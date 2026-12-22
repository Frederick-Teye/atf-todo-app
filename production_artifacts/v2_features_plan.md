# Product & Engineering Plan (v2 Features) — PulseNote To-Do App

**Role:** Product & Spec Architect (`spec_lead`)  
**Status:** Approved (implementing in 5 phases)  
**Target Codebase Directory:** `app_build/`  
**Related Specs:** `production_artifacts/spec.md`, `production_artifacts/accounts_app_design.md`, `production_artifacts/sanitization_and_http_standards.md`, `production_artifacts/mobile_reorder_design.md`

---

## 1. Goals & Preserved Core Invariants

This plan adds five major features to the existing Django + SQLite + Bootstrap 5.3 codebase (`accounts/` + `todos/` + `config/`):
1. **Due dates on items**, with overdue items highlighted
2. **Filter a list by All / Open / Done** + **"Clear completed"** button
3. **Share a list with another user** (with strict permission & anti-IDOR controls)
4. **Full keyboard accessibility & screen-reader labels** (without visual up/down button clutter)
5. **Dark mode** (Bootstrap 5.3 `data-bs-theme` with system preference & zero flash)

### Existing Invariants That MUST Remain Unbroken
- **Strict `position` vs. `is_done` separation:** Reordering mutates only `position` via `POST /lists/<pk>/reorder/` inside `transaction.atomic()`; toggling completion mutates only `is_done` (never `position`).
- **Explicit `POST` confirmation for destructive actions:** Deleting a list and bulk "Clear completed" both require explicit CSRF-protected `POST` confirmation modals.
- **Anti-IDOR isolation:** Unrelated users receive `404` on every list/item/share endpoint (existence is never leaked).
- **Plain-text sanitization (`nh3`) & output encoding:** All free-text inputs continue passing through `config.sanitizers.sanitize_plain_text` and Django auto-escaping (zero `innerHTML`).
- **Clean app boundaries:** `accounts/` stays independent of `todos/`; `todos/` references users only via `settings.AUTH_USER_MODEL` and `get_user_model()`.
- **No unwanted up/down buttons:** Keyboard reordering uses native keyboard interaction on focused rows (no visual up/down buttons added back).

---

## 2. Feature Designs

### Feature 1 — Due Dates & Overdue Highlighting

#### Data Model (`app_build/todos/models.py`)
- Add optional `due_date` to `TodoItem`:
  ```python
  due_date = models.DateField(null=True, blank=True, db_index=True)
  ```
- Add composite index `models.Index(fields=["todo_list", "due_date"])` in `TodoItem.Meta.indexes`.
- Add read-only helper properties on `TodoItem` using `django.utils.timezone.localdate()`:
  - `is_overdue -> bool`: `bool(self.due_date and not self.is_done and self.due_date < timezone.localdate())`
  - `is_due_today -> bool`: `bool(self.due_date and not self.is_done and self.due_date == timezone.localdate())`
- **Important rule:** Completed items (`is_done=True`) are **never** marked overdue.
- Keep `TodoItem.Meta.ordering = ["position", "id"]` unchanged (due dates do not override manual priority order).

#### Forms & Views (`app_build/todos/forms.py`, `app_build/todos/views.py`)
- Update `TodoItemForm`:
  - `fields = ["title", "due_date"]`
  - `due_date` is optional (`required=False`), rendered with `forms.DateInput(attrs={"type": "date"})`, label `"Due date (optional)"`.
- Update `item_edit`: save with `update_fields=["title", "due_date"]` (still never touching `position` or `is_done`).
- Update `item_toggle` JSON response to also return `"is_overdue": item.is_overdue` and `"is_due_today": item.is_due_today` so `dnd.js` updates overdue styling live when a user checks/unchecks a task.
- Annotate `overdue_count = Count("items", filter=Q(items__is_done=False, items__due_date__lt=today), distinct=True)` on list querysets so dashboard cards can display an optional red `N overdue` badge when `overdue_count > 0`.

