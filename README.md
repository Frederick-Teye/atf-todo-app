# PulseNote — Django + SQLite + Bootstrap 5.3 To-Do App

A multi-user, server-rendered To-Do web application built with **Django 5**, **SQLite**, **Bootstrap 5.3**, **WhiteNoise**, **`django-allauth`** (optional Google & GitHub OAuth2), **`nh3`** plain-text sanitization, and **unified desktop, touch, and keyboard drag-and-drop**.

Key architectural & feature highlights:
- **Strict Multi-Tenant Isolation & Sharing Permissions:** Owners have full control; shared lists (`TodoListShare`) enforce `Can edit` vs. `Can view` (`403` on unauthorized mutations) while unrelated users receive `404` everywhere.
- **Strict `position` vs. `is_done` Separation:** Drag-and-drop (desktop mouse, mobile touch, and keyboard `Space`/`Alt+Arrow`) updates priority (`position`) atomically via `POST /lists/<id>/reorder/` inside `transaction.atomic()` and never toggles `is_done`.
- **Explicit `POST` Confirmation for Destructive Actions:** Deleting a list and bulk "Clear completed" require explicit confirmation via Bootstrap 5.3 modals backed by real CSRF-protected `POST` forms (plus `GET`/`POST` `/lists/<id>/delete/`).
- **Due Dates, Filters, Dark Mode & Accessibility:** Optional due dates with overdue highlighting (past dates rejected on new items, allowed on edits), All/Open/Done filters, `nh3` plain-text sanitization, HTTP `DELETE` AJAX item deletion, sun/moon Bootstrap 5.3 dark mode, skip links, and screen-reader live announcements.
- **SQL Counts (`distinct=True`):** Open, total, overdue, and share counts are computed in SQL with `distinct=True` to prevent join inflation across shared lists.

Project specifications and audit documentation live in:
- [`production_artifacts/spec.md`](production_artifacts/spec.md)
- [`production_artifacts/audit_report.md`](production_artifacts/audit_report.md)

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| Backend | Python 3.11+ (tested on Python 3.15), Django (`>=5.1,<6.0`), `django-allauth[socialaccount]` (`>=65.0,<66.0`), `nh3` (`0.3.8`) |
| Database | SQLite (`SQLITE_PATH` env var with `app_build/db.sqlite3` fallback) |
| Frontend | Django Templates, Bootstrap 5.3.3 CDN + Bootstrap Icons 1.11.3 CDN (SRI), unified Pointer/Touch/Keyboard drag-and-drop (`fetch()` + CSRF), Dark Mode (`data-bs-theme`) |
| Static Files | WhiteNoise (`>=6.7,<7.0`) with `CompressedManifestStaticFilesStorage` in production |
| Configuration | Environment variables loaded via `python-dotenv` (`>=1.0,<2.0`) |
| Hosting Target | PythonAnywhere (WSGI + persistent SQLite filesystem) |

---

## Repository Layout

```text
atf-todo-app/
├── .env.example                 # Environment variable template (copy to .env)
├── .gitignore                   # Excludes .env, *.sqlite3, staticfiles/, .venv/
├── requirements.txt             # Python dependencies
├── README.md                    # Setup, testing, and deployment guide
├── production_artifacts/
│   ├── spec.md                  # Approved product & technical specification
│   └── audit_report.md          # Security & QA audit report
└── app_build/                   # Runnable Django project
    ├── manage.py
    ├── config/                  # settings.py, forms.py, sanitizers.py, urls.py, wsgi.py
    ├── accounts/                # custom User(AbstractUser), auth forms/views/urls/admin/context_processors/tests
    ├── todos/                   # TodoList, TodoListShare & TodoItem models, forms, views, urls, tests
    ├── templates/               # Bootstrap 5.3 templates (base, accounts/, socialaccount/, todos/)
    └── static/todos/            # app.css, dnd.js, theme.js
```

---

## Local Development Setup

### 1. Create a virtual environment and install dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure `.env` for local development
Copy `.env.example` to `.env` and enable debug mode for local HTTP development:
```bash
cp .env.example .env
```

Edit `.env`:
```dotenv
DJANGO_SECRET_KEY=replace-with-a-generated-random-secret
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost
DJANGO_CSRF_TRUSTED_ORIGINS=http://127.0.0.1:8000,http://localhost:8000
SQLITE_PATH=
```

Generate a random secret key with:
```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

### 3. Apply database migrations and start the server
```bash
python app_build/manage.py migrate
python app_build/manage.py runserver
```

Visit `http://127.0.0.1:8000/` and sign up or log in.

### 4. Run the automated test suite
```bash
python app_build/manage.py test accounts todos -v 2
```

---

## Test Account Seeding

