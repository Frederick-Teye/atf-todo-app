# Security & QA Audit Report — Django SQLite To-Do App

**Auditor:** Security & QA Auditor (`qa_auditor`)  
**Scope:** `app_build/` re-verified against `production_artifacts/spec.md` and `production_artifacts/accounts_app_design.md` (after extracting custom `AbstractUser` & auth into `app_build/accounts/`)  
**Date:** 2026-12-22  
**Overall Verdict:** **PASS — 0 Critical, 0 High, 0 Medium blockers** (cleared for release)

---

## 1. Executive Summary

| Severity | Count | Release Blocker? |
| --- | --- | --- |
| **Critical** | 0 | No |
| **High** | 0 | No |
| **Medium** | 0 | No |
| **Low** | 1 | No (optional post-MVP mobile/touch polish) |
| **Informational** | 3 | No |

All mandatory security, data-integrity, dedicated `accounts` app separation-of-concerns, and functional controls specified in `production_artifacts/spec.md` and `production_artifacts/accounts_app_design.md` were verified via static code inspection, `makemigrations --check --dry-run`, Django `check --deploy`, fail-closed configuration testing, Git migration tracking verification, and the 19-test automated suite (`manage.py test accounts todos -v 2`, 19/19 passing).

---

## 2. Control-by-Control Verification Matrix

### 2.1 Anti-IDOR / Ownership Scoping (`owner=request.user`) — PASS
- Audited every `get_object_or_404` and ORM query in `app_build/todos/views.py`:
  - `list_index`: `_user_lists_queryset(request.user)` filters `TodoList.objects.filter(owner=user)`.
  - `list_create`: assigns `todo_list.owner = request.user` server-side (never reads `owner` from POST data).
  - `list_detail`: `get_object_or_404(_user_lists_queryset(request.user), pk=pk)` + items filtered by `todo_list=todo_list, todo_list__owner=request.user`.
  - `list_edit`: `get_object_or_404(TodoList, pk=pk, owner=request.user)`.
  - `list_delete`: `get_object_or_404(_user_lists_queryset(request.user), pk=pk)`.
  - `item_create`: list fetched via `get_object_or_404(_user_lists_queryset(request.user), pk=list_pk)`; `Max("position")` also scoped by `todo_list__owner=request.user`.
  - `item_toggle`, `item_edit`, `item_delete`: all fetch via `get_object_or_404(TodoItem, pk=item_pk, todo_list_id=list_pk, todo_list__owner=request.user)`.
  - `list_reorder`: `TodoList.objects.filter(pk=pk, owner=request.user).first()` returning `404` JSON on mismatch; items fetched with `todo_list=todo_list, todo_list__owner=request.user`.
- **Result:** Zero raw `get_object_or_404(TodoList, pk=pk)` or unscoped `TodoItem` lookups exist. Verified by `AntiIdorIsolationTests` (cross-user access and same-user cross-list item access both return `404`).

### 2.2 CSRF Protection & Safe HTTP Methods — PASS
- `django.middleware.csrf.CsrfViewMiddleware` is active in `app_build/config/settings.py`.
- Zero occurrences of `@csrf_exempt` in `app_build/`.
- All state-changing endpoints enforce `POST`:
  - Auth: `POST /accounts/logout/` (navbar form + `{% csrf_token %}`; `GET` returns `405`).
  - Lists: `POST /lists/create/`, `POST /lists/<pk>/edit/`, `POST /lists/<pk>/delete/`, `POST /lists/<pk>/reorder/` (`GET` returns `405`).
  - Items: `POST /lists/<list_pk>/items/create/`, `POST /lists/<list_pk>/items/<item_pk>/toggle/`, `POST /lists/<list_pk>/items/<item_pk>/edit/`, `POST /lists/<list_pk>/items/<item_pk>/delete/` (`GET` returns `405`).
- No bare `<a>` links trigger list or item deletion.
- `app_build/static/todos/dnd.js` sends `X-CSRFToken` on both reorder and toggle `fetch()` requests. Verified with `Client(enforce_csrf_checks=True)` (`403` without header, `200` with valid token).