#### UI & Styling (`list_detail.html`, `item_form.html`, `list_index.html`, `app.css`)
- Inline Add Task form on `list_detail.html`: Title input (`col-12 col-md-6`), optional date input (`col-12 col-md-3`), Add Task submit (`col-12 col-md-3`).
- On each item row with `due_date`: render a semantic `<time datetime="{{ item.due_date|date:'Y-m-d' }}">` badge:
  - **Overdue:** `badge text-bg-danger` reading `Overdue · M j` + `.todo-item-overdue` row accent (`border-start border-4 border-danger` + `bg-danger-subtle` tint). Uses explicit text `"Overdue"` (never color alone, satisfying WCAG 1.4.1).
  - **Due today:** `badge text-bg-warning` reading `Due today`.
  - **Upcoming:** `badge text-bg-secondary` reading `Due M j`.
  - **Done:** muted `badge text-bg-secondary opacity-75` reading `M j` (no overdue highlight).

---

### Feature 2 — List Filtering (All / Open / Done) & "Clear Completed"

#### Filtering (`GET /lists/<int:pk>/?filter=all|open|done`)
- Parse `status_filter = request.GET.get("filter", "all").strip().lower()`; default to `"all"` for any unknown value.
- Annotate/compute SQL counts for the list (`total_count`, `open_count`, `done_count = total_count - open_count`) so all three filter pills always show accurate counts:
  - `All ({{ todo_list.total_count }})`
  - `Open ({{ todo_list.open_count }})`
  - `Done ({{ done_count }})`
- Filter displayed `items` queryset:
  - `"all"` → all items in list
  - `"open"` → `items.filter(is_done=False)`
  - `"done"` → `items.filter(is_done=True)`
- **Drag-and-Drop Integrity Rule When Filtered:**
  - `POST /lists/<pk>/reorder/` requires the exact full set of item IDs in the list (anti-corruption invariant).
  - Set `data-reorder-enabled="{% if status_filter == 'all' and can_edit %}true{% else %}false{% endif %}"` on `#todo-items-list`.
  - When `status_filter != "all"`, disable drag initiation in `dnd.js`, hide `.drag-handle` / set default cursor, and display a subtle hint: *"Switch to All to reorder tasks."*
  - When toggling an item via `fetch()` while on the `"open"` or `"done"` filter tab, smoothly remove that row from the filtered view and update all three filter tab counts (`All`, `Open`, `Done`) from the server JSON response.

#### "Clear Completed" (`POST /lists/<int:pk>/clear-completed/`)
- **Route:** `POST /lists/<int:pk>/clear-completed/` (`name="list_clear_completed"`).
- **Security:** `@login_required`, `@require_POST`, CSRF-protected, requires **edit access** (owner or `edit` collaborator; `403` for `view`-only collaborator; `404` for unrelated user).
- **Explicit Confirmation Modal:**
  - Display a `"Clear completed ({{ done_count }})"` button alongside the filter bar (only rendered/enabled when `can_edit` and `done_count > 0`).
  - Clicking opens Bootstrap modal `#clearCompletedModal` with a real `<form method="post" action="{% url 'list_clear_completed' todo_list.pk %}">{% csrf_token %}` confirming *"Remove N completed task(s)? Open tasks will remain untouched."*
- **Atomic Deletion & Compaction:**
  - Inside `transaction.atomic()`:
    1. Delete `TodoItem.objects.filter(todo_list=todo_list, is_done=True)`.
    2. Re-index remaining open items' `position` sequentially (`0..M-1`) via `bulk_update(..., ["position"])` so positions stay clean.
  - Flash `"Cleared N completed task(s)."` and redirect to `list_detail` (returning to `?filter=all`).

---

### Feature 3 — Share a List with Another User

#### Data Model (`app_build/todos/models.py`)
Add `TodoListShare` join model (auditable, role-aware, duplicate-safe):

