# Product & Technical Specification — Django SQLite To-Do App

**Role:** Product & Spec Architect (`spec_lead`)  
**Status:** Approved (ready for `app_build/` implementation)  
**Approved Implementation Notes:**
1. Return explicit HTTP `401` JSON (`{"error": "Authentication required."}`) for **all** unauthenticated requests to `/lists/<id>/reorder/`.
2. Label the signup username field clearly as **Username**.
**Target Codebase Directory:** `app_build/`  
**Target Hosting:** Local development & PythonAnywhere (WSGI + SQLite + WhiteNoise)

---

## 1. Overview & Architecture

A multi-user, server-rendered To-Do web application built with **Django 5.x** (`Django>=5.1,<6.0`), **SQLite**, **Bootstrap 5.3** (CDN), and **vanilla JavaScript** (HTML5 Drag-and-Drop + `fetch()` with CSRF).

### Architectural Principles
1. **Strict Multi-Tenant Isolation (Anti-IDOR):** Every database query for lists or items is scoped by `owner=request.user` (or `todo_list__owner=request.user`). Ownership mismatches return HTTP `404` so resource existence is never leaked.
2. **Strict Separation of Priority (`position`) vs. Completion (`is_done`):**
   - Drag-and-drop priority reordering updates **only** `TodoItem.position` via `POST /lists/<id>/reorder/`. It **never** reads, toggles, or auto-completes `is_done`.
   - Completion status (`is_done`) is mutated **only** by an explicit user action on the item's completion checkbox/button via `POST /lists/<list_id>/items/<item_id>/toggle/`.
3. **Explicit `POST` Confirmation for Destructive List Deletion:** Deleting a list is never triggered via `GET` or bare links. It requires an explicit confirmation step backed by a real CSRF-protected `POST` form (rendered both inside a Bootstrap 5.3 confirmation modal and on a dedicated `/lists/<id>/delete/` confirmation page).
4. **Environment-Driven Configuration:** Secrets, debug mode, hosts, CSRF origins, and SQLite database path are loaded from environment variables via `python-dotenv`, with fail-safe production defaults (`DJANGO_DEBUG=False`).
5. **No Build-Tool Overhead:** Django Templates + Bootstrap 5.3 CDN + WhiteNoise for lightweight local static assets (`app.css`, `dnd.js`).

### Repository & Directory Layout
```text
atf-todo-app/
├── .env.example                    # Tracked template for environment variables
├── .gitignore                      # Ignores .env, *.sqlite3, staticfiles/, .venv/, .agents
├── requirements.txt                # Django>=5.1,<6.0, whitenoise, python-dotenv
├── README.md                       # Finalized by release_ops
├── production_artifacts/
│   ├── spec.md                     # This specification (spec_lead)
│   ├── accounts_app_design.md      # Dedicated accounts app refactor design (spec_lead)
│   └── audit_report.md             # Security & QA audit report (qa_auditor)
└── app_build/                      # All runnable Django code (django_builder)
    ├── manage.py
    ├── config/                     # Django project settings, shared form mixin, urls, wsgi
    │   ├── settings.py
    │   ├── forms.py
    │   ├── urls.py
    │   └── wsgi.py
    ├── accounts/                   # Identity & authentication app (AUTH_USER_MODEL = "accounts.User")
    │   ├── models.py
    │   ├── forms.py
    │   ├── views.py
    │   ├── urls.py
    │   ├── admin.py
    │   ├── tests.py
    │   └── migrations/
    ├── todos/                      # Core to-do domain application
    │   ├── models.py
    │   ├── forms.py
    │   ├── views.py
    │   ├── urls.py
    │   ├── admin.py
    │   ├── tests.py
    │   └── migrations/
    ├── templates/
    │   ├── base.html
    │   ├── accounts/
    │   │   ├── login.html
    │   │   └── signup.html
    │   └── todos/
    │       ├── list_index.html
    │       ├── list_detail.html
    │       ├── list_confirm_delete.html
    │       ├── list_form.html
    │       └── item_form.html
    └── static/
        └── todos/
            ├── app.css
            └── dnd.js
```

