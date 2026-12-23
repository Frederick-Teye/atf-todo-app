(function () {
  "use strict";

  const originalNodesMap = new WeakMap();

  function setButtonLoading(button, isLoading, loadingText) {
    if (!button) return;

    if (isLoading) {
      if (!originalNodesMap.has(button)) {
        const savedNodes = Array.from(button.childNodes).map((node) =>
          node.cloneNode(true)
        );
        originalNodesMap.set(button, savedNodes);
      }

      button.disabled = true;
      button.setAttribute("aria-busy", "true");
      button.textContent = "";

      const spinner = document.createElement("span");
      spinner.className = "spinner-border spinner-border-sm";
      spinner.setAttribute("role", "status");
      spinner.setAttribute("aria-hidden", "true");
      button.appendChild(spinner);

      const text =
        typeof loadingText === "string"
          ? loadingText
          : button.dataset.loadingText || "";
      if (text) {
        spinner.classList.add("me-1");
        const label = document.createElement("span");
        label.textContent = text;
        button.appendChild(label);
      }
      return;
    }

    button.disabled = false;
    button.removeAttribute("aria-busy");
    const savedNodes = originalNodesMap.get(button);
    if (savedNodes) {
      button.textContent = "";
      savedNodes.forEach((node) => {
        button.appendChild(node.cloneNode(true));
      });
      originalNodesMap.delete(button);
    }
  }

  function resetAllLoadingForms() {
    document.querySelectorAll('form[data-submitting="true"]').forEach((form) => {
      delete form.dataset.submitting;
      form.querySelectorAll('button[aria-busy="true"]').forEach((btn) => {
        setButtonLoading(btn, false);
      });
    });
  }

  function initFormSubmitSpinners() {
    document.addEventListener("submit", (event) => {
      if (event.defaultPrevented) return;
      const form = event.target;
      if (!(form instanceof HTMLFormElement)) return;
      if ((form.getAttribute("method") || "get").toLowerCase() !== "post") {
        return;
      }

      // Skip AJAX-intercepted forms (they manage their own loading lifecycle)
      if (
        form.id === "add-task-form" ||
        form.classList.contains("toggle-item-form") ||
        form.classList.contains("delete-item-form") ||
        form.dataset.ajaxForm === "true"
      ) {
        return;
      }

      if (form.dataset.submitting === "true") {
        event.preventDefault();
        return;
      }

      const submitBtn =
        event.submitter instanceof HTMLButtonElement
          ? event.submitter
          : form.querySelector('button[type="submit"]');

      form.dataset.submitting = "true";
      if (submitBtn) {
        const loadingText =
          submitBtn.dataset.loadingText !== undefined
            ? submitBtn.dataset.loadingText
            : "Working...";
        setButtonLoading(submitBtn, true, loadingText);
      }
    });

    // Reset any spinning buttons if user navigates back via bfcache
    window.addEventListener("pageshow", () => {
      resetAllLoadingForms();
    });
  }

  window.PulseNoteUI = {
    setButtonLoading,
    resetAllLoadingForms,
  };

  document.addEventListener("DOMContentLoaded", () => {
    initFormSubmitSpinners();
  });
})();