```python
class TodoListShare(models.Model):
    class Permission(models.TextChoices):
        VIEW = "view", "Can view"
        EDIT = "edit", "Can edit"

    todo_list = models.ForeignKey(
        TodoList,
        on_delete=models.CASCADE,
        related_name="shares",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="shared_todo_lists",
    )
    permission = models.CharField(
        max_length=10,
        choices=Permission.choices,
        default=Permission.EDIT,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [  # noqa: RUF012
            models.UniqueConstraint(
                fields=["todo_list", "user"],
                name="unique_todolist_share_per_user",
            )
        ]
        indexes = [  # noqa: RUF012
            models.Index(fields=["user", "todo_list"]),
        ]
```

#### Centralized Authorization & Anti-IDOR Rules (`app_build/todos/views.py`)
Replace single-owner checks with three centralized queryset/permission helpers (never raw `get_object_or_404(TodoList, pk=pk)`!):
1. `_owned_lists_queryset(user)` → `TodoList.objects.filter(owner=user)`
2. `_shared_lists_queryset(user)` → `TodoList.objects.filter(shares__user=user).select_related("owner")`
3. `_resolve_list_access(user, pk)` → returns `(todo_list, role)` where `role` is `"owner"`, `"edit"`, `"view"`, or `None` (raising `404` / returning `404` JSON when `None`!).

**Critical SQL Count Rule:** Every `Count("items", ...)` annotation on querysets that can join `shares` MUST pass **`distinct=True`** (`Count("items", filter=Q(items__is_done=False), distinct=True)`) to prevent SQL join fan-out from multiplying item counts!

#### Permission Matrix
| Action / Route | Owner | Collaborator (`edit`) | Collaborator (`view`) | Unrelated User |
| --- | --- | --- | --- | --- |
| `GET /lists/<pk>/` (`list_detail`) | Allow | Allow | Allow (read-only UI) | **404** |
| `POST` item create / toggle / edit / delete / reorder / clear-completed | Allow | Allow | **403** (`403` JSON for JSON/`DELETE`) | **404** |
| `GET/POST /lists/<pk>/edit/` (rename) | Allow | **403** | **403** | **404** |
| `GET/POST /lists/<pk>/delete/` (delete list) | Allow | **403** | **403** | **404** |
| `GET/POST /lists/<pk>/share/` (`list_share`) | Allow | **403** | **403** | **404** |
| `POST /lists/<pk>/share/<share_pk>/revoke/` (`list_share_revoke`) | Allow | **403** | **403** | **404** |
| `POST /lists/<pk>/leave/` (`list_leave`) | **403** (owner cannot leave own list) | Allow | Allow | **404** |

#### Share Form & UX (`app_build/todos/forms.py`, `templates/todos/list_share.html`, `list_index.html`)
- `TodoListShareForm`: accepts exact `username` (stripped, case-insensitive lookup via `get_user_model().objects.filter(username__iexact=username).first()`) + `permission` (`Can edit` default, or `Can view`).
  - No public user-directory autocomplete/dropdown (avoids bulk username harvesting).
  - Rejects sharing with the list owner (`"You already own this list."`).
  - If already shared with that user, updates their permission cleanly (`update_or_create`) with a clear flash message.
- `list_share.html`: shows current collaborators with their permission badge and a CSRF-protected `POST` **Remove** button per collaborator, plus the "Share with another user" form.
- `list_index.html`: splits dashboard into **"My Lists"** (with Open, Rename, Share, Delete buttons + shared badge if shared) and **"Shared With Me"** (showing owner username, `Can edit` / `View only` badge, open count, Open button, and CSRF-protected `POST` **Leave** button).
- `list_detail.html`: hides Add Task, Edit, Delete, Clear Completed, Rename, Share, and Delete List controls when `not can_edit` (showing a `"Shared by <owner> · View only"` badge and Leave button instead). Server-side permissions still enforce `403` even if requests are forged directly!

---

### Feature 4 — Accessibility: Full Keyboard Use & Screen-Reader Labels

#### Keyboard-Only Reordering (Without Extra Visual Buttons)
- Every `.todo-item` on an editable `"all"` list receives `tabindex="0"` and `aria-describedby="reorder-keyboard-hint"`.
- Visually hidden instruction element `#reorder-keyboard-hint`:
  *"Press Space to grab a task, then use Up and Down arrow keys to move it, and press Space or Enter to drop, or Escape to cancel. You can also press Alt+Up or Alt+Down to move immediately."*
