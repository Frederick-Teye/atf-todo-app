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
    if (typeof openCount === "number" && typeof totalCount === "number") {
      const doneCount = Math.max(0, totalCount - openCount);
      const allEl = document.getElementById("filter-all-count");
      const openEl = document.getElementById("filter-open-count");
      const doneEl = document.getElementById("filter-done-count");
      const clearCountEl = document.getElementById("clear-completed-count");
      const clearBtn = document.getElementById("clear-completed-btn");

      if (allEl) allEl.textContent = String(totalCount);
      if (openEl) openEl.textContent = String(openCount);
      if (doneEl) doneEl.textContent = String(doneCount);
      if (clearCountEl) clearCountEl.textContent = String(doneCount);
      if (clearBtn) {
        clearBtn.classList.toggle("d-none", doneCount === 0);
      }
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

  function initDragAndDrop() {
    const listEl = document.getElementById("todo-items-list");
    if (!listEl) return;

    const reorderUrl = listEl.dataset.reorderUrl;
    if (!reorderUrl || listEl.dataset.reorderEnabled === "false") return;

    const DRAG_THRESHOLD_PX = 4;

    let activeMode = null; // "pointer" | "touch" | null
    let activeItem = null;
    let activePointerId = null;
    let activeTouchId = null;
    let startY = 0;
    let isDragging = false;
    let snapshot = [];
    let isSaving = false;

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
    }

    function isInteractiveTarget(target) {
      return Boolean(
        target && target.closest("button, a, input, textarea, select")
      );
    }

    function moveItemToClientY(clientY) {
      if (!activeItem) return;
      const items = getOrderedItems();
      if (items.length < 2) return;

      const firstItem = items[0];
      const lastItem = items[items.length - 1];

      if (
        firstItem !== activeItem &&
        clientY < firstItem.getBoundingClientRect().top
      ) {
        firstItem.before(activeItem);
        return;
      }

      if (
        lastItem !== activeItem &&
        clientY > lastItem.getBoundingClientRect().bottom
      ) {
        lastItem.after(activeItem);
        return;
      }

      for (const sibling of items) {
        if (sibling === activeItem) continue;
        const rect = sibling.getBoundingClientRect();
        if (clientY >= rect.top && clientY <= rect.bottom) {
          const midpoint = rect.top + rect.height / 2;
          if (clientY < midpoint) {
            sibling.before(activeItem);
          } else {
            sibling.after(activeItem);
          }
          break;
        }
      }
    }

    async function persistOrder(prevOrder) {
      const currentOrder = getOrderedItems();
      const prevIds = getOrderedIds(prevOrder);
      const nextIds = getOrderedIds(currentOrder);

      const orderChanged =
        prevIds.length === nextIds.length &&
        prevIds.some((id, idx) => id !== nextIds[idx]);

      if (!orderChanged) {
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
          restoreOrder(prevOrder);
          const errorMessage =
            (data && data.error) ||
            "Could not save the new task order. Previous order restored.";
          showAlert(errorMessage);
          announceStatus(errorMessage);
          return;
        }

        updateCounts(data.open_count, data.total_count);
        announceStatus("Task priority order saved.");
      } catch (_err) {
        restoreOrder(prevOrder);
        const message =
          "Network error while saving task order. Previous order restored.";
        showAlert(message);
        announceStatus(message);
      } finally {
        isSaving = false;
      }
    }

    function beginDrag(mode, item, clientY, pointerId, touchId) {
      activeMode = mode;
      activeItem = item;
      activePointerId = pointerId;
      activeTouchId = touchId;
      startY = clientY;
      isDragging = false;
      snapshot = getOrderedItems();
    }

    function updateDrag(clientY, event) {
      if (!activeItem) return;

      if (!isDragging) {
        if (Math.abs(clientY - startY) < DRAG_THRESHOLD_PX) {
          return;
        }
        isDragging = true;
        activeItem.classList.add("dragging");
        listEl.classList.add("is-reordering");
      }

      if (event && event.cancelable) {
        event.preventDefault();
      }
      moveItemToClientY(clientY);
    }

    async function endDrag(cancelled) {
      if (!activeItem) return;

      const item = activeItem;
      const wasDragging = isDragging;
      const prevOrder = snapshot.slice();
      const pointerId = activePointerId;

      activeMode = null;
      activeItem = null;
      activePointerId = null;
      activeTouchId = null;
      startY = 0;
      isDragging = false;
      snapshot = [];

      item.classList.remove("dragging");
      listEl.classList.remove("is-reordering");

      if (pointerId !== null) {
        try {
          item.releasePointerCapture(pointerId);
        } catch (_err) {
          // Ignore if already released or unsupported
        }
      }

      if (!wasDragging) {
        return;
      }

      if (cancelled) {
        restoreOrder(prevOrder);
        return;
      }

      await persistOrder(prevOrder);
    }

    // --- Unified Pointer Events (desktop mouse, pen, and modern touch/DevTools) ---
    listEl.addEventListener("pointerdown", (event) => {
      if (isSaving || activeMode !== null) return;
      if (event.pointerType === "mouse" && event.button !== 0) return;
      if (isInteractiveTarget(event.target)) return;

      const item = event.target.closest(".todo-item");
      if (!item) return;

      if (event.pointerType === "mouse") {
        event.preventDefault();
      }

      beginDrag("pointer", item, event.clientY, event.pointerId, null);
      try {
        item.setPointerCapture(event.pointerId);
      } catch (_err) {
        // Ignore if pointer capture is unsupported
      }
    });

    window.addEventListener("pointermove", (event) => {
      if (activeMode !== "pointer" || event.pointerId !== activePointerId) {
        return;
      }
      updateDrag(event.clientY, event);
    });

    window.addEventListener("pointerup", (event) => {
      if (activeMode === "pointer" && event.pointerId === activePointerId) {
        endDrag(false);
      }
    });

    window.addEventListener("pointercancel", (event) => {
      if (activeMode === "pointer" && event.pointerId === activePointerId) {
        endDrag(true);
      }
    });

    // --- Touch Events fallback & scroll-lock guard (iOS Safari / mobile browsers / DevTools) ---
    listEl.addEventListener(
      "touchstart",
      (event) => {
        if (isSaving || activeMode !== null) return;
        if (event.touches.length !== 1) return;
        if (isInteractiveTarget(event.target)) return;

        const item = event.target.closest(".todo-item");
        if (!item) return;

        const touch = event.touches[0];
        beginDrag("touch", item, touch.clientY, null, touch.identifier);
      },
      { passive: true }
    );

    window.addEventListener(
      "touchmove",
      (event) => {
        if (!activeItem) return;

        if (activeMode === "pointer") {
          // Prevent browser touch-scrolling from cancelling active pointer drag
          if (event.cancelable) {
            event.preventDefault();
          }
          return;
        }

        if (activeMode !== "touch") return;
        const touch = Array.from(event.touches).find(
          (t) => t.identifier === activeTouchId
        );
        if (!touch) return;

        updateDrag(touch.clientY, event);
      },
      { passive: false }
    );

    window.addEventListener("touchend", (event) => {
      if (activeMode !== "touch") return;
      const ended = Array.from(event.changedTouches).some(
        (t) => t.identifier === activeTouchId
      );
      if (ended) {
        endDrag(false);
      }
    });

    window.addEventListener("touchcancel", (event) => {
      if (activeMode !== "touch") return;
      const cancelled = Array.from(event.changedTouches).some(
        (t) => t.identifier === activeTouchId
      );
      if (cancelled) {
        endDrag(true);
      }
    });

    let keyboardGrabbedItem = null;
    let keyboardSnapshot = [];

    function describePosition(item) {
      const items = getOrderedItems();
      const index = items.indexOf(item) + 1;
      return `${index} of ${items.length}`;
    }

    function moveKeyboardItem(item, direction) {
      const sibling =
        direction === "up"
          ? item.previousElementSibling
          : item.nextElementSibling;
      if (!sibling || !sibling.classList.contains("todo-item")) {
        return false;
      }
      if (direction === "up") {
        sibling.before(item);
      } else {
        sibling.after(item);
      }
      item.focus();
      return true;
    }

    async function finishKeyboardGrab(cancelled) {
      if (!keyboardGrabbedItem) return;
      const item = keyboardGrabbedItem;
      const prevOrder = keyboardSnapshot.slice();
      keyboardGrabbedItem = null;
      keyboardSnapshot = [];

      item.classList.remove("keyboard-grabbed");
      item.removeAttribute("aria-grabbed");

      if (cancelled) {
        restoreOrder(prevOrder);
        item.focus();
        announceStatus("Reorder cancelled.");
        return;
      }

      await persistOrder(prevOrder);
      item.focus();
    }

    listEl.addEventListener("keydown", async (event) => {
      if (isSaving) return;

      // Active keyboard grab mode
      if (keyboardGrabbedItem) {
        if (event.key === "ArrowUp" || event.key === "ArrowDown") {
          event.preventDefault();
          const moved = moveKeyboardItem(
            keyboardGrabbedItem,
            event.key === "ArrowUp" ? "up" : "down"
          );
          if (moved) {
            announceStatus(`Position ${describePosition(keyboardGrabbedItem)}.`);
          }
          return;
        }
        if (event.key === " " || event.key === "Enter") {
          event.preventDefault();
          await finishKeyboardGrab(false);
          return;
        }
        if (event.key === "Escape") {
          event.preventDefault();
          await finishKeyboardGrab(true);
          return;
        }
        return;
      }

      // Only initiate keyboard reorder when focus is on the row itself
      const item = event.target.classList && event.target.classList.contains("todo-item")
        ? event.target
        : null;
      if (!item) return;

      const title = item.dataset.itemTitle || "task";

      // Instant move with Alt+ArrowUp / Alt+ArrowDown
      if (event.altKey && (event.key === "ArrowUp" || event.key === "ArrowDown")) {
        event.preventDefault();
        const prevOrder = getOrderedItems();
        const moved = moveKeyboardItem(
          item,
          event.key === "ArrowUp" ? "up" : "down"
        );
        if (moved) {
          announceStatus(`Moved '${title}' to position ${describePosition(item)}.`);
          await persistOrder(prevOrder);
          item.focus();
        }
        return;
      }

      // Grab mode with Space
      if (event.key === " ") {
        event.preventDefault();
        keyboardGrabbedItem = item;
        keyboardSnapshot = getOrderedItems();
        item.classList.add("keyboard-grabbed");
        item.setAttribute("aria-grabbed", "true");
        announceStatus(
          `Grabbed '${title}', position ${describePosition(item)}. Use Up and Down arrows to move, Space or Enter to drop, Escape to cancel.`
        );
      }
    });

    // Allow cancelling an active pointer/touch drag with Escape
    window.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && activeItem) {
        endDrag(true);
      }
    });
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

        if (response.status === 401) {
          showAlert("Your session has expired. Please log in again.");
          return;
        }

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
        const isOverdue = Boolean(data.is_overdue);
        const isDueToday = Boolean(data.is_due_today);

        if (itemEl) {
          itemEl.classList.toggle("todo-item-done", isDone);
          itemEl.classList.toggle("todo-item-overdue", isOverdue);
        }
        if (titleEl) {
          titleEl.classList.toggle("text-decoration-line-through", isDone);
          titleEl.classList.toggle("text-body-secondary", isDone);
        }
        const dueBadge = itemEl ? itemEl.querySelector(".due-date-badge") : null;
        if (dueBadge) {
          const shortDate = dueBadge.dataset.dateShort || "";
          dueBadge.classList.remove(
            "text-bg-danger",
            "text-bg-warning",
            "text-bg-secondary",
            "opacity-75"
          );
          if (isOverdue) {
            dueBadge.classList.add("text-bg-danger");
            dueBadge.textContent = `Overdue \u00b7 ${shortDate}`;
          } else if (isDueToday) {
            dueBadge.classList.add("text-bg-warning");
            dueBadge.textContent = "Due today";
          } else if (isDone) {
            dueBadge.classList.add("text-bg-secondary", "opacity-75");
            dueBadge.textContent = shortDate;
          } else {
            dueBadge.classList.add("text-bg-secondary");
            dueBadge.textContent = `Due ${shortDate}`;
          }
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
        const itemTitle = button ? button.dataset.itemTitle || "task" : "task";
        announceStatus(
          `Marked '${itemTitle}' as ${isDone ? "complete" : "incomplete"}.`
        );

        const activeFilter = listEl.dataset.statusFilter || "all";
        if (
          itemEl &&
          ((activeFilter === "open" && isDone) ||
            (activeFilter === "done" && !isDone))
        ) {
          itemEl.remove();
          if (listEl.querySelectorAll(".todo-item").length === 0) {
            window.location.reload();
          }
        }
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
        updateCounts(data.open_count, data.total_count);
        announceStatus("Task deleted.");

        if (listEl.querySelectorAll(".todo-item").length === 0) {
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

  function initReorderHint() {
    const hintEl = document.getElementById("reorder-hint");
    if (!hintEl) return;

    const mobileHint = hintEl.dataset.mobileHint || "";
    const desktopHint = hintEl.dataset.desktopHint || mobileHint;

    function updateHint(isDesktop) {
      hintEl.textContent = isDesktop ? desktopHint : mobileHint;
    }

    if (window.matchMedia) {
      const desktopQuery = window.matchMedia("(hover: hover) and (pointer: fine)");
      updateHint(desktopQuery.matches);
      desktopQuery.addEventListener("change", (event) => {
        updateHint(event.matches);
      });
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    initReorderHint();
    initDragAndDrop();
    initCompletionToggles();
    initItemDeletes();
  });
})();