---

## 2. Authentication & Session Flow

Uses `accounts.User(AbstractUser)` (`AUTH_USER_MODEL = "accounts.User"`) with standard `django.contrib.auth` (`LoginView`, `LogoutView`, `UserCreationForm`, `@login_required`).

| Capability | Behavior & Rules |
| --- | --- |
| **Sign Up** (`GET/POST /accounts/signup/`) | Uses a Bootstrap-styled `UserCreationForm` with the username field explicitly labeled **Username**. Validates unique username and Django password validators. On success, creates the user, logs them into a persistent session (`login(request, user)`), shows a welcome flash message, and redirects to `list_index` (`/`). Authenticated users visiting signup are redirected to `/`. |
| **Log In** (`GET/POST /accounts/login/`) | Uses `LoginView` with `redirect_authenticated_user=True`, `LOGIN_URL = "login"`, `LOGIN_REDIRECT_URL = "list_index"`. Invalid credentials display a clear, non-enumerating Bootstrap alert ("Please enter a correct username and password..."). Preserves `?next=` redirect (validated by Django against open redirects). |
| **Log Out** (`POST /accounts/logout/`) | Uses `LogoutView` with `LOGOUT_REDIRECT_URL = "login"`. Triggered strictly via a navbar `<form method="post">` containing `{% csrf_token %}` (no `GET` logout link). Displays a logged-out confirmation notice on the login page. |
| **Session Persistence** | Standard Django database-backed sessions (`django.contrib.sessions.backends.db` in SQLite). Sessions persist across browser reloads until explicit logout or expiry (`SESSION_COOKIE_AGE` default 2 weeks). `SESSION_COOKIE_HTTPONLY = True`. |
| **Unauthenticated Access** | All list and item HTML routes are decorated with `@login_required` and redirect unauthenticated users to `/accounts/login/?next=<path>`. The JSON reorder endpoint (`/lists/<id>/reorder/`) MUST unconditionally return explicit HTTP `401` JSON `{"error": "Authentication required."}` for any unauthenticated request so clients always receive structured JSON rather than an HTML login redirect. |
| **Clear Error Messages** | Form validation errors render inline beside inputs (`is-invalid` + `invalid-feedback`) and non-field errors render in a Bootstrap `alert-danger` banner. Action feedback uses Django `messages` mapped to Bootstrap contextual alerts (`success`, `warning`, `danger`, `info`). |

---

## 3. Database Schema & Models

Custom `User(AbstractUser)` lives in `app_build/accounts/models.py` (`AUTH_USER_MODEL = "accounts.User"`), and to-do domain models live in `app_build/todos/models.py`, backed by SQLite (`SQLITE_PATH` env var, falling back to `BASE_DIR / "db.sqlite3"`).

### 3.1 `TodoList`
| Field | Type & Constraints | Notes |
| --- | --- | --- |
| `id` | `BigAutoField` (PK) | Auto-generated primary key |
| `owner` | `ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="todo_lists")` | Required; every query filters by `owner=request.user` |
| `name` | `CharField(max_length=120)` | Required; stripped of leading/trailing whitespace, non-blank |
| `created_at` | `DateTimeField(auto_now_add=True)` | Creation timestamp |

- **`Meta`**:
  - `ordering = ["created_at", "id"]`
  - `indexes = [models.Index(fields=["owner", "created_at"])]`
- **`__str__`**: returns `self.name`.

### 3.2 `TodoItem`
| Field | Type & Constraints | Notes |
| --- | --- | --- |
| `id` | `BigAutoField` (PK) | Auto-generated primary key |
| `todo_list` | `ForeignKey(TodoList, on_delete=models.CASCADE, related_name="items")` | Required; cascades on list deletion |
| `title` | `CharField(max_length=255)` | Required; stripped of leading/trailing whitespace, non-blank |
| `is_done` | `BooleanField(default=False)` | Completion state; strictly independent of `position` |
| `position` | `PositiveIntegerField(default=0, db_index=True)` | 0-based priority order (`0` = highest priority) |
| `created_at` | `DateTimeField(auto_now_add=True)` | Creation timestamp |

