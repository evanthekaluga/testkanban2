from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash

from .extensions import db
from .models import User, Column, Task

views_bp = Blueprint("views", __name__)

@views_bp.get("/login")
def login():
    return render_template("login.html", user=current_user)

@views_bp.post("/login")
def login_post():
    login_or_email = request.form.get("login", "").strip()
    password = request.form.get("password", "")

    user = User.query.filter((User.email == login_or_email) | (User.username == login_or_email)).first()
    if not user or not check_password_hash(user.password_hash, password):
        flash("Неверный логин/email или пароль")
        return redirect(url_for("views.login"))

    login_user(user)
    return redirect(url_for("views.board"))

@views_bp.get("/register")
def register():
    return render_template("register.html", user=current_user)

@views_bp.post("/register")
def register_post():
    email = request.form.get("email", "").strip().lower()
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")

    if not email or not username or not password:
        flash("Заполните все поля")
        return redirect(url_for("views.register"))

    if User.query.filter((User.email == email) | (User.username == username)).first():
        flash("Пользователь уже существует")
        return redirect(url_for("views.register"))

    u = User(email=email, username=username, password_hash=generate_password_hash(password), role="user")
    db.session.add(u)
    db.session.commit()

    login_user(u)
    return redirect(url_for("views.board"))

@views_bp.get("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("views.login"))

@views_bp.get("/")
@login_required
def board():
    columns = Column.query.order_by(Column.position.asc()).all()
    tasks = Task.query.filter(Task.is_archived.is_(False)).order_by(Task.column_id.asc(), Task.position.asc()).all()
    return render_template("board.html", columns=columns, tasks=tasks, user=current_user)

@views_bp.get("/archive")
@login_required
def archive():
    tasks = Task.query.filter(Task.is_archived.is_(True)).order_by(Task.updated_at.desc()).all()
    return render_template("archive.html", tasks=tasks, user=current_user)
