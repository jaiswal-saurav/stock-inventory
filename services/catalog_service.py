"""Product categories and products."""
from models import Product, ProductCategory, db
from utils.http import BusinessRuleError, Conflict, NotFound, ValidationError

from . import audit
from .sequences import next_number

PRODUCT_FIELDS = ("category_id", "sku", "name", "design_no", "fabric", "color", "hsn_code", "gst_rate",
                  "default_pieces_per_bundle", "purchase_price_per_bundle", "selling_price_per_bundle",
                  "description", "is_active", "reorder_level")


def _iso(dt):
    return dt.isoformat() if dt else None


def _diff(obj, data, fields):
    changes = {}
    for field in fields:
        if field in data and getattr(obj, field) != data[field]:
            changes[field] = {"from": _plain(getattr(obj, field)), "to": _plain(data[field])}
            setattr(obj, field, data[field])
    return changes


def _plain(value):
    return str(value) if value is not None and not isinstance(value, (str, int, bool)) else value


# --- categories -------------------------------------------------------------------------

def serialize_category(category, product_count=None):
    data = {"id": category.id, "name": category.name, "description": category.description,
            "is_active": category.is_active, "created_at": _iso(category.created_at)}
    if product_count is not None:
        data["product_count"] = product_count
    return data


def product_count_subquery():
    return (db.select(db.func.count(Product.id)).where(Product.category_id == ProductCategory.id)
            .correlate(ProductCategory).scalar_subquery())


def count_products(category_id):
    return db.session.execute(db.select(db.func.count(Product.id)).where(Product.category_id == category_id)).scalar_one()


def get_category(business_id, category_id):
    category = db.session.execute(ProductCategory.for_business(business_id)
                                  .where(ProductCategory.id == category_id)).scalar_one_or_none()
    if category is None:
        raise NotFound("Category not found.")
    return category


def _ensure_unique_category(business_id, name, exclude_id=None):
    stmt = db.select(ProductCategory.id).where(ProductCategory.business_id == business_id,
                                               db.func.lower(ProductCategory.name) == name.lower())
    if exclude_id:
        stmt = stmt.where(ProductCategory.id != exclude_id)
    if db.session.execute(stmt).first():
        raise Conflict("A category with this name already exists.", {"name": "already_exists"})


def create_category(business_id, data):
    _ensure_unique_category(business_id, data["name"])
    category = ProductCategory(business_id=business_id, name=data["name"], description=data.get("description"),
                               is_active=data.get("is_active", True))
    db.session.add(category)
    db.session.flush()
    audit.record("category.created", entity_type="product_category", entity_id=category.id, details={"name": category.name})
    db.session.commit()
    return category


def update_category(business_id, category_id, data):
    category = get_category(business_id, category_id)
    if data.get("name"):
        _ensure_unique_category(business_id, data["name"], exclude_id=category.id)
    elif "name" in data:
        raise ValidationError("Name is required.", {"name": "This field is required"})
    changes = _diff(category, data, ("name", "description", "is_active"))
    if changes:
        audit.record("category.updated", entity_type="product_category", entity_id=category.id, details=changes)
    db.session.commit()
    return category


def delete_category(business_id, category_id):
    category = get_category(business_id, category_id)
    if count_products(category.id):
        raise BusinessRuleError("This category still has products. Move them or deactivate the category instead.")
    audit.record("category.deleted", entity_type="product_category", entity_id=category.id, details={"name": category.name})
    db.session.delete(category)
    db.session.commit()


# --- products ---------------------------------------------------------------------------

def serialize_product(product, with_stock=True):
    data = {
        "id": product.id,
        "sku": product.sku,
        "name": product.name,
        "category": {"id": product.category.id, "name": product.category.name} if product.category else None,
        "category_id": product.category_id,
        "design_no": product.design_no,
        "fabric": product.fabric,
        "color": product.color,
        "hsn_code": product.hsn_code,
        "gst_rate": product.gst_rate,
        "default_pieces_per_bundle": product.default_pieces_per_bundle,
        "purchase_price_per_bundle": product.purchase_price_per_bundle,
        "selling_price_per_bundle": product.selling_price_per_bundle,
        "description": product.description,
        "is_active": product.is_active,
        "reorder_level": product.reorder_level,
        "created_at": _iso(product.created_at),
    }
    if with_stock:
        data["available_pieces"] = int(product.available_pieces or 0)
        data["available_bundles"] = int(product.available_bundles or 0)
        data["low_stock"] = is_low(product.reorder_level, data["available_pieces"])
    return data


def is_low(reorder_level, available):
    """Low stock: a reorder level is set and available pieces are at or below it."""
    return bool(reorder_level) and available <= reorder_level


def low_stock_clause(available_expr):
    return (Product.reorder_level > 0) & (available_expr <= Product.reorder_level)


def get_product(business_id, product_id, for_update=False):
    stmt = Product.for_business(business_id).where(Product.id == product_id)
    product = db.session.execute(stmt).scalar_one_or_none()
    if product is None:
        raise NotFound("Product not found.")
    return product


def _check_category(business_id, category_id):
    if category_id is None:
        return
    exists = db.session.execute(db.select(ProductCategory.id).where(
        ProductCategory.business_id == business_id, ProductCategory.id == category_id)).first()
    if not exists:
        raise ValidationError("Category not found.", {"category_id": "Choose a valid category"})


def _ensure_unique_sku(business_id, sku, exclude_id=None):
    stmt = db.select(Product.id).where(Product.business_id == business_id, db.func.lower(Product.sku) == sku.lower())
    if exclude_id:
        stmt = stmt.where(Product.id != exclude_id)
    if db.session.execute(stmt).first():
        raise Conflict("Another product already uses this SKU.", {"sku": "Already used by another product"})


def create_product(business_id, data):
    _check_category(business_id, data.get("category_id"))
    if data.get("sku"):
        _ensure_unique_sku(business_id, data["sku"])
    else:
        data["sku"] = next_number(business_id, "product")
    product = Product(business_id=business_id, **{k: v for k, v in data.items() if k in PRODUCT_FIELDS})
    db.session.add(product)
    db.session.flush()
    audit.record("product.created", entity_type="product", entity_id=product.id,
                 details={"sku": product.sku, "name": product.name})
    db.session.commit()
    return product


def update_product(business_id, product_id, data):
    product = get_product(business_id, product_id)
    if "category_id" in data:
        _check_category(business_id, data["category_id"])
    if "sku" in data:
        if not data["sku"]:
            raise ValidationError("SKU is required.", {"sku": "This field is required"})
        _ensure_unique_sku(business_id, data["sku"], exclude_id=product.id)
    if "name" in data and not data["name"]:
        raise ValidationError("Name is required.", {"name": "This field is required"})
    if "gst_rate" in data and data["gst_rate"] is None:
        raise ValidationError("GST rate is required.", {"gst_rate": "This field is required"})
    changes = _diff(product, data, PRODUCT_FIELDS)
    if changes:
        audit.record("product.updated", entity_type="product", entity_id=product.id, details=changes)
    db.session.commit()
    return product