- **`Meta`**:
  - `ordering = ["position", "id"]` *(required deterministic ordering)*
  - `indexes = [models.Index(fields=["todo_list", "position"]), models.Index(fields=["todo_list", "is_done"])]`
- **`__str__`**: returns `self.title`.
- **New Item Positioning Rule:** When creating an item in a list, compute `next_pos = (todo_list.items.aggregate(max_pos=Max("position"))["max_pos"] or -1) + 1` (handling empty lists so the first item gets `position = 0`) inside `transaction.atomic()`.

### 3.3 Open-Item Count Calculation
Open-item counts MUST be computed in SQL using Django's `Count` annotation rather than Python loops:

```python
from django.db.models import Count, Q

lists = TodoList.objects.filter(owner=request.user).annotate(
    open_count=Count("items", filter=Q(items__is_done=False)),
    total_count=Count("items"),
)
```

- Every list card/row displays its `open_count` badge (e.g., `3 open` / `0 open`) alongside total item count if helpful.
- The list detail header displays `open_count` and updates immediately from server responses after item completion toggles, additions, or deletions.

---

## 4. Security & Anti-IDOR Rules

1. **Mandatory Ownership Scoping:**
   - **Lists:** ALWAYS fetch via `get_object_or_404(TodoList, pk=pk, owner=request.user)` or `TodoList.objects.filter(owner=request.user)`.
   - **Items:** ALWAYS fetch via `get_object_or_404(TodoItem, pk=item_pk, todo_list_id=list_pk, todo_list__owner=request.user)`.
   - **Forbidden Pattern:** Raw `get_object_or_404(TodoList, pk=pk)` or `get_object_or_404(TodoItem, pk=pk)` without `owner=request.user` is strictly disallowed anywhere in views.
   - **404 on Mismatch:** Attempting to view, edit, delete, toggle, or reorder another user's list or item MUST return HTTP `404` (never `403`, never silently succeeding).
2. **CSRF & HTTP Method Safety:**
   - Every state-changing action (sign up, login, logout, create/rename/delete list, create/edit/toggle/delete item, reorder items) MUST use `POST` (`@require_POST` where `GET` is not needed) and validate Django CSRF tokens (`{% csrf_token %}` for forms, `X-CSRFToken` header for `fetch()`).
   - No state-changing `GET` endpoints or bare `<a href=".../delete/">` links that execute deletions.
3. **Server-Side Input Validation:**
   - Strip whitespace on `TodoList.name` and `TodoItem.title`; reject whitespace-only inputs with clear form error messages.
   - Rely on Django template auto-escaping for all user-supplied strings (`name`, `title`, `username`) to prevent XSS.
   - Never trust client-supplied `owner`, `is_done` (in reorder), or cross-list item IDs.
4. **Production Security Defaults (`settings.py`):**
   - `SECRET_KEY` loaded from `DJANGO_SECRET_KEY` (raise `ImproperlyConfigured` if missing when `DEBUG=False`; dev fallback only when `DEBUG=True`).
   - `DEBUG` parsed from `DJANGO_DEBUG`, defaulting strictly to `False`.
   - `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` parsed from environment variables.
   - When `DEBUG=False`: `SESSION_COOKIE_SECURE = True`, `CSRF_COOKIE_SECURE = True`, `SECURE_CONTENT_TYPE_NOSNIFF = True`, `X_FRAME_OPTIONS = "DENY"`.

---

## 5. URL & View Map

