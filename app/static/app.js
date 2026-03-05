const Kanban = (() => {
  const api = async (url, opts={}) => {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      ...opts
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.message || data.error || `HTTP ${res.status}`);
    return data;
  };

  const state = {
    columns: [],
    tasksById: new Map(),
    users: [],
    projects: [],
    modal: null,
    deadlineDays: 2,
  };

  const prioClass = (p) => ({
    low: "task-prio-low",
    medium: "task-prio-medium",
    high: "task-prio-high",
    critical: "task-prio-critical"
  }[p] || "task-prio-medium");

  const escapeHtml = (s) =>
    String(s).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");

  const ensureModal = () => {
    if (!state.modal) state.modal = new bootstrap.Modal(document.getElementById("taskModal"));
  };

  const loadUsers = async () => {
    state.users = await api("/api/users", { method: "GET" });
    const sel = document.getElementById("assignee");
    if (sel) {
      sel.innerHTML = `<option value="">Исполнитель (любой)</option>` +
        state.users.map(u => `<option value="${u.id}">${escapeHtml(u.username)}</option>`).join("");
    }
  };

  const loadProjects = async () => {
    state.projects = await api("/api/projects", { method: "GET" });
    const sel = document.getElementById("project");
    if (sel) {
      sel.innerHTML = `<option value="">Проект (любой)</option>` +
        state.projects.map(p => `<option value="${p.id}">${escapeHtml(p.name)}</option>`).join("");
    }
  };

  const fillAssigneeSelect = (selectedId) => {
    const sel = document.getElementById("taskAssignee");
    sel.innerHTML = "";

    const opt0 = document.createElement("option");
    opt0.value = "";
    opt0.textContent = "unassigned";
    sel.appendChild(opt0);

    state.users.forEach(u => {
      const opt = document.createElement("option");
      opt.value = String(u.id);
      opt.textContent = u.username;
      sel.appendChild(opt);
    });

    sel.value = selectedId ? String(selectedId) : "";
  };

  const fillProjectSelect = (selectedId) => {
    const sel = document.getElementById("taskProject");
    sel.innerHTML = `<option value="">(без проекта)</option>` +
      state.projects.map(p => `<option value="${p.id}">${escapeHtml(p.name)}</option>`).join("");
    sel.value = selectedId ? String(selectedId) : "";
  };

  const calcDueClass = (t) => {
    if (!t.due_date) return "";
    const today = new Date();
    today.setHours(0,0,0,0);
    const due = new Date(t.due_date + "T00:00:00");
    const horizon = new Date(today);
    horizon.setDate(horizon.getDate() + state.deadlineDays);
    if (due < today) return " task-overdue";
    if (due <= horizon) return " task-due-soon";
    return "";
  };

  const render = () => {
    const board = document.getElementById("board");
    board.innerHTML = "";

    state.columns.forEach(col => {
      const colEl = document.createElement("div");
      colEl.className = `card kanban-col ${col.wip_exceeded ? "wip-exceeded" : ""}`;

      const header = document.createElement("div");
      header.className = "card-header kanban-col-header";
      header.innerHTML = `
        <div class="fw-semibold">${escapeHtml(col.name)}</div>
        <div class="badge text-bg-secondary" style="font-size: 12px;">
          ${col.count}${col.wip_limit != null ? " / " + col.wip_limit : ""}
        </div>
      `;

      const body = document.createElement("div");
      body.className = "card-body p-2";

      const list = document.createElement("div");
      list.className = "d-flex flex-column gap-2 kanban-list";
      list.dataset.columnId = col.id;

      col.tasks.forEach(t => {
        const card = document.createElement("div");
        card.className = `card task-card ${prioClass(t.priority)}${calcDueClass(t)}`;
        card.dataset.taskId = t.id;
        card.innerHTML = `
          <div class="card-body py-2">
            <div class="d-flex justify-content-between gap-2">
              <div class="fw-semibold">${escapeHtml(t.title)}</div>
              <div class="text-muted small">#${t.id}</div>
            </div>
            <div class="text-muted small">
              ${t.project ? escapeHtml(t.project.name) + " · " : ""}
              ${t.assignee ? "@" + escapeHtml(t.assignee.username) : "unassigned"}
              ${t.due_date ? " · due " + t.due_date : ""}
            </div>
            ${t.description ? `<div class="small mt-2 text-muted">${escapeHtml(t.description).slice(0, 120)}</div>` : ""}
            <div class="mt-2 d-flex gap-2 flex-wrap">
              <button class="btn btn-outline-primary btn-sm" onclick="Kanban.openEdit(${t.id})">Edit</button>
              <button class="btn btn-outline-secondary btn-sm" onclick="Kanban.archive(${t.id})">Archive</button>
              <button class="btn btn-outline-danger btn-sm" onclick="Kanban.remove(${t.id})">Delete</button>
            </div>
          </div>
        `;
        list.appendChild(card);
      });

      body.appendChild(list);
      colEl.appendChild(header);
      colEl.appendChild(body);
      board.appendChild(colEl);
    });

    document.querySelectorAll(".kanban-list").forEach(listEl => {
      new Sortable(listEl, {
        group: "kanban",
        animation: 150,
        onEnd: async (evt) => {
          const toColId = parseInt(evt.to.dataset.columnId, 10);
          const ordered = Array.from(evt.to.querySelectorAll("[data-task-id]"))
            .map(el => parseInt(el.dataset.taskId, 10));
          const taskId = parseInt(evt.item.dataset.taskId, 10);

          try {
            await api(`/api/tasks/${taskId}/move`, {
              method: "POST",
              body: JSON.stringify({ to_column_id: toColId, ordered_task_ids: ordered })
            });
            await reload();
          } catch (e) {
            alert(e.message);
            await reload();
          }
        }
      });
    });
  };

  const reload = async () => {
    const q = document.getElementById("q")?.value || "";
    const priority = document.getElementById("priority")?.value || "";
    const tag = document.getElementById("tag")?.value || "";
    const project_id = document.getElementById("project")?.value || "";
    const assignee_id = document.getElementById("assignee")?.value || "";

    const params = new URLSearchParams({ q, priority, tag, project_id, assignee_id });
    state.columns = await api(`/api/board?${params.toString()}`, { method: "GET" });

    state.tasksById = new Map();
    state.columns.forEach(c => (c.tasks || []).forEach(t => state.tasksById.set(t.id, t)));

    render();
  };

  const openCreate = async () => {
    ensureModal();
    await Promise.all([loadUsers(), loadProjects()]);

    document.getElementById("taskModalTitle").textContent = "Создать задачу";
    document.getElementById("taskId").value = "";
    document.getElementById("taskTitle").value = "";
    document.getElementById("taskDescription").value = "";
    document.getElementById("taskTags").value = "";
    document.getElementById("taskPriority").value = "medium";
    document.getElementById("taskDueDate").value = "";

    fillAssigneeSelect(null);
    fillProjectSelect(null);

    state.modal.show();
  };

  const openEdit = async (id) => {
    ensureModal();
    await Promise.all([loadUsers(), loadProjects()]);

    const t = state.tasksById.get(id);
    if (!t) {
      alert("Задача не найдена, обнови доску");
      return;
    }

    document.getElementById("taskModalTitle").textContent = `Редактировать #${t.id}`;
    document.getElementById("taskId").value = String(t.id);
    document.getElementById("taskTitle").value = t.title || "";
    document.getElementById("taskDescription").value = t.description || "";
    document.getElementById("taskTags").value = (t.tags || []).join(", ");
    document.getElementById("taskPriority").value = t.priority || "medium";
    document.getElementById("taskDueDate").value = t.due_date || "";

    fillAssigneeSelect(t.assignee_id);
    fillProjectSelect(t.project_id);

    state.modal.show();
  };

  const saveTask = async () => {
    const idRaw = document.getElementById("taskId").value;
    const title = document.getElementById("taskTitle").value.trim();
    const description = document.getElementById("taskDescription").value.trim();
    const tags = document.getElementById("taskTags").value;
    const assigneeRaw = document.getElementById("taskAssignee").value;
    const projectRaw = document.getElementById("taskProject").value;
    const priority = document.getElementById("taskPriority").value;
    const due_date = document.getElementById("taskDueDate").value;

    if (!title) {
      alert("Название обязательно");
      return;
    }

    if (!idRaw) {
      const newColEl = document.getElementById("newColumn");
      const column_id = newColEl ? parseInt(newColEl.value, 10) : state.columns[0].id;

      await api("/api/tasks", {
        method: "POST",
        body: JSON.stringify({
          title,
          description,
          column_id,
          assignee_id: assigneeRaw ? parseInt(assigneeRaw, 10) : null,
          project_id: projectRaw ? parseInt(projectRaw, 10) : null,
          priority,
          due_date: due_date || null,
          tags
        })
      });
    } else {
      const id = parseInt(idRaw, 10);
      await api(`/api/tasks/${id}`, {
        method: "PUT",
        body: JSON.stringify({
          title,
          description,
          assignee_id: assigneeRaw ? parseInt(assigneeRaw, 10) : null,
          project_id: projectRaw ? parseInt(projectRaw, 10) : null,
          priority,
          due_date: due_date || null,
          tags
        })
      });
    }

    state.modal.hide();
    await reload();
  };

  const remove = async (id) => {
    if (!confirm("Удалить задачу?")) return;
    await api(`/api/tasks/${id}`, { method: "DELETE" });
    await reload();
  };

  const archive = async (id) => {
    await api(`/api/tasks/${id}/archive`, { method: "POST" });
    await reload();
  };

  const unarchive = async (id) => {
    await api(`/api/tasks/${id}/unarchive`, { method: "POST" });
    location.reload();
  };

  const renderDeadlines = (data) => {
    const badge = document.getElementById("deadlineBadge");
    const info = document.getElementById("deadlineInfo");
    const list = document.getElementById("deadlineList");
    if (!badge || !info || !list) return;

    const total = (data.overdue_count || 0) + (data.due_soon_count || 0);
    badge.textContent = String(total);
    badge.classList.toggle("d-none", total === 0);

    info.textContent = `Просрочено: ${data.overdue_count}, ближайшие ${data.days} дн.: ${data.due_soon_count}`;

    const makeItem = (t, cls) => `
      <div class="border rounded px-2 py-1 ${cls}">
        <div class="d-flex justify-content-between">
          <div class="fw-semibold text-truncate" style="max-width: 260px;">${escapeHtml(t.title)}</div>
          <div class="text-muted small">${t.due_date || ""}</div>
        </div>
        <div class="text-muted small">#${t.id} · ${t.assignee ? "@" + escapeHtml(t.assignee.username) : "unassigned"}</div>
      </div>
    `;

    const items =
      (data.overdue || []).map(t => makeItem(t, "bg-danger-subtle")).join("") +
      (data.due_soon || []).map(t => makeItem(t, "bg-warning-subtle")).join("");

    list.innerHTML = items || `<div class="text-muted small">Нет задач с дедлайном</div>`;
  };

  const pollDeadlines = async () => {
    const data = await api(`/api/notifications/deadlines?days=${state.deadlineDays}`, { method: "GET" });
    renderDeadlines(data);
  };

  const startDeadlinePolling = () => {
    pollDeadlines().catch(() => {});
    setInterval(() => pollDeadlines().catch(() => {}), 60_000);
  };

  const init = async () => {
    await Promise.all([loadUsers(), loadProjects()]);
    await reload();
    startDeadlinePolling();
  };

  return { init, reload, openCreate, openEdit, saveTask, remove, archive, unarchive };
})();

document.addEventListener("DOMContentLoaded", () => {
  Kanban.init();
});