You can create a user directly in the browser at `/accounts/signup/`, via `python app_build/manage.py createsuperuser`, or by seeding an idempotent local/demo account with sample lists and prioritized tasks:

```bash
python app_build/manage.py shell -c '
from django.contrib.auth import get_user_model
from todos.models import TodoList, TodoItem

User = get_user_model()
user, created = User.objects.get_or_create(username="demo_user")
if created:
    user.set_password("DemoPass123!")
    user.save()

work, _ = TodoList.objects.get_or_create(owner=user, name="Work Priorities")
if not work.items.exists():
    TodoItem.objects.bulk_create([
        TodoItem(todo_list=work, title="Review pull requests", position=0, is_done=False),
        TodoItem(todo_list=work, title="Prepare sprint demo", position=1, is_done=False),
        TodoItem(todo_list=work, title="Send weekly status note", position=2, is_done=True),
    ])

personal, _ = TodoList.objects.get_or_create(owner=user, name="Errands")
if not personal.items.exists():
    TodoItem.objects.bulk_create([
        TodoItem(todo_list=personal, title="Buy groceries", position=0, is_done=False),
        TodoItem(todo_list=personal, title="Pick up dry cleaning", position=1, is_done=False),
    ])

print("Seeded demo_user with sample lists.")
'
```

> **Security Note:** Change or delete `demo_user` before exposing a real production instance, and never commit `.env` or `*.sqlite3` files to Git.

---

## Environment Variables Reference

| Variable | Required in Prod | Default | Description |
| --- | --- | --- | --- |
| `DJANGO_SECRET_KEY` | **Yes** | Fails closed when `DEBUG=False` | Long random Django secret key |
| `DJANGO_DEBUG` | No | `False` | Enable debug mode (`True` for local dev only) |
| `DJANGO_ALLOWED_HOSTS` | **Yes** | `127.0.0.1,localhost` (dev only) | Comma-separated allowed hostnames |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Recommended | *(empty)* | Comma-separated origins with scheme (e.g. `https://<user>.pythonanywhere.com`) |
| `SQLITE_PATH` | No | `app_build/db.sqlite3` | Absolute path to persistent SQLite database file |
| `DJANGO_SECURE_COOKIES` | No | `True` when `DEBUG=False` | Sets `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE` |
| `DJANGO_SECURE_SSL_REDIRECT` | No | `False` | Optional Django-level HTTP→HTTPS redirect |
| `DJANGO_SECURE_HSTS_SECONDS` | No | `0` | Optional HSTS max-age in seconds (e.g. `31536000` once HTTPS is verified) |
| `DJANGO_SECURE_HSTS_PRELOAD` | No | `False` | Optional HSTS preload flag |
| `GOOGLE_CLIENT_ID` | No | *(empty)* | Google OAuth2 Web Client ID (enables "Continue with Google") |
| `GOOGLE_CLIENT_SECRET` | No | *(empty)* | Google OAuth2 Client Secret |
| `GITHUB_CLIENT_ID` | No | *(empty)* | GitHub OAuth App Client ID (enables "Continue with GitHub") |
| `GITHUB_CLIENT_SECRET` | No | *(empty)* | GitHub OAuth App Client Secret |

---

## Optional OAuth2 Setup (Google & GitHub Sign-In)

Social login buttons appear automatically when the corresponding `.env` keys are set (never commit credentials to Git). See [`production_artifacts/oauth_allauth_design.md`](production_artifacts/oauth_allauth_design.md) for the full security design.

- **Google Cloud Console** (`Google Auth Platform → Clients → Web application`):
  - **Authorized redirect URIs:**
    - Local: `http://127.0.0.1:8000/accounts/google/login/callback/`
    - PythonAnywhere: `https://<your-username>.pythonanywhere.com/accounts/google/login/callback/`
  - Put `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env`.
- **GitHub Developer Settings** (`Settings → Developer settings → OAuth Apps`):
  - Create one OAuth App for local dev and a second for PythonAnywhere (GitHub allows one callback URL per app):
    - Local: `http://127.0.0.1:8000/accounts/github/login/callback/`
    - PythonAnywhere: `https://<your-username>.pythonanywhere.com/accounts/github/login/callback/`
  - Put `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET` in `.env`.

---

## Deploying to PythonAnywhere

