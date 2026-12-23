# Design & Security Plan — Google & GitHub OAuth2 with `django-allauth`

**Role:** Product & Spec Architect (`spec_lead`)  
**Status:** Approved (implementing Option A: Username or Email + Google & GitHub OAuth2)  
**Target Codebase Directory:** `app_build/`  
**Related Specs:** `production_artifacts/spec.md`, `production_artifacts/accounts_app_design.md`, `production_artifacts/v2_features_plan.md`

---

## 1. Key Question Answered: Do We Have to Replace Username with Email?

**No — you do NOT have to abandon usernames to use `django-allauth` with Google & GitHub OAuth2.**

Our custom user model (`accounts.User(AbstractUser)`) **already has both `username` and `email` columns**. Modern `django-allauth` (`>=65.0`) supports flexible login methods without breaking our existing **List Sharing by username** feature or existing tests:

| Mode | `ACCOUNT_LOGIN_METHODS` | Trade-off for PulseNote |
| --- | --- | --- |
| **Option A (Recommended): Username OR Email + Social** | `{"username", "email"}` | Users can sign in with **username OR email**, **Google**, or **GitHub**. Every social user automatically gets a unique `username` (e.g., GitHub handle or Google email prefix), so navbar display and **Share List by username** keep working seamlessly with zero breaking changes. |
| **Option B: Username-only Local + Social** | `{"username"}` | Local forms stay identical to today; Google/GitHub users still sign in via OAuth2 and receive an auto-generated unique `username`. |
| **Option C: Email-only Local + Social** | `{"email"}` | Hides username on local login; still keeps `username` internally (or requires updating `TodoListShareForm` to accept email/username). |

**Recommended Plan (Option A):** Keep `username` on every account (still clearly labeled **Username** on signup), add optional/unique `email` support on local signup/login (allowing login by **Username or Email**), and add **Continue with Google** and **Continue with GitHub** buttons powered by `django-allauth[socialaccount]`.

---

## 2. Clean Architecture (Preserving `accounts/` vs. `todos/` Separation)

All OAuth2 configuration stays strictly inside `app_build/config/` and `app_build/accounts/` — **`app_build/todos/` requires zero changes**.

### 2.1 Dependency to Install (`requirements.txt`)
Add the `[socialaccount]` extra (which includes `requests`, `PyJWT[crypto]`, and `cryptography` required for Google OIDC JWT validation and GitHub OAuth2):
```text
django-allauth[socialaccount]>=65.0,<66.0
```

### 2.2 Settings (`app_build/config/settings.py`)
1. **`INSTALLED_APPS`** (add `allauth` apps cleanly; no `django.contrib.sites` needed when using env-driven `APP` config):
   ```python
   INSTALLED_APPS = [
       "django.contrib.admin",
       "django.contrib.auth",
       "django.contrib.contenttypes",
       "django.contrib.sessions",
       "django.contrib.messages",
       "django.contrib.staticfiles",
       "allauth",
       "allauth.account",
       "allauth.socialaccount",
       "allauth.socialaccount.providers.google",
       "allauth.socialaccount.providers.github",
       "accounts",
       "todos",
   ]
   ```
2. **`MIDDLEWARE`** (add `AccountMiddleware` right after `MessageMiddleware`):
   ```python
   "allauth.account.middleware.AccountMiddleware",
   ```
3. **`AUTHENTICATION_BACKENDS`**:
   ```python
   AUTHENTICATION_BACKENDS = [
       "django.contrib.auth.backends.ModelBackend",
       "allauth.account.auth_backends.AuthenticationBackend",
   ]
   ```
   > **Critical Implementation Note:** With two authentication backends configured, `accounts/views.py` `signup_view()` MUST pass `backend="django.contrib.auth.backends.ModelBackend"` to `login(request, user, backend=...)` to prevent `ValueError`.
