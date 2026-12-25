import os
import json
import redis
import flask
import decimal
from flask import Flask, jsonify, request, render_template, redirect
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_cors import CORS
from flask_session import Session
from models import db, AuditLog
from json import JSONEncoder
from functools import wraps
from werkzeug.security import check_password_hash, generate_password_hash
import datetime
from urllib.parse import urlparse
from config import Config
from io import BytesIO
from flask import send_file

app = Flask(__name__)
env = os.environ.get
CORS(app, supports_credentials=True, origins=['http://localhost:9000'])
BUCKET_NAME = 'al-zain-saas'

def set_session(user):
    import uuid
    flask.session['user_id'] = user.id
    flask.session['email'] = user.email
    flask.session['first_name'] = getattr(user, 'first_name', '')
    flask.session['last_name'] = getattr(user, 'last_name', '')
    flask.session['is_active'] = user.is_active
    flask.session['is_first_login'] = user.is_first_login
    flask.session['last_login'] = str(user.last_login)
    flask.session['privilege'] = user.privilege
    

app.config.from_object(Config)
redis_client = redis.from_url(app.config['SESSION_REDIS_URL'])
app.config['SESSION_REDIS'] = redis_client

redis_conn = redis.Redis()

Session(app)
db.init_app(app)
migrate = Migrate(app, db)
class JsonEncoder(JSONEncoder):
    def default(self, obj):
        if isinstance(obj, decimal.Decimal):
            return float(obj)
        if isinstance(obj, datetime.date):
            return str(obj)

