from flask import g, jsonify

from models import Product, ProductCategory, db
from services import catalog_service
from utils.auth import require_permission
from utils.http import ok
from utils.listing import paginate, parse_bool
from utils.validation import HSN_RE, Validator, json_body

from . import api_v1, int_filter


# --- categories -------------------------------------------------------------------------

@api_v1.get("/product-categories")
@require_permission("products.view", "purchases.view")
def list_categories():
    """GET /product-categories?page&page_size&q&sort&order&is_active"""
    product_count = catalog_service.product_count_subquery()
    return jsonify(paginate(
        db.select(ProductCategory).where(ProductCategory.business_id == g.business_id),
        sortable={"name": ProductCategory.name, "created_at": ProductCategory.created_at,
                  "product_count": product_count, "is_active": ProductCategory.is_active},
        default_sort="name",
        searchable=(ProductCategory.name, ProductCategory.description),
        filters={"is_active": lambda s, raw: s.where(ProductCategory.is_active.is_(parse_bool(raw, "is_active")))},
        serialize=lambda c: catalog_service.serialize_category(c, catalog_service.count_products(c.id)),
    ))


def _category_validator(body, creating):
    return (Validator(body)
            .string("name", required=creating, max_length=100)
            .string("description", max_length=255)
            .boolean("is_active")
            .validate())


@api_v1.post("/product-categories")
@require_permission("products.manage")
def create_category():
    category = catalog_service.create_category(g.business_id, _category_validator(json_body(), True))
    return ok(catalog_service.serialize_category(category, 0), 201)


@api_v1.patch("/product-categories/<int:category_id>")
@require_permission("products.manage")
def update_category(category_id):
    category = catalog_service.update_category(g.business_id, category_id, _category_validator(json_body(), False))
    return ok(catalog_service.serialize_category(category, catalog_service.count_products(category.id)))


@api_v1.delete("/product-categories/<int:category_id>")
@require_permission("products.manage")
def delete_category(category_id):
    catalog_service.delete_category(g.business_id, category_id)
    return "", 204


# --- products ---------------------------------------------------------------------------

def _stock_filter(stmt, raw):
    if raw == "in_stock":
        return stmt.where(Product.available_pieces > 0)
    if raw == "out_of_stock":
        return stmt.where(Product.available_pieces == 0)
    if raw == "low":
        return stmt.where(catalog_service.low_stock_clause(Product.available_pieces))
    from utils.http import ValidationError
    raise ValidationError("'stock' must be in_stock, out_of_stock or low", {"stock": "invalid"})


@api_v1.get("/products")
@require_permission("products.view", "purchases.view")
def list_products():
    """GET /products?page&page_size&q&sort&order&is_active&category_id&stock"""
    return jsonify(paginate(
        db.select(Product).where(Product.business_id == g.business_id)
        .options(db.undefer(Product.available_pieces), db.undefer(Product.available_bundles)),
        sortable={"name": Product.name, "sku": Product.sku, "design_no": Product.design_no,
                  "selling_price_per_bundle": Product.selling_price_per_bundle, "gst_rate": Product.gst_rate,
                  "available_pieces": Product.available_pieces, "created_at": Product.created_at,
                  "is_active": Product.is_active, "reorder_level": Product.reorder_level},
        default_sort="name",
        searchable=(Product.name, Product.sku, Product.design_no, Product.fabric, Product.color, Product.hsn_code),
        filters={
            "is_active": lambda s, raw: s.where(Product.is_active.is_(parse_bool(raw, "is_active"))),
            "category_id": int_filter(Product.category_id, "category_id"),
            "stock": _stock_filter,
        },
        serialize=catalog_service.serialize_product,
    ))


def _product_validator(body, creating):
    return (Validator(body)
            .string("name", required=creating, max_length=200)
            .string("sku", max_length=50, upper=True)
            .ref("category_id")
            .string("design_no", max_length=50)
            .string("fabric", max_length=100)
            .string("color", max_length=100)
            .string("hsn_code", max_length=8, pattern=HSN_RE, message="HSN code is 4, 6 or 8 digits")
            .decimal("gst_rate", required=creating, minimum=0, maximum=40)
            .integer("default_pieces_per_bundle", minimum=1, maximum=1000)
            .decimal("purchase_price_per_bundle", minimum=0, maximum=99999999)
            .decimal("selling_price_per_bundle", minimum=0, maximum=99999999)
            .string("description", max_length=2000)
            .boolean("is_active")
            .integer("reorder_level", minimum=0, maximum=1000000)
            .validate())


@api_v1.post("/products")
@require_permission("products.manage")
def create_product():
    product = catalog_service.create_product(g.business_id, _product_validator(json_body(), True))
    return ok(catalog_service.serialize_product(product), 201)


@api_v1.get("/products/<int:product_id>")
@require_permission("products.view", "purchases.view")
def get_product(product_id):
    return ok(catalog_service.serialize_product(catalog_service.get_product(g.business_id, product_id)))


@api_v1.patch("/products/<int:product_id>")
@require_permission("products.manage")
def update_product(product_id):
    product = catalog_service.update_product(g.business_id, product_id, _product_validator(json_body(), False))
    return ok(catalog_service.serialize_product(product))