4. **Env-Driven `SOCIALACCOUNT_PROVIDERS` (Zero Manual Admin Setup, Graceful Fallback):**
   Only attach `"APP"` credentials for a provider when both `CLIENT_ID` and `CLIENT_SECRET` are non-empty in `.env`. Expose booleans `GOOGLE_OAUTH_ENABLED` / `GITHUB_OAUTH_ENABLED` (via a tiny context processor in `accounts/context_processors.py`) so templates automatically show **Continue with Google** / **Continue with GitHub** buttons only when configured—keeping local dev and automated tests working cleanly even without OAuth secrets!
   ```python
   GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
   GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
   GITHUB_CLIENT_ID = os.environ.get("GITHUB_CLIENT_ID", "").strip()
   GITHUB_CLIENT_SECRET = os.environ.get("GITHUB_CLIENT_SECRET", "").strip()

   GOOGLE_OAUTH_ENABLED = bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)
   GITHUB_OAUTH_ENABLED = bool(GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET)

   SOCIALACCOUNT_PROVIDERS = {
       "google": {
           "SCOPE": ["profile", "email"],
           "AUTH_PARAMS": {"access_type": "online"},
           "OAUTH_PKCE_ENABLED": True,
           **({"APP": {"client_id": GOOGLE_CLIENT_ID, "secret": GOOGLE_CLIENT_SECRET, "key": ""}} if GOOGLE_OAUTH_ENABLED else {}),
       },
       "github": {
           "SCOPE": ["read:user", "user:email"],
           **({"APP": {"client_id": GITHUB_CLIENT_ID, "secret": GITHUB_CLIENT_SECRET, "key": ""}} if GITHUB_OAUTH_ENABLED else {}),
       },
   }
   ```