| URL Pattern | Name | Methods | Auth & Ownership Scope | Behavior & Response |
| --- | --- | --- | --- | --- |
| `/accounts/signup/` | `signup` | `GET`, `POST` | Public (redirects authed users to `/`) | Renders signup form; `POST` creates user, logs in, redirects to `/`. |
| `/accounts/login/` | `login` | `GET`, `POST` | Public (`redirect_authenticated_user=True`) | Django `LoginView` with Bootstrap template. |
| `/accounts/logout/` | `logout` | `POST` | Authenticated | Django `LogoutView`; redirects to `/accounts/login/`. |
| `/` | `list_index` | `GET` | `@login_required`; `owner=request.user` | Dashboard showing all user lists with SQL `open_count` & `total_count`, quick "Create List" form, and per-list Delete modal trigger. |
| `/lists/create/` | `list_create` | `POST` | `@login_required`; sets `owner=request.user` | Creates `TodoList`, flashes success message, redirects to `list_detail`. On validation error, re-renders `list_index` with inline errors (`400` or form errors). |
| `/lists/<int:pk>/` | `list_detail` | `GET` | `@login_required`; `owner=request.user` (`404` on mismatch) | Displays list header, `open_count` badge, inline add-item form, drag-and-drop ordered items (`["position", "id"]`), rename/delete list controls, and Delete List Bootstrap modal. |
| `/lists/<int:pk>/edit/` | `list_edit` | `GET`, `POST` | `@login_required`; `owner=request.user` (`404` on mismatch) | `GET` renders rename form; `POST` updates `TodoList.name` and redirects to `list_detail`. |
| `/lists/<int:pk>/delete/` | `list_delete` | `GET`, `POST` | `@login_required`; `owner=request.user` (`404` on mismatch) | **Explicit confirmation route:** `GET` renders `list_confirm_delete.html` showing list name, item count warning, Cancel link, and real `POST` form with `{% csrf_token %}`. `POST` deletes the list (cascading items), flashes confirmation, and redirects to `list_index`. |
| `/lists/<int:list_pk>/items/create/` | `item_create` | `POST` | `@login_required`; list `owner=request.user` (`404` on mismatch) | Creates `TodoItem` with `is_done=False` and next sequential `position`; redirects to `list_detail`. |
| `/lists/<int:list_pk>/items/<int:item_pk>/toggle/` | `item_toggle` | `POST` | `@login_required`; item `todo_list_id=list_pk, todo_list__owner=request.user` (`404` on mismatch) | Flips **only** `item.is_done = not item.is_done` and saves with `update_fields=["is_done"]` (never mutates `position`). Returns JSON `{"id": item.id, "is_done": item.is_done, "open_count": ..., "total_count": ...}` for `fetch()` JSON requests, or redirects to `list_detail` for standard form `POST`. |
| `/lists/<int:list_pk>/items/<int:item_pk>/edit/` | `item_edit` | `GET`, `POST` | `@login_required`; item `todo_list_id=list_pk, todo_list__owner=request.user` (`404` on mismatch) | `GET` renders edit form; `POST` updates **only** `item.title` (`update_fields=["title"]`) and redirects to `list_detail`. |
| `/lists/<int:list_pk>/items/<int:item_pk>/delete/` | `item_delete` | `POST` | `@login_required`; item `todo_list_id=list_pk, todo_list__owner=request.user` (`404` on mismatch) | Deletes item inside list; redirects to `list_detail` (or returns JSON with updated `open_count`/`total_count` if requested via JSON `fetch()`). |
| `/lists/<int:pk>/reorder/` | `list_reorder` | `POST` | Unconditional `401` JSON if unauthenticated; list `owner=request.user` (`404` on mismatch) | JSON endpoint accepting `{"ordered_ids": [int, ...]}` with `X-CSRFToken`. Persists `position` only inside `transaction.atomic()`. See Section 6. |

---

## 6. Drag-and-Drop Priority Reordering Specification

### 6.1 Core Invariant: `position` vs. `is_done` Separation
- Dragging and dropping an item changes **only** its priority (`position`).
- Dragging MUST **never** check, uncheck, or auto-complete an item (`is_done`).
- Both open (`is_done=False`) and completed (`is_done=True`) items remain in the list's single deterministic `["position", "id"]` ordering; reordering them preserves every item's existing `is_done` value untouched.
- Toggling `is_done` MUST **never** alter `position` (items stay in their priority slot when checked/unchecked, with visual styling such as strikethrough + muted text indicating completion).