- In `app_build/static/todos/dnd.js`, add keyboard handlers on `#todo-items-list` (only when `event.target === item`, never hijacking keys inside child buttons/links/inputs):
  - **`Alt + ArrowUp` / `Alt + ArrowDown`:** Immediately swaps focused row up/down one slot, persists via `POST /lists/<pk>/reorder/`, retains focus on the row, and announces `"Moved '<title>' to position X of Y."` in `#reorder-status` (`aria-live="polite"`).
  - **`Space` (when focused on `.todo-item`):** Toggles keyboard grab mode (`aria-grabbed` visual ring + `.dragging` class, announces `"Grabbed '<title>', position X of Y. Use Up and Down arrows to move, Space or Enter to drop, Escape to cancel."`).
  - **`ArrowUp` / `ArrowDown` (while grabbed):** Moves row live in DOM and announces `"Position X of Y."`.
  - **`Space` or `Enter` (while grabbed):** Drops row and calls `persistOrder(snapshot)` (`POST /lists/<pk>/reorder/` with rollback on failure).
  - **`Escape` (while grabbed):** Cancels and restores `snapshot`, announcing `"Reorder cancelled."`.

#### Landmarks, Focus Management & Screen-Reader Polish
- **Skip Link (`base.html`):** First focusable element in `<body>`: `<a href="#main-content" class="visually-hidden-focusable skip-link">Skip to main content</a>` targeting `<main id="main-content" tabindex="-1">`.
- **Visible Focus Rings (`app.css`):** Clear `:focus-visible` outline (`3px solid var(--bs-primary)`, `outline-offset: 2px`) on `.todo-item`, buttons, links, form controls, and navbar controls across both Light and Dark modes.
- **ARIA & Semantic Labeling:**
  - `<nav aria-label="Main navigation">` in `base.html`; `<nav aria-label="Filter tasks">` on filter tabs with `aria-current="page"` on active tab.
  - Explicit `<label for="...">` on every form input (including Due Date, Share username, Share permission).
  - Descriptive `aria-label` on all action controls (toggle, edit, delete, clear completed, share, revoke, leave, theme toggle).
  - Live regions: `#reorder-alert` (`role="alert"`, `aria-atomic="true"`) and `#reorder-status` (`role="status"`, `aria-live="polite"`, `aria-atomic="true"`).
  - Bootstrap modals retain `aria-labelledby`, `aria-hidden="true"`, `Escape` close, and focus restoration to trigger button.

---

### Feature 5 — Dark Mode

#### Theme Switching & Zero-FOUC Initialization
- Uses Bootstrap 5.3's built-in `data-bs-theme="light" | "dark"` attribute on `<html>`.
- **Inline `<head>` boot script (`base.html`):** Runs synchronously before first paint to read `localStorage.getItem("pulsenote-theme")` (falling back to `window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"`) and apply `document.documentElement.setAttribute("data-bs-theme", theme)`—preventing any white flash on page reload.
- **Navbar Toggle (`base.html` + `app_build/static/todos/theme.js`):**
  - Accessible `<button type="button" id="theme-toggle" class="btn btn-outline-light btn-sm" aria-pressed="false" aria-label="Switch to dark mode">` in the navbar (works on both public auth pages and authenticated pages).
  - Persists user choice in `localStorage`, updates label/icon/`aria-pressed`, announces theme change to a polite live region, and automatically tracks OS `prefers-color-scheme` changes when the user hasn't set an explicit override.
- **Dark-Mode CSS & Template Audit:**
  - `base.html`: change footer `bg-white` → `bg-body`.
  - `list_index.html`: change list title `link-dark` → `link-body-emphasis`.
  - `app.css`: style `.todo-item.dragging`, `.todo-item-overdue`, `.skip-link`, and `:focus-visible` strictly with Bootstrap 5.3 semantic CSS variables (`var(--bs-*)`) so contrast meets WCAG AA in both light and dark modes.

---

## 3. Phased Implementation Plan (Recommended Execution Order)

