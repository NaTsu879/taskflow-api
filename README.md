# TaskFlow API: Team Task Management REST API

**A REST API for teams to manage projects and tasks, built with Django REST Framework and PostgreSQL.** It focuses on clean API design, authentication, permissions, database relationships and automated tests.

> **Live API docs (Swagger):** `https://taskflow-api.onrender.com/api/docs/` *(replace with your URL)*
> **Demo login:** `alice@taskflow.dev` / `Demo@1234` (use the **Authorize** button in Swagger)
>
> Hosted on a free tier: the first request after 15 minutes of inactivity can take about a minute.

---

## Why I built this

Backend work is mostly about designing good APIs and data models and making sure only the right people can do the right things. This project concentrates on exactly that, without a frontend, and is fully documented and tested.

| Job requirement | Where it shows up in this project |
|---|---|
| Python backend | Django + Django REST Framework |
| REST APIs | Resource-based URLs, correct HTTP methods and status codes, pagination, filtering, versioning |
| Database design | One-to-many, many-to-many with a through table, constraints, indexes |
| Django/DRF (advantage) | Serializers, viewsets, routers, custom permissions, throttling |
| PostgreSQL (advantage) | Production database (Neon), and CI runs the tests against PostgreSQL 16 |
| Git/GitHub | Pull requests, CI that must pass before merging |
| Debugging | Fixed N+1 queries found with Django Debug Toolbar; tests for every bug fixed |
| Architecture | Business logic separated into a service layer, settings split per environment |

---

## Features

### Authentication
- Register, log in and refresh tokens with **JWT** (`djangorestframework-simplejwt`)
- Log out by blacklisting the refresh token
- Change password

### Projects
- Create projects; the creator becomes the **owner**
- Invite other users by email as **members**
- Owners can rename, archive or delete the project and remove members
- Members can see and work on the project's tasks
- Users who aren't members get `404`, so the API doesn't even reveal that the project exists

### Tasks
- Fields: title, description, status (`todo`, `in_progress`, `done`), priority (`low`, `medium`, `high`), due date, assignee, labels
- The assignee must be a member of the project (validated)
- Filter: `?status=todo&priority=high&assignee=me&label=bug&due_before=2026-12-31`
  (also `assignee=none`, `assignee=<id>`, `due_after=` and `overdue=true`)
- Search: `?search=login` (title and description)
- Sort: `?ordering=-priority,due_date` (priority sorts low → medium → high and status todo → in_progress → done, not alphabetically)
- Pagination: 20 per page
- `GET /api/v1/tasks/my/` lists tasks assigned to you across all projects
- `completed_at` is set automatically when a task moves to `done`

### Comments and labels
- Members can comment on tasks; only the author can edit or delete a comment
- Each project has its own labels (e.g. `bug`, `feature`) with colours
- Tasks can have many labels (many-to-many)

### Project stats
- `GET /api/v1/projects/{id}/stats/` returns task counts by status and priority, overdue and unassigned tasks, and open/done tasks per member

### Quality
- Interactive Swagger and ReDoc documentation
- Throttling: 100 requests/minute per user, 20/minute for anonymous users
- Consistent error format
- **Over 90% test coverage**
- Query optimisation with `select_related` and `prefetch_related` (no N+1 queries)

---

## Tech stack

| Layer | Technology |
|---|---|
| Language | Python 3.12 |
| Framework | Django 5, Django REST Framework |
| Auth | djangorestframework-simplejwt |
| Database | PostgreSQL 16 |
| Filtering | django-filter |
| API docs | drf-spectacular (OpenAPI 3, Swagger UI, ReDoc) |
| Testing | pytest, pytest-django, factory_boy, coverage |
| Code quality | ruff, black, pre-commit |
| DevOps | GitHub Actions (PostgreSQL service container) |
| Hosting | Render (free web service) + Neon (free PostgreSQL) |

---

## Database design