5. **Security-Hardened `allauth` Settings:**
   - `ACCOUNT_LOGIN_METHODS = {"username", "email"}`
   - `ACCOUNT_UNIQUE_EMAIL = True`
   - `ACCOUNT_EMAIL_VERIFICATION = "optional"` *(or `"none"` if no SMTP server is configured yet; social provider emails marked verified by Google/GitHub are trusted automatically)*
   - `ACCOUNT_DEFAULT_HTTP_PROTOCOL = "http" if DEBUG else "https"` *(prevents `redirect_uri_mismatch` behind PythonAnywhere's HTTPS proxy!)*
   - `SOCIALACCOUNT_LOGIN_ON_GET = False` *(enforces CSRF-protected `POST` initiation — defeats Login CSRF!)*
   - `SOCIALACCOUNT_AUTO_SIGNUP = True` *(creates account smoothly without extra interstitial form when provider returns a verified email; auto-generates unique username if needed)*
   - `SOCIALACCOUNT_EMAIL_AUTHENTICATION = True` *(allows signing into an existing account via Google/GitHub ONLY when the provider verifies the email address)*
   - `SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = False` *(fail-safe default: prevents silent account takeover if a local user registered an unverified email; users with existing local accounts can explicitly link Google/GitHub from `/accounts/3rdparty/` after logging in!)*
   - `SOCIALACCOUNT_STORE_TOKENS = False` *(never store raw third-party OAuth access/refresh tokens in SQLite since we only need authentication, not API calls to Google/GitHub!)*
   - `SESSION_COOKIE_SAMESITE = "Lax"` *(already set in `settings.py`; required so OAuth2 redirects preserve session state while blocking cross-site POSTs)*

### 2.3 URL Routing (`app_build/config/urls.py`)
Keep our existing `/accounts/signup/`, `/accounts/login/`, `/accounts/logout/` routes first so all existing URL names (`signup`, `login`, `logout`) and tests remain 100% intact, and mount `allauth.urls` right beneath `/accounts/` for OAuth2 flows (`/accounts/google/login/`, `/accounts/google/login/callback/`, `/accounts/github/login/`, `/accounts/github/login/callback/`, `/accounts/3rdparty/`):
```python
urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("accounts/", include("allauth.urls")),
    path("", include("todos.urls")),
]
```

### 2.4 Forms, Templates & Connected Accounts UI (`app_build/accounts/` & `templates/`)
1. **`accounts/forms.py`:**
   - Update `SignUpForm`: keep `Username` (required, explicitly labeled `Username`) + add optional `Email` field (normalized lowercase, validated unique case-insensitively across `User` and `EmailAddress`).
   - Update `LoginForm`: allow entering **Username or Email** (if input contains `@` and matches a user's unique email, authenticate cleanly via `allauth.account.auth_backends.AuthenticationBackend` or resolve username safely without leaking account existence).
2. **`templates/accounts/login.html` & `templates/accounts/signup.html`:**
   - Add a Bootstrap divider (`or continue with`) and **CSRF-protected `POST` forms** (never bare `<a>` GET links!) for Google and GitHub when `GOOGLE_OAUTH_ENABLED` / `GITHUB_OAUTH_ENABLED` is `True`:
     ```html
     {% load socialaccount %}
     {% if GOOGLE_OAUTH_ENABLED %}
       <form method="post" action="{% provider_login_url 'google' %}" class="d-grid mb-2">
         {% csrf_token %}
         <button type="submit" class="btn btn-outline-secondary">
           Continue with Google
         </button>
       </form>
     {% endif %}
     {% if GITHUB_OAUTH_ENABLED %}
       <form method="post" action="{% provider_login_url 'github' %}" class="d-grid mb-2">
         {% csrf_token %}
         <button type="submit" class="btn btn-outline-secondary">
           Continue with GitHub
         </button>
       </form>
     {% endif %}
     ```
3. **Bootstrap-Styled `allauth` Social Templates (`app_build/templates/socialaccount/`):**
   Override the 4 user-facing social templates so every OAuth edge case matches PulseNote's Bootstrap 5.3 + Dark Mode UI:
   - `templates/socialaccount/login.html` (confirmation step if triggered)
   - `templates/socialaccount/signup.html` (fallback form if a GitHub account has no public/verified email or username collision needs user choice)
   - `templates/socialaccount/connections.html` (linked accounts page at `/accounts/3rdparty/` linked from the navbar, allowing users to connect/disconnect Google & GitHub safely)
   - `templates/socialaccount/authentication_error.html` (clean dark-mode-friendly error card if user cancels consent or provider fails)

---

## 3. What You Need to Get from Google & GitHub

Never commit any Client ID or Client Secret to Git—put them strictly in `.env` (local) and PythonAnywhere `.env` (production), with empty placeholders in `.env.example`.

### 3.1 Google Cloud Console Setup (What to Get from Google)
1. Open **[Google Cloud Console](https://console.cloud.google.com/)** and create or select a project (e.g., `PulseNote`).
2. Go to **Google Auth Platform → Branding / OAuth consent screen**:
   - Choose **External** audience.
   - Enter App Name (`PulseNote`), User Support Email, and Developer Contact Email.
   - Under **Data Access / Scopes**, add ONLY minimal scopes: `openid`, `userinfo.email`, `userinfo.profile`.
   - While in **Testing** mode, add your Gmail address(es) under **Audience → Test users** (until ready to publish).
3. Go to **Google Auth Platform → Clients → Create Client** (or **APIs & Services → Credentials → Create Credentials → OAuth client ID**):
   - Application type: **Web application**
   - Name: `PulseNote Web`
   - **Authorized JavaScript origins:**
     - Local dev: `http://127.0.0.1:8000` (and `http://localhost:8000` if used)
     - PythonAnywhere prod: `https://<your-username>.pythonanywhere.com`
   - **Authorized redirect URIs** *(must match `django-allauth` verbatim, including trailing slash!)*:
     - Local dev: `http://127.0.0.1:8000/accounts/google/login/callback/`
     - Local dev (optional): `http://localhost:8000/accounts/google/login/callback/`
     - PythonAnywhere prod: `https://<your-username>.pythonanywhere.com/accounts/google/login/callback/`
4. Save and copy these two values into `.env`:
   ```dotenv
   GOOGLE_CLIENT_ID=<your-google-client-id>.apps.googleusercontent.com
   GOOGLE_CLIENT_SECRET=<your-google-client-secret>
   ```

### 3.2 GitHub Developer Settings Setup (What to Get from GitHub)
> **Important GitHub Quirk:** GitHub only allows **one** Authorization callback URL per OAuth App. Create **two separate GitHub OAuth Apps**—one for Local Dev and one for PythonAnywhere Production.

1. Open **GitHub → Settings → Developer settings → OAuth Apps → New OAuth App** (`https://github.com/settings/developers`).
2. **App 1 — Local Development:**
   - Application name: `PulseNote (Local Dev)`
   - Homepage URL: `http://127.0.0.1:8000`
   - **Authorization callback URL:** `http://127.0.0.1:8000/accounts/github/login/callback/`
3. **App 2 — PythonAnywhere Production:**
   - Application name: `PulseNote`
   - Homepage URL: `https://<your-username>.pythonanywhere.com`
   - **Authorization callback URL:** `https://<your-username>.pythonanywhere.com/accounts/github/login/callback/`
4. For each app, click **Generate a new client secret** and copy these two values into the matching `.env`:
   ```dotenv
   GITHUB_CLIENT_ID=<your-github-client-id>
   GITHUB_CLIENT_SECRET=<your-github-client-secret>
   ```

### 3.3 `.env.example` Additions
```dotenv
# Optional OAuth2 social login credentials (leave blank to disable provider buttons)
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
GITHUB_CLIENT_ID=
GITHUB_CLIENT_SECRET=
```

---

## 4. Security Checklist (Zero-Hole OAuth2 Hardening)

| Risk | Mitigation in This Plan |
| --- | --- |
| **Login CSRF** (attacker forces victim into attacker's account) | `SOCIALACCOUNT_LOGIN_ON_GET = False`; all social login buttons are CSRF-protected `POST` forms (`{% csrf_token %}`). |
| **Authorization Code Interception** | Google PKCE enabled (`OAUTH_PKCE_ENABLED = True`); `allauth` validates cryptographic `state` parameter on every callback. |
| **Pre-Account Takeover via Unverified Email** | `SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = False`; unverified local accounts are never silently hijacked by an OAuth login. |
| **Excessive OAuth Scopes** | Minimal scopes only: Google `["profile", "email"]`, GitHub `["read:user", "user:email"]`. |
| **Token Leakage at Rest** | `SOCIALACCOUNT_STORE_TOKENS = False` (no OAuth tokens persisted in SQLite). |
| **HTTP Redirect URI Mismatch in Prod** | `ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https"` when `not DEBUG`, paired with `SECURE_PROXY_SSL_HEADER` and PythonAnywhere **Force HTTPS**. |
| **Secret Leakage** | Secrets loaded exclusively from `.env` (gitignored); zero hardcoded credentials in `settings.py` or DB fixtures. |
| **Lockout on Disconnect** | `allauth` `/accounts/3rdparty/` prevents disconnecting the user's sole social login if they have not set a local password. |

---

## 5. Phased Implementation Plan (`django_builder` → `qa_auditor` → `release_ops`)

1. **Phase 1 — Dependencies, Settings & Migrations:**
   - Install `django-allauth[socialaccount]>=65.0,<66.0` into `.venv` and update `requirements.txt`.
   - Configure `INSTALLED_APPS`, `MIDDLEWARE`, `AUTHENTICATION_BACKENDS`, env-driven `SOCIALACCOUNT_PROVIDERS`, security settings, and `accounts/context_processors.py`.
   - Fix `signup_view()` `login(..., backend=...)` and mount `allauth.urls` in `config/urls.py`.
   - Run `manage.py migrate` (applies `allauth`'s `account` and `socialaccount` tables cleanly without resetting `todos` or `accounts`!).
2. **Phase 2 — Forms, Social Login Buttons & Bootstrap Templates:**
   - Add optional unique email to `SignUpForm` and Username-or-Email support to `LoginForm`.
   - Add CSRF-protected `POST` Google & GitHub buttons to `templates/accounts/login.html` and `signup.html`.
   - Create Bootstrap 5.3 + Dark Mode templates in `templates/socialaccount/{login,signup,connections,authentication_error}.html` and add a **Connected Accounts** link in `base.html`.
3. **Phase 3 — Automated Tests, QA Audit & Docs:**
   - Add tests in `accounts/tests.py`:
     - Provider buttons hidden when env vars are unset and rendered as `POST` + CSRF forms when set (`override_settings`).
     - `GET /accounts/google/login/` does not auto-redirect (enforces `SOCIALACCOUNT_LOGIN_ON_GET = False`).
     - Local signup still requires/labels `Username`, accepts optional unique email, rejects duplicate email, and allows login with either username or email.
     - Authenticated user can view `/accounts/3rdparty/` (unauthenticated redirects to login).
     - All existing 37 tests + new OAuth tests pass 100%.
   - Update `.env.example`, `README.md` (with Google/GitHub setup + PythonAnywhere notes), and `production_artifacts/audit_report.md` (`@qa_auditor`).
