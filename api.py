"""
JSON API blueprint for the React/Vite frontend.

This does NOT touch the existing template routes in app.py — it's purely
additive, so the original server-rendered UI keeps working if you still
want it. All pipeline logic (search, enrichment, validation, classification,
sending) is reused as-is from the existing modules; this file only adapts
inputs/outputs to JSON instead of form posts + render_template.

Mount with:
    from api import api_bp
    app.register_blueprint(api_bp, url_prefix="/api")
"""
import csv
import io
from pathlib import Path

from flask import Blueprint, jsonify, request, session, send_file
from werkzeug.utils import secure_filename

from config import (
    UPLOAD_DIR, PRESENTATION_PATH, DAILY_SEND_LIMIT,
    SENDER_NAME, COMPANY_NAME, SENDER_PHONE,
)
from data_store import (
    read_csv, append_buyers, contacted_emails, save_classifications,
    load_settings, save_settings,
    BUYERS_CSV, INCOMPLETE_CSV, BUYER_FIELDS, SENT_LOG_CSV,
)
from search.hunter_discover import search_hunter_buyers
from search.website_search import enrich_website
from validation.hunter import enrich_missing_emails
from validation.email_validator import validate_and_clean
from classification.gemini_classifier import classify_records
from outreach.attachment_handler import valid_attachment
from outreach.gmail_sender import send_campaign
from activity_logging.activity_logger import log_send
from reports.report_generator import summarize, csv_report

api_bp = Blueprint("api", __name__)


def _json_error(message, status=400):
    return jsonify({"error": message}), status


@api_bp.get("/stats")
def stats():
    buyers = read_csv(BUYERS_CSV)
    sent_log = read_csv(SENT_LOG_CSV)
    incomplete = read_csv(INCOMPLETE_CSV)
    sent_count = sum(1 for r in sent_log if r.get("status") == "sent")
    total_attempts = len(sent_log) or 1
    delivery_rate = round((sent_count / total_attempts) * 100) if sent_log else 0
    return jsonify({
        "buyers": len(buyers),
        "sent": sent_count,
        "delivery_rate": delivery_rate,
        "incomplete": len(incomplete),
    })


@api_bp.post("/discover")
def discover():
    payload = request.get_json(silent=True) or {}
    product = (payload.get("product") or "").strip()
    country = (payload.get("country") or "").strip()
    buyer_type = (payload.get("buyer_type") or "").strip() or "buyer"
    keywords = (payload.get("keywords") or "").strip() or f"{product} {buyer_type} {country}"

    try:
        max_results = min(int(payload.get("max_results", 20)), 20)
    except (TypeError, ValueError):
        max_results = 20

    if not product or not country:
        return _json_error("Product and target country are required.")

    records, error = search_hunter_buyers(product, country, buyer_type, keywords, max_results)
    if error:
        # Non-fatal: the response below exposes the warning to the React UI.
        pass

    for r in records:
        enrich_website(r)

    records = enrich_missing_emails(records)
    valid, incomplete = validate_and_clean(records)
    append_buyers(valid)

    if incomplete:
        with INCOMPLETE_CSV.open("a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=BUYER_FIELDS).writerows(incomplete)

    session["last_discovery"] = valid
    return jsonify({
        "valid_count": len(valid),
        "incomplete_count": len(incomplete),
        "search_warning": error,
        "records": valid,
    })


@api_bp.get("/buyers")
def buyers():
    records = session.get("last_discovery") or read_csv(BUYERS_CSV)
    return jsonify(records)


@api_bp.post("/classify")
def classify():
    payload = request.get_json(silent=True) or {}
    records = payload.get("records") or session.get("last_discovery") or read_csv(BUYERS_CSV)
    records = classify_records(records)

    business_types = {
        "business buyer", "importer", "distributor",
        "wholesaler", "retailer", "high-priority lead",
    }
    save_classifications(
        [r["email"] for r in records if r.get("classification") in business_types],
        [r["email"] for r in records if r.get("classification") == "individual buyer"],
    )
    session["last_discovery"] = records
    return jsonify({"records": records})


@api_bp.post("/send")
def send():
    records = session.get("last_discovery") or read_csv(BUYERS_CSV)
    already = contacted_emails()

    subject = request.form.get("subject", "")
    body = request.form.get("body", "")
    audience = request.form.get("audience", "all")
    try:
        limit = int(request.form.get("limit", DAILY_SEND_LIMIT))
    except ValueError:
        limit = DAILY_SEND_LIMIT
    try:
        delay = float(request.form.get("delay", "2"))
    except ValueError:
        delay = 2

    if audience != "all":
        records = [r for r in records if (r.get("classification", "").lower() == audience.lower())]

    candidates = []
    for r in records:
        email = r.get("email", "").strip().lower()
        if not email or email in already:
            continue
        candidates.append(r)

    attachment = request.files.get("attachment")
    attachment_path = ""
    if attachment and attachment.filename:
        filename = secure_filename(attachment.filename)
        path = UPLOAD_DIR / filename
        attachment.save(path)
        attachment_path = str(path)
    elif PRESENTATION_PATH.exists():
        attachment_path = str(PRESENTATION_PATH)

    if not attachment_path or not valid_attachment(attachment_path):
        return _json_error("Please provide a valid company presentation/product catalogue attachment.")

    try:
        results = send_campaign(candidates, subject, body, attachment_path, limit=limit, delay=delay)
    except Exception as exc:
        return _json_error(str(exc), 500)

    for record, status_, error in results:
        log_send(record, status_, Path(attachment_path).name, error)

    session["last_report"] = [
        {"email": r.get("email", ""), "company": r.get("company_name", ""), "status": s, "error": e}
        for r, s, e in results
    ]
    summary = summarize(results)
    return jsonify({"sent": summary["sent"], "failed": summary["failed"]})


@api_bp.get("/report")
def report():
    results = session.get("last_report", [])
    return jsonify({
        "results": results,
        "summary": {
            "total": len(results),
            "sent": sum(1 for r in results if r["status"] == "sent"),
            "failed": sum(1 for r in results if r["status"] == "failed"),
        },
    })


@api_bp.get("/download-report")
def download_report():
    results = session.get("last_report", [])
    rows = [({"email": r["email"], "company_name": r["company"]}, r["status"], r["error"]) for r in results]
    data = csv_report(rows).encode("utf-8-sig")
    return send_file(
        io.BytesIO(data), mimetype="text/csv", as_attachment=True,
        download_name="campaign_report.csv",
    )


@api_bp.get("/settings")
def get_settings():
    saved = load_settings()
    return jsonify({
        "sender_name": saved.get("sender_name", SENDER_NAME),
        "company_name": saved.get("company_name", COMPANY_NAME),
        "sender_phone": saved.get("sender_phone", SENDER_PHONE),
        "daily_send_limit": saved.get("daily_send_limit", DAILY_SEND_LIMIT),
    })


@api_bp.post("/settings")
def post_settings():
    payload = request.get_json(silent=True) or {}
    save_settings(payload)
    return jsonify({"ok": True})