```
User ──< ProjectMember >── Project ──< Task >──< TaskLabel >── Label
  │                                     │                        │
  │                                     └──< Comment             └── belongs to Project
  └── assignee of Task, author of Comment
```

| Table | Key fields | Constraints and indexes |
|---|---|---|
| `User` | email (login), name | email unique |
| `Project` | name, description, owner → User, is_archived, created_at | |
| `ProjectMember` | project → Project, user → User, role (`owner`/`member`), joined_at | **unique (project, user)** |
| `Task` | project → Project, title, description, status, priority, due_date, assignee → User (nullable), created_by → User, completed_at, created_at, updated_at | index (project, status), index (assignee, status) |
| `Label` | project → Project, name, color | **unique (project, name)** |
| `Task.labels` | many-to-many through `TaskLabel` | unique (task, label) |
| `Comment` | task → Task, author → User, body, created_at, updated_at | index (task, created_at) |

Design decisions:
- `ProjectMember` is a separate table (not just a many-to-many field) so it can store the **role** and join date.
- Labels belong to a project so that two teams can both have a "bug" label with different colours.
- Deleting a user sets `assignee` to `NULL` instead of deleting their tasks.

---

## API endpoints

Base URL: `/api/v1/`. All endpoints except register, login and refresh need `Authorization: Bearer <access_token>`.

### Auth

| Method | Endpoint | Description |
|---|---|---|
| POST | `/auth/register/` | Create an account |
| POST | `/auth/login/` | Get access and refresh tokens |
| POST | `/auth/refresh/` | New access token |
| POST | `/auth/logout/` | Blacklist the refresh token |
| GET | `/auth/me/` | Current user |
| POST | `/auth/change-password/` | Change password |

### Projects and members

| Method | Endpoint | Who |
|---|---|---|
| GET, POST | `/projects/` | Any user (list shows only your projects) |
| GET | `/projects/{id}/` | Members |
| PATCH, DELETE | `/projects/{id}/` | Owner |
| GET | `/projects/{id}/stats/` | Members |
| GET, POST | `/projects/{id}/members/` | Members can view; owner can add |
| DELETE | `/projects/{id}/members/{user_id}/` | Owner (or a member removing themselves) |

### Tasks

| Method | Endpoint | Who |
|---|---|---|
| GET, POST | `/projects/{id}/tasks/` | Members |
| GET, PATCH, DELETE | `/tasks/{id}/` | Members (delete: owner or task creator) |
| GET | `/tasks/my/` | Any user |

### Labels and comments

| Method | Endpoint | Who |
|---|---|---|
| GET, POST | `/projects/{id}/labels/` | Members |
| PATCH, DELETE | `/labels/{id}/` | Owner |
| GET, POST | `/tasks/{id}/comments/` | Members |
| PATCH, DELETE | `/comments/{id}/` | Comment author |

### Example: create a task

```http
POST /api/v1/projects/3/tasks/
Authorization: Bearer eyJ...
Content-Type: application/json

{
  "title": "Fix login button on mobile",
  "priority": "high",
  "due_date": "2026-12-10",
  "assignee_id": 7,
  "label_ids": [2]
}
```

```http
201 Created

{
  "id": 41,
  "title": "Fix login button on mobile",
  "status": "todo",
  "priority": "high",
  "due_date": "2026-12-10",
  "assignee": {"id": 7, "name": "Bob Karim"},
  "labels": [{"id": 2, "name": "bug", "color": "#e5484d"}],
  "created_at": "2026-12-03T10:21:44Z"
}
```

### Status codes used

| Code | When |
|---|---|
| 200 / 201 / 204 | Success / created / deleted |
| 400 | Validation error |
| 401 | Missing or expired token |
| 403 | Logged in and a member, but not allowed (e.g. a member trying to delete the project) |
| 404 | Doesn't exist, or you're not a member |
| 429 | Too many requests |

### Error format

