from datetime import date, datetime, timedelta

from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from sqlalchemy import func

from .extensions import db
from .models import Task, Column, User, Project, Comment
from .services.tasks import normalize_tags, log_event, move_task, reorder_within_column

api_bp = Blueprint("api", __name__)

def task_to_dict(t: Task):
    return {
        "id": t.id,
        "title": t.title,
        "description": t.description,
        "priority": t.priority,
        "task_type": t.task_type,
        "column_id": t.column_id,
        "position": t.position,
        "project_id": t.project_id,
        "project": None if not t.project else {"id": t.project.id, "name": t.project.name, "color": t.project.color},
        "assignee_id": t.assignee_id,
        "assignee": None if not t.assignee else {"id": t.assignee.id, "username": t.assignee.username},
        "tags": t.tags or [],
        "due_date": None if not t.due_date else t.due_date.isoformat(),
        "created_at": t.created_at.isoformat(),
        "updated_at": t.updated_at.isoformat(),
        "is_archived": t.is_archived,
    }

@api_bp.get("/users")
@login_required
def users_list():
    users = User.query.order_by(User.username.asc()).all()
    return jsonify([{"id": u.id, "username": u.username, "email": u.email, "role": u.role} for u in users])

@api_bp.get("/projects")
@login_required
def projects_list():
    projects = Project.query.order_by(Project.name.asc()).all()
    return jsonify([{"id": p.id, "name": p.name, "color": p.color} for p in projects])

@api_bp.post("/projects")
@login_required
def projects_create():
    data = request.get_json(force=True)
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "name_required"}), 400
    p = Project(name=name, color=(data.get("color") or None))
    db.session.add(p)
    db.session.commit()
    return jsonify({"id": p.id, "name": p.name, "color": p.color}), 201

@api_bp.get("/board")
@login_required
def board_json():
    q = (request.args.get("q") or "").strip()
    priority = (request.args.get("priority") or "").strip()
    tag = (request.args.get("tag") or "").strip()
    project_id = request.args.get("project_id")
    assignee_id = request.args.get("assignee_id")

    cols = Column.query.order_by(Column.position.asc()).all()

    tq = Task.query.filter(Task.is_archived.is_(False))
    if q:
        tq = tq.filter((Task.title.ilike(f"%{q}%")) | (Task.description.ilike(f"%{q}%")))
    if priority:
        tq = tq.filter(Task.priority == priority)
    if tag:
        tq = tq.filter(Task.tags.any(tag))
    if project_id:
        tq = tq.filter(Task.project_id == int(project_id))
    if assignee_id:
        tq = tq.filter(Task.assignee_id == int(assignee_id))

    tasks = tq.order_by(Task.column_id.asc(), Task.position.asc()).all()
    tasks_by_col = {}
    for t in tasks:
        tasks_by_col.setdefault(t.column_id, []).append(task_to_dict(t))

    payload = []
    for c in cols:
        count = len(tasks_by_col.get(c.id, []))
        payload.append({
            "id": c.id,
            "name": c.name,
            "position": c.position,
            "wip_limit": c.wip_limit,
            "count": count,
            "wip_exceeded": (c.wip_limit is not None and count > c.wip_limit),
            "tasks": tasks_by_col.get(c.id, []),
        })
    return jsonify(payload)

@api_bp.post("/tasks")
@login_required
def task_create():
    data = request.get_json(force=True)

    title = (data.get("title") or "").strip()
    if not title:
        return jsonify({"error": "title_required"}), 400

    column_id = int(data.get("column_id"))
    col = Column.query.get_or_404(column_id)

    max_pos = db.session.query(func.coalesce(func.max(Task.position), -1)).filter(
        Task.column_id == col.id, Task.is_archived.is_(False)
    ).scalar() or -1

    due = data.get("due_date")
    t = Task(
        title=title,
        description=(data.get("description") or "").strip() or None,
        column_id=col.id,
        position=int(max_pos) + 1,
        priority=(data.get("priority") or "medium"),
        task_type=(data.get("task_type") or "feature"),
        assignee_id=(int(data["assignee_id"]) if data.get("assignee_id") else None),
        project_id=(int(data["project_id"]) if data.get("project_id") else None),
        tags=normalize_tags(data.get("tags")),
        due_date=(date.fromisoformat(due) if due else None),
    )
    db.session.add(t)
    db.session.flush()
    log_event(t.id, current_user.id, "create")
    db.session.commit()
    return jsonify(task_to_dict(t)), 201

