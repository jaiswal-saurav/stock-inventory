from sqlalchemy.dialects.postgresql import TEXT, ARRAY
import decimal
import json
from flask_sqlalchemy import SQLAlchemy
import uuid
from datetime import datetime, date


db = SQLAlchemy()

class BaseModel(db.Model):
    __abstract__ = True

    def to_dict(self):
        import datetime
        fields = {}
        # Only iterate over actual columns
        for field in self.__table__.columns:  
            field_name = field.name
            data = self.__getattribute__(field_name)

            if isinstance(data, datetime.datetime):
                data = data.strftime('%Y-%m-%dT%H:%M:%SZ')
            elif isinstance(data, datetime.date):
                data = data.strftime('%Y-%m-%d')
            elif isinstance(data, decimal.Decimal):
                data = float(data)

            # Special conditions for JSON-like fields
            if field_name in ['evaluation_details', 'extra_details', 'old_value', 'new_value']:
                data = json.loads(data) if data else {}

            # Try to serialize and handle lists properly
            try:
                json.dumps(data)
                if field_name[-4:] == "List" and isinstance(data, str):
                    fields[field_name] = [x for x in data.split(",") if x.strip()]
                else:
                    fields[field_name] = data
            except TypeError:
                fields[field_name] = None  # Handle non-serializable fields

        return fields
    
class User(BaseModel):
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    email = db.Column(db.String(150))
    first_name = db.Column(db.String(150))
    last_name = db.Column(db.String(150))
    password = db.Column(db.String(200))
    is_first_login = db.Column(db.Boolean)
    is_active = db.Column(db.Boolean)
    last_login = db.Column(db.DateTime)
    privilege = db.Column(ARRAY(db.String))
    department = db.Column(db.String(150))
    role = db.Column(db.String(150), nullable=True)
    create_datetime = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    update_datetime = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    created_by = db.Column(db.Integer, nullable=False)
    updated_by = db.Column(db.Integer, nullable=True)


class AuditLog(BaseModel): 
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    page_name = db.Column(db.String(255))
    event_type = db.Column(db.String(255))
    user_id = db.Column(db.Integer, nullable=True)
    event_description = db.Column(db.Text())
    create_datetime = db.Column(db.DateTime, default=db.func.utcnow())
    purchase_request_id = db.Column(db.Integer, nullable=True)
    extra_details = db.Column(db.JSON, default={})
    new_value = db.Column(db.JSON, nullable=True, default={})
    old_value = db.Column(db.JSON, nullable=True, default={})
    user_type = db.Column(db.String(255))