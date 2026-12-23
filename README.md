# PulseNote — Multi-User To-Do Web App

**Live Demo:** [https://frederickteye.pythonanywhere.com/](https://frederickteye.pythonanywhere.com/)

**PulseNote Todo App** is a fast, accessible, security-hardened multi-user To-Do application built with **Django 5**, **SQLite**, **Bootstrap 5.3**, **WhiteNoise**, **`django-allauth`** (Google & GitHub OAuth2), **`nh3`**, and a zero-dependency **unified desktop, touch, and keyboard drag-and-drop** engine.

---

## Highlights & Key Features

- **Flexible Authentication & OAuth2:** Sign up with username (plus optional unique email), log in via **Username or Email**, or sign in with **Google** / **GitHub** (`django-allauth` with PKCE, `POST`-only OAuth initiation, minimal scopes, and a Connected Accounts manager at `/accounts/3rdparty/`).
- **Unified Desktop, Mobile & Keyboard Priority Reordering:**
  - Drag any task row up or down smoothly on desktop mouse **and** mobile touch screens—with no cluttered move buttons.
  - Full keyboard reordering: press `Tab` to focus a task, then use **`Space` + Arrow keys** (`Space`/`Enter` to drop, `Esc` to cancel) or **`Alt + Arrow Up/Down`**.
  - **Strict `position` vs. `is_done` separation:** Reordering persists only `position` inside `transaction.atomic()` (`POST /lists/<id>/reorder/`) and never marks tasks complete; failed requests roll back DOM state automatically.
- **Due Dates & Overdue Highlighting:** Optional due dates with past-date prevention on new tasks, editable dates on existing tasks, semantic `<time>` badges (`Overdue`, `Due today`, `Due ...`), live overdue state updates on completion toggle, and dashboard overdue counts.
- **Status Filtering & Confirmed "Clear Completed":** Filter any list by **All**, **Open**, or **Done** with live counts (reordering safely disables on filtered views), plus a modal-confirmed `POST` **Clear completed** action that compacts remaining positions atomically.
- **Multi-User List Sharing & Role Permissions:** Share lists with other registered users as **`Can edit`** or **`Can view`**, revoke access anytime, or leave a shared list—backed by strict anti-IDOR authorization (`404` for unrelated users, `403` for unauthorized collaborator mutations) and `distinct=True` SQL count annotations.
- **Safe Destructive Actions & RESTful Semantics:** Deleting a list requires explicit CSRF-protected `POST` confirmation (Bootstrap modal + `GET`/`POST` confirmation page); deleting an item supports both no-JS `POST` forms and progressive-enhancement HTTP `DELETE` JSON requests.
- **Zero-Reload Task Creation & Loading Feedback:** Adding, toggling, reordering, and deleting tasks update the DOM live without full page reloads, while non-idempotent form actions disable with Bootstrap spinners and `bfcache` recovery to prevent double submissions.
- **Dark Mode & Accessibility:** Bootstrap 5.3 `data-bs-theme` with zero-flash `<head>` initialization, sun/moon (`☀️` / `🌙`) navbar toggle, OS `prefers-color-scheme` fallback, skip-to-content link, `:focus-visible` outlines, ARIA labels, and polite screen-reader announcements.
- **Defense-in-Depth Input Sanitization:** `nh3` plain-text sanitization (`config/sanitizers.py`) strips HTML/scripts/comments/control characters while preserving legitimate characters (`&`, `<`, `>`) without double-escaping.

---

## 2-Minute Live Demo Walkthrough

Visit **[https://frederickteye.pythonanywhere.com/](https://frederickteye.pythonanywhere.com/)**:
1. **Sign up** with a username/password or click **Continue with Google** / **Continue with GitHub**.
2. **Toggle Dark Mode** using the `🌙` / `☀️` button in the top navigation bar (persists across reloads).
3. **Create a list** and add tasks with and without due dates (note that new tasks prevent past dates, while editing an existing task lets you set a past date to see the red **Overdue** highlight).
4. **Reorder tasks** by dragging any row on desktop or mobile—or on desktop, press `Tab` to focus a task and use `Space` + Arrow keys or `Alt` + Arrow keys—then reload (`F5`) to confirm order persists without toggling completion.
5. **Test Filters & Clear Completed:** Check off a task, switch between **All / Open / Done**, and use **Clear completed**.
6. **Share a list:** Click **Share** on any list you own to invite another username with **Can edit** or **Can view** access.

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| Backend | Python 3.11+, Django (`>=5.1,<6.0`), `django-allauth[socialaccount]` (`>=65.0,<66.0`), `nh3` (`0.3.8`) |
| Database | SQLite (`SQLITE_PATH` env var with `app_build/db.sqlite3` fallback) |
| Frontend | Django Templates, Bootstrap 5.3.3 CDN + Bootstrap Icons 1.11.3 CDN (SRI-verified), vanilla Pointer/Touch/Keyboard DnD (`fetch()` + CSRF), Dark Mode (`data-bs-theme`) |
| Static Files | WhiteNoise (`>=6.7,<7.0`) with `CompressedManifestStaticFilesStorage` (gzip + content-hashed immutable caching) |
| Configuration | Environment variables via `python-dotenv` (`>=1.0,<2.0`) |
| Hosting | PythonAnywhere (WSGI + persistent SQLite + Force HTTPS) |

---

## Project Architecture

Clean separation of concerns across three focused packages inside `app_build/`:

```text
atf-todo-app/
├── .env.example                 # Environment variable template (copy to .env)
├── .gitignore                   # Excludes .env, *.sqlite3, staticfiles/, .venv/
├── requirements.txt             # Python dependencies
├── README.md                    # Documentation & deployment guide
└── app_build/                   # Runnable Django project
    ├── manage.py
    ├── config/                  # settings.py, forms.py, sanitizers.py, urls.py, wsgi.py
    ├── accounts/                # Custom User(AbstractUser), auth forms/views/urls/admin/OAuth helpers/tests
    ├── todos/                   # TodoList, TodoListShare & TodoItem models, forms, views, urls, migrations, tests
    ├── templates/               # Bootstrap 5.3 templates (base, accounts/, socialaccount/, todos/)
    └── static/todos/            # app.css, dnd.js, theme.js, ui.js, favicon.svg
```

### Security & Data Integrity Design
- **Anti-IDOR Authorization:** Centralized `_resolve_list_access()` / `_require_list_access()` helpers ensure unrelated users always receive `404` (zero resource-existence leakage), `Can view` collaborators receive `403` on mutations, and `Can edit` collaborators receive `403` on owner-only actions (rename, delete list, manage shares).
- **CSRF & Method Safety:** `CsrfViewMiddleware` enforced on every mutation (`POST` / `DELETE`), zero `@csrf_exempt` usages, `SOCIALACCOUNT_LOGIN_ON_GET = False`, `OAUTH_PKCE_ENABLED = True`, `SOCIALACCOUNT_STORE_TOKENS = False`, and explicit `401` JSON responses on unauthenticated AJAX calls (`/items/create/`, `/reorder/`, `/toggle/`, `/delete/`).
- **Fail-Closed Production Config:** `DJANGO_DEBUG` defaults to `False`; missing `DJANGO_SECRET_KEY` raises `ImproperlyConfigured`; Secure/HttpOnly cookies and proxy HTTPS headers are enabled automatically in production.

---

## Local Development Setup

### 1. Create a virtual environment and install dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure `.env` for local development
```bash
cp .env.example .env
```

Update `.env` for local HTTP development:
```dotenv
DJANGO_SECRET_KEY=<generate-via-secrets.token_urlsafe(50)>
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost
DJANGO_CSRF_TRUSTED_ORIGINS=http://127.0.0.1:8000,http://localhost:8000
SQLITE_PATH=
```

Generate a random secret key:
```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

### 3. Migrate and run locally
```bash
python app_build/manage.py migrate
python app_build/manage.py runserver
```

Open `http://127.0.0.1:8000/`.

### 4. Run the Automated Test Suite (44 Tests)
```bash
python app_build/manage.py test accounts todos -v 2
```

The test suite verifies custom `AbstractUser` wiring, username/email auth, OAuth2 CSRF/security defaults, anti-IDOR `404`/`403` boundaries, list sharing permissions, `distinct=True` SQL counts, `nh3` sanitization, HTTP `DELETE`, due dates & overdue highlighting, status filters & clear completed, atomic reordering, dark mode, SRI integrity, and keyboard/ARIA attributes.

---

## Environment Variables Reference

| Variable | Required in Prod | Default | Description |
| --- | --- | --- | --- |
| `DJANGO_SECRET_KEY` | **Yes** | Fails closed (`DEBUG=False`) | Long random Django secret key |
| `DJANGO_DEBUG` | No | `False` | Enable debug mode (`True` for local dev only) |
| `DJANGO_ALLOWED_HOSTS` | **Yes** | `127.0.0.1,localhost` (dev only) | Comma-separated allowed hostnames |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Recommended | *(empty)* | Comma-separated origins with scheme (e.g. `https://frederickteye.pythonanywhere.com`) |
| `SQLITE_PATH` | No | `app_build/db.sqlite3` | Absolute path to persistent SQLite database file |
| `DJANGO_SECURE_COOKIES` | No | `True` when `DEBUG=False` | Sets `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE` |
| `DJANGO_SECURE_SSL_REDIRECT` | No | `False` | Optional Django-level HTTP→HTTPS redirect |
| `DJANGO_SECURE_HSTS_SECONDS` | No | `0` | Optional HSTS max-age in seconds (e.g. `31536000`) |
| `DJANGO_SECURE_HSTS_PRELOAD` | No | `False` | Optional HSTS preload flag |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | No | *(empty)* | Google OAuth2 Web Client credentials (buttons hide automatically if blank) |
| `GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET` | No | *(empty)* | GitHub OAuth App credentials (buttons hide automatically if blank) |

### Optional Google & GitHub OAuth2 Callback URLs
- **Google Cloud Console** (`Web application` → Authorized redirect URIs):
  - Local: `http://127.0.0.1:8000/accounts/google/login/callback/`
  - Prod: `https://<your-domain>/accounts/google/login/callback/`
- **GitHub Developer Settings** (`OAuth Apps` → Authorization callback URL; create separate apps for local & prod):
  - Local: `http://127.0.0.1:8000/accounts/github/login/callback/`
  - Prod: `https://<your-domain>/accounts/github/login/callback/`

---

## Deploying & Updating on PythonAnywhere

### Initial Deploy
1. Clone the repository, create `.venv`, and install `requirements.txt`.
2. Create `.env` with `DJANGO_DEBUG=False`, a strong `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, persistent `SQLITE_PATH`, and optional OAuth2 keys.
3. Run migrations and collect compressed static assets:
   ```bash
   python app_build/manage.py migrate
   python app_build/manage.py collectstatic --noinput --clear
   ```
4. Configure the PythonAnywhere **Web** tab:
   - **Virtualenv:** `/home/<username>/atf-todo-app/.venv`
   - **Source code:** `/home/<username>/atf-todo-app/app_build`
   - **Static files (optional — WhiteNoise also serves `/static/` directly):** URL `/static/` → `/home/<username>/atf-todo-app/app_build/staticfiles`
   - **Security:** Enable **Force HTTPS** (resolves `check --deploy` `W004`/`W008` without reverse-proxy loops).
   - **WSGI file:**
     ```python
     import os, sys
     from pathlib import Path
     from dotenv import load_dotenv

     REPO_ROOT = Path("/home/<username>/atf-todo-app")
     APP_DIR = REPO_ROOT / "app_build"
     if str(APP_DIR) not in sys.path:
         sys.path.insert(0, str(APP_DIR))

     load_dotenv(REPO_ROOT / ".env", override=False)
     os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

     from django.core.wsgi import get_wsgi_application
     application = get_wsgi_application()
     ```

### Pulling Updates Safely (Preserves SQLite & `.env`)
Because `.env` and `*.sqlite3` are gitignored, `git pull` never overwrites your database or secrets:
```bash
cd ~/atf-todo-app
git pull origin main
source .venv/bin/activate
python app_build/manage.py migrate
python app_build/manage.py collectstatic --noinput --clear
```
Then click **Reload** on the PythonAnywhere **Web** tab.

### Safe Online SQLite Backup
```bash
mkdir -p ~/backups
sqlite3 ~/atf-todo-app/db.sqlite3 ".backup '/home/<username>/backups/todo_$(date +%F).sqlite3'"
```
