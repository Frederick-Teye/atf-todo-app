# Design & Implementation Plan — Input Sanitization (`nh3`) & HTTP Delete Standards

**Role:** Product & Spec Architect (`spec_lead`)  
**Status:** Approved (proceeding with `app_build/` implementation)  
**Target Codebase Directory:** `app_build/`  
**Related Specs:** `production_artifacts/spec.md`, `production_artifacts/accounts_app_design.md`

---

## 1. Architectural Assessment & Standards Answers

### 1.1 Is `nh3==0.3.8` Enough for Sanitizing User Inputs?
**Short answer:** `nh3==0.3.8` (Rust-backed `ammonia`, the modern replacement for deprecated `bleach`) is an **excellent** HTML sanitization engine, **but no single sanitizer is enough on its own**—and using `nh3` naively on plain-text fields introduces a subtle **double-escaping bug** if not paired properly with Django's auto-escaping.

#### Why `nh3` Alone Is Not Enough (Defense-in-Depth Layers)
| Layer | Role in This App | Status / Action |
| --- | --- | --- |
| **1. Input Validation (Allowlists & Types)** | Enforce strict formats & bounds (`max_length`, Django `UnicodeUsernameValidator` allowlist, strict `int` checks on `ordered_ids`, reject blank strings) | Active; reject inputs that become empty after sanitization |
| **2. Input Normalization & HTML Sanitization (`nh3`)** | Strip raw HTML tags, `<script>`/`<style>` bodies, HTML comments, null bytes, and ASCII control characters from free-text fields (`TodoList.name`, `TodoItem.title`) | **Add via `config/sanitizers.py`** |
| **3. Context-Aware Output Encoding** | Primary XSS defense: Django template auto-escaping (`{{ ... }}`) + DOM `textContent` (never `innerHTML` or `|safe` on user data) | Active; preserve strictly |
| **4. Parameterized Queries** | Prevent SQL injection via Django ORM (zero raw SQL string interpolation) | Active |
| **5. Auth, CSRF & Anti-IDOR** | `@login_required` / `401` JSON, `CsrfViewMiddleware`, `owner=request.user` (`404` on mismatch) | Active |

#### Critical `nh3` Pitfalls to Avoid (Verified Against `nh3==0.3.8`)
1. **Do NOT use `nh3.clean_text()` for database storage:** `nh3.clean_text("Buy milk & eggs")` outputs `'Buy&#32;milk&#32;&amp;&#32;eggs'` (it encodes spaces as `&#32;`), which corrupts stored data.
2. **Do NOT store raw `nh3.clean(val, tags=set())` without handling HTML entities:** `nh3.clean("Buy milk & eggs", tags=set())` outputs `'Buy milk &amp; eggs'`. When Django templates auto-escape that value, users see literal `Buy milk &amp; eggs` (double-escaping).
3. **Handle entity-encoded HTML payloads (`&lt;script&gt;...`):** Running a bounded 2-pass `nh3.clean(..., tags=set(), strip_comments=True)` → `html.unescape()` loop strips both raw `<script>alert(1)</script>` and entity-obfuscated `&lt;script&gt;alert(1)&lt;/script&gt;`, while cleanly preserving legitimate plain text like `Buy milk & eggs` and `Keep budget < $500`.
4. **Never sanitize passwords or loosen username validation:**
   - **Passwords:** NEVER sanitize or modify passwords (they are hashed and never rendered; mutating them breaks logins and reduces entropy).
   - **Usernames:** Django's `UnicodeUsernameValidator` already enforces a strict character allowlist (`^[\w.@+-]+\Z`), rejecting `<`, `>`, `"`, `'`, spaces, and control characters before storage.

---

### 1.2 Should Delete Requests Use `POST` or HTTP `DELETE`?
**Short answer:** Keeping **`POST` for HTML `<form>` deletions is completely correct and standard**; adding **HTTP `DELETE` for JavaScript `fetch()` item deletion** gives us the best of both worlds (progressive enhancement + REST semantics) without breaking browsers or no-JS support.

#### Standards Breakdown
- **WHATWG HTML Living Standard:** Native `<form method="...">` supports **only `GET` and `POST`**. Writing `<form method="delete">` silently falls back to `GET` in browsers. That is why Django's own `DeleteView` uses `GET` (confirmation page) + `POST` (delete with CSRF).
- **RFC 9110 (HTTP Semantics) / `fetch()` API:** JavaScript `fetch()` supports `method: "DELETE"` with `X-CSRFToken`, which is the cleanest RESTful verb for AJAX deletions.
- **Recommended Standard for This Codebase:**
  1. **List Deletion (`/lists/<int:pk>/delete/`) — Keep `GET` + `POST` only:**
     - `GET` renders `list_confirm_delete.html` (never mutates).
     - `POST` executes deletion after explicit confirmation (via Bootstrap modal `<form method="post">` or the confirmation page form), with `{% csrf_token %}`.
     - Strictly preserves our approved `spec.md` requirement: *"require explicit POST confirmation before deleting a list"*.
  2. **Item Deletion (`/lists/<int:list_pk>/items/<int:item_pk>/delete/`) — Support `POST` + `DELETE` (Progressive Enhancement):**
     - **`POST`** (standard HTML `<form method="post">` with `{% csrf_token %}`): works even with JavaScript disabled; deletes item, flashes message, redirects (`302`) to `list_detail`.
     - **`DELETE`** (progressive-enhancement `fetch()` from `dnd.js` with `X-CSRFToken` + `Accept: application/json`): deletes item, returns HTTP `200` JSON `{"deleted_id": item_pk, "open_count": ..., "total_count": ...}`, allowing the UI to remove the `<li>` smoothly and update open/total counts without a full page reload.
     - **`GET` / other methods:** Return `405 Method Not Allowed`.
     - **Unauthenticated `DELETE` / JSON requests:** Return explicit HTTP `401` JSON `{"error": "Authentication required."}` (consistent with `/lists/<pk>/reorder/`).

---

## 2. Implementation Plan for `django_builder`

### 2.1 Create Shared Plain-Text Sanitizer (`app_build/config/sanitizers.py`)
Create `app_build/config/sanitizers.py` (alongside `config/forms.py` so `accounts` and `todos` remain decoupled):

```python
import html
import re
import unicodedata

