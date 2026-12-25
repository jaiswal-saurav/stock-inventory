"""Gap-free, per-business document numbers (invoice, receipt, purchase, return) and record codes.

Takes a row lock (SELECT ... FOR UPDATE) so two cashiers can never get the same number.
Call inside the same transaction that creates the document; the number is consumed
only if that transaction commits.
"""
from models import BusinessSettings, DocumentSequence, db

PREFIX_FIELDS = {
    "invoice": "invoice_prefix",
    "receipt": "receipt_prefix",
    "purchase": "purchase_prefix",
    "return": "return_prefix",
}
# Codes for master records and internal documents use fixed prefixes.
FIXED_PREFIXES = {
    "product": "P-",
    "supplier": "S-",
    "customer": "C-",
    "bundle": "B-",
    "supplier_payment": "SP-",
    "agent": "AG-",
    "agent_payment": "AP-",
    "stock_adjustment": "ADJ-",
    "stock_count": "SC-",
    "estimate": "EST-",  # estimates are not tax invoices, so they have their own series
    "credit_note": "CN-",
    "refund": "RF-",
    "expense": "EXP-",
    "income": "INC-",
    "cash_transfer": "CT-",
}


def next_number(business_id, doc_type):
    if doc_type not in PREFIX_FIELDS and doc_type not in FIXED_PREFIXES:
        raise ValueError(f"Unknown document type: {doc_type}")

    seq = db.session.execute(
        db.select(DocumentSequence)
        .where(DocumentSequence.business_id == business_id, DocumentSequence.doc_type == doc_type)
        .execution_options(populate_existing=True).with_for_update()
    ).scalar_one_or_none()
    if seq is None:
        # First use: create the row, then lock it. A concurrent creator hits the unique
        # constraint; the caller's transaction retries.
        seq = DocumentSequence(business_id=business_id, doc_type=doc_type, next_value=1)
        db.session.add(seq)
        db.session.flush()

    if doc_type in FIXED_PREFIXES:
        prefix = FIXED_PREFIXES[doc_type]
    else:
        settings = db.session.execute(
            db.select(BusinessSettings).where(BusinessSettings.business_id == business_id)
        ).scalar_one()
        prefix = getattr(settings, PREFIX_FIELDS[doc_type])

    value = seq.next_value
    seq.next_value = value + 1
    db.session.flush()
    return f"{prefix}{value:0{seq.padding}d}"
