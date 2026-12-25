from zoneinfo import available_timezones

from flask import g

from models import LABEL_LAYOUTS, Business, db
from services import business_service
from utils.auth import require_permission
from utils.http import ok
from utils.india import resolve_state
from utils.validation import GSTIN_RE, PINCODE_RE, Validator, json_body

from . import api_v1


def _business():
    return db.session.get(Business, g.business_id)


@api_v1.get("/business/settings")
@require_permission("business.settings.view")
def get_settings():
    return ok(business_service.serialize_settings(_business()))


@api_v1.put("/business/settings")
@require_permission("business.settings.manage")
def update_settings():
    body = json_body()
    v = (Validator(body)
         .string("name", required=True, max_length=200)
         .string("legal_name", max_length=200)
         .string("phone", max_length=30)
         .email("email")
         .string("gstin", max_length=15, upper=True, pattern=GSTIN_RE, message="Enter a valid 15-character GSTIN")
         .string("address_line1", max_length=200)
         .string("address_line2", max_length=200)
         .string("city", max_length=100)
         .string("state_code", max_length=2)
         .string("pincode", max_length=6, pattern=PINCODE_RE, message="Enter a 6-digit PIN code")
         .string("currency", max_length=3, upper=True)
         .string("timezone", max_length=64)
         .string("invoice_prefix", max_length=20)
         .string("receipt_prefix", max_length=20)
         .string("purchase_prefix", max_length=20)
         .string("return_prefix", max_length=20)
         .integer("default_invoice_due_days", minimum=0, maximum=365)
         .choice("label_layout", LABEL_LAYOUTS)
         .choice("bill_print_format", ("a4", "thermal", "both"))
         .decimal("max_staff_discount_percent", minimum=0, maximum=100)
         .decimal("opening_cash", minimum=0, maximum=999999999)
         .date("cash_start_date"))
    resolve_state(v)
    if v.clean.get("timezone") and v.clean["timezone"] not in available_timezones():
        v.errors["timezone"] = "Unknown timezone"
    if "opening_cash" in v.clean and v.clean["opening_cash"] is None:
        v.errors["opening_cash"] = "This field is required"
    if "bill_print_format" in v.clean and v.clean["bill_print_format"] is None:
        v.errors["bill_print_format"] = "This field is required"
    if "max_staff_discount_percent" in v.clean and v.clean["max_staff_discount_percent"] is None:
        v.errors["max_staff_discount_percent"] = "This field is required"
    for field in ("currency", "timezone", "invoice_prefix", "receipt_prefix", "purchase_prefix", "return_prefix"):
        if field in body and v.clean.get(field) is None and field not in v.errors:
            v.errors[field] = "This field is required"
    data = v.validate()
    return ok(business_service.update_settings(_business(), data))