```json
{
  "error": "validation_error",
  "detail": {"assignee_id": ["This user is not a member of the project."]}
}
```

---

## Project structure

```
taskflow-api/
├── config/
│   ├── settings/ (base.py, dev.py, prod.py, test.py)
│   └── urls.py
├── apps/
│   ├── accounts/        # User model, auth endpoints
│   ├── projects/        # Project, ProjectMember, Label, permissions
│   ├── tasks/           # Task, Comment, filters
│   └── core/            # error handler, pagination, seed_demo command
│       each app: models.py, serializers.py, views.py, permissions.py,
│                 services.py, filters.py, urls.py, tests/
├── conftest.py          # shared pytest fixtures and factory_boy factories
├── render.yaml
├── requirements.txt / requirements-dev.txt
├── .github/workflows/ci.yml
└── .env.example
```

Business rules (for example "the assignee must be a member", "set `completed_at` when done") live in `services.py`, so views stay short and the rules are easy to test.

---

## Pre-filled demo data

```bash
python manage.py seed_demo           # does nothing if the demo data already exists
python manage.py seed_demo --reset   # wipe and recreate
```

Creates 5 users, 3 projects ("Company Website Redesign", "Mobile App v2", "Office IT Setup"), shared labels, about 60 tasks in a realistic mix of statuses, priorities and due dates (including some overdue), and comment threads. Every demo user's password is `Demo@1234`.

---

## Running locally

No Docker needed. You need Python 3.12+.

```bash
git clone https://github.com/<you>/taskflow-api.git
cd taskflow-api
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Swagger: `http://localhost:8000/api/docs/` · ReDoc: `http://localhost:8000/api/redoc/`

**Database:** if `DATABASE_URL` is not set, the app uses a local SQLite file (`db.sqlite3`), so you can run it without installing anything else. Set `DATABASE_URL` in `.env` to use PostgreSQL instead, for example a free Neon database or a local PostgreSQL install.

### Environment variables

| Variable | Example |
|---|---|
| `DJANGO_SETTINGS_MODULE` | `config.settings.dev` |
| `SECRET_KEY` | random 50-character string |
| `DATABASE_URL` | `postgresql://user:pass@host/taskflow?sslmode=require` (unset = SQLite) |
| `ALLOWED_HOSTS` | `localhost,taskflow-api.onrender.com` |
| `ACCESS_TOKEN_MINUTES` | `15` |
| `REFRESH_TOKEN_DAYS` | `7` |

---

## Tests and CI

```bash
pytest --cov=apps --cov-report=term-missing
```

Locally the tests use in-memory SQLite. When `DATABASE_URL` is set in the environment (as in CI), they run against PostgreSQL.

What's tested:
- **Auth:** register, login, refresh, logout, expired tokens
- **Permissions:** owner vs member vs non-member for every endpoint
- **Validation:** assignee must be a member, labels must belong to the same project, due date formats
- **Filtering, search, ordering and pagination**
- **Query counts:** `django_assert_num_queries` makes sure list endpoints don't run extra queries per row

`ci.yml` runs ruff, black, a missing-migrations check and pytest (failing below 90% coverage) against a PostgreSQL 16 service container on every push and pull request.

---

## Deployment (free)

1. Create a free Neon project and copy the connection string (with `?sslmode=require`).
2. Create a free Render Web Service from the repo (or use the included `render.yaml` blueprint):
   - Build: `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate`
   - Start: `gunicorn config.wsgi:application`
3. Add the environment variables (with `DJANGO_SETTINGS_MODULE=config.settings.prod`).
4. Run `python manage.py seed_demo` once from your machine against the Neon database.

---

## What I learned

- Designing URLs and choosing the right status codes (`403` vs `404`)
- Writing object-level permissions in DRF
- Using a through table when a relationship needs extra data
- Finding and fixing N+1 queries
- Writing tests first for permission rules, which caught several bugs before deployment
