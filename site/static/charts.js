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
  document.addEventListener("focusin", function (e) {
    var el = e.target.closest && e.target.closest("[data-tip]");
    if (el) { var r = el.getBoundingClientRect(); show(el, r.left + r.width / 2, r.top); }
  });
  document.addEventListener("focusout", hide);
  window.addEventListener("scroll", hide, { passive: true });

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
