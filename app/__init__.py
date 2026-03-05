import os
from flask import Flask
from werkzeug.security import generate_password_hash

from .extensions import db, migrate, login_manager
from .models import User, Column, Project
from .views import views_bp
from .api import api_bp

DEFAULT_COLUMNS = ["Backlog", "To Do", "In Progress", "Review", "Done"]

def create_app():
    app = Flask(__name__, static_folder="static", template_folder="templates")

    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-me")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL")
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)

    app.register_blueprint(views_bp)
    app.register_blueprint(api_bp, url_prefix="/api")

    return app

@login_manager.user_loader
def load_user(user_id: str):
    return User.query.get(int(user_id))

def seed_defaults():
    if Column.query.count() == 0:
        for i, name in enumerate(DEFAULT_COLUMNS):
            wip = 3 if name == "In Progress" else None
            db.session.add(Column(name=name, position=i, wip_limit=wip))
        db.session.commit()

    if Project.query.count() == 0:
        db.session.add(Project(name="General", color="#0d6efd"))
        db.session.commit()

    admin_email = os.environ.get("ADMIN_EMAIL")
    admin_user = os.environ.get("ADMIN_USERNAME")
    admin_pass = os.environ.get("ADMIN_PASSWORD")
    if admin_email and admin_user and admin_pass:
        exists = User.query.filter((User.email == admin_email) | (User.username == admin_user)).first()
        if not exists:
            db.session.add(User(
                email=admin_email,
                username=admin_user,
                password_hash=generate_password_hash(admin_pass),
                role="admin",
            ))
            db.session.commit()
