"""Users within the current business."""
from sqlalchemy import func

from models import Role, User, db, user_roles
from utils.http import BusinessRuleError, Conflict, NotFound, ValidationError

from . import audit
from .passwords import hash_password


def serialize_user(user):
    return {
        "id": user.id,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "full_name": user.full_name,
        "phone": user.phone,
        "is_active": user.is_active,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "roles": [{"id": r.id, "name": r.name, "system_key": r.system_key} for r in user.roles],
    }


def get_user(business_id, user_id):
    user = db.session.execute(
        db.select(User).where(User.business_id == business_id, User.id == user_id)
    ).scalar_one_or_none()
    if user is None:
        raise NotFound("User not found.")
    return user


def _roles_for(business_id, role_ids):
    roles = list(db.session.execute(
        db.select(Role).where(Role.business_id == business_id, Role.id.in_(role_ids))
    ).scalars()) if role_ids else []
    if len(roles) != len(set(role_ids)):
        raise ValidationError("One or more roles were not found.", {"role_ids": "invalid"})
    return roles


def _active_owner_count(business_id, exclude_user_id=None):
    stmt = (
        db.select(func.count(func.distinct(User.id)))
        .join(user_roles, user_roles.c.user_id == User.id)
        .join(Role, Role.id == user_roles.c.role_id)
        .where(User.business_id == business_id, User.is_active.is_(True), Role.system_key == "owner")
    )
    if exclude_user_id:
        stmt = stmt.where(User.id != exclude_user_id)
    return db.session.execute(stmt).scalar_one()


def create_user(business_id, actor, data):
    if db.session.execute(db.select(User.id).where(User.email == data["email"])).first():
        raise Conflict("A user with this email already exists.", {"email": "already_exists"})
    roles = _roles_for(business_id, data.get("role_ids", []))
    if not roles:
        raise ValidationError("Choose at least one role.", {"role_ids": "required"})
    user = User(
        business_id=business_id,
        email=data["email"],
        first_name=data["first_name"],
        last_name=data.get("last_name"),
        phone=data.get("phone"),
        password_hash=hash_password(data["password"]),
        is_active=data.get("is_active", True),
        created_by_id=actor.id,
    )
    user.roles = roles
    db.session.add(user)
    db.session.flush()
    audit.record("user.created", entity_type="user", entity_id=user.id,
                 details={"email": user.email, "roles": [r.name for r in roles]})
    db.session.commit()
    return user


def update_user(business_id, actor, user_id, data):
    user = get_user(business_id, user_id)
    changes = {}

    for field in ("first_name", "last_name", "phone"):
        if field in data and getattr(user, field) != data[field]:
            if field == "first_name" and not data[field]:
                raise ValidationError("First name is required.", {"first_name": "This field is required"})
            changes[field] = {"from": getattr(user, field), "to": data[field]}
            setattr(user, field, data[field])

    was_owner = user.is_owner and user.is_active
    if "role_ids" in data:
        roles = _roles_for(business_id, data["role_ids"])
        if not roles:
            raise ValidationError("Choose at least one role.", {"role_ids": "required"})
        old = sorted(r.name for r in user.roles)
        user.roles = roles
        new = sorted(r.name for r in roles)
        if old != new:
            changes["roles"] = {"from": old, "to": new}

    if "is_active" in data and data["is_active"] != user.is_active:
        if user.id == actor.id and not data["is_active"]:
            raise BusinessRuleError("You can't deactivate your own account.")
        changes["is_active"] = {"from": user.is_active, "to": data["is_active"]}
        user.is_active = data["is_active"]
        if not user.is_active:
            user.session_version += 1  # sign the user out everywhere

    if was_owner and not (user.is_owner and user.is_active) and _active_owner_count(business_id, user.id) == 0:
        raise BusinessRuleError("The business must keep at least one active Owner.")

    if changes:
        audit.record("user.updated", entity_type="user", entity_id=user.id, details=changes)
    db.session.commit()
    return user


def reset_password(business_id, actor, user_id, new_password):
    """Admin password reset (works offline). Signs the user out of existing sessions."""
    user = get_user(business_id, user_id)
    user.password_hash = hash_password(new_password)
    user.session_version += 1
    audit.record("user.password_reset", entity_type="user", entity_id=user.id,
                 details={"by_self": user.id == actor.id})
    db.session.commit()
    return user
