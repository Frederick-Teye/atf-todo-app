(function () {
  "use strict";

  function getCsrfToken() {
    const cookieMatch = document.cookie
      .split(";")
      .map((part) => part.trim())
      .find((part) => part.startsWith("csrftoken="));
    if (cookieMatch) {
      return decodeURIComponent(cookieMatch.slice("csrftoken=".length));
    }
    const tokenInput = document.querySelector('input[name="csrfmiddlewaretoken"]');
    return tokenInput ? tokenInput.value : "";
  }

  function updateCounts(openCount, totalCount) {
    const openBadge = document.getElementById("open-count-badge");
    if (openBadge && typeof openCount === "number") {
      openBadge.textContent = `${openCount} open`;
    }
    const totalText = document.getElementById("total-count-text");
    if (totalText && typeof totalCount === "number") {
      const label = totalCount === 1 ? "item" : "items";
      totalText.textContent = `(${totalCount} ${label})`;
    }
  }

  function showAlert(message) {
    const alertEl = document.getElementById("reorder-alert");
    if (!alertEl) return;
    alertEl.textContent = message;
    alertEl.classList.remove("d-none");
  }

  function clearAlert() {
    const alertEl = document.getElementById("reorder-alert");
    if (!alertEl) return;
    alertEl.textContent = "";
    alertEl.classList.add("d-none");
  }

  function announceStatus(message) {
    const statusEl = document.getElementById("reorder-status");
    if (!statusEl) return;
    statusEl.textContent = "";
    window.setTimeout(() => {
      statusEl.textContent = message;
    }, 50);
  }

  function syncMoveButtons() {
    const listEl = document.getElementById("todo-items-list");
    if (!listEl) return;
    const items = Array.from(listEl.querySelectorAll(".todo-item"));
    items.forEach((item, index) => {
      const upBtn = item.querySelector(".move-item-up-btn");
      const downBtn = item.querySelector(".move-item-down-btn");
      if (upBtn) {
        upBtn.disabled = index === 0;
      }
      if (downBtn) {
        downBtn.disabled = index === items.length - 1;
      }
    });
  }

  function initDragAndDrop() {
    const listEl = document.getElementById("todo-items-list");
    if (!listEl) return;

    const reorderUrl = listEl.dataset.reorderUrl;
    if (!reorderUrl) return;

    let draggedItem = null;
    let previousOrder = [];
    let didDrop = false;
    let isSaving = false;
    let suppressDrag = false;

    let touchDraggedItem = null;
    let touchSnapshot = [];
    let activePointerId = null;
    let activeHandle = null;

    function getOrderedItems() {
      return Array.from(listEl.querySelectorAll(".todo-item"));
    }

    function getOrderedIds(elements) {
      return elements.map((el) => Number(el.dataset.itemId));
    }

    function restoreOrder(elements) {
      elements.forEach((el) => {
        listEl.appendChild(el);
      });
      syncMoveButtons();
    }

    function clearDragOverHighlights() {
      getOrderedItems().forEach((el) => el.classList.remove("drag-over"));
    }

    async function persistOrder(snapshot) {
      const currentOrder = getOrderedItems();
      const prevIds = getOrderedIds(snapshot);
      const nextIds = getOrderedIds(currentOrder);

      const orderChanged =
        prevIds.length === nextIds.length &&
        prevIds.some((id, idx) => id !== nextIds[idx]);

      if (!orderChanged) {
        syncMoveButtons();
        return;
      }

      isSaving = true;
      clearAlert();

      try {
        const response = await fetch(reorderUrl, {
          method: "POST",
          credentials: "same-origin",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": getCsrfToken(),
            Accept: "application/json",
          },
          body: JSON.stringify({ ordered_ids: nextIds }),
        });

        let data = null;
        try {
          data = await response.json();
        } catch (_err) {
          data = null;
        }

        if (!response.ok || !data || data.status !== "ok") {
          restoreOrder(snapshot);
          const errorMessage =
            (data && data.error) ||
            "Could not save the new task order. Previous order restored.";
          showAlert(errorMessage);
          announceStatus(errorMessage);
          return;
        }

        syncMoveButtons();
        updateCounts(data.open_count, data.total_count);
        announceStatus("Task priority order saved.");
      } catch (_err) {
        restoreOrder(snapshot);
        const message =
          "Network error while saving task order. Previous order restored.";
        showAlert(message);
        announceStatus(message);
      } finally {
        isSaving = false;
      }
    }

    // --- Desktop mouse HTML5 Drag-and-Drop ---
    listEl.addEventListener("pointerdown", (event) => {
      const interactive = event.target.closest("button, a, input, textarea, select");
      suppressDrag = Boolean(interactive);

      // Touch / pen drag initiated on the drag handle
      if (event.pointerType !== "mouse") {
        const handle = event.target.closest(".drag-handle");
        const item = handle ? handle.closest(".todo-item") : null;
        if (!handle || !item || isSaving || touchDraggedItem) return;

        event.preventDefault();
        suppressDrag = true;
        touchDraggedItem = item;
        touchSnapshot = getOrderedItems();
        activePointerId = event.pointerId;
        activeHandle = handle;

        item.classList.add("dragging", "touch-dragging");
        try {
          handle.setPointerCapture(event.pointerId);
        } catch (_err) {
          // Ignore if pointer capture is unsupported in emulated environments
        }
      }
    });

    listEl.addEventListener("pointerup", () => {
      if (!touchDraggedItem) {
        suppressDrag = false;
      }
    });

    window.addEventListener("pointermove", (event) => {
      if (!touchDraggedItem || event.pointerId !== activePointerId) return;
      event.preventDefault();

      const items = getOrderedItems();
      if (items.length < 2) return;

      const firstItem = items[0];
      const lastItem = items[items.length - 1];
      if (firstItem !== touchDraggedItem && event.clientY < firstItem.getBoundingClientRect().top) {
        firstItem.before(touchDraggedItem);
        syncMoveButtons();
        return;
      }
      if (lastItem !== touchDraggedItem && event.clientY > lastItem.getBoundingClientRect().bottom) {
        lastItem.after(touchDraggedItem);
        syncMoveButtons();
        return;
      }

      for (const sibling of items) {
        if (sibling === touchDraggedItem) continue;
        const rect = sibling.getBoundingClientRect();
        const midpoint = rect.top + rect.height / 2;
        if (event.clientY >= rect.top && event.clientY <= rect.bottom) {
          if (event.clientY < midpoint) {
            sibling.before(touchDraggedItem);
          } else {
            sibling.after(touchDraggedItem);
          }
          syncMoveButtons();
          break;
        }
      }
    });

    async function finishTouchDrag(cancelled) {
      if (!touchDraggedItem) return;

      const item = touchDraggedItem;
      const snapshot = touchSnapshot.slice();
      const pointerId = activePointerId;
      const handle = activeHandle;

      touchDraggedItem = null;
      touchSnapshot = [];
      activePointerId = null;
      activeHandle = null;
      suppressDrag = false;

      item.classList.remove("dragging", "touch-dragging");
      if (handle && pointerId !== null) {
        try {
          handle.releasePointerCapture(pointerId);
        } catch (_err) {
          // Ignore if already released
        }
      }

      if (cancelled) {
        restoreOrder(snapshot);
        return;
      }

      await persistOrder(snapshot);
    }

    window.addEventListener("pointerup", (event) => {
      if (touchDraggedItem && event.pointerId === activePointerId) {
        finishTouchDrag(false);
      }
    });

    window.addEventListener("pointercancel", (event) => {
      if (touchDraggedItem && event.pointerId === activePointerId) {
        finishTouchDrag(true);
      }
    });

    listEl.addEventListener("dragstart", (event) => {
      const item = event.target.closest(".todo-item");
      if (!item || isSaving || suppressDrag || touchDraggedItem) {
        event.preventDefault();
        return;
      }

      draggedItem = item;
      previousOrder = getOrderedItems();
      didDrop = false;
      item.classList.add("dragging");

      if (event.dataTransfer) {
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", item.dataset.itemId || "");
      }
    });

    listEl.addEventListener("dragover", (event) => {
      if (!draggedItem) return;
      event.preventDefault();
      if (event.dataTransfer) {
        event.dataTransfer.dropEffect = "move";
      }

      const target = event.target.closest(".todo-item");
      if (!target || target === draggedItem) return;

      clearDragOverHighlights();
      target.classList.add("drag-over");

      const rect = target.getBoundingClientRect();
      const insertAfter = event.clientY > rect.top + rect.height / 2;
      if (insertAfter) {
        target.after(draggedItem);
      } else {
        target.before(draggedItem);
      }
    });

    listEl.addEventListener("drop", (event) => {
      if (!draggedItem) return;
      event.preventDefault();
      didDrop = true;
      clearDragOverHighlights();
    });

    listEl.addEventListener("dragend", async () => {
      clearDragOverHighlights();
      if (!draggedItem) return;

      draggedItem.classList.remove("dragging");
      draggedItem = null;
      suppressDrag = false;

      if (!didDrop) {
        restoreOrder(previousOrder);
        return;
      }

      await persistOrder(previousOrder.slice());
    });

    // --- One-tap & keyboard Move Up / Move Down buttons ---
    listEl.addEventListener("click", async (event) => {
      const moveBtn = event.target.closest(".move-item-up-btn, .move-item-down-btn");
      if (!moveBtn || moveBtn.disabled || isSaving) return;

      const item = moveBtn.closest(".todo-item");
      if (!item) return;

      const isUp = moveBtn.classList.contains("move-item-up-btn");
      const targetSibling = isUp
        ? item.previousElementSibling
        : item.nextElementSibling;
      if (!targetSibling || !targetSibling.classList.contains("todo-item")) return;

      const snapshot = getOrderedItems();
      if (isUp) {
        targetSibling.before(item);
      } else {
        targetSibling.after(item);
      }

      syncMoveButtons();
      await persistOrder(snapshot);

      if (!moveBtn.disabled) {
        moveBtn.focus();
      } else {
        const fallbackBtn = item.querySelector(
          isUp ? ".move-item-down-btn" : ".move-item-up-btn"
        );
        if (fallbackBtn && !fallbackBtn.disabled) {
          fallbackBtn.focus();
        }
      }
    });

    syncMoveButtons();
  }

  function initCompletionToggles() {
    const listEl = document.getElementById("todo-items-list");
    if (!listEl) return;

    listEl.addEventListener("submit", async (event) => {
      const form = event.target.closest(".toggle-item-form");
      if (!form) return;

      event.preventDefault();
      clearAlert();

      const button = form.querySelector(".todo-check-btn");
      const itemEl = form.closest(".todo-item");
      const titleEl = itemEl ? itemEl.querySelector(".todo-item-title") : null;
      const iconEl = button ? button.querySelector(".todo-check-icon") : null;

      if (button) {
        button.disabled = true;
      }

      try {
        const response = await fetch(form.action, {
          method: "POST",
          credentials: "same-origin",
          headers: {
            "X-CSRFToken": getCsrfToken(),
            Accept: "application/json",
            "X-Requested-With": "XMLHttpRequest",
          },
        });

        if (response.redirected) {
          window.location.href = response.url;
          return;
        }

        if (!response.ok) {
          showAlert("Could not update task completion status. Please try again.");
          return;
        }

        const data = await response.json();
        const isDone = Boolean(data.is_done);

        if (itemEl) {
          itemEl.classList.toggle("todo-item-done", isDone);
        }
        if (titleEl) {
          titleEl.classList.toggle("text-decoration-line-through", isDone);
          titleEl.classList.toggle("text-body-secondary", isDone);
        }
        if (button) {
          button.classList.toggle("btn-success", isDone);
          button.classList.toggle("btn-outline-secondary", !isDone);
          button.setAttribute("aria-pressed", isDone ? "true" : "false");
          const itemTitle = button.dataset.itemTitle || "task";
          button.setAttribute(
            "aria-label",
            `Mark '${itemTitle}' as ${isDone ? "incomplete" : "complete"}`
          );
        }
        if (iconEl) {
          iconEl.textContent = isDone ? "\u2713" : "\u00A0";
        }

        updateCounts(data.open_count, data.total_count);
      } catch (_err) {
        showAlert("Network error while updating task status. Please try again.");
      } finally {
        if (button) {
          button.disabled = false;
        }
      }
    });
  }

  function initItemDeletes() {
    const listEl = document.getElementById("todo-items-list");
    if (!listEl) return;

    listEl.addEventListener("submit", async (event) => {
      const form = event.target.closest(".delete-item-form");
      if (!form) return;

      event.preventDefault();
      clearAlert();

      const button = form.querySelector('button[type="submit"]');
      const itemEl = form.closest(".todo-item");
      if (button) {
        button.disabled = true;
      }

      try {
        const response = await fetch(form.action, {
          method: "DELETE",
          credentials: "same-origin",
          headers: {
            "X-CSRFToken": getCsrfToken(),
            Accept: "application/json",
            "X-Requested-With": "XMLHttpRequest",
          },
        });

        let data = null;
        try {
          data = await response.json();
        } catch (_err) {
          data = null;
        }

        if (response.status === 401) {
          showAlert("Your session has expired. Please log in again.");
          return;
        }

        if (!response.ok || !data) {
          const message =
            (data && data.error) || "Could not delete task. Please try again.";
          showAlert(message);
          return;
        }

        if (itemEl) {
          itemEl.remove();
        }
        syncMoveButtons();
        updateCounts(data.open_count, data.total_count);
        announceStatus("Task deleted.");

        if (data.total_count === 0) {
          window.location.reload();
        }
      } catch (_err) {
        showAlert("Network error while deleting task. Please try again.");
      } finally {
        if (button && button.isConnected) {
          button.disabled = false;
        }
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initDragAndDrop();
    initCompletionToggles();
    initItemDeletes();
  });
})();
