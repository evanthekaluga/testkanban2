from sqlalchemy import func
from ..extensions import db
from ..models import Task, Column, TaskHistory

def log_event(task_id, actor_id, event, field=None, old_value=None, new_value=None):
    db.session.add(TaskHistory(
        task_id=task_id,
        actor_id=actor_id,
        event=event,
        field=field,
        old_value=None if old_value is None else str(old_value),
        new_value=None if new_value is None else str(new_value),
    ))

def normalize_tags(tags):
    if not tags:
        return []
    if isinstance(tags, str):
        parts = [t.strip() for t in tags.split(',')]
        return sorted({t for t in parts if t})
    if isinstance(tags, list):
        return sorted({str(t).strip() for t in tags if str(t).strip()})
    return []

def wip_count(column_id: int) -> int:
    return db.session.query(func.count(Task.id)).filter(
        Task.column_id == column_id,
        Task.is_archived.is_(False),
    ).scalar() or 0

def ensure_wip_ok(target_column: Column, moving_from_column_id: int | None):
    if target_column.wip_limit is None:
        return
    current = wip_count(target_column.id)
    if moving_from_column_id == target_column.id:
        return
    if current + 1 > target_column.wip_limit:
        raise ValueError(f"WIP limit exceeded for column '{target_column.name}'")

def reorder_within_column(column_id: int, ordered_task_ids: list[int], actor_id: int | None):
    tasks = Task.query.filter(Task.column_id == column_id, Task.is_archived.is_(False)).all()
    by_id = {t.id: t for t in tasks}

    pos = 0
    for tid in ordered_task_ids:
        t = by_id.get(int(tid))
        if not t:
            continue
        if t.position != pos:
            log_event(t.id, actor_id, 'move', field='position', old_value=t.position, new_value=pos)
            t.position = pos
        pos += 1

def move_task(task: Task, to_column: Column, ordered_task_ids_in_target: list[int], actor_id: int | None):
    from_column_id = task.column_id
    ensure_wip_ok(to_column, moving_from_column_id=from_column_id)

    if from_column_id != to_column.id:
        log_event(task.id, actor_id, 'move', field='column_id', old_value=from_column_id, new_value=to_column.id)
        task.column_id = to_column.id

    reorder_within_column(to_column.id, ordered_task_ids_in_target, actor_id=actor_id)
