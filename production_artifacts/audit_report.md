# Security & QA Audit Report — Django SQLite To-Do App

**Auditor:** Security & QA Auditor (`qa_auditor`)  
**Scope:** `app_build/` evaluated against `production_artifacts/spec.md` (commit `3663801`)  
**Date:** 2026-12-22  
**Overall Verdict:** **PASS — 0 Critical, 0 High, 0 Medium blockers** (cleared for `deploy-pythonanywhere` / `release_ops`)

---

## 1. Executive Summary

| Severity | Count | Release Blocker? |
| --- | --- | --- |
| **Critical** | 0 | No |
| **High** | 0 | No |
| **Medium** | 0 | No |
| **Low** | 2 | No (optional polish / hosting doc notes) |
| **Informational** | 3 | No |

All mandatory security, data-integrity, and functional controls specified in `production_artifacts/spec.md` were verified via static code inspection, Django `check --deploy`, fail-closed configuration testing, and the 15-test automated suite (`manage.py test todos -v 2`, 15/15 passing).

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
- Confirmed `signup.html` and `SignUpForm` clearly label the username input as `Username` (`<label for="id_username" class="form-label">Username</label>`).

### 2.7 Responsiveness & Accessibility — PASS (with minor polish notes)
- Bootstrap 5.3.3 CDN CSS & JS bundle loaded with SRI integrity attributes; responsive `navbar-expand-md` with `aria-label="Toggle navigation"` and `container` layout.
- Forms use explicit `<label for="...">` bindings (using `visually-hidden` where compact inline forms omit visible labels) and Bootstrap `is-invalid` + `invalid-feedback` error rendering.
- Icon/action buttons include descriptive `aria-label` values (e.g., `Mark '<title>' as complete/incomplete`, `Edit '<title>'`, `Delete '<title>'`), completion buttons expose `aria-pressed`, alerts use `role="alert"`, and reorder announcements use `aria-live="polite"`.
- Bootstrap modals define `aria-labelledby` and `aria-hidden="true"`.

---

## 3. Detailed Findings (Non-Blocking)

### [LOW-1] `check --deploy` HTTPS Warnings (`security.W004`, `security.W008`)
- **Location:** `app_build/config/settings.py`
- **Observation:** Running `manage.py check --deploy` with `DJANGO_DEBUG=False` reports:
  - `security.W004`: `SECURE_HSTS_SECONDS` is not set.
  - `security.W008`: `SECURE_SSL_REDIRECT` is not set to `True`.
- **Risk & Rationale:** Low. On PythonAnywhere, HTTPS enforcement is typically enabled via the platform's **Force HTTPS** toggle on the Web tab (avoiding local/reverse-proxy redirect loops when testing `DJANGO_DEBUG=False` over HTTP).
- **Recommended Action (`release_ops`):** Document enabling **Force HTTPS** in PythonAnywhere deployment instructions (and optionally support `DJANGO_SECURE_SSL_REDIRECT` / `DJANGO_SECURE_HSTS_SECONDS` env vars if desired).

### [LOW-2] Narrow-Mobile Row Density & Touch Drag-and-Drop Ergonomics
- **Location:** `app_build/templates/todos/list_detail.html` (lines 77–139), `app_build/static/todos/dnd.js`
- **Observation:**
  1. Each task row uses a single horizontal flex line (`d-flex align-items-center justify-content-between gap-2`) with non-shrinking `Edit` and `Delete` buttons on the right. Although `min-w-0` and `text-break` prevent horizontal overflow, very long task titles on `320px–375px` mobile screens wrap into narrow columns next to the action buttons.
  2. Native HTML5 Drag-and-Drop (`draggable="true"`) is not uniformly supported on mobile touch browsers (iOS Safari / Android Chrome).
- **Risk & Rationale:** Low / UX enhancement. Matches the approved MVP scope (keyboard/touch Move Up & Down buttons are explicitly listed as post-MVP Stretch Feature #1 in `production_artifacts/spec.md`).
- **Recommended Action (Optional Post-MVP):** Add `flex-wrap flex-sm-nowrap` to `.todo-item` rows for extra-small viewports, and implement Stretch Feature #1 (Move Up / Move Down buttons calling `/lists/<id>/reorder/`) if touch/keyboard reordering is prioritized.

### [INFO-1] `|safe` Filter on Form Help Text in `signup.html`
- **Location:** `app_build/templates/registration/signup.html` (lines 29, 42, 55)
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
# 1. Run full automated unit & integration test suite (15 tests)
.venv/bin/python app_build/manage.py test todos -v 2

# 2. Verify production deployment checks (with DEBUG=False)
DJANGO_DEBUG=False \
DJANGO_SECRET_KEY=audit-check-secret-key-0123456789abcdef0123456789abcdef \
DJANGO_ALLOWED_HOSTS=example.pythonanywhere.com \
.venv/bin/python app_build/manage.py check --deploy

# 3. Verify fail-closed startup when DJANGO_SECRET_KEY is missing in production
DJANGO_DEBUG=False .venv/bin/python -c \
  "import os, sys; sys.path.insert(0, 'app_build'); os.environ['DJANGO_SETTINGS_MODULE']='config.settings'; import django; django.setup()"
# Expected: django.core.exceptions.ImproperlyConfigured

# 4. Static scan for unscoped lookups, csrf_exempt, innerHTML, or hardcoded secrets
grep -rnE "get_object_or_404|csrf_exempt|SECRET_KEY|DEBUG|innerHTML|outerHTML|mark_safe" \
  app_build/ --exclude-dir=__pycache__ --exclude-dir=migrations
```

### Observed Results
- `manage.py test todos -v 2`: **Ran 15 tests — OK** (auth redirects, explicit `401` JSON on unauthenticated reorder, `Username` signup label, session persistence, `POST`-only logout, cross-user & cross-list `404` IDOR isolation, blank-input rejection, explicit `POST` list-delete confirmation, SQL open-item counts, toggle preserving `position`, atomic reorder preserving `is_done`, bad/duplicate/cross-list reorder rejection, and enforced CSRF verification).
- `manage.py check --deploy`: **0 errors**, 2 expected HTTPS proxy advisories (`W004`, `W008`).
- Fail-closed `DJANGO_SECRET_KEY` check: raised `ImproperlyConfigured` as specified.

---

## 5. Rework Items for `django_builder`

**None required for release.** Zero Critical, High, or Medium findings were identified. The codebase is approved to advance to `deploy-pythonanywhere` (`release_ops`).
