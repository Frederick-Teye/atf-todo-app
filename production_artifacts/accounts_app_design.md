# Design Spec — Dedicated `accounts` App for Custom User & Authentication

**Role:** Product & Spec Architect (`spec_lead`)  
**Status:** Approved (proceeding with `app_build/` implementation)  
**Target Codebase Directory:** `app_build/`  
**Related Specs:** `production_artifacts/spec.md`

---

## 1. Purpose & Separation of Concerns

Currently, the custom `User` model, authentication views (`signup`, `login`, `logout`), auth forms (`SignUpForm`, `LoginForm`), and user admin registration all live inside `app_build/todos/`.

Extracting them into a dedicated **`accounts`** Django app establishes clear module boundaries so any developer can immediately tell where code belongs:

| App | Responsibility | Owns | Must NOT Own |
| --- | --- | --- | --- |
| **`accounts`** | Identity, authentication, and user management | `User(AbstractUser)`, `SignUpForm`, `LoginForm`, `signup_view`, `CustomLoginView`, `CustomLogoutView`, `CustomUserAdmin`, `/accounts/*` URLs, `templates/accounts/*`, auth tests | Lists, items, drag-and-drop logic, or direct imports from `todos` |
| **`todos`** | To-do list & task domain logic | `TodoList`, `TodoItem`, `TodoListForm`, `TodoItemForm`, list/item/reorder views, `/` & `/lists/*` URLs, `TodoListAdmin`, `TodoItemAdmin`, `templates/todos/*`, `static/todos/*`, domain/IDOR/DnD tests | Custom `User` model, auth forms/views, or `/accounts/*` URLs |
| **`config`** | Project configuration & URL routing | `settings.py`, root `urls.py`, `wsgi.py`, `asgi.py` | Business logic or models |

### Dependency Direction Rule
- `config` wires both `accounts` and `todos`.
- `todos` references the user model **only** via `settings.AUTH_USER_MODEL` (in models) and `django.contrib.auth.get_user_model()` (in tests/queries) — never `from accounts.models import User` in runtime app code.
- `accounts` has **zero Python imports from `todos`** (it redirects to `LOGIN_REDIRECT_URL = "list_index"` by URL name only).

---

## 2. Target Directory Layout (`app_build/`)

