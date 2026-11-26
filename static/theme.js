(function () {
  function systemPrefersDark() {
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  }

  function currentTheme() {
    return document.documentElement.getAttribute("data-theme") || (systemPrefersDark() ? "dark" : "light");
  }

  const SUN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" width="15" height="15"><circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/></svg>';
  const MOON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" width="15" height="15"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>';

  function applyIcon() {
    const btn = document.getElementById("themeToggle");
    if (!btn) return;
    btn.innerHTML = currentTheme() === "dark" ? SUN : MOON;
  }

  function setTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    try { localStorage.setItem("theme", theme); } catch (_) { /* e'tiborsiz */ }
    applyIcon();
  }

  document.addEventListener("DOMContentLoaded", function () {
    const btn = document.getElementById("themeToggle");
    if (btn) {
      btn.addEventListener("click", function () {
        setTheme(currentTheme() === "dark" ? "light" : "dark");
      });
    }
    applyIcon();

    const shell = document.getElementById("shell") || document.querySelector(".shell");
    const navToggle = document.getElementById("mobileNavToggle");
    const scrim = document.getElementById("navScrim");
    if (shell && navToggle) {
      navToggle.addEventListener("click", function () { shell.classList.toggle("nav-open"); });
    }
    if (shell && scrim) {
      scrim.addEventListener("click", function () { shell.classList.remove("nav-open"); });
    }
  });
})();
