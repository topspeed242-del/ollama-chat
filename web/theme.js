"use strict";
/* Ollama Chat - the owner's look (spec 022), set before the page is drawn so a chosen light or dark does not
   flash. The Settings window (app.js) saves these three in this browser; nothing here talks to the server. */
(() => {
  const read = (key, allowed, fallback) => {
    try { const v = localStorage.getItem(key); return allowed.includes(v) ? v : fallback; } catch { return fallback; }
  };
  const root = document.documentElement;
  root.dataset.theme = read("theme", ["system", "light", "dark"], "system");
  root.dataset.size = read("textSize", ["small", "normal", "large"], "normal");
  root.dataset.accent = read("accent", ["teal", "blue", "olive", "graphite"], "teal");
  if (read("sideHidden", ["1", "0"], "0") === "1") root.dataset.side = "hidden";
})();
