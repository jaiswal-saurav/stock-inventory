"""Business-local dates. Timestamps are stored in UTC; calendar dates follow the business timezone."""
from datetime import datetime
from zoneinfo import ZoneInfo

from models import BusinessSettings, db


def business_today(business_id):
    tz = db.session.execute(
        db.select(BusinessSettings.timezone).where(BusinessSettings.business_id == business_id)
    ).scalar_one_or_none() or "Asia/Kolkata"
    return datetime.now(ZoneInfo(tz)).date()
