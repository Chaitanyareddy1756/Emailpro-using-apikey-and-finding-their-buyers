
import csv
from pathlib import Path
from datetime import datetime
from config import (
    BUYERS_CSV, BUSINESS_EMAILS_CSV, INDIVIDUAL_EMAILS_CSV,
    SENT_LOG_CSV, INCOMPLETE_CSV, SETTINGS_JSON
)
import json

BUYER_FIELDS = [
    "buyer_name", "company_name", "email", "website", "country",
    "source_platform", "business_type", "relevant_url", "product",
    "validation_status", "classification", "contacted_status"
]

SENT_FIELDS = [
    "buyer_name", "company_name", "email", "country", "product",
    "source_platform", "classification", "timestamp", "status",
    "attachment", "error"
]

def ensure_files():
    for path, fields in [
        (BUYERS_CSV, BUYER_FIELDS),
        (SENT_LOG_CSV, SENT_FIELDS),
        (INCOMPLETE_CSV, BUYER_FIELDS),
    ]:
        if not path.exists():
            with path.open("w", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=fields).writeheader()
    for path in [BUSINESS_EMAILS_CSV, INDIVIDUAL_EMAILS_CSV]:
        if not path.exists():
            with path.open("w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(["email"])

def read_csv(path):
    if not path.exists():
        return []
    with path.open("r", newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def write_csv(path, rows, fields):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

def append_csv(path, row, fields):
    with path.open("a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=fields).writerow(row)

def append_buyers(rows):
    ensure_files()
    existing = {r.get("email","").strip().lower() for r in read_csv(BUYERS_CSV) if r.get("email")}
    new_rows = []
    for row in rows:
        email = row.get("email","").strip().lower()
        if email and email not in existing:
            row["email"] = email
            new_rows.append(row)
            existing.add(email)
    if new_rows:
        with BUYERS_CSV.open("a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=BUYER_FIELDS).writerows(new_rows)
    return new_rows

def contacted_emails():
    return {
        r.get("email","").strip().lower()
        for r in read_csv(SENT_LOG_CSV)
        if r.get("email") and r.get("status") in {"sent", "delivered"}
    }

def append_send(row):
    ensure_files()
    append_csv(SENT_LOG_CSV, row, SENT_FIELDS)

def save_classifications(business, individual):
    with BUSINESS_EMAILS_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["email"]); w.writerows([[e] for e in business])
    with INDIVIDUAL_EMAILS_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["email"]); w.writerows([[e] for e in individual])

def load_settings():
    if SETTINGS_JSON.exists():
        try:
            return json.loads(SETTINGS_JSON.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}

def save_settings(settings):
    SETTINGS_JSON.write_text(json.dumps(settings, indent=2), encoding="utf-8")

def timestamp():
    return datetime.now().astimezone().isoformat(timespec="seconds")