### 2.3 Explicit `POST` Confirmation for List Deletion — PASS
- `list_index.html` renders a per-list Bootstrap 5.3 confirmation modal (`#deleteListModal-<id>`) displaying list name and item count, containing Cancel + a real `<form method="post" action="/lists/<pk>/delete/">` with `{% csrf_token %}`.
- `list_detail.html` renders `#deleteListModal` with the same confirmation text and real CSRF-protected `POST` form.
- `GET /lists/<pk>/delete/` renders `list_confirm_delete.html` and performs **no** mutation; only `POST /lists/<pk>/delete/` deletes the list and cascades items.
- Verified by `ListAndItemCrudTests.test_list_delete_requires_explicit_post_confirmation`.

### 2.4 Drag-and-Drop Reorder Validation & `position` vs. `is_done` Separation — PASS
- **Auth:** Unauthenticated `POST /lists/<pk>/reorder/` unconditionally returns HTTP `401` JSON `{"error": "Authentication required."}` (verified both with and without `Accept: application/json`).
- **Payload Validation:** Rejects invalid JSON, non-object payloads, missing `ordered_ids`, booleans/strings in `ordered_ids`, duplicate IDs, missing/partial IDs, and cross-list or cross-user IDs with HTTP `400` without mutating existing positions.
- **Atomic Persistence:** Wraps exact ID-set verification and `TodoItem.objects.bulk_update(items_to_update, ["position"])` inside `transaction.atomic()`. Because `bulk_update` specifies `["position"]` exclusively, `is_done` cannot be mutated.
- **Toggle Independence:** `item_toggle` saves strictly with `update_fields=["is_done"]`, leaving `position` unchanged.
- **Client Rollback & Safety (`dnd.js`):** Captures `previousOrder` on `dragstart`, restores DOM order if drag is cancelled (`!didDrop`) or if `fetch()` returns non-2xx / network error, surfaces a visible `role="alert"` banner, suppresses accidental drags from buttons/links/inputs, avoids `innerHTML` (uses `textContent`), and never touches completion toggles during drag events.

### 2.5 SQL Open-Item Counts — PASS
- `_user_lists_queryset()` annotates `open_count=Count("items", filter=Q(items__is_done=False))` and `total_count=Count("items")` in SQL.
- `_list_counts()` computes `open_count` and `total_count` in SQL for JSON responses (`item_toggle`, `item_delete`, `list_reorder`).
- `dnd.js` updates `#open-count-badge` and `#total-count-text` directly from server JSON responses.

### 2.6 Secrets, Production Config & Auth Labeling — PASS
- No hardcoded `SECRET_KEY`, API keys, or `DEBUG=True` defaults in `app_build/config/settings.py`.
- Confirmed `DJANGO_DEBUG` defaults to `False`.
- Confirmed fail-closed startup: running with `DJANGO_DEBUG=False` and no `DJANGO_SECRET_KEY` raises `django.core.exceptions.ImproperlyConfigured`.
- `SESSION_COOKIE_HTTPONLY = True`, `X_FRAME_OPTIONS = "DENY"`, `SECURE_CONTENT_TYPE_NOSNIFF = True`, and `SESSION_COOKIE_SECURE` / `CSRF_COOKIE_SECURE` default to `True` when `DEBUG=False` (non-test).
- Confirmed `.gitignore` excludes `.env`, `*.sqlite3`, `staticfiles/`, `.venv/`, and `.agents`.
- Confirmed `app_build/templates/accounts/signup.html` and `accounts.forms.SignUpForm` clearly label the username input as `Username` (`<label for="id_username" class="form-label">Username</label>`).

### 2.7 Responsiveness & Accessibility — PASS (with minor polish notes)
- Bootstrap 5.3.3 CDN CSS & JS bundle loaded with SRI integrity attributes; responsive `navbar-expand-md` with `aria-label="Toggle navigation"` and `container` layout.
- Forms use explicit `<label for="...">` bindings (using `visually-hidden` where compact inline forms omit visible labels) and Bootstrap `is-invalid` + `invalid-feedback` error rendering.
- Icon/action buttons include descriptive `aria-label` values (e.g., `Mark '<title>' as complete/incomplete`, `Edit '<title>'`, `Delete '<title>'`), completion buttons expose `aria-pressed`, alerts use `role="alert"`, and reorder announcements use `aria-live="polite"`.
- Bootstrap modals define `aria-labelledby` and `aria-hidden="true"`.