import nh3

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_WHITESPACE_RE = re.compile(r"\s+")


def sanitize_plain_text(value: str) -> str:
    """Normalize and strip HTML/scripts/control characters from plain-text inputs.

    Preserves legitimate plain-text characters (e.g. '&', '<', '>') without
    HTML entity double-escaping; output encoding is enforced by Django templates.
    """
    text = unicodedata.normalize("NFC", value or "")
    text = _CONTROL_CHARS_RE.sub(" ", text)

    for _ in range(2):
        cleaned = nh3.clean(text, tags=set(), strip_comments=True)
        unescaped = html.unescape(cleaned)
        if unescaped == text:
            break
        text = unescaped

    return _WHITESPACE_RE.sub(" ", text).strip()
```

### 2.2 Wire Sanitization into `app_build/todos/forms.py`
Update `TodoListForm.clean_name()` and `TodoItemForm.clean_title()` to call `sanitize_plain_text(...)`:
- `TodoListForm.clean_name()`:
  ```python
  name = sanitize_plain_text(self.cleaned_data.get("name") or "")
  if not name:
      raise forms.ValidationError("Please enter a valid list name.")
  return name
  ```
- `TodoItemForm.clean_title()`:
  ```python
  title = sanitize_plain_text(self.cleaned_data.get("title") or "")
  if not title:
      raise forms.ValidationError("Please enter a valid task title.")
  return title
  ```
- Verify max-length enforcement: ensure `name` (`<= 120`) and `title` (`<= 255`) still respect model `max_length` constraints (Django validates `max_length` before `clean_<field>`, and `sanitize_plain_text` never lengthens strings).
- **Do NOT** call `sanitize_plain_text` on `LoginForm.password` or `SignUpForm.password1`/`password2`.

### 2.3 Upgrade `item_delete` to Support `POST` + `DELETE` (`app_build/todos/views.py`)
- Update `item_delete` decorator from `@login_required` + `@require_POST` to `@require_http_methods(["POST", "DELETE"])` with explicit auth handling:
  - If `not request.user.is_authenticated`:
    - If `request.method == "DELETE"` or `_wants_json(request)`: return `JsonResponse({"error": "Authentication required."}, status=401)`.
    - Otherwise: redirect to login (matching `@login_required` behavior, e.g., `redirect_to_login(request.get_full_path())`).
  - Fetch item strictly scoped by ownership:
    ```python
    item = get_object_or_404(
        TodoItem,
        pk=item_pk,
        todo_list_id=list_pk,
        todo_list__owner=request.user,
    )
    ```
    (When `request.method == "DELETE"` or `_wants_json(request)`, return `JsonResponse({"error": "Item not found."}, status=404)` on ownership/ID mismatch so JSON callers always get JSON rather than an HTML 404 page.)
  - Delete item, recompute `_list_counts(todo_list, request.user)` in SQL:
    - If `request.method == "DELETE"` or `_wants_json(request)`: return HTTP `200` `JsonResponse({"deleted_id": item_pk, "open_count": counts["open_count"], "total_count": counts["total_count"]})`.
    - Else (`POST` HTML form): flash `messages.success(...)` and redirect to `list_detail`.
- Keep `list_delete` strictly `GET` (confirm page) + `POST` (explicit confirmation form) — unchanged.

### 2.4 Progressive-Enhancement `DELETE` Fetch in `app_build/static/todos/dnd.js` & `list_detail.html`
- Add class `delete-item-form` to the item delete `<form method="post" action="{% url 'item_delete' ... %}">` in `app_build/templates/todos/list_detail.html` (keeping `method="post"` and `{% csrf_token %}` for no-JS fallback!).
- Add `initItemDeletes()` in `app_build/static/todos/dnd.js`:
  - Intercept `submit` on `.delete-item-form` (`event.preventDefault()`).
  - Disable the delete button while in flight.
  - Send `fetch(form.action, { method: "DELETE", credentials: "same-origin", headers: { "X-CSRFToken": getCsrfToken(), Accept: "application/json", "X-Requested-With": "XMLHttpRequest" } })`.
  - If `response.status === 401`: show session-expired alert (or redirect to login).
  - If `!response.ok` or network error: re-enable button and display visible `#reorder-alert` (`role="alert"`).
  - On HTTP `200` JSON:
    - Remove the deleted `<li class="todo-item">` from the DOM.
    - Sync `#open-count-badge` and `#total-count-text` via `updateCounts(data.open_count, data.total_count)`.
    - Announce `"Task deleted."` in `#reorder-status` (`aria-live="polite"`).
    - If `data.total_count === 0` (list is now empty), reload or render the empty-state cleanly so the UI stays consistent.