@api_bp.put("/tasks/<int:task_id>")
@login_required
def task_update(task_id: int):
    t = Task.query.get_or_404(task_id)
    data = request.get_json(force=True)

    def set_field(field, value):
        old = getattr(t, field)
        if old != value:
            log_event(t.id, current_user.id, "update", field=field, old_value=old, new_value=value)
            setattr(t, field, value)

    if "title" in data:
        set_field("title", (data.get("title") or "").strip())
    if "description" in data:
        set_field("description", (data.get("description") or "").strip() or None)
    if "priority" in data:
        set_field("priority", data.get("priority") or "medium")
    if "task_type" in data:
        set_field("task_type", data.get("task_type") or "feature")
    if "assignee_id" in data:
        set_field("assignee_id", int(data["assignee_id"]) if data.get("assignee_id") else None)
    if "project_id" in data:
        set_field("project_id", int(data["project_id"]) if data.get("project_id") else None)
    if "tags" in data:
        set_field("tags", normalize_tags(data.get("tags")))
    if "due_date" in data:
        set_field("due_date", date.fromisoformat(data["due_date"]) if data.get("due_date") else None)

    db.session.commit()
    return jsonify(task_to_dict(t))

@api_bp.delete("/tasks/<int:task_id>")
@login_required
def task_delete(task_id: int):
    t = Task.query.get_or_404(task_id)
    db.session.delete(t)
    db.session.commit()
    return jsonify({"ok": True})

@api_bp.post("/tasks/<int:task_id>/move")
@login_required
def task_move(task_id: int):
    t = Task.query.get_or_404(task_id)
    data = request.get_json(force=True)

    to_column_id = int(data["to_column_id"])
    ordered_ids = [int(x) for x in (data.get("ordered_task_ids") or [])]

    col = Column.query.get_or_404(to_column_id)

    try:
        move_task(t, col, ordered_ids, actor_id=current_user.id)
        db.session.commit()
    except ValueError as e:
        db.session.rollback()
        return jsonify({"error": "wip_limit", "message": str(e)}), 409

    return jsonify({"ok": True})

@api_bp.post("/tasks/<int:task_id>/archive")
@login_required
def task_archive(task_id: int):
    t = Task.query.get_or_404(task_id)
    if not t.is_archived:
        log_event(t.id, current_user.id, "archive")
        t.is_archived = True
        db.session.commit()
    return jsonify({"ok": True})

@api_bp.post("/tasks/<int:task_id>/unarchive")
@login_required
def task_unarchive(task_id: int):
    t = Task.query.get_or_404(task_id)
    if t.is_archived:
        log_event(t.id, current_user.id, "unarchive")
        t.is_archived = False
        db.session.commit()
    return jsonify({"ok": True})

@api_bp.get("/notifications/deadlines")
@login_required
def deadlines_notifications():
    days = int(request.args.get("days", "2"))
    days = max(0, min(days, 30))

    today = date.today()
    horizon = today + timedelta(days=days)

    done_col = Column.query.filter(Column.name == "Done").first()

    base = Task.query.filter(
        Task.is_archived.is_(False),
        Task.due_date.isnot(None),
    )
    if done_col:
        base = base.filter(Task.column_id != done_col.id)

    due_soon = base.filter(Task.due_date >= today, Task.due_date <= horizon).order_by(Task.due_date.asc()).all()
    overdue = base.filter(Task.due_date < today).order_by(Task.due_date.asc()).all()

    return jsonify({
        "days": days,
        "today": today.isoformat(),
        "due_soon_count": len(due_soon),
        "overdue_count": len(overdue),
        "due_soon": [task_to_dict(t) for t in due_soon][:50],
        "overdue": [task_to_dict(t) for t in overdue][:50],
    })
