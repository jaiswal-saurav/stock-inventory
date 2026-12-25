"""Command-line tasks: `flask --app app <command>`."""
import click
from flask import current_app

from models import db
from services.business_service import create_business
from services.permissions import sync_permissions


def register(app):
    @app.cli.command("sync-permissions")
    def sync_permissions_cmd():
        """Insert/update the permission catalogue."""
        sync_permissions()
        db.session.commit()
        click.echo("Permissions synced.")

    @app.cli.command("create-business")
    @click.option("--name", prompt="Business name")
    @click.option("--owner-email", prompt="Owner email")
    @click.option("--owner-first-name", prompt="Owner first name")
    @click.option("--owner-last-name", prompt="Owner last name", default="", show_default=False)
    @click.option("--owner-password", prompt="Owner password", hide_input=True, confirmation_prompt=True)
    def create_business_cmd(name, owner_email, owner_first_name, owner_last_name, owner_password):
        """Create a business with default roles and its Owner account (use on real installs)."""
        if len(owner_password) < 8:
            raise click.ClickException("Password must be at least 8 characters.")
        business, owner = create_business(
            name=name, owner_email=owner_email.strip().lower(), owner_password=owner_password,
            owner_first_name=owner_first_name, owner_last_name=owner_last_name or None)
        db.session.commit()
        click.echo(f"Created business #{business.id} '{business.name}' with owner {owner.email}.")

    @app.cli.command("seed-dev")
    @click.option("--email", default="owner@example.com", show_default=True)
    @click.option("--password", default="admin@1234", show_default=True)
    def seed_dev(email, password):
        """Development-only sample business + owner. Refuses to run in production."""
        if current_app.config["APP_ENV"] == "production":
            raise click.ClickException("seed-dev is disabled when APP_ENV=production.")
        from models import User
        if db.session.execute(db.select(User.id).where(User.email == email.lower())).first():
            click.echo(f"{email} already exists; nothing to do.")
            return
        business, owner = create_business(
            name="Demo Saree Wholesale", owner_email=email.lower(), owner_password=password,
            owner_first_name="Demo", owner_last_name="Owner", city="Surat", state="Gujarat")
        db.session.commit()
        click.echo(f"Seeded business #{business.id} with owner {owner.email}.")