### 6.2 Backend Contract (`POST /lists/<int:pk>/reorder/`)
1. **Authentication & Ownership:**
   - Unauthenticated request → HTTP `401` `{"error": "Authentication required."}`.
   - Non-existent list or list owned by another user → HTTP `404` `{"error": "List not found."}`.
2. **CSRF:** Standard Django `CsrfViewMiddleware` validates `X-CSRFToken` header (never `@csrf_exempt`).
3. **Payload Validation:**
   - Parse JSON body; invalid JSON or non-dict → HTTP `400` `{"error": "Invalid JSON payload."}`.
   - `ordered_ids` must be a JSON list of integers (reject booleans, strings, nulls, floats) → HTTP `400`.
   - Fetch existing items for the list: `existing_items = list(TodoItem.objects.filter(todo_list=todo_list).only("id", "position"))`.
   - Reject duplicates (`len(ordered_ids) != len(set(ordered_ids))`) → HTTP `400` `{"error": "Duplicate item IDs are not allowed."}`.
   - Verify exact set membership: `set(ordered_ids) == {item.id for item in existing_items}` → if any ID is missing, unknown, or belongs to a different list/user, reject with HTTP `400` `{"error": "Item IDs must match all items in this list exactly."}`.
4. **Atomic Persistence:**
   - Inside `with transaction.atomic():`, map each item by ID, assign `item.position = index` (`0, 1, ..., N-1`) following `ordered_ids`, and persist with `TodoItem.objects.bulk_update(items_to_update, ["position"])`.
   - Because `update_fields` is strictly `["position"]`, the SQL `UPDATE` statement cannot modify `is_done` or `title`.
5. **Response:**
   - HTTP `200` JSON:
     ```json
     {
       "status": "ok",
       "ordered_ids": [12, 5, 8],
       "open_count": 2,
       "total_count": 3
     }
     ```

### 6.3 Frontend Behavior (`static/todos/dnd.js`)
- Uses vanilla HTML5 Drag-and-Drop events (`dragstart`, `dragover`, `dragleave`, `drop`, `dragend`) on list items (`<li class="todo-item" draggable="true" data-item-id="{{ item.id }}">`).
- Provides a visible drag handle icon with cursor feedback (`grab` / `grabbing`) and a clear drop-target indicator class (e.g., border highlight).
- **Safe Interaction Target:** Clicking checkboxes, labels, edit links, or delete buttons must not accidentally initiate a drag or swallow clicks.
- **Optimistic Reorder + Rollback:**
  1. On `dragstart`, capture the exact pre-drag DOM child order (`previousOrder`).
  2. On `drop`, apply the new DOM order if it actually changed; if unchanged, skip the network call.
  3. Read CSRF token from the page's CSRF cookie (`csrftoken`) or `<meta name="csrf-token">` / hidden form input.
  4. Send `fetch(reorderUrl, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": token, "Accept": "application/json" }, body: JSON.stringify({ ordered_ids }) })`.
  5. If `!response.ok` or a network error occurs: **restore the DOM to `previousOrder`** and display a visible, accessible error banner (`role="alert"`) explaining that reordering failed and the previous order was restored.
  6. On success, sync the open-item count badge from the JSON response and announce the updated order to an `aria-live="polite"` status element.
- **No Auto-Completion:** Drag handlers must never inspect, click, or mutate any completion checkbox.

---

## 7. Explicit List Deletion Confirmation Flow

To prevent accidental deletion of a list and all its items:
1. **UI Trigger (Bootstrap 5.3 Modal):**
   - Clicking "Delete" on a list (on `list_index` or `list_detail`) opens a Bootstrap 5.3 modal displaying the list's name and item count warning (e.g., *"Delete 'Work' and its 4 items? This cannot be undone."*).
   - The modal contains a "Cancel" button (`data-bs-dismiss="modal"`) and a real `<form method="post" action="/lists/<id>/delete/">` with `{% csrf_token %}` and a red "Confirm Delete" submit button (`btn-danger`).
