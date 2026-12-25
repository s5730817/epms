from urllib.parse import urlsplit

from flask import Flask, flash, redirect, request
from flask_wtf.csrf import CSRFError
from epms.config import BaseConfig as config
from epms.extensions import csrf, db, login_manager
from flask_login import current_user
from epms.routes.auth import auth as auth_blueprint
from epms.routes.main import main_bp as main_blueprint
from epms.modules.part_search import PartSearchCache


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

def create_app(config_file=config):
    app =  Flask(__name__)
    app.config.from_object(config_file)
    app.extensions["part_search_cache"] = PartSearchCache()
    register_extensions(app)
        
    @app.cli.command("seed")
    def seed_command():
        with app.app_context():
            from .models import seed_db
            seed_db(db=db)   
    return app


if __name__ == "__main__":
    app = create_app(config_file=config)
    app.run(debug=False )
