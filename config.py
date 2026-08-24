
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

GMAIL_EMAIL = os.getenv("GMAIL_EMAIL") or os.getenv("SMTP_EMAIL", "")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD") or os.getenv("SMTP_APP_PASSWORD", "")
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))

GOOGLE_PLACES_API_KEY = os.getenv("GOOGLE_PLACES_API_KEY", "")
HUNTER_API_KEY = os.getenv("HUNTER_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

SENDER_NAME = os.getenv("SENDER_NAME", "Export Sales Team")
COMPANY_NAME = os.getenv("COMPANY_NAME", "Export Company")
SENDER_PHONE = os.getenv("SENDER_PHONE", "")
SEARCH_KEYWORD = os.getenv("SEARCH_KEYWORD", "Singing Bowls")
DAILY_SEND_LIMIT = int(os.getenv("DAILY_SEND_LIMIT", "20"))
SEND_DELAY = float(os.getenv("SEND_DELAY", "2"))
PRESENTATION_PATH = BASE_DIR / os.getenv(
    "PRESENTATION_PATH", "assets/company_presentation.pdf"
)

DATA_DIR = BASE_DIR / "data"
ASSETS_DIR = BASE_DIR / "assets"
UPLOAD_DIR = BASE_DIR / "uploads"

BUYERS_CSV = DATA_DIR / "buyers.csv"
BUSINESS_EMAILS_CSV = DATA_DIR / "business_emails.csv"
INDIVIDUAL_EMAILS_CSV = DATA_DIR / "individual_emails.csv"
SENT_LOG_CSV = DATA_DIR / "sent_log.csv"
INCOMPLETE_CSV = DATA_DIR / "incomplete_review.csv"
SETTINGS_JSON = DATA_DIR / "settings.json"

for path in [DATA_DIR, ASSETS_DIR, UPLOAD_DIR]:
    path.mkdir(parents=True, exist_ok=True)