2. **Server-Side Confirmation Route (Progressive Enhancement / No-JS Fallback):**
   - `GET /lists/<int:pk>/delete/` renders `list_confirm_delete.html` with the same warning, Cancel button, and real CSRF-protected `POST` form targeting `/lists/<int:pk>/delete/`.
   - `POST /lists/<int:pk>/delete/` verifies `owner=request.user` (404 otherwise), deletes the list, adds a Bootstrap flash message, and redirects to `list_index`.
3. **Prohibited Patterns:** No `GET`-based deletion, no bare delete links that mutate state, and no `window.confirm()`-only bypass without a real `POST` form + CSRF token.

---

## 8. UI, Responsiveness & Accessibility Requirements

- **Bootstrap 5.3 CDN:** Included in `templates/base.html` (CSS + JS bundle) for clean forms, cards, navbar, badges, alerts, and modals.
- **Responsive Layout:** Usable on both mobile (`375px` viewport) and desktop (`1280px+` viewport) without horizontal overflow. Navbar collapses cleanly on mobile; action buttons wrap cleanly on narrow screens.
- **Accessibility (a11y):**
  - Every form input has an explicit `<label for="...">` or `aria-label`.
  - Completion toggles expose clear accessible labels (e.g., `aria-label="Mark 'Buy milk' as complete"` / `"incomplete"`).
  - Icon-only buttons (edit, delete, drag handle) include `aria-label` and `visually-hidden` text where appropriate.
  - Confirmation modal uses proper `aria-labelledby`, `aria-hidden="true"`, and Bootstrap focus trapping.
  - Status/error feedback uses `role="alert"` / `aria-live="polite"`.
  - Contrast meets WCAG AA defaults (Bootstrap 5.3 standard palette; completed items remain legible with `text-decoration-line-through text-body-secondary`).

---

## 9. Scope: Required vs. Stretch Features

> **Delivery Rule:** All **Required (MVP)** features MUST be implemented, tested, and verified with zero Critical/High audit findings before any **Stretch** features are attempted.

### 9.1 Required Features (Must Ship)
1. **Authentication & Sessions**
   - Sign up, log in, `POST`-only log out, persistent sessions, redirect unauthenticated users to login, clear inline and flash error messages.
2. **Multi-User Ownership Isolation (Anti-IDOR)**
   - Strict `owner=request.user` / `todo_list__owner=request.user` scoping across all list and item endpoints, returning `404` on ownership mismatch.
3. **List Management**
   - Dashboard listing all user lists with SQL `Count`-annotated open-item counts (`is_done=False`).
   - Create list, view list detail, rename list.
   - Delete list requiring explicit `POST` confirmation (Bootstrap modal + dedicated `GET`/`POST` confirm route).
4. **Item Management**
   - Create item (appended at bottom of priority order, `is_done=False`), edit item title, delete item (`POST` + CSRF).
   - Explicit completion toggle (`POST` + CSRF) mutating only `is_done`, updating open-item counts from server response, without altering `position`.
5. **Drag-and-Drop Priority Reordering**
   - Vanilla HTML5 drag-and-drop + `fetch()` `POST /lists/<id>/reorder/` with CSRF header.
   - Strict validation (ownership, no duplicates, exact ID set membership) and atomic `bulk_update(["position"])` inside `transaction.atomic()`.
   - Strictly separate from `is_done` (never toggles completion on drag).
   - Client-side DOM rollback + visible error banner on failed requests; persists across full page reloads.
