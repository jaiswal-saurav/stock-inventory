"""Roles and their permissions within the current business."""
from sqlalchemy import func

from models import Permission, Role, User, db, user_roles
from utils.http import BusinessRuleError, Conflict, NotFound, ValidationError

from . import audit
from .permissions import ALL_CODES, PERMISSIONS


def user_count_subquery():
    return (
        db.select(func.count(user_roles.c.user_id))
        .where(user_roles.c.role_id == Role.id)
        .correlate(Role)
        .scalar_subquery()
    )


def serialize_role(role, include_permissions=False, user_count=None):
    data = {
        "id": role.id,
        "name": role.name,
        "description": role.description,
        "system_key": role.system_key,
        "is_system": role.system_key is not None,
        "is_owner": role.is_owner,
        "permission_count": len(role.permissions),
        "created_at": role.created_at.isoformat() if role.created_at else None,
    }
    if user_count is not None:
        data["user_count"] = user_count
    if include_permissions:
        data["permissions"] = [p.code for p in role.permissions]
    return data


def permission_catalogue():
    groups = {}
    for code, module, description in PERMISSIONS:
        groups.setdefault(module, []).append({"code": code, "description": description})
    return [{"module": module, "permissions": perms} for module, perms in groups.items()]


def get_role(business_id, role_id):
    role = db.session.execute(
        db.select(Role).where(Role.business_id == business_id, Role.id == role_id)
    ).scalar_one_or_none()
    if role is None:
        raise NotFound("Role not found.")
    return role


def count_users(role_id):
    return db.session.execute(
        db.select(func.count()).select_from(user_roles).where(user_roles.c.role_id == role_id)
    ).scalar_one()


def _permissions(codes):
    unknown = sorted(set(codes) - set(ALL_CODES))
    if unknown:
        raise ValidationError("Unknown permissions.", {"permissions": unknown})
    if not codes:
        return []
    return list(db.session.execute(db.select(Permission).where(Permission.code.in_(codes))).scalars())


def _ensure_unique_name(business_id, name, exclude_id=None):
    stmt = db.select(Role.id).where(Role.business_id == business_id, func.lower(Role.name) == name.lower())
    if exclude_id:
        stmt = stmt.where(Role.id != exclude_id)
    if db.session.execute(stmt).first():
        raise Conflict("A role with this name already exists.", {"name": "already_exists"})


def create_role(business_id, data):
    _ensure_unique_name(business_id, data["name"])
    role = Role(business_id=business_id, name=data["name"], description=data.get("description"))
    role.permissions = _permissions(data.get("permissions", []))
    db.session.add(role)
    db.session.flush()
    audit.record("role.created", entity_type="role", entity_id=role.id,
                 details={"name": role.name, "permissions": [p.code for p in role.permissions]})
    db.session.commit()
    return role


def update_role(business_id, role_id, data):
    role = get_role(business_id, role_id)
    changes = {}
    if "name" in data and data["name"] != role.name:
        _ensure_unique_name(business_id, data["name"], role.id)
        changes["name"] = {"from": role.name, "to": data["name"]}
        role.name = data["name"]
    if "description" in data and data["description"] != role.description:
        role.description = data["description"]
        changes["description"] = True
    if "permissions" in data:
        if role.is_owner:
            raise BusinessRuleError("The Owner role always has every permission and can't be changed.")
        old = sorted(p.code for p in role.permissions)
        role.permissions = _permissions(data["permissions"])
        new = sorted(p.code for p in role.permissions)
        if old != new:
            changes["permissions"] = {"added": sorted(set(new) - set(old)), "removed": sorted(set(old) - set(new))}
    if changes:
        audit.record("role.updated", entity_type="role", entity_id=role.id, details=changes)
    db.session.commit()
    return role


def delete_role(business_id, role_id):
    role = get_role(business_id, role_id)
    if role.system_key:
        raise BusinessRuleError("Built-in roles can't be deleted.")
    if count_users(role.id):
        raise BusinessRuleError("This role is assigned to users. Remove it from them first.")
    audit.record("role.deleted", entity_type="role", entity_id=role.id, details={"name": role.name})
    db.session.delete(role)
    db.session.commit()
