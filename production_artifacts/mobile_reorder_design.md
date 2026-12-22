# Design Spec — Unified Desktop & Mobile Touch Drag-and-Drop Reordering

**Role:** Product & Spec Architect (`spec_lead`)  
**Status:** Approved & Implemented (revised per user feedback — no extra Move Up/Down buttons)  
**Target Codebase Directory:** `app_build/`  
**Related Specs:** `production_artifacts/spec.md`, `production_artifacts/audit_report.md`

---

## 1. Root Cause Analysis

1. Native HTML5 Drag-and-Drop (`draggable="true"`, `dragstart`, `dragover`, `drop`) does **not** fire on touch devices or in browser phone emulation (DevTools Device Toolbar).
2. Restricting touch handlers solely to `.drag-handle` also failed when dragging anywhere else on the item row, because `.todo-item` lacked `touch-action: none` and browsers cancelled touch moves into page scrolling.

---

## 2. Unified Solution (No Extra Buttons, Identical Desktop & Phone Dragging)

Replace native HTML5 `draggable="true"` with a single **vanilla Pointer Events + Touch Events drag engine** (`app_build/static/todos/dnd.js`) directly on `.todo-item` rows, posting to the exact existing **`POST /lists/<pk>/reorder/`** endpoint (`{"ordered_ids": [...]}` + `X-CSRFToken`):

- **Drag anywhere on any `.todo-item` row** on desktop mouse, DevTools phone emulation, and real iOS/Android phones—with **no extra up/down buttons**.
- **Interactive controls stay clickable/tappable:** `button`, `a`, `input`, `textarea`, and `select` elements are ignored by drag initiation and styled with `touch-action: manipulation`.
- **Scroll-lock during item drag:** `.todo-item` sets `touch-action: none` and `touchmove` (`{ passive: false }`) calls `preventDefault()` while a row drag is active so mobile browsers and DevTools phone mode never hijack vertical drags into scrolling.
- **Smooth live reordering + edge snapping:** After crossing a `4px` vertical movement threshold, the dragged row highlights (`.dragging`) and reorders live above/below sibling rows (including snapping above the first item or below the last item).
- **Strict invariants preserved:** Reorder calls `POST /lists/<pk>/reorder/` (`bulk_update(["position"])` inside `transaction.atomic()`), never mutates `is_done`, rolls back DOM order on failed requests or `Escape`/`cancel`, and keeps clean responsive mobile row wrapping (`flex-wrap flex-sm-nowrap`).
