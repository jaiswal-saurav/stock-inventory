from flask import g, jsonify

from models import Role, User, db, user_roles
from services import user_service
from utils.auth import require_permission
from utils.http import ValidationError, created, ok
from utils.listing import paginate, parse_bool
from utils.validation import Validator, json_body

from . import api_v1


def _filter_role(stmt, raw):
    try:
        role_id = int(raw)
    except ValueError:
        raise ValidationError("'role_id' must be a number", {"role_id": "invalid"})
    return stmt.where(User.id.in_(db.select(user_roles.c.user_id).where(user_roles.c.role_id == role_id)))


@api_v1.get("/users")
@require_permission("users.view")
def list_users():
    """GET /users?page&page_size&q&sort&order&is_active&role_id"""
    result = paginate(
        db.select(User).where(User.business_id == g.business_id),
        sortable={"name": User.first_name, "email": User.email, "last_login_at": User.last_login_at,
                  "created_at": User.created_at, "is_active": User.is_active},
        default_sort="name",
        searchable=(User.first_name, User.last_name, User.email, User.phone),
        filters={
            "is_active": lambda stmt, raw: stmt.where(User.is_active.is_(parse_bool(raw, "is_active"))),
            "role_id": _filter_role,
        },
        serialize=user_service.serialize_user,
    )
    return jsonify(result)


@api_v1.get("/users/stats")
@require_permission("users.view")
def user_stats():
    base = db.select(db.func.count(User.id)).where(User.business_id == g.business_id)
    total = db.session.execute(base).scalar_one()
    active = db.session.execute(base.where(User.is_active.is_(True))).scalar_one()
    roles = db.session.execute(
        db.select(db.func.count(Role.id)).where(Role.business_id == g.business_id)).scalar_one()
    return ok({"total": total, "active": active, "inactive": total - active, "roles": roles})


@api_v1.post("/users")
@require_permission("users.manage")
def create_user():
    data = (Validator(json_body())
            .email("email", required=True)
            .string("first_name", required=True, max_length=100)
            .string("last_name", max_length=100)
            .string("phone", max_length=30)
            .password("password")
            .boolean("is_active")
            .id_list("role_ids", required=True)
            .validate())
    user = user_service.create_user(g.business_id, g.user, data)
    return created(user_service.serialize_user(user))


@api_v1.get("/users/<int:user_id>")
@require_permission("users.view")
def get_user(user_id):
    return ok(user_service.serialize_user(user_service.get_user(g.business_id, user_id)))


@api_v1.patch("/users/<int:user_id>")
@require_permission("users.manage")
def update_user(user_id):
    data = (Validator(json_body())
            .string("first_name", max_length=100)
            .string("last_name", max_length=100)
            .string("phone", max_length=30)
            .boolean("is_active")
            .id_list("role_ids")
            .validate())
    user = user_service.update_user(g.business_id, g.user, user_id, data)
    return ok(user_service.serialize_user(user))


@api_v1.post("/users/<int:user_id>/reset-password")
@require_permission("users.manage")
def reset_password(user_id):
    data = Validator(json_body()).password("new_password").validate()
    user = user_service.reset_password(g.business_id, g.user, user_id, data["new_password"])
    return ok({"id": user.id, "password_reset": True})
