from urllib.parse import urlsplit
from weakref import finalize

import click
from flask import Flask, flash, redirect, request
from flask_wtf.csrf import CSRFError
from epms.config import BaseConfig, configure_app
from epms.extensions import csrf, db, init_mongo, login_manager
from flask_login import current_user
from epms.routes.auth import auth as auth_blueprint
from epms.routes import main_bp as main_blueprint
from epms.services.llm_client import init_llm
from epms.services.part_search import PartSearchCache


def _admin_command_user(email):
    from epms.models import User

    users = db.session.execute(
        db.select(User).where(db.func.lower(User.email) == email.strip().lower()).limit(2)
    ).scalars().all()
    if not users:
        raise click.ClickException("No account found with that email.")
    if len(users) > 1:
        raise click.ClickException("Multiple accounts match that email; resolve the duplicate emails first.")
    return users[0]


def register_extensions(app):
    db.init_app(app)
    csrf.init_app(app)
    login_manager.login_view = "auth.login"

    @app.context_processor
    def inject_globals():
        return {"is_logged": current_user.is_authenticated}
    
    app.register_blueprint(auth_blueprint)
    app.register_blueprint(main_blueprint, url_prefix="/")

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        referrer = request.referrer
        if referrer:
            parsed_referrer = urlsplit(referrer)
            if (
                parsed_referrer.scheme in {"http", "https"}
                and parsed_referrer.netloc == request.host
            ):
                flash("Your security token expired. Please try submitting the form again.")
                return redirect(referrer)
        return error.description, 400
    
    login_manager.init_app(app)

def create_app(config_file=None):
    app =  Flask(__name__)
    app.config.from_object(BaseConfig)
    if config_file is not None:
        app.config.from_object(config_file)
    configure_app(app)
    init_mongo(app)
    init_llm(app)
    app.extensions["part_search_cache"] = PartSearchCache()
    finalize(app, app.extensions["part_search_cache"].close)
    register_extensions(app)
        
    @app.cli.command("seed")
    def seed_command():
        with app.app_context():
            from .seed import seed_db
            seed_db(db=db)   

    @app.cli.command("datasheet-worker")
    def datasheet_worker_command():
        """Process queued datasheets until interrupted."""
        from epms.services.datasheet_queue import run_worker

        click.echo("Starting datasheet worker. Press Ctrl+C to stop.")
        try:
            run_worker()
        except RuntimeError as error:
            raise click.ClickException(str(error)) from error

    @app.cli.command("grant-admin")
    @click.argument("email")
    def grant_admin_command(email):
        """Grant administrator access to an existing account by email."""
        user = _admin_command_user(email)
        if user.is_admin:
            click.echo(f"{user.email} is already an administrator.")
            return

        user.is_admin = True
        db.session.commit()
        app.logger.info("Granted administrator privileges to user ID %s", user.id)
        click.echo(f"Administrator access granted to {user.email}.")

    @app.cli.command("revoke-admin")
    @click.argument("email")
    def revoke_admin_command(email):
        """Revoke administrator access from an existing account by email."""
        user = _admin_command_user(email)
        if not user.is_admin:
            click.echo(f"{user.email} is not an administrator.")
            return

        user.is_admin = False
        db.session.commit()
        app.logger.info("Revoked administrator privileges from user ID %s", user.id)
        click.echo(f"Administrator access revoked from {user.email}.")

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=False )
