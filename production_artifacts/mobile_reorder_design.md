# Design Spec — Mobile, Touch & Keyboard Priority Reordering

**Role:** Product & Spec Architect (`spec_lead`)  
**Status:** Approved (proceeding with `app_build/` implementation)  
**Target Codebase Directory:** `app_build/`  
**Related Specs:** `production_artifacts/spec.md`, `production_artifacts/audit_report.md`

---

## 1. Root Cause Analysis

When switching a desktop browser to phone screen emulation (DevTools Device Toolbar) or using a real phone/tablet:
1. Browsers switch from mouse input to **touch input** (`touchstart`/`touchmove` and `pointerType === "touch"`).
2. **Native HTML5 Drag-and-Drop (`draggable="true"`, `dragstart`, `dragover`, `drop`) does not fire on touch devices or in browser phone emulation**—the browser treats touch drags as vertical page scrolling instead.
3. Additionally, on narrow phone screens (`320px–375px`), keeping the drag handle, checkbox, title, and action buttons on one non-wrapping row crowds long task titles.

---

## 2. Solution Overview (Zero New Dependencies, Same Backend Contract)

Support mobile/phone priority reordering through **two complementary mechanisms**, both posting to the exact existing **`POST /lists/<pk>/reorder/`** endpoint (`{"ordered_ids": [...]}` + `X-CSRFToken`), preserving strict `position` vs. `is_done` separation and rollback-on-failure:

1. **Touch/Pointer Dragging on the Drag Handle (`.drag-handle`):**
   - Keeps desktop mouse HTML5 Drag-and-Drop unchanged.
   - Adds vanilla **Pointer Events** (`pointerdown`, `pointermove`, `pointerup`, `pointercancel`) for touch/pen pointers (`event.pointerType !== "mouse"`) initiated on `.drag-handle`.
   - Sets CSS `touch-action: none` **strictly on `.drag-handle`** (with a comfortable touch target size, e.g., `44px × 44px` minimum tap area on mobile) so dragging the handle reorders smoothly while touching anywhere else on the page still scrolls normally.
2. **One-Tap Accessible Move Up (`↑`) & Move Down (`↓`) Buttons:**
   - Adds accessible `Move up` and `Move down` `<button type="button">` controls on each task row so phone users, keyboard-only users, and screen-reader users can reprioritize items reliably with a single tap/keypress.
   - Automatically disables `Move up` on the first item and `Move down` on the last item (updated on page load, after every reorder, and after every AJAX item deletion).
3. **Cleaner Mobile Row Layout (`flex-wrap flex-sm-nowrap`):**
   - Allows action buttons (`↑`, `↓`, `Edit`, `Delete`) to wrap neatly below the task title on extra-small phone screens (`< 576px`) while staying single-row on `sm+` screens, preventing cramped text or horizontal overflow.

---

## 3. Exact File-by-File Implementation Plan (`django_builder`)

### 3.1 Backend (`app_build/todos/views.py`)
- **No backend changes required.** Both touch-drag and `↑`/`↓` buttons reuse `POST /lists/<int:pk>/reorder/` verbatim (existing ownership scoping `404`, explicit `401` JSON, CSRF validation, exact ID-set validation `400`, and atomic `bulk_update(["position"])` without touching `is_done`).

### 3.2 Template (`app_build/templates/todos/list_detail.html`)
1. Update the hint text above `#todo-items-list`:
   - *"Drag the handle or use the up/down buttons to reprioritize tasks. Reordering changes priority order only and never marks tasks complete."*
2. Update each `<li class="list-group-item ... todo-item">` to use responsive wrapping:
   - `class="list-group-item d-flex flex-wrap flex-sm-nowrap align-items-center justify-content-between gap-2 todo-item{% if item.is_done %} todo-item-done{% endif %}"`
3. Give `.drag-handle` a touch-friendly hit area (still `aria-hidden="true"` since keyboard/screen-reader users use the Move Up / Move Down buttons).
4. In the right-hand actions group, add a compact Bootstrap `btn-group btn-group-sm` before `Edit` and `Delete`:
   ```html
   <div class="btn-group btn-group-sm" role="group" aria-label="Reorder '{{ item.title }}'">
     <button
       type="button"
       class="btn btn-outline-secondary move-item-up-btn"
       aria-label="Move '{{ item.title }}' up"
       title="Move up"
       {% if forloop.first %}disabled{% endif %}
     >
       <span aria-hidden="true">&#8593;</span>
     </button>
     <button
       type="button"
       class="btn btn-outline-secondary move-item-down-btn"
       aria-label="Move '{{ item.title }}' down"
       title="Move down"
       {% if forloop.last %}disabled{% endif %}
     >
       <span aria-hidden="true">&#8595;</span>
     </button>
   </div>
   ```

### 3.3 Styles (`app_build/static/todos/app.css`)
- Style `.drag-handle` with:
  - `touch-action: none;` *(prevents browser scroll hijacking during touch drag on the handle only)*
  - `display: inline-flex; align-items: center; justify-content: center; min-width: 2.25rem; min-height: 2.25rem;` *(comfortable mobile touch target)*