### 2.5 Keep `requirements.txt` Clean
- Keep `nh3==0.3.8` in `requirements.txt` (add a trailing newline).

---

## 3. Acceptance & Automated Test Matrix

`django_builder` must add tests in `app_build/todos/tests.py` covering every case below, and `qa_auditor` will verify them:

### A. Input Sanitization (`nh3` + Validation)
- [ ] Legitimate plain text with `&`, `<`, `>`, quotes (`"Buy milk & eggs"`, `"Budget < $500"`) is stored uncorrupted (no `&amp;` or `&lt;` stored in DB) and rendered cleanly without double-escaping.
- [ ] `<script>alert(1)</script>Buy milk` is sanitized to `"Buy milk"` on both `list_create`/`list_edit` and `item_create`/`item_edit`.
- [ ] `<b>Urgent</b> <img src=x onerror=alert(1)> call Bob` is sanitized to `"Urgent call Bob"`.
- [ ] Entity-encoded script payloads (`&lt;script&gt;alert(1)&lt;/script&gt;Hello`) are sanitized to `"Hello"`.
- [ ] HTML-only payloads (`<script>alert(1)</script>`, `<img src=x onerror=alert(1)>`) sanitize to empty and are rejected with HTTP `400` and inline validation errors (no empty list/item created).
- [ ] Control characters and null bytes (`"Line 1\x00\nLine 2"`) are normalized to `"Line 1 Line 2"`.

### B. HTTP `DELETE` vs `POST` Standards
- [ ] `DELETE /lists/<list_pk>/items/<item_pk>/delete/` deletes an owned item, enforces CSRF (`403` without `X-CSRFToken`, `200` with valid token), and returns `{"deleted_id": ..., "open_count": ..., "total_count": ...}`.
- [ ] Unauthenticated `DELETE /lists/<list_pk>/items/<item_pk>/delete/` returns explicit HTTP `401` JSON `{"error": "Authentication required."}`.
- [ ] Cross-user or cross-list `DELETE /lists/<list_pk>/items/<item_pk>/delete/` returns HTTP `404` JSON without deleting the item.
- [ ] `POST /lists/<list_pk>/items/<item_pk>/delete/` continues to work for standard HTML forms (redirects to `list_detail`), and `GET` returns `405`.
- [ ] `list_delete` (`/lists/<pk>/delete/`) remains `GET` (confirmation page, no delete) + `POST` (explicit confirmation delete) only; `DELETE` on `list_delete` returns `405`.

### C. Regression & Security Checks
- [ ] `manage.py check` and `manage.py check --deploy` pass with 0 issues.
- [ ] `manage.py test accounts todos -v 2` passes 100% of existing + new tests.
