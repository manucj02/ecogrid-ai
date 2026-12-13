"""Environment-driven configuration. No secrets are ever hard-coded."""
import os
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

load_dotenv()

TZ = ZoneInfo(os.getenv("AGENCY_TZ", "Europe/Riga"))


def env(name, default=""):
    return os.getenv(name, default)


def db_path():
    return env("DB_PATH", "data/ecogrid.db")


def public_url():
    return env("PUBLIC_URL", "").rstrip("/")


def daily_email_time():
    return env("DAILY_EMAIL_TIME", "18:00")


ROLES = {
    "ATLAS": "AI Project Manager / Chief of Staff",
    "PULSE": "Energy Data Analyst",
    "SENTINEL": "Energy Waste Detection Agent",
    "ORACLE": "Energy Demand Forecasting Agent",
    "ECONOVA": "Energy Cost Optimization Agent",
    "CARBON": "Carbon Emissions and Sustainability Agent",
    "OPTIMA": "Energy Efficiency and Recommendation Agent",
    "VISION": "Sustainability Reporting Agent",
}
SPECIALISTS = [a for a in ROLES if a != "ATLAS"]
STATUSES = ["Queued", "In Progress", "Blocked", "Completed"]
PRIORITIES = ["Low", "Medium", "High", "Critical"]