```text
app_build/
├── manage.py
├── config/
│   ├── settings.py                 # INSTALLED_APPS += "accounts"; AUTH_USER_MODEL = "accounts.User"
│   ├── urls.py                     # Mounts /admin/, /accounts/, and /
│   └── wsgi.py
├── accounts/                       # NEW: identity & authentication app
│   ├── __init__.py
│   ├── apps.py
│   ├── models.py                   # class User(AbstractUser)
│   ├── forms.py                    # SignUpForm (label="Username"), LoginForm
│   ├── views.py                    # signup_view, CustomLoginView, CustomLogoutView
│   ├── urls.py                     # signup/, login/, logout/
│   ├── admin.py                    # CustomUserAdmin registered via get_user_model()
│   ├── tests.py                    # Auth, session, signup label, custom User config tests
│   └── migrations/
│       ├── __init__.py
│       └── 0001_initial.py         # Creates accounts.User
├── todos/                          # CLEANED: to-do domain app only
│   ├── __init__.py
│   ├── apps.py
│   ├── models.py                   # TodoList, TodoItem (no User)
│   ├── forms.py                    # TodoListForm, TodoItemForm (no auth forms)
│   ├── views.py                    # List, item, and reorder views only
│   ├── urls.py                     # "" and "lists/..." routes only
│   ├── admin.py                    # TodoListAdmin, TodoItemAdmin only
│   ├── tests.py                    # Anti-IDOR, list/item CRUD, DnD reorder, auth-gate tests
│   └── migrations/
│       ├── __init__.py
│       └── 0001_initial.py         # Creates TodoList, TodoItem (depends on AUTH_USER_MODEL)
├── templates/
│   ├── base.html                   # Unchanged URL names: login, signup, logout, list_index
│   ├── accounts/                   # Moved from templates/registration/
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

## 3. File-by-File Change Plan

### 3.1 Create `app_build/accounts/`
1. **`accounts/apps.py`**: Standard `AccountsConfig(AppConfig)` with `default_auto_field = "django.db.models.BigAutoField"` and `name = "accounts"`.
2. **`accounts/models.py`**: Move `class User(AbstractUser):` out of `todos/models.py` into `accounts/models.py`.
3. **`accounts/forms.py`**: Move `SignUpForm` (keeping `Meta.model = get_user_model()`, `fields = ("username",)`, and `username.label = "Username"`) and `LoginForm` out of `todos/forms.py`, applying Bootstrap `form-control` / `is-invalid` classes cleanly.
4. **`accounts/views.py`**: Move `CustomLoginView` (`template_name = "accounts/login.html"`), `CustomLogoutView`, and `signup_view` (`render(request, "accounts/signup.html", ...)`).
5. **`accounts/urls.py`**:
   ```python
   from django.urls import path
   from . import views

   urlpatterns = [
       path("signup/", views.signup_view, name="signup"),
       path("login/", views.CustomLoginView.as_view(), name="login"),
       path("logout/", views.CustomLogoutView.as_view(), name="logout"),
   ]
   ```
   - Keeping un-namespaced URL names (`signup`, `login`, `logout`) preserves 100% compatibility with `LOGIN_URL = "login"`, `LOGOUT_REDIRECT_URL = "login"`, `base.html`, and all existing tests/templates.
6. **`accounts/admin.py`**: Move `CustomUserCreationForm`, `CustomUserChangeForm`, and `CustomUserAdmin(UserAdmin)` registered via `@admin.register(get_user_model())`.
7. **`accounts/tests.py`**: Move `AuthAndSessionTests` (updating `test_custom_user_model_is_configured` to assert `settings.AUTH_USER_MODEL == "accounts.User"` and `get_user_model() is accounts.models.User`, plus signup `Username` label, session persistence, invalid login, and `POST`-only logout). Keep `test_unauthenticated_html_routes_redirect_to_login` and `test_unauthenticated_reorder_returns_explicit_401_json` in `todos/tests.py` since they test `todos` endpoints.

### 3.2 Clean Up `app_build/todos/`
1. **`todos/models.py`**: Remove `class User(AbstractUser)` and `AbstractUser` import; keep only `TodoList` (still using `settings.AUTH_USER_MODEL`) and `TodoItem`.
2. **`todos/forms.py`**: Remove `SignUpForm`, `LoginForm`, `get_user_model`, `AuthenticationForm`, and `UserCreationForm`; keep only `BootstrapFormMixin`, `TodoListForm`, and `TodoItemForm`.
3. **`todos/views.py`**: Remove `CustomLoginView`, `CustomLogoutView`, `signup_view`, and unused auth imports (`login`, `LoginView`, `LogoutView`); keep only list, item, and reorder views.
4. **`todos/urls.py`**: Remove the three `accounts/...` paths; keep only `""` (`list_index`) and `lists/...` routes.
5. **`todos/admin.py`**: Remove `CustomUserCreationForm`, `CustomUserChangeForm`, and `CustomUserAdmin`; keep only `TodoListAdmin` and `TodoItemAdmin`.
6. **`todos/tests.py`**: Keep `AntiIdorIsolationTests`, `ListAndItemCrudTests`, `DragAndDropReorderTests`, plus a focused `TodoAuthGateTests` (unauthenticated HTML redirects + explicit `401` JSON on `/lists/<pk>/reorder/`).

### 3.3 Update Project Wiring (`app_build/config/`)
1. **`config/settings.py`**:
   - Add `"accounts"` before `"todos"` in `INSTALLED_APPS`.
   - Change `AUTH_USER_MODEL = "todos.User"` → `AUTH_USER_MODEL = "accounts.User"`.
   - Keep `LOGIN_URL = "login"`, `LOGIN_REDIRECT_URL = "list_index"`, `LOGOUT_REDIRECT_URL = "login"`.
2. **`config/urls.py`**:
   ```python
   from django.contrib import admin
   from django.urls import include, path

   urlpatterns = [
       path("admin/", admin.site.urls),
       path("accounts/", include("accounts.urls")),
       path("", include("todos.urls")),
   ]
   ```

### 3.4 Relocate Auth Templates
- Move `app_build/templates/registration/login.html` → `app_build/templates/accounts/login.html`.
- Move `app_build/templates/registration/signup.html` → `app_build/templates/accounts/signup.html`.
- Remove empty `app_build/templates/registration/` directory.

---

## 4. Database, Migrations & `.gitignore` Considerations

Changing `AUTH_USER_MODEL` from `"todos.User"` to `"accounts.User"` changes the database table (`todos_user` → `accounts_user`) and migration dependency graph (`accounts.0001_initial` must apply before `todos.0001_initial` and `admin.0001_initial`).

Because the app is still in pre-production local development, the cleanest path is a fresh local reset:
1. Delete local SQLite files (`app_build/db.sqlite3`, `app_build/db.sqlite3-journal`).
2. Delete numbered migration files in `app_build/todos/migrations/` (preserving `__init__.py`).
3. Generate clean initial migrations:
   ```bash
   DJANGO_DEBUG=True .venv/bin/python app_build/manage.py makemigrations accounts todos
   ```
4. Apply migrations:
   ```bash
   DJANGO_DEBUG=True .venv/bin/python app_build/manage.py migrate
   ```

> **Important `.gitignore` Note:** Commit `ddc1b86` added `migrations/` to `.gitignore`. Because `accounts/migrations/0001_initial.py` will be a brand-new file, Git will ignore it unless `migrations/` is removed from `.gitignore` (recommended for Django + PythonAnywhere so `manage.py migrate` runs reproducibly on deploy) or force-added. Please confirm during approval whether you want `migrations/` removed from `.gitignore` or kept ignored.

---

## 5. Acceptance & Verification Checklist

Before closing the refactor, `django_builder` and `qa_auditor` will verify:
- [ ] `settings.AUTH_USER_MODEL == "accounts.User"` and `get_user_model() is accounts.models.User`.
- [ ] Zero references to `todos.User` or `django.contrib.auth.models.User` remain anywhere in `app_build/`.
- [ ] `accounts` has zero imports from `todos`.
- [ ] `todos` contains no user model, auth forms, auth views, or `/accounts/*` URLs.
- [ ] Public routes remain identical: `/accounts/signup/`, `/accounts/login/`, `/accounts/logout/`, `/`, `/lists/...`.
- [ ] `manage.py makemigrations --check --dry-run` reports `No changes detected`.
- [ ] `manage.py check` reports `0 issues`.
- [ ] `manage.py test accounts todos -v 2` passes all tests (16+ tests across both apps).
- [ ] `production_artifacts/spec.md` and `README.md` directory layouts are updated to reflect `accounts/` + `todos/` once implemented.