6. **UI & Deployment Readiness**
   - Clean Bootstrap 5.3 responsive layout (mobile & desktop) with accessible labels.
   - Environment-driven settings (`DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `SQLITE_PATH`), WhiteNoise static serving, and PythonAnywhere deployment docs + test-account seed instructions.

### 9.2 Stretch Features (Optional — Strictly Post-MVP)
1. **Keyboard-Accessible Priority Move Controls** — Explicit "Move Up" / "Move Down" buttons calling the same `/lists/<id>/reorder/` contract for touch/keyboard-only users.
2. **Filter View Tabs** — Client- or query-param filter for All / Open / Completed items (while disabling drag-and-drop when filtered so partial ID lists are never submitted).
3. **Light/Dark Theme Toggle** — Bootstrap 5.3 `data-bs-theme` toggle persisted in `localStorage`.
4. **Due Dates or Priority Labels** — Optional metadata fields on `TodoItem` (not required for MVP schema).
5. **Inline Quick-Edit for Item Titles** — Editing item title directly in the list row without leaving `list_detail`.
6. **Bulk "Clear Completed" Action** — Explicit `POST` confirmation button to remove completed items in a list.

---

## 10. Acceptance Checklist & Automated Test Matrix

`django_builder` should cover these cases in `app_build/accounts/tests.py` and `app_build/todos/tests.py`, and `qa_auditor` will verify all of them before sign-off.

### A. Authentication & Sessions
- [ ] Unauthenticated `GET /` and `GET /lists/<id>/` redirect (`302`) to `/accounts/login/?next=...`.
- [ ] Unauthenticated `POST /lists/<id>/reorder/` returns explicit HTTP `401` JSON (does not redirect or mutate data).
- [ ] New user can sign up, is logged in, and session persists across subsequent requests.
- [ ] Invalid login displays clear error message without leaking account existence.
- [ ] Logout requires `POST` with CSRF token and invalidates the session.

### B. Anti-IDOR / Multi-Tenant Isolation
- [ ] User B receives `404` when requesting `GET /lists/<user_a_list_id>/`.
- [ ] User B receives `404` when posting to edit, delete, add item, toggle item, edit item, delete item, or reorder on User A's list/items.
- [ ] User A's dashboard (`GET /`) displays only User A's lists and never User B's lists.

### C. Lists & Explicit `POST` Delete Confirmation
- [ ] User can create and rename a list; blank/whitespace names are rejected with clear errors.
- [ ] `GET /lists/<id>/delete/` renders a confirmation page and does **not** delete the list.
- [ ] `POST /lists/<id>/delete/` deletes the list and cascades its items, then redirects to `/`.
- [ ] Dashboard and list detail delete buttons open a Bootstrap confirmation modal backed by a real `POST` form with `{% csrf_token %}`.

### D. Items & Open-Item Counts
- [ ] New items default to `is_done=False` and receive sequential `position` values at the end of the list.
- [ ] Open-item count badge is computed via SQL `Count(..., filter=Q(items__is_done=False))` and matches actual open items on dashboard and list detail.
- [ ] Toggling `is_done` via `POST` flips `is_done`, updates the returned `open_count`, and leaves `position` completely unchanged.
- [ ] Deleting an item requires `POST` + CSRF and decrements counts accurately.

### E. Drag-and-Drop Reordering (`position` vs. `is_done` Separation)
- [ ] `POST /lists/<id>/reorder/` with valid `{"ordered_ids": [...]}` persists new `position` values (`0..N-1`) inside `transaction.atomic()`, surviving a fresh `GET /lists/<id>/` reload.
- [ ] Reordering a list containing both open (`is_done=False`) and completed (`is_done=True`) items leaves every item's `is_done` flag strictly unchanged.
- [ ] Reorder rejects duplicate IDs (`400`), missing IDs (`400`), non-integer IDs (`400`), and IDs belonging to another list or another user (`400`), leaving existing positions untouched.
- [ ] Missing or invalid CSRF token on reorder returns `403`.
- [ ] On simulated failed `fetch()` response (`400`/`500`/network error), `dnd.js` rolls the DOM back to pre-drag order and shows a visible error alert.

### F. Security, Responsiveness & Deployment Readiness
- [ ] No hardcoded production `SECRET_KEY` or `DEBUG=True` default in `settings.py`.
- [ ] `.env`, `*.sqlite3`, and `staticfiles/` are excluded from Git.
- [ ] Pages render cleanly at mobile (`375px`) and desktop (`1280px`) viewports with proper form labels and ARIA attributes.
