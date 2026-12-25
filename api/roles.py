from flask import g, jsonify

from models import Role, db
from services import role_service
from utils.auth import require_permission
from utils.http import created, ok
from utils.listing import paginate, parse_bool
from utils.validation import Validator, json_body

from . import api_v1


@api_v1.get("/permissions")
@require_permission("roles.view")
def list_permissions():
    return ok(role_service.permission_catalogue())


@api_v1.get("/roles")
@require_permission("roles.view", "users.view")
def list_roles():
    """GET /roles?page&page_size&q&sort&order&is_system"""
    user_count = role_service.user_count_subquery()
    result = paginate(
        db.select(Role).where(Role.business_id == g.business_id),
        sortable={"name": Role.name, "created_at": Role.created_at, "user_count": user_count},
        default_sort="name",
        searchable=(Role.name, Role.description),
        filters={"is_system": lambda stmt, raw: stmt.where(
            Role.system_key.isnot(None) if parse_bool(raw, "is_system") else Role.system_key.is_(None))},
        serialize=lambda role: role_service.serialize_role(role, user_count=role_service.count_users(role.id)),
    )
    return jsonify(result)


@api_v1.post("/roles")
@require_permission("roles.manage")
def create_role():
    data = (Validator(json_body())
            .string("name", required=True, max_length=100)
            .string("description", max_length=255)
            .string_list("permissions")
            .validate())
    role = role_service.create_role(g.business_id, data)
    return created(role_service.serialize_role(role, include_permissions=True, user_count=0))


@api_v1.get("/roles/<int:role_id>")
@require_permission("roles.view")
def get_role(role_id):
    role = role_service.get_role(g.business_id, role_id)
    return ok(role_service.serialize_role(role, include_permissions=True, user_count=role_service.count_users(role.id)))


@api_v1.patch("/roles/<int:role_id>")
@require_permission("roles.manage")
def update_role(role_id):
    data = (Validator(json_body())
            .string("name", max_length=100)
            .string("description", max_length=255)
            .string_list("permissions")
            .validate())
    role = role_service.update_role(g.business_id, role_id, data)
    return ok(role_service.serialize_role(role, include_permissions=True, user_count=role_service.count_users(role.id)))


@api_v1.delete("/roles/<int:role_id>")
@require_permission("roles.manage")
def delete_role(role_id):
    role_service.delete_role(g.business_id, role_id)
    return ok({"deleted": True})