### 2.8 Dedicated `accounts` App, Custom `AbstractUser`, Forms, Admin & Migrations — PASS
- **Separation of Concerns & Dependency Boundaries:**
  - `app_build/accounts/` owns `User(AbstractUser)`, `SignUpForm`, `LoginForm`, `signup_view`, `CustomLoginView`, `CustomLogoutView`, `CustomUserAdmin`, `/accounts/*` URLs, `templates/accounts/*`, and `accounts/tests.py` with **zero imports from `todos`**.
  - `app_build/todos/` owns strictly `TodoList`, `TodoItem`, list/item/reorder views, `/` & `/lists/*` URLs, `templates/todos/*`, and `static/todos/*` with **zero imports from `accounts`** (referencing only `settings.AUTH_USER_MODEL` and `get_user_model()`).
  - Shared `BootstrapFormMixin` lives in `app_build/config/forms.py` so neither app duplicates form-styling logic or imports from the other.
- **Model, Setting & Mass-Assignment Safety:** `AUTH_USER_MODEL = "accounts.User"` in `app_build/config/settings.py`; `SignUpForm.Meta.fields = ("username",)` prevents mass-assigning `is_staff`/`is_superuser`/`is_active`; zero hardcoded `django.contrib.auth.models.User` references exist in `app_build/`.
- **Runtime Wiring Verified (`ACCOUNTS_WIRING_OK`):** `get_user_model()`, `SignUpForm._meta.model`, `admin.site._registry[User]` (`CustomUserAdmin`), `CustomUserAdmin.add_form._meta.model`, and `CustomUserAdmin.form._meta.model` all resolve to `accounts.models.User`.
- **Migrations & Git Tracking:** `migrations/` removed from `.gitignore` so both `app_build/accounts/migrations/0001_initial.py` and `app_build/todos/migrations/0001_initial.py` (plus `__init__.py` files) are tracked in Git for reproducible fresh-clone / PythonAnywhere deployments; `manage.py makemigrations --check --dry-run` reports `No changes detected`.

---

## 3. Detailed Findings (Non-Blocking)

### [RESOLVED / LOW-1] `check --deploy` HTTPS Warnings (`security.W004`, `security.W008`)
- **Status:** **Resolved in `63f7271` (`release_ops`).**
- **Verification:** `app_build/config/settings.py` now sets `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")` when `not DEBUG and not TESTING` and supports env-driven `DJANGO_SECURE_SSL_REDIRECT`, `DJANGO_SECURE_HSTS_SECONDS`, and `DJANGO_SECURE_HSTS_PRELOAD`. `README.md` documents enabling **Force HTTPS** on PythonAnywhere's Web tab. Re-running `manage.py check --deploy` with those env vars enabled produces **0 issues (0 warnings)**.

### [LOW-2] Narrow-Mobile Row Density & Touch Drag-and-Drop Ergonomics
- **Location:** `app_build/templates/todos/list_detail.html` (lines 77–139), `app_build/static/todos/dnd.js`
- **Observation:**
  1. Each task row uses a single horizontal flex line (`d-flex align-items-center justify-content-between gap-2`) with non-shrinking `Edit` and `Delete` buttons on the right. Although `min-w-0` and `text-break` prevent horizontal overflow, very long task titles on `320px–375px` mobile screens wrap into narrow columns next to the action buttons.
  2. Native HTML5 Drag-and-Drop (`draggable="true"`) is not uniformly supported on mobile touch browsers (iOS Safari / Android Chrome).
