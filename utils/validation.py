"""Small request-body validation helpers. Backend validation is authoritative."""
import re

from flask import request

from .http import ValidationError

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
PINCODE_RE = re.compile(r"^\d{6}$")
MIN_PASSWORD_LENGTH = 8


def json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object")
    return data


class Validator:
    """Collects field errors so the client gets them all at once."""

    def __init__(self, data):
        self.data = data
        self.errors = {}
        self.clean = {}

    def string(self, name, *, required=False, max_length=None, lower=False, upper=False, pattern=None, message=None):
        raw = self.data.get(name)
        if raw is None or (isinstance(raw, str) and raw.strip() == ""):
            if required:
                self.errors[name] = "This field is required"
            elif name in self.data:
                self.clean[name] = None
            return self
        if not isinstance(raw, str):
            self.errors[name] = "Must be text"
            return self
        value = raw.strip()
        if lower:
            value = value.lower()
        if upper:
            value = value.upper()
        if max_length and len(value) > max_length:
            self.errors[name] = f"Must be at most {max_length} characters"
        elif pattern and not pattern.match(value):
            self.errors[name] = message or "Invalid format"
        else:
            self.clean[name] = value
        return self

    def email(self, name, *, required=False):
        return self.string(name, required=required, max_length=200, lower=True, pattern=EMAIL_RE,
                           message="Enter a valid email address")

    def password(self, name, *, required=True):
        raw = self.data.get(name)
        if not raw:
            if required:
                self.errors[name] = "This field is required"
            return self
        if not isinstance(raw, str) or len(raw) < MIN_PASSWORD_LENGTH:
            self.errors[name] = f"Must be at least {MIN_PASSWORD_LENGTH} characters"
        elif len(raw) > 128:
            self.errors[name] = "Must be at most 128 characters"
        else:
            self.clean[name] = raw
        return self

    def boolean(self, name, *, required=False):
        if name not in self.data:
            if required:
                self.errors[name] = "This field is required"
            return self
        if not isinstance(self.data[name], bool):
            self.errors[name] = "Must be true or false"
        else:
            self.clean[name] = self.data[name]
        return self

    def integer(self, name, *, required=False, minimum=None, maximum=None):
        if name not in self.data or self.data[name] is None:
            if required:
                self.errors[name] = "This field is required"
            return self
        value = self.data[name]
        if isinstance(value, bool) or not isinstance(value, int):
            self.errors[name] = "Must be a whole number"
        elif minimum is not None and value < minimum:
            self.errors[name] = f"Must be at least {minimum}"
        elif maximum is not None and value > maximum:
            self.errors[name] = f"Must be at most {maximum}"
        else:
            self.clean[name] = value
        return self

    def id_list(self, name, *, required=False):
        if name not in self.data:
            if required:
                self.errors[name] = "This field is required"
            return self
        value = self.data[name]
        if not isinstance(value, list) or not all(isinstance(v, int) and not isinstance(v, bool) for v in value):
            self.errors[name] = "Must be a list of ids"
        else:
            self.clean[name] = sorted(set(value))
        return self

    def string_list(self, name, *, required=False):
        if name not in self.data:
            if required:
                self.errors[name] = "This field is required"
            return self
        value = self.data[name]
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            self.errors[name] = "Must be a list of text values"
        else:
            self.clean[name] = sorted(set(value))
        return self

    def validate(self):
        if self.errors:
            raise ValidationError("Please correct the highlighted fields", self.errors)
        return self.clean