- Add `.todo-item.touch-dragging` visual highlight (subtle elevation/border highlight while dragging on touch screens).

### 3.4 Client JavaScript (`app_build/static/todos/dnd.js`)
Refactor persistence inside `initDragAndDrop()` into a single shared helper `persistOrder(snapshot)` used by all three reorder paths:
1. **Shared `persistOrder(snapshot)` helper:**
   - Computes `prevIds` vs `nextIds`; returns immediately if unchanged.
   - Guards against concurrent saves with `isSaving`.
   - Sends `fetch(reorderUrl, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-CSRFToken": getCsrfToken(), Accept: "application/json" }, body: JSON.stringify({ ordered_ids: nextIds }) })`.
   - On failure (`!response.ok`, network error, or invalid JSON): restores DOM to `snapshot`, re-syncs Move Up/Down disabled states (`syncMoveButtons()`), displays `#reorder-alert`, and announces error in `#reorder-status`.
   - On success: updates counts (`updateCounts(data.open_count, data.total_count)`), calls `syncMoveButtons()`, and announces `"Task priority order saved."` in `#reorder-status`.
2. **`syncMoveButtons()` helper:**
   - Iterates current `.todo-item` rows: sets `.move-item-up-btn.disabled = (idx === 0)` and `.move-item-down-btn.disabled = (idx === items.length - 1)`.
   - Called on initial load, after every reorder (success or rollback), and after every AJAX item deletion in `initItemDeletes()`.
3. **Desktop Mouse HTML5 Drag-and-Drop:**
   - Unchanged (`dragstart`, `dragover`, `drop`, `dragend`), calling `persistOrder(snapshot)`.
4. **Touch/Pen Pointer Drag-and-Drop on `.drag-handle`:**
   - On `pointerdown` where `event.pointerType !== "mouse"` and `event.target.closest(".drag-handle")`:
     - If `isSaving`, return.
     - `event.preventDefault()`, capture pointer (`handle.setPointerCapture(event.pointerId)`), snapshot `touchSnapshot = getOrderedItems()`, set `touchDraggedItem = item`, add `.dragging` + `.touch-dragging`.
   - On `pointermove` while `touchDraggedItem` is active:
     - `event.preventDefault()`.
     - Compare `event.clientY` against sibling `.todo-item` bounding boxes (`getBoundingClientRect()`):
       - If cursor moves above a preceding item's vertical midpoint, call `sibling.before(touchDraggedItem)`.
       - If cursor moves below a following item's vertical midpoint, call `sibling.after(touchDraggedItem)`.
   - On `pointerup`: release pointer capture, remove dragging classes, call `await persistOrder(touchSnapshot)`.
   - On `pointercancel`: release pointer capture, remove dragging classes, call `restoreOrder(touchSnapshot)` and `syncMoveButtons()` (no network call).
5. **Move Up / Move Down Button Click Handler:**
   - On `click` on `.move-item-up-btn` or `.move-item-down-btn`:
     - If `isSaving` or button is disabled, return.
     - Snapshot `previousOrder = getOrderedItems()`.
     - For Up: move `item` before `item.previousElementSibling` (if it is a `.todo-item`).
     - For Down: move `item` after `item.nextElementSibling` (if it is a `.todo-item`).
     - Call `syncMoveButtons()` immediately for responsive feedback, then `await persistOrder(previousOrder)`.
     - Keep keyboard focus cleanly on the moved item's button (if still enabled, else the sibling reorder button).
6. **Zero Auto-Completion Invariant:** None of the drag, touch, or move-button handlers ever inspect or mutate `.todo-check-btn` or `is_done`.

---

## 4. Acceptance & Verification Checklist

- [ ] **Phone Emulation / Touch Drag:** In browser DevTools phone viewport (`375×667`), pressing and dragging the `⋮⋮` handle smoothly moves an item above/below sibling items and persists across full page reload (`POST /lists/<pk>/reorder/` returns `200`).
- [ ] **Page Scrolling Unblocked:** Touch-scrolling anywhere outside `.drag-handle` scrolls the page normally.
- [ ] **One-Tap Move Up / Down:** Tapping `↑` or `↓` moves the item one slot, updates disabled states on first/last items, persists via `POST /lists/<pk>/reorder/`, and never mutates `is_done`.
- [ ] **Rollback on Failure:** If `POST /lists/<pk>/reorder/` fails, DOM order and button disabled states roll back to pre-move order and `#reorder-alert` displays an error.
- [ ] **Desktop Mouse DnD Unchanged:** Standard desktop mouse drag-and-drop continues working identically.
- [ ] **Mobile Layout (`375px`):** No horizontal overflow; long task titles wrap cleanly with accessible `aria-label` on `Move '<title>' up` and `Move '<title>' down`.
- [ ] **Automated Tests:** Template test in `todos/tests.py` verifies `move-item-up-btn` (disabled on first item only) and `move-item-down-btn` (disabled on last item only) render with proper `aria-label` attributes, and all existing + new tests pass (`manage.py test accounts todos -v 2`).
