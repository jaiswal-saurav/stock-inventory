"""Indian GST state codes (first two digits of a GSTIN)."""

STATES = {
    "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh",
    "05": "Uttarakhand", "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh",
    "10": "Bihar", "11": "Sikkim", "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur",
    "15": "Mizoram", "16": "Tripura", "17": "Meghalaya", "18": "Assam", "19": "West Bengal",
    "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh", "24": "Gujarat",
    "26": "Dadra and Nagar Haveli and Daman and Diu", "27": "Maharashtra", "29": "Karnataka",
    "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry",
    "35": "Andaman and Nicobar Islands", "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh",
    "97": "Other Territory",
}


def resolve_state(validator, gstin_field="gstin", code_field="state_code", name_field="state"):
    """Fill state_code/state from the GSTIN (authoritative) or the chosen code; record errors.

    Works on a Validator after its string fields have been checked.
    """
    clean, errors = validator.clean, validator.errors
    gstin = clean.get(gstin_field)
    code = clean.get(code_field)
    if code and code not in STATES:
        errors[code_field] = "Unknown state code"
        return
    if gstin and gstin_field not in errors:
        gst_code = gstin[:2]
        if gst_code not in STATES:
            errors[gstin_field] = "GSTIN starts with an unknown state code"
            return
        if code and code != gst_code:
            errors[code_field] = f"Doesn't match the GSTIN (state code {gst_code})"
            return
        code = gst_code
        clean[code_field] = code
    if code_field in clean:
        clean[name_field] = STATES[code] if code else None
