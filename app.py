
import io
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, flash, send_file, session
from werkzeug.utils import secure_filename

from config import (
    BASE_DIR, UPLOAD_DIR, PRESENTATION_PATH, SEARCH_KEYWORD, DAILY_SEND_LIMIT,
    SENDER_NAME, COMPANY_NAME, SENDER_PHONE
)
from data_store import (
    ensure_files, read_csv, append_buyers, contacted_emails, save_classifications,
    BUYERS_CSV, INCOMPLETE_CSV, BUYER_FIELDS, SENT_LOG_CSV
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

app = Flask(__name__)
app.secret_key = __import__("os").getenv("FLASK_SECRET_KEY", "local-demo-secret")
ensure_files()

# --- React/Vite frontend support -------------------------------------------------
# Registers /api/* JSON endpoints (see api.py) for the new frontend, and enables
# CORS with credentials so the SPA's session cookie (used for last_discovery /
# last_report) works across origins in local dev. This is purely additive: every
# existing template route below is untouched.
from flask_cors import CORS
from api import api_bp

CORS(
    app,
    supports_credentials=True,
    origins=__import__("os").getenv("FRONTEND_ORIGIN", "http://localhost:5173").split(","),
)
app.register_blueprint(api_bp, url_prefix="/api")
# Cross-origin session cookies (React dev server on :5173, Flask on :5000) need
# SameSite=None + Secure in real deployments; for local http dev, Lax still works
# because both are localhost. Adjust if you deploy the two on different domains.

DEFAULT_SUBJECT = "Export Partnership Opportunity – <Product Name>"
DEFAULT_BODY = """Dear <Buyer Name>,

I hope this email finds you well.

We came across your company while researching businesses involved in the import, distribution, or sale of <Product Name>.

We would like to introduce our company and explore a potential business partnership with your organization. We offer quality products suitable for international buyers, distributors, wholesalers, and retailers.

Buyer Details

• Contact Name: <Buyer Name>
• Company Name: <Company Name>
• Country: <Country>
• Website: <Website>
• Source Platform: <Source Platform>

Product Details

• Product Name: <Product Name>
• Product Category: Export product
• Export Availability: Available for international orders
• Customization Options: Available on request
• Minimum Order Quantity: Discussable
• Shipping Availability: International shipping available

Please find our company presentation and product information attached for your review.

We would be pleased to discuss pricing, product specifications, samples, customization, and long-term supply opportunities.

Thank you for your time and consideration. We look forward to hearing from you.

Best Regards,

<Sender Name>
<Sender Company Name>
<Email Address>
<Phone Number>
"""

@app.context_processor
def inject_globals():
    return {
        "sender_name": SENDER_NAME,
        "company_name": COMPANY_NAME,
        "sender_phone": SENDER_PHONE,
    }

@app.route("/")
def home():
    buyers = read_csv(BUYERS_CSV)
    sent = read_csv(SENT_LOG_CSV)
    return render_template("home.html", buyers=len(buyers), sent=len(sent))

@app.route("/upload", methods=["GET", "POST"])
def upload():
    if request.method == "POST":
        product = request.form.get("product", "").strip()
        country = request.form.get("country", "").strip()
        buyer_type = request.form.get("buyer_type", "").strip() or "buyer"
        keywords = request.form.get("keywords", "").strip() or f"{product} {buyer_type} {country}"
        try:
            max_results = min(int(request.form.get("max_results", "20")), 20)
        except ValueError:
            max_results = 20

        if not product or not country:
            flash("Product and target country are required.", "error")
            return redirect(url_for("upload"))

        records, error = search_hunter_buyers(product, country, buyer_type, keywords, max_results)
        if error:
            flash(f"Hunter buyer discovery: {error}", "error")

        # Enrich with website text where available.
        for r in records:
            enrich_website(r)

        # Hunter email discovery.
        records = enrich_missing_emails(records)

        valid, incomplete = validate_and_clean(records)
        append_buyers(valid)

        if incomplete:
            with INCOMPLETE_CSV.open("a", newline="", encoding="utf-8") as f:
                import csv
                csv.DictWriter(f, fieldnames=BUYER_FIELDS).writerows(incomplete)

        session["last_discovery"] = valid
        flash(
            f"Buyer discovery completed: {len(valid)} valid buyer contact(s), "
            f"{len(incomplete)} incomplete/invalid record(s).",
            "success" if valid else "error",
        )
        return redirect(url_for("classify"))

    return render_template("upload.html", default_product=SEARCH_KEYWORD)

@app.route("/classify", methods=["GET", "POST"])
def classify():
    records = session.get("last_discovery") or read_csv(BUYERS_CSV)
    if request.method == "POST":
        records = classify_records(records)
        save_classifications(
            [r["email"] for r in records if r.get("classification") in {"business buyer","importer","distributor","wholesaler","retailer","high-priority lead"}],
            [r["email"] for r in records if r.get("classification") == "individual buyer"],
        )
        session["last_discovery"] = records
        flash("AI classification completed.", "success")
    return render_template("classify.html", records=records)

@app.route("/send", methods=["GET", "POST"])
def send():
    records = session.get("last_discovery") or read_csv(BUYERS_CSV)
    already = contacted_emails()

    if request.method == "POST":
        subject = request.form.get("subject", DEFAULT_SUBJECT)
        body = request.form.get("body", DEFAULT_BODY)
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
            records = [
                r for r in records
                if (r.get("classification","").lower() == audience.lower())
            ]

        candidates = []
        for r in records:
            email = r.get("email","").strip().lower()
            if not email:
                continue
            if email in already:
                r["contacted_status"] = "already_contacted"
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
            flash("Please provide a valid company presentation/product catalogue attachment.", "error")
            return redirect(url_for("send"))

        try:
            results = send_campaign(
                candidates, subject, body, attachment_path, limit=limit, delay=delay
            )
        except Exception as exc:
            flash(str(exc), "error")
            return redirect(url_for("send"))

        for record, status, error in results:
            log_send(record, status, Path(attachment_path).name, error)

        session["last_report"] = [
            {"email": r.get("email",""), "company": r.get("company_name",""),
             "status": s, "error": e}
            for r, s, e in results
        ]
        summary = summarize(results)
        flash(
            f"Campaign complete: {summary['sent']} sent, {summary['failed']} failed.",
            "success" if summary["sent"] else "error",
        )
        return redirect(url_for("report"))

    return render_template(
        "send.html",
        records=records,
        subject=DEFAULT_SUBJECT,
        body=DEFAULT_BODY,
        daily_limit=DAILY_SEND_LIMIT,
    )

@app.route("/report")
def report():
    results = session.get("last_report", [])
    return render_template("report.html", results=results, summary={
        "total": len(results),
        "sent": sum(1 for r in results if r["status"] == "sent"),
        "failed": sum(1 for r in results if r["status"] == "failed"),
    })

@app.route("/download-report")
def download_report():
    results = session.get("last_report", [])
    rows = []
    for r in results:
        rows.append(({"email": r["email"], "company_name": r["company"]}, r["status"], r["error"]))
    data = csv_report(rows).encode("utf-8-sig")
    return send_file(
        io.BytesIO(data),
        mimetype="text/csv",
        as_attachment=True,
        download_name="campaign_report.csv",
    )

@app.route("/settings")
def settings():
    return render_template("settings.html")

if __name__ == "__main__":
    app.run(debug=True)
