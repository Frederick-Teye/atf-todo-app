# Plan — UI Polish (Emoji Theme Toggle, Social Login Placement & Bootstrap Icons) + Due Date Guard

**Role:** Product & Spec Architect (`spec_lead`)  
**Status:** Approved (implementing Smart Guard for past due dates + UI polish)  
**Target Codebase Directory:** `app_build/`

---

## 1. Sun & Moon Emoji Theme Toggle (`base.html`, `theme.js`)

Replace the `"Dark mode"` / `"Light mode"` button text with compact sun/moon emojis while preserving full screen-reader accessibility:
- **In Light Mode:** Show `🌙` (`title="Switch to dark mode"`, `aria-label="Switch to dark mode"`, `aria-pressed="false"`).
- **In Dark Mode:** Show `☀️` (`title="Switch to light mode"`, `aria-label="Switch to light mode"`, `aria-pressed="true"`).
- Wrap the emoji in `<span id="theme-toggle-icon" aria-hidden="true">🌙</span>` so screen readers announce the clear `aria-label` instead of reading emoji unicode names.
- Update `app_build/static/todos/theme.js` to toggle `#theme-toggle-icon` between `"☀️"` (when dark) and `"🌙"` (when light).

---

## 2. Social Login Below Password Form + Bootstrap Icons (`login.html`, `signup.html`, `connections.html`, `base.html`)

### 2.1 Load Official Bootstrap Icons CDN (`base.html`)
Add the official Bootstrap Icons 1.11.3 stylesheet in `app_build/templates/base.html`:
```html
<link
  rel="stylesheet"
  href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css"
/>
```
*(Bootstrap Icons natively includes `bi-google` and `bi-github`, inherits `currentColor` automatically in both light and dark modes, and needs zero custom asset maintenance.)*

### 2.2 Reorder & Restyle `templates/accounts/login.html` and `templates/accounts/signup.html`
On **both** `/accounts/login/` and `/accounts/signup/`:
1. Render the local credential form (**Username / Email + Password** on login; **Username + Email + Password + Confirm Password** on signup) and its primary submit button **first**.
2. Below the primary submit button (when `GOOGLE_OAUTH_ENABLED or GITHUB_OAUTH_ENABLED`), render a horizontal divider (`or continue with`).
3. Render the CSRF-protected `POST` social buttons **below the divider**, replacing `G` / `GH` with official Bootstrap Icons:
   - Google: `<i class="bi bi-google" aria-hidden="true"></i> <span>Continue with Google</span>`
   - GitHub: `<i class="bi bi-github" aria-hidden="true"></i> <span>Continue with GitHub</span>`
4. Keep the bottom account-switch link (`Create one` / `Log in`) at the bottom of the card.
5. Also add the matching `<i class="bi bi-google">` / `<i class="bi bi-github">` icons to `Connect Google` / `Connect GitHub` buttons in `app_build/templates/socialaccount/connections.html` for visual consistency.

---

## 3. Assessment & Plan: Preventing Past Due Dates

### Product & Security Trade-Off Analysis
Blocking past dates is useful to prevent accidental scheduling typos, **provided we avoid two classic pitfalls**:
1. **Editing an already-overdue task:** If a task was created last week (`due_date = Dec 20`) and is now overdue today (`Dec 23`), blindly rejecting `due_date < today` on edit would **lock users out of fixing a typo in the task's title** unless they also move the due date.
2. **UTC vs. user local timezone:** Because the server runs in `UTC`, a strict server check against `timezone.localdate()` could reject a user's local "today" if their timezone is behind UTC (e.g., late evening in UTC-5 when server UTC is already tomorrow).

### Recommended Rule (Smart Guard — Prevents Typos Without Breaking Overdue Edits)
- **HTML date picker (`TodoItemForm`):** Set `min` to `timezone.localdate().isoformat()` on the date input when creating a new task (grays out past dates in browser date pickers).
- **Server-side validation (`TodoItemForm.clean_due_date()`):**
  - On **new items** (`not self.instance.pk`): if `due_date` is provided and `due_date < timezone.localdate()`, raise `ValidationError("Due date cannot be in the past.")`.
  - On **existing items** (`self.instance.pk`): if the user **keeps** the existing past `due_date` unchanged while editing the title, **allow it**; if the user **changes** `due_date` to a new past date (`due_date < timezone.localdate()`), reject it with `"Due date cannot be in the past."`.
- **Overdue highlighting remains intact:** Tasks whose due date passes over time (and existing overdue items created in tests via `TodoItem.objects.create(...)`) still trigger `is_overdue=True` and the red `Overdue` highlight automatically.

*(Alternative if you want zero UTC timezone edge cases: apply `min` on the `<input type="date">` in the UI only, without hard server rejection. Please confirm which option you prefer!)*

---

## 4. Files to Update & Verification Checklist (`django_builder`)

- `app_build/templates/base.html` — add Bootstrap Icons CDN; change theme button label to `🌙` / `☀️` with `aria-hidden="true"` + clear `aria-label`.
- `app_build/static/todos/theme.js` — toggle `#theme-toggle-icon` between `"☀️"` and `"🌙"`.
- `app_build/templates/accounts/login.html` & `app_build/templates/accounts/signup.html` — move social login forms below the local form; use `bi-google` and `bi-github`.
- `app_build/templates/socialaccount/connections.html` — add `bi-google` and `bi-github` icons.
- `app_build/todos/forms.py` — add smart `clean_due_date()` + `min` attribute (if approved).
- `app_build/todos/tests.py` & `app_build/accounts/tests.py`:
  - Verify `bi-google` and `bi-github` render below the local `<form>` on both `/accounts/login/` and `/accounts/signup/`.
  - Verify `#theme-toggle-icon` renders `🌙` (not `"Dark mode"` text) while keeping `aria-label="Switch to dark mode"`.
  - Verify past `due_date` is rejected (`400`) on new item creation, while editing the title of an already-overdue item (keeping its existing `due_date`) succeeds (`302`), and overdue highlighting still renders properly.
  - Run `node --check`, `manage.py check`, and full `manage.py test accounts todos`.
