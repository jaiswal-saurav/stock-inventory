"""Stock Inventory — Flask entry point.

Run (development):   python app.py              (listens on port 5001)
Migrations:          flask --app app db upgrade
Dev data:            flask --app app seed-dev
First owner (prod):  flask --app app create-business
Tests:               pytest
"""
import decimal

import redis
from flask import Flask
from flask.json.provider import DefaultJSONProvider
from flask_cors import CORS
from flask_migrate import Migrate
from flask_session import Session

from config import Config
from models import db
from utils.http import register_http_handlers


class JSONProvider(DefaultJSONProvider):
    """Money (NUMERIC -> Decimal) is sent as a string so no precision is lost to floats."""

    def default(self, obj):
        if isinstance(obj, decimal.Decimal):
            return str(obj)
        return super().default(obj)


app = Flask(__name__)
app.json = JSONProvider(app)
app.config.from_object(Config)

redis_client = redis.from_url(app.config["REDIS_URL"])
app.extensions["redis"] = redis_client
app.config["SESSION_REDIS"] = redis_client

Session(app)
db.init_app(app)
migrate = Migrate(app, db, compare_type=True)
if app.config["CORS_ORIGINS"]:
    CORS(app, supports_credentials=True, origins=app.config["CORS_ORIGINS"])

register_http_handlers(app)

from api import api_v1  # noqa: E402

app.register_blueprint(api_v1)

import cli  # noqa: E402

cli.register(app)

if __name__ == "__main__":
    # 5000 is taken by macOS AirPlay Receiver, so use 5001
    app.run(debug=app.config["APP_ENV"] == "development", port=5001)
