// The home page: the copy buttons, the tabs and the theme.
(function () {
  "use strict";
  function copies(button, text) {
    var said = button.title;
    button.hidden = false;
    button.addEventListener("click", function () {
      function tell(kind, word) {
        button.classList.add(kind); button.title = word;
        setTimeout(function () { button.classList.remove(kind); button.title = said; }, 1600);
      }
      if (!navigator.clipboard) { tell("refused", "The browser refuses: select the text"); return; }
      navigator.clipboard.writeText(text()).then(function () { tell("done", "Copied"); }, function () { tell("refused", "The browser refuses: select the text"); });
    });
  }
  document.querySelectorAll("[data-copy]").forEach(function (button) { copies(button, function () { return document.getElementById(button.dataset.copy).textContent; }); });
  var example = document.getElementById("copy"); // only where the page has examples under tabs
  if (example) { copies(example, function () { return document.querySelector("[role=tabpanel]:not([hidden])").dataset.code; }); }

  var tabs = Array.prototype.slice.call(document.querySelectorAll("[role=tab]"));
  function choose(tab) {
    tabs.forEach(function (other) {
      var on = other === tab;
      other.setAttribute("aria-selected", on);
      other.tabIndex = on ? 0 : -1;
      document.getElementById(other.getAttribute("aria-controls")).hidden = !on;
    });
  }
  tabs.forEach(function (tab, at) {
    tab.addEventListener("click", function () { choose(tab); });
    tab.addEventListener("keydown", function (event) {
      var step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
      if (step) { var next = tabs[(at + step + tabs.length) % tabs.length]; choose(next); next.focus(); }
    });
  });

  // The theme, kept as the inner pages' theme keeps it: the system's until one is chosen.
  var root = document.documentElement, theme = document.getElementById("theme"), modes = ["auto", "light", "dark"], night = matchMedia("(prefers-color-scheme: dark)");
  function dress() {
    var mode = root.dataset.mode;
    root.dataset.theme = mode === "auto" ? (night.matches ? "dark" : "light") : mode;
    theme.title = "Theme: " + mode;
    theme.setAttribute("aria-label", "Theme: " + mode);
  }
  theme.hidden = false;
  theme.addEventListener("click", function () {
    root.dataset.mode = modes[(modes.indexOf(root.dataset.mode) + 1) % modes.length];
    dress();
    try { localStorage.setItem("mode", root.dataset.mode); localStorage.setItem("theme", root.dataset.theme); } catch (refused) { /* not kept */ }
  });
  night.addEventListener("change", dress);
  dress();
})();