Each phase ends with passing tests and a dedicated Conventional Commit (no `git push`):

| Phase | Scope | Files Touched | Commit Target |
| --- | --- | --- | --- |
| **Phase 1** | **Dark Mode & Base Accessibility** | `templates/base.html`, `static/todos/theme.js`, `static/todos/app.css`, `templates/todos/list_index.html` | `feat(ui): add dark mode toggle, skip link, and focus-visible styling` |
| **Phase 2** | **Due Dates & Overdue Highlighting** | `todos/models.py`, `todos/migrations/0002_*.py`, `todos/forms.py`, `todos/views.py`, `templates/todos/{list_detail,item_form,list_index}.html`, `static/todos/dnd.js`, `todos/tests.py` | `feat(items): add optional due dates with overdue highlighting` |
| **Phase 3** | **Filter (All / Open / Done) & Clear Completed** | `todos/urls.py`, `todos/views.py`, `templates/todos/list_detail.html`, `static/todos/dnd.js`, `todos/tests.py` | `feat(lists): add status filters and confirmed clear-completed action` |
| **Phase 4** | **Share a List with Another User** | `todos/models.py`, `todos/migrations/0003_*.py`, `todos/admin.py`, `todos/forms.py`, `todos/urls.py`, `todos/views.py`, `templates/todos/{list_index,list_detail,list_share}.html`, `todos/tests.py` | `feat(lists): add list sharing with view/edit permissions and anti-IDOR checks` |
| **Phase 5** | **Full Keyboard Reordering, ARIA Polish & QA Audit** | `templates/todos/list_detail.html`, `static/todos/dnd.js`, `todos/tests.py`, `production_artifacts/audit_report.md` | `feat(dnd): add keyboard reordering and screen-reader announcements` + `chore(specs): audit v2 features` |

---

## 4. Verification & Acceptance Test Matrix

Before marking v2 complete, `@django_builder` and `@qa_auditor` will verify:
- [ ] **Due Dates:** Creating/editing items with and without `due_date`; past-due open item has `is_overdue=True` and renders `Overdue` badge + `.todo-item-overdue`; toggling it to `is_done=True` clears `is_overdue`; invalid date formats return `400`.
- [ ] **Filters & Clear Completed:** `?filter=all`, `?filter=open`, `?filter=done` (and unknown filter values defaulting safely to `all`); `data-reorder-enabled="false"` on filtered views; `POST /lists/<pk>/clear-completed/` removes only `is_done=True` items inside `transaction.atomic()`, keeps open items untouched, enforces CSRF + edit permission, and rejects `GET` (`405`).
- [ ] **Sharing & Anti-IDOR:**
  - Owner can share by username (`edit` or `view`), update permission, and revoke access (`POST` + CSRF).
  - `edit` collaborator can view, add/edit/toggle/delete/reorder/clear-completed items, and leave the list—but gets `403` on rename list, delete list, and share management.
  - `view` collaborator can view list detail and leave—but gets `403` on all item/list mutations (HTML & JSON/`DELETE`).
  - Unrelated User C still gets **`404`** on every single endpoint (list detail, items, reorder, clear-completed, share, revoke, leave).
  - SQL `open_count` / `total_count` / `overdue_count` remain exact (`distinct=True`) even when a list is shared with multiple collaborators.
- [ ] **Keyboard & Screen-Reader A11y:** Skip link works on first `Tab`; focused `.todo-item` supports `Alt+ArrowUp`/`Alt+ArrowDown` and `Space` grab → arrows → `Space`/`Enter` drop / `Escape` cancel; zero extra visual up/down buttons; live regions announce state changes.
- [ ] **Dark Mode:** Inline `<head>` script sets `data-bs-theme` before paint; toggle persists in `localStorage` and updates `aria-pressed`/`aria-label`; no `bg-white` or `link-dark` contrast regressions.
- [ ] **Global Checks:** `node --check` on all JS files, `makemigrations --check --dry-run` (`No changes detected`), `manage.py check`, `manage.py check --deploy`, WhiteNoise `collectstatic --noinput`, and 100% passing `manage.py test accounts todos -v 2`.