### 1. Upload or clone code and install dependencies
In a PythonAnywhere **Bash** console:
```bash
git clone <your-repo-url> ~/atf-todo-app
cd ~/atf-todo-app
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Create production `.env`
Create `/home/<your-username>/atf-todo-app/.env` (never commit this file):
```dotenv
DJANGO_SECRET_KEY=<paste-output-of-secrets.token_urlsafe(50)>
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=<your-username>.pythonanywhere.com
DJANGO_CSRF_TRUSTED_ORIGINS=https://<your-username>.pythonanywhere.com
SQLITE_PATH=/home/<your-username>/atf-todo-app/db.sqlite3
```

### 3. Run migrations and collect WhiteNoise static assets
```bash
cd ~/atf-todo-app
source .venv/bin/activate
python app_build/manage.py migrate
python app_build/manage.py collectstatic --noinput --clear
```

WhiteNoise serves compressed, content-hashed static files directly from `app_build/staticfiles/` via `CompressedManifestStaticFilesStorage` (including `todos/app.css`, `todos/dnd.js`, `todos/theme.js`, `todos/favicon.svg`, and Django Admin static assets). On the PythonAnywhere **Web** tab → **Static files** section, you may also add:
- **URL:** `/static/`
- **Directory:** `/home/<your-username>/atf-todo-app/app_build/staticfiles`

Re-run `python app_build/manage.py collectstatic --noinput --clear` and click **Reload** whenever you change CSS, JS, or images.

### 4. Configure the PythonAnywhere Web app & WSGI file
1. On the PythonAnywhere **Web** tab, create a **Manual configuration** Python web app matching your virtualenv Python version.
2. Set **Virtualenv** to:
   `/home/<your-username>/atf-todo-app/.venv`
3. Set **Source code** to:
   `/home/<your-username>/atf-todo-app/app_build`
4. Open the **WSGI configuration file** (`/var/www/<your-username>_pythonanywhere_com_wsgi.py`) and replace its contents with:

```python
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path("/home/<your-username>/atf-todo-app")
APP_DIR = REPO_ROOT / "app_build"

if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

load_dotenv(REPO_ROOT / ".env", override=False)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from django.core.wsgi import get_wsgi_application  # noqa: E402

application = get_wsgi_application()
```

5. Click **Reload `<your-username>.pythonanywhere.com`**.

### 5. Enable Force HTTPS (resolves `check --deploy` `W004` / `W008`)
Running `python app_build/manage.py check --deploy` with default settings reports Django advisories `security.W004` (`SECURE_HSTS_SECONDS`) and `security.W008` (`SECURE_SSL_REDIRECT`). On PythonAnywhere:

1. Open the **Web** tab → **Security** section and enable **Force HTTPS**. This terminates TLS and redirects all HTTP requests to HTTPS at the PythonAnywhere reverse proxy without risking local/proxy redirect loops.
2. `config/settings.py` already sets `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")` when `DEBUG=False`, plus `SESSION_COOKIE_SECURE = True` and `CSRF_COOKIE_SECURE = True`.
3. *(Optional)* Once HTTPS is confirmed working on your domain, if you also want Django-level enforcement and zero `check --deploy` warnings (`W004`/`W008`), add the following to your PythonAnywhere `.env` and reload:
   ```dotenv
   DJANGO_SECURE_SSL_REDIRECT=True
   DJANGO_SECURE_HSTS_SECONDS=31536000
   ```

### 6. Persistent Filesystem, SQLite Backups & Free-Tier Renewal
- **Persistent Filesystem:** PythonAnywhere stores `/home/<your-username>/` on persistent disk across reloads, making SQLite reliable for single-instance personal or small-team apps. Keep `SQLITE_PATH` pointed to a path outside Git (such as `/home/<your-username>/atf-todo-app/db.sqlite3`).
- **Safe SQLite Backups:** Always use SQLite's online `.backup` command (rather than `cp`, which can copy a mid-transaction file):
  ```bash
  mkdir -p ~/backups
  sqlite3 ~/atf-todo-app/db.sqlite3 ".backup '/home/<your-username>/backups/todo_$(date +%F).sqlite3'"
  ```
- **Free-Tier Renewal Reminder:** PythonAnywhere Beginner (free) web apps expire every **3 months**. Log in to the PythonAnywhere **Web** tab and click **"Run until 3 months from today"** before the renewal date so your app stays online.

---

## Known Issues & Limitations

- **SQLite Concurrency Ceiling:** SQLite supports a single writer at a time and is ideal for personal or small-team deployments on PythonAnywhere; high-concurrency production workloads should migrate `DATABASES["default"]` to PostgreSQL.
- **UTC Server Timezone for Due Dates:** New-item past-date validation compares against the server's `timezone.localdate()` (`UTC`), which may differ by up to 1 day from local client timezones near midnight (existing items can be edited to any date).
- **WhiteNoise Test Warning:** Running `manage.py test` before `collectstatic` emits a harmless `UserWarning` about a missing `app_build/staticfiles/` directory; this does not affect test execution or production deploys (where `collectstatic` creates `staticfiles/`).
