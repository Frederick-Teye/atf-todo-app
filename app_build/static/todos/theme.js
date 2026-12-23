(function () {
  "use strict";

  const STORAGE_KEY = "pulsenote-theme";

  function getStoredTheme() {
    try {
      const value = window.localStorage.getItem(STORAGE_KEY);
      return value === "dark" || value === "light" ? value : null;
    } catch (_err) {
      return null;
    }
  }

  function setStoredTheme(theme) {
    try {
      window.localStorage.setItem(STORAGE_KEY, theme);
    } catch (_err) {
      // Ignore storage errors in private/restricted browsers
    }
  }

  function getPreferredTheme() {
    const stored = getStoredTheme();
    if (stored) return stored;
    if (
      window.matchMedia &&
      window.matchMedia("(prefers-color-scheme: dark)").matches
    ) {
      return "dark";
    }
    return "light";
  }

  function applyTheme(theme, announce) {
    document.documentElement.setAttribute("data-bs-theme", theme);
    const toggleBtn = document.getElementById("theme-toggle");
    const lightIcon = document.querySelector(".theme-icon-light");
    const darkIcon = document.querySelector(".theme-icon-dark");
    const isDark = theme === "dark";
    const actionLabel = isDark
      ? "Switch to light mode"
      : "Switch to dark mode";

    if (toggleBtn) {
      toggleBtn.setAttribute("aria-pressed", isDark ? "true" : "false");
      toggleBtn.setAttribute("aria-label", actionLabel);
      toggleBtn.setAttribute("title", actionLabel);
    }
    if (lightIcon) {
      lightIcon.hidden = isDark;
    }
    if (darkIcon) {
      darkIcon.hidden = !isDark;
    }

    if (announce) {
      const statusEl = document.getElementById("theme-status");
      if (statusEl) {
        statusEl.textContent = "";
        window.setTimeout(() => {
          statusEl.textContent = isDark
            ? "Dark mode enabled."
            : "Light mode enabled.";
        }, 50);
      }
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    applyTheme(getPreferredTheme(), false);

    const toggleBtn = document.getElementById("theme-toggle");
    if (toggleBtn) {
      toggleBtn.addEventListener("click", () => {
        const current =
          document.documentElement.getAttribute("data-bs-theme") === "dark"
            ? "dark"
            : "light";
        const next = current === "dark" ? "light" : "dark";
        setStoredTheme(next);
        applyTheme(next, true);
      });
    }

    if (window.matchMedia) {
      const mediaQuery = window.matchMedia("(prefers-color-scheme: dark)");
      mediaQuery.addEventListener("change", (event) => {
        if (!getStoredTheme()) {
          applyTheme(event.matches ? "dark" : "light", false);
        }
      });
    }
  });
})();