app.json_encoder = JsonEncoder
def requires_auth(privileges=None):
    def wrapper(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            session = flask.session
            # Check if user is logged in
            if "user_id" not in session:
                return flask.jsonify(msg="Unauthorized Request!"), 401

            user_privileges = set(session.get("privilege", []))

            if privileges:
                required_privileges = set(privileges)
                if not required_privileges.intersection(user_privileges):
                    return flask.jsonify(msg="Forbidden! You don't have the required privileges."), 403

            return f(*args, **kwargs)

        return decorated

    return wrapper


def log_user_activity(**data):
    from datetime import datetime
    audit_log = AuditLog()
    audit_log.page_name = data.get("page_name", "")
    audit_log.event_type = data.get("event_type")
    audit_log.event_description = data.get("event_description")
    audit_log.user_id = data.get("user_id", flask.session.get("user_id"))
    audit_log.create_datetime = datetime.utcnow()
    audit_log.purchase_request_id = data.get("purchase_request_id")
    audit_log.extra_details = json.dumps(data.get("extra_details", {}))
    audit_log.new_value = json.dumps(data.get("new_value", {}))
    audit_log.old_value = json.dumps(data.get("old_value", {}))

    try:
        db.session.add(audit_log)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        print(f"Logging error: {e}")


@app.route("/api/login/", methods=["POST"])
def login(*args,**kwargs):
    """
    This is the login API endpoint.
    This function is called when a GET,POST request is made to /api/login/.
    """
    from models import User
    from sqlalchemy import or_
    from datetime import datetime

    try:
        data = flask.request.json

        email = data.get('email')
        password = data.get('password')

        user = User.query.filter(or_(User.email==email)).first()

        if user is not None and check_password_hash(user.password, password):
            set_session(user)
            # "Remember me": keep the session for PERMANENT_SESSION_LIFETIME (Flask default 31 days),
            # otherwise the cookie ends when the browser closes.
            flask.session.permanent = bool(data.get('remember_me'))
            temp_dict=dict()
            temp_dict['user_id'] = user.id
            temp_dict['email'] = user.email
            temp_dict['first_name'] = user.first_name
            temp_dict['last_name'] = user.last_name
            temp_dict['privilege'] = user.privilege
            temp_dict['is_first_login'] = user.is_first_login
            temp_dict['last_login'] = str(user.last_login)
            temp_dict['is_active'] = str(user.is_active)
            temp_dict['last_login'] = str(user.last_login)

            
            user.last_login = datetime.utcnow()

            if user.is_first_login:
                user.is_first_login=False
        
            db.session.add(user)
            db.session.commit()
            
            return flask.jsonify(ok=True, data=temp_dict)
        else:
            return flask.jsonify(ok=False, error="No such user or incorrect password")
    except KeyError as e:
        return flask.jsonify(error = f"Missing parameter: {str(e)}")
    except Exception as e:
        return flask.jsonify(error = f"An error occurred: {str(e)}")

@app.route("/api/get_authenticated_user_information/")
def get_authenticated_user_information():
    from models import User
    if "user_id" in flask.session:
        user = db.session.get(User, flask.session["user_id"])
        if user:
            set_session(user)
            temp_dict=dict()
            temp_dict['user_id'] = user.id
            temp_dict['email'] = user.email
            temp_dict['first_name'] = user.first_name
            temp_dict['last_name'] = user.last_name
            temp_dict['privilege'] = user.privilege
            temp_dict['is_first_login'] = user.is_first_login
            temp_dict['last_login'] = str(user.last_login)
            temp_dict['is_active'] = str(user.is_active)
            temp_dict['last_login'] = str(user.last_login)

            return flask.jsonify(ok=True, data=temp_dict)
        else:
            return flask.jsonify(ok=False, error="No such user or incorrect password") 
    return flask.jsonify(ok=False)


@app.route('/api/logout', methods=['GET'])
def logout():
    map(lambda x: flask.session.pop(x), flask.session.keys())
    flask.session.clear()
    return flask.jsonify(ok=True)


@app.route("/api/create/", methods=["POST"])
def create():
    from datetime import datetime
    from models import User
    data = flask.request.json

    hashed_password = generate_password_hash(data['password'], method='pbkdf2:sha512', salt_length=8)

    user = User(
        email=data.get('email'),
        first_name=data.get('first_name'),
        last_name=data.get('last_name'),
        password=hashed_password,
        privilege=data.get('privilege', []),
        department=data.get('department'),
        role=data.get('role'),
        is_first_login=data.get('is_first_login', True),
        is_active=data.get('is_active', True),
        last_login=datetime.utcnow(),
        create_datetime=datetime.utcnow(),
        update_datetime=datetime.utcnow(),
        created_by=data.get('created_by', 1),
        updated_by=data.get('updated_by')
    )

    db.session.add(user)
    db.session.commit()
    return flask.jsonify(ok=True)


# ---------------------------------------------------------------------------
# Forgot password: email OTP -> verify OTP -> set new password
# OTPs and reset tokens live in Redis with a short expiry.
# ---------------------------------------------------------------------------
OTP_TTL_SECONDS = 10 * 60
OTP_MAX_ATTEMPTS = 5


def _otp_key(email):
    return f"pwd_reset:otp:{email}"


def _otp_attempts_key(email):
    return f"pwd_reset:attempts:{email}"


def _reset_token_key(email):
    return f"pwd_reset:token:{email}"


def send_email(to_address, subject, body_text):
    """Send a plain-text email through AWS SES.
    With DEBUG_EMAIL_SEND on, every email goes to TEST_EMAIL_ID instead of the real recipient."""
    import boto3

    if app.config.get('DEBUG_EMAIL_SEND'):
        to_address = app.config['TEST_EMAIL_ID']

    ses = boto3.client('ses', region_name=app.config['AWS_REGION'])
    ses.send_email(
        Source=app.config['SENDER_EMAIL'],
        Destination={'ToAddresses': [to_address]},
        Message={
            'Subject': {'Data': subject},
            'Body': {'Text': {'Data': body_text}},
        },
    )


@app.route("/api/forgot_password/", methods=["POST"])
def forgot_password():
    import secrets
    from models import User

    email = ((flask.request.json or {}).get('email') or '').strip().lower()
    if not email:
        return flask.jsonify(ok=False, error="Email is required")

    user = User.query.filter(db.func.lower(User.email) == email).first()
    if user is not None and user.is_active is not False:
        otp = f"{secrets.randbelow(1_000_000):06d}"
        redis_client.setex(_otp_key(email), OTP_TTL_SECONDS, generate_password_hash(otp))
        redis_client.delete(_otp_attempts_key(email))
        try:
            send_email(
                user.email,
                "Your StockInvoice password reset code",
                f"Your password reset code is {otp}. It expires in {OTP_TTL_SECONDS // 60} minutes.\n\n"
                "If you didn't ask to reset your password, you can ignore this email.",
            )
        except Exception as e:
            app.logger.exception("Failed to send password reset email")
            return flask.jsonify(ok=False, error=f"Could not send email: {str(e)}")

    # Same answer whether or not the account exists, so the form can't be used to discover emails.
    return flask.jsonify(ok=True, message="If an account exists for this email, a code has been sent.")


@app.route("/api/verify_otp/", methods=["POST"])
def verify_otp():
    import secrets

    data = flask.request.json or {}
    email = (data.get('email') or '').strip().lower()
    otp = str(data.get('otp') or '').strip()
    if not email or not otp:
        return flask.jsonify(ok=False, error="Email and code are required")

    stored = redis_client.get(_otp_key(email))
    if stored is None:
        return flask.jsonify(ok=False, error="Code expired or not requested. Please request a new one.")

    attempts = redis_client.incr(_otp_attempts_key(email))
    redis_client.expire(_otp_attempts_key(email), OTP_TTL_SECONDS)
    if attempts > OTP_MAX_ATTEMPTS:
        redis_client.delete(_otp_key(email))
        return flask.jsonify(ok=False, error="Too many attempts. Please request a new code.")

    if not check_password_hash(stored.decode(), otp):
        return flask.jsonify(ok=False, error="Incorrect code")

    redis_client.delete(_otp_key(email), _otp_attempts_key(email))
    token = secrets.token_urlsafe(32)
    redis_client.setex(_reset_token_key(email), OTP_TTL_SECONDS, token)
    return flask.jsonify(ok=True, reset_token=token)


@app.route("/api/reset_password/", methods=["POST"])
def reset_password():
    import hmac
    from datetime import datetime
    from models import User

    data = flask.request.json or {}
    email = (data.get('email') or '').strip().lower()
    token = data.get('reset_token') or ''
    new_password = data.get('new_password') or ''

    if len(new_password) < 8:
        return flask.jsonify(ok=False, error="Password must be at least 8 characters")

    stored = redis_client.get(_reset_token_key(email))
    if stored is None or not hmac.compare_digest(stored.decode(), token):
        return flask.jsonify(ok=False, error="Reset session expired. Please start again.")

    user = User.query.filter(db.func.lower(User.email) == email).first()
    if user is None:
        return flask.jsonify(ok=False, error="Reset session expired. Please start again.")

    user.password = generate_password_hash(new_password, method='pbkdf2:sha512', salt_length=8)
    user.update_datetime = datetime.utcnow()
    db.session.add(user)
    db.session.commit()
    redis_client.delete(_reset_token_key(email))
    return flask.jsonify(ok=True)



# from api import *   # no api module in this project yet; re-enable once api.py exists

if __name__ == '__main__':
    # 5000 is taken by macOS AirPlay Receiver, so use 5001
    app.run(debug=True, port=5001)
