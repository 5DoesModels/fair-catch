// Fair Catch charts: hover tooltips, count-ups and entrance motion.
(function () {
  var reduce = (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) || document.documentElement.classList.contains("calm");
  var tip = document.getElementById("tip");

  // ---- tooltips: any element with data-tip. Lines split on "|".
  function show(el, x, y) {
    var text = el.getAttribute("data-tip");
    if (!text || !tip) return;
    tip.textContent = "";
    text.split("|").forEach(function (line, i) {
      var d = document.createElement("div");
      d.textContent = line;
      if (i === 0) d.className = "tip-head";
      tip.appendChild(d);
    });
    tip.hidden = false;
    var w = tip.offsetWidth, h = tip.offsetHeight;
    var left = Math.min(window.innerWidth - w - 8, Math.max(8, x + 14));
    var top = y - h - 14 < 8 ? y + 18 : y - h - 14;
    tip.style.left = left + "px";
    tip.style.top = top + "px";
  }
  function hide() { if (tip) tip.hidden = true; }
  document.addEventListener("pointermove", function (e) {
    var el = e.target.closest && e.target.closest("[data-tip]");
    if (el) show(el, e.clientX, e.clientY); else hide();
  });
  function showAt(el) { var r = el.getBoundingClientRect(); show(el, r.left + r.width / 2, r.top); }
  document.addEventListener("focusin", function (e) {
    var el = e.target.closest && e.target.closest("[data-tip]");
    if (el) showAt(el);
  });
  document.addEventListener("focusout", hide);

  // ---- charts by keyboard: Tab stops once on a chart, arrows move through its marks,
  // Enter opens the deal under the mark. Screen readers hear each mark as it's reached.
  var say = null;
  document.querySelectorAll(".chart svg[data-walk]").forEach(function (svg) {
    var marks = null, at = -1, byX = svg.getAttribute("data-walk") === "x";
    svg.setAttribute("tabindex", "0");
    svg.setAttribute("role", "application");
    svg.setAttribute("aria-roledescription", "chart");
    svg.setAttribute("aria-label", svg.getAttribute("aria-label") + ". Use the arrow keys to read it.");
    function middle(el) { var r = el.getBoundingClientRect(); return byX ? r.left + r.width / 2 : r.top + r.height / 2; }
    function go(i) {
      if (!marks) {
        marks = Array.prototype.map.call(svg.querySelectorAll("[data-tip]"), function (el) { return [middle(el), el]; })
          .sort(function (a, b) { return a[0] - b[0]; }).map(function (x) { return x[1]; });
      }
      if (!marks.length) return;
      if (marks[at]) marks[at].classList.remove("at");
      at = Math.max(0, Math.min(marks.length - 1, i));
      var el = marks[at], r = el.getBoundingClientRect();
      el.classList.add("at");
      if (r.top < 90 || r.bottom > innerHeight - 90) el.scrollIntoView({ block: "center" });
      held = el;
      showAt(el);
      if (!say) { say = document.createElement("div"); say.className = "say"; say.setAttribute("aria-live", "polite"); document.body.appendChild(say); }
      say.textContent = el.getAttribute("data-tip").split("|").join(". ");
    }
    svg.addEventListener("keydown", function (e) {
      var step = e.shiftKey ? 10 : 1;
      var fwd = e.key === "ArrowRight" || e.key === "ArrowDown", back = e.key === "ArrowLeft" || e.key === "ArrowUp";
      if (fwd || back) { e.preventDefault(); go(at + (fwd ? step : -step)); }
      else if (e.key === "Home") { e.preventDefault(); go(0); }
      else if (e.key === "End") { e.preventDefault(); go(1e6); }
      else if (e.key === "Escape") { held = null; hide(); }
      else if (e.key === "Enter" && marks && marks[at]) { var a = marks[at].closest("a[href]"); if (a) location.href = a.getAttribute("href"); }
    });
    svg.addEventListener("blur", function () { held = null; if (marks && marks[at]) marks[at].classList.remove("at"); });
  });
  var held = null; // the chart mark being read by keyboard: its note follows the page as it scrolls
  window.addEventListener("scroll", function () { if (held) showAt(held); else hide(); }, { passive: true });

  // ---- count-ups for key numbers
  function countUp(el) {
    var end = parseFloat(el.getAttribute("data-count"));
    var fmt = el.getAttribute("data-fmt");
    if (isNaN(end) || reduce) return;
    var t0 = null, dur = 900;
    function step(t) {
      if (!t0) t0 = t;
      var k = Math.min(1, (t - t0) / dur);
      var v = end * (1 - Math.pow(1 - k, 3));
      el.textContent = fmt === "pct" ? Math.round(v) + "%" : fmt === "money" ? "$" + v.toFixed(1) + "M" : Math.round(v).toLocaleString("en-US");
      if (k < 1) requestAnimationFrame(step); else if (el.hasAttribute("data-final")) el.textContent = el.getAttribute("data-final");
    }
    requestAnimationFrame(step);
  }

  // ---- reveal charts and panels as they scroll in
  var targets = document.querySelectorAll(".chart, .reveal, .stamps");
  if (reduce || !("IntersectionObserver" in window)) {
    targets.forEach(function (el) { el.classList.add("in"); });
    return;
  }
  document.documentElement.classList.add("motion");
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (en) {
      if (!en.isIntersecting) return;
      en.target.classList.add("in");
      en.target.querySelectorAll("[data-count]").forEach(countUp);
      io.unobserve(en.target);
    });
  }, { threshold: 0, rootMargin: "0px 0px -8% 0px" });
  targets.forEach(function (el) { io.observe(el); });
})();
