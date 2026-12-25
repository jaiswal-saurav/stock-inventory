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


_ONES = ("", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve",
         "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen")
_TENS = ("", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety")


def _below_hundred(n):
    return _ONES[n] if n < 20 else (_TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else ""))


def _below_thousand(n):
    hundreds, rest = divmod(n, 100)
    parts = [_ONES[hundreds] + " Hundred"] if hundreds else []
    if rest:
        parts.append(_below_hundred(rest))
    return " ".join(parts)


def number_in_words(n):
    """Whole number in Indian words: 125000 -> 'One Lakh Twenty Five Thousand'."""
    if n == 0:
        return "Zero"
    parts = []
    crore, n = divmod(n, 10_000_000)
    if crore:
        parts.append(number_in_words(crore) + " Crore")
    lakh, n = divmod(n, 100_000)
    if lakh:
        parts.append(_below_hundred(lakh) + " Lakh")
    thousand, n = divmod(n, 1000)
    if thousand:
        parts.append(_below_hundred(thousand) + " Thousand")
    if n:
        parts.append(_below_thousand(n))
    return " ".join(parts)


def rupees_in_words(amount):
    """Decimal amount -> 'Rupees One Thousand Two Hundred Fifty and Fifty Paise Only'."""
    from decimal import ROUND_HALF_UP, Decimal
    paise_total = int((Decimal(amount) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    rupees, paise = divmod(abs(paise_total), 100)
    words = "Rupees " + number_in_words(rupees)
    if paise:
        words += " and " + _below_hundred(paise) + " Paise"
    return words + " Only"
