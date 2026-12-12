// Boot screen (same "panel boot" idea as MonoPanel). A classic script on purpose: it runs before the app bundle so the
// loader paints immediately. app.js calls window.__monoLoader.hide() once the session and first page are ready;
// MIN_MS stops it flashing, MAX_MS makes sure it can never trap the visitor.
(function () {
  var root = document.documentElement, el = document.getElementById("mp-loader");
  if (!el) return;
  root.classList.add("mp-loading");
  var fill = document.getElementById("mp-l-fill"), pctEl = document.getElementById("mp-l-pct"), label = document.getElementById("mp-l-label");
  var steps = ["starting player", "tuning in", "loading library", "syncing state", "ready"];
  var MIN_MS = 800, MAX_MS = 12000, t0 = performance.now(), p = 0, done = false, hiding = false;
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  function render() {
    fill.style.transform = "scaleX(" + p / 100 + ")";
    pctEl.textContent = Math.round(p) + "%";
    label.textContent = steps[Math.min(steps.length - 1, Math.floor(p / 25))];
  }
  function tick() {                                  // creep towards 90%; the last 10% is the real "app is ready" signal
    if (done) return;
    p = Math.max(p, 90 * (1 - Math.exp(-(performance.now() - t0) / 1400)));
    render(); requestAnimationFrame(tick);
  }
  function finish() {
    if (done) return; done = true;
    setTimeout(function () {
      p = 100; render(); root.classList.add("mp-loaded");
      setTimeout(function () { root.classList.remove("mp-loading", "mp-loaded"); if (el.parentNode) el.parentNode.removeChild(el); }, reduce ? 0 : 900);
    }, Math.max(0, MIN_MS - (performance.now() - t0)));
  }
  function hide() {
    if (hiding) return; hiding = true;
    if (document.readyState === "complete") finish(); else window.addEventListener("load", finish, { once: true });
  }
  requestAnimationFrame(tick);
  window.__monoLoader = { hide: hide };
  setTimeout(hide, MAX_MS);
})();
