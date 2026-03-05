# Kanban Flask (Docker + PostgreSQL)

## Run

```bash
docker compose up --build
```

Open:
- http://localhost:8000/login
- http://localhost:8000/register

Admin user is created from env vars in docker-compose.yml (ADMIN_*).

## Features
- Columns + WIP limits
- Tasks: title, description, project, assignee, priority (color), tags, due date
- Drag & drop between columns with order persistence
- Deadline notifications (dropdown + card highlights)