- **Risk & Rationale:** Low / UX enhancement. Matches the approved MVP scope (keyboard/touch Move Up & Down buttons are explicitly listed as post-MVP Stretch Feature #1 in `production_artifacts/spec.md`).
- **Recommended Action (Optional Post-MVP):** Add `flex-wrap flex-sm-nowrap` to `.todo-item` rows for extra-small viewports, and implement Stretch Feature #1 (Move Up / Move Down buttons calling `/lists/<id>/reorder/`) if touch/keyboard reordering is prioritized.

### [INFO-1] `|safe` Filter on Form Help Text in `accounts/signup.html`
- **Location:** `app_build/templates/accounts/signup.html` (lines 29, 42, 55)
- **Observation:** `form.username.help_text|safe`, `form.password1.help_text|safe`, and `form.password2.help_text|safe` render static Django `UserCreationForm` guidance HTML. No user input enters `help_text`, so there is no XSS vulnerability.
- **Recommendation:** Keep `|safe` restricted solely to static Django validator help text and never use it on user-supplied values.

### [INFO-2] WhiteNoise `UserWarning` During Test Runs Before `collectstatic`
- **Location:** Test output when `app_build/staticfiles/` does not exist yet
- **Observation:** `UserWarning: No directory at: .../app_build/staticfiles/` is emitted during `manage.py test`. Harmless; disappears once `collectstatic` runs during deployment.

### [INFO-3] CSRF Middleware Precedence on Unauthenticated Reorder Requests
- **Location:** `app_build/todos/views.py` (`list_reorder`)
- **Observation:** An unauthenticated `POST /lists/<pk>/reorder/` *without* a CSRF token receives `403 Forbidden` from `CsrfViewMiddleware`, whereas an unauthenticated request *with* a valid CSRF cookie/header (e.g., an expired browser session) receives `401 Unauthorized` JSON `{"error": "Authentication required."}`. This ordering is intentional and preserves strict CSRF protection.

---

## 4. Exact Verification Commands & Reproduction Steps

```bash
# 1. Verify clean migration state and system/admin checks
DJANGO_DEBUG=True .venv/bin/python app_build/manage.py makemigrations --check --dry-run
DJANGO_DEBUG=True .venv/bin/python app_build/manage.py check

# 2. Run full automated unit & integration test suite (19 tests: 7 accounts + 12 todos)
.venv/bin/python app_build/manage.py test accounts todos -v 2

# 3. Verify production deployment checks with HTTPS/HSTS env vars (0 warnings)
DJANGO_DEBUG=False \
DJANGO_SECRET_KEY="a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6q7r8s9t0u1v2w3x4y5z6A7B8C9D0" \
DJANGO_ALLOWED_HOSTS=example.pythonanywhere.com \
DJANGO_SECURE_SSL_REDIRECT=True \
DJANGO_SECURE_HSTS_SECONDS=31536000 \
DJANGO_SECURE_HSTS_PRELOAD=True \
.venv/bin/python app_build/manage.py check --deploy

# 4. Verify fail-closed startup when DJANGO_SECRET_KEY is missing in production
DJANGO_DEBUG=False .venv/bin/python -c \
  "import os, sys; sys.path.insert(0, 'app_build'); os.environ['DJANGO_SETTINGS_MODULE']='config.settings'; import django; django.setup()"
# Expected: django.core.exceptions.ImproperlyConfigured

# 5. Static scan for hardcoded auth.User, unscoped lookups, csrf_exempt, innerHTML, or secrets
grep -rnE "contrib\.auth\.models\.User|from django\.contrib\.auth\.models import User|get_object_or_404|csrf_exempt|innerHTML|outerHTML|mark_safe" \
  app_build/ --exclude-dir=__pycache__ --exclude-dir=migrations
```

### Observed Results (Post-`accounts` App Refactor & Fixes)
- `manage.py makemigrations --check --dry-run`: **No changes detected**.
- `git ls-files "*migrations*"`: tracks both `app_build/accounts/migrations/{__init__.py,0001_initial.py}` and `app_build/todos/migrations/{__init__.py,0001_initial.py}`.
- `manage.py check`: **System check identified no issues (0 silenced)**.
- Custom User wiring check: **`ACCOUNTS_WIRING_OK`** (`get_user_model()`, `SignUpForm`, `CustomUserAdmin`, `add_form`, and `form` all bound to `accounts.models.User`).
- `manage.py test accounts todos -v 2`: **Ran 19 tests — OK** (7 in `accounts.tests` covering custom user model config, `Username` label, session persistence, duplicate username rejection, authenticated signup redirect, invalid login, `POST`-only logout, and enforced CSRF on signup/logout; 12 in `todos.tests` covering auth gates + explicit `401` JSON reorder, cross-user & cross-list `404` IDOR isolation, explicit `POST` list-delete confirmation, SQL open-item counts, toggle preserving `position`, atomic reorder preserving `is_done`, bad/duplicate/cross-list reorder rejection, and enforced CSRF on reorder).
- `manage.py check --deploy` (with HTTPS/HSTS env vars): **System check identified no issues (0 silenced)**.
- Fail-closed `DJANGO_SECRET_KEY` check: raised `ImproperlyConfigured` as specified.

---

## 5. Rework Items for `django_builder`

**None required for release.** Zero Critical, High, or Medium findings remain after tracking `accounts/migrations/`, deduplicating `BootstrapFormMixin` in `config/forms.py`, syncing `spec.md`, and expanding `accounts/tests.py` to 7 tests (19 total). The codebase is cleared for release.
