// Tabs on team and player pages. Without JavaScript every section shows in order.
// One click (or tap) anywhere on a tab switches it. The new panel's charts and
// numbers show at once with one quick fade, a dark pill slides to the chosen
// tab, and the tab bar sticks under the header. Switching never makes the page
// jump: if you're scrolled down a long panel, the new one starts right under
// the tab bar instead.
(function () {
  var nav = document.querySelector("nav.tabs");
  var wrap = document.querySelector(".tabpanels");
  if (!nav || !wrap) return;
  var root = document.documentElement;
  var hdr = document.getElementById("top");
  var links = Array.prototype.slice.call(nav.querySelectorAll("a[data-tab]"));
  var panels = Array.prototype.slice.call(wrap.querySelectorAll(".tabpanel"));
  var ids = {};
  panels.forEach(function (p) { ids[p.id] = p; });
  wrap.classList.add("js");
  var pill = document.createElement("i");
  pill.className = "tab-pill";
  pill.setAttribute("aria-hidden", "true");
  nav.insertBefore(pill, nav.firstChild);
  var current = null;

  // the tab bar sticks just under the header, whatever height the header is now
  function setHdr() { if (hdr) root.style.setProperty("--hdr", hdr.offsetHeight + "px"); }
  setHdr();
  if (hdr && "ResizeObserver" in window) new ResizeObserver(setHdr).observe(hdr);

  function selected() { return links.filter(function (a) { return a.getAttribute("aria-selected") === "true"; })[0]; }
  function movePill(animate) {
    var a = selected(); if (!a) return;
    if (!animate) pill.style.transition = "none";
    pill.style.width = a.offsetWidth + "px";
    pill.style.transform = "translateX(" + a.offsetLeft + "px)";
    if (!animate) { void pill.offsetWidth; pill.style.transition = ""; }
    nav.classList.add("ready");
    // on phones the bar scrolls sideways: keep the chosen tab in view
    var l = a.offsetLeft, r = l + a.offsetWidth;
    if (l < nav.scrollLeft || r > nav.scrollLeft + nav.clientWidth)
      nav.scrollTo({ left: Math.max(0, l - (nav.clientWidth - a.offsetWidth) / 2), behavior: animate && !root.classList.contains("calm") ? "smooth" : "auto" });
  }

  function show(id, user) {
    if (!ids[id]) id = wrap.getAttribute("data-default");
    if (!ids[id] || id === current) return;
    current = id;
    var p = ids[id];
    // Is the tab bar stuck (are we scrolled into the panels)? Then the new panel
    // should start just under it rather than leave the page wherever it lands.
    var stuck = user && wrap.getBoundingClientRect().top < nav.getBoundingClientRect().bottom - 1;
    if (user) p.querySelectorAll(".reveal, .chart, .stamps").forEach(function (r) { r.classList.add("in"); });
    panels.forEach(function (q) { q.hidden = q !== p; });
    links.forEach(function (a) {
      var sel = a.getAttribute("data-tab") === id;
      a.setAttribute("aria-selected", sel ? "true" : "false");
      a.tabIndex = sel ? 0 : -1;
    });
    movePill(user);
    if (user) {
      p.classList.remove("snap"); void p.offsetWidth; p.classList.add("snap");
      history.replaceState(null, "", "#" + id);
      if (stuck) {
        var y = scrollY + wrap.getBoundingClientRect().top - (hdr ? hdr.offsetHeight : 0) - nav.offsetHeight - 8;
        scrollTo({ top: Math.max(0, y), behavior: "auto" });
      }
    }
  }

  nav.addEventListener("click", function (e) {
    var a = e.target.closest("a[data-tab]"); if (!a) return;
    e.preventDefault();
    show(a.getAttribute("data-tab"), true);
  });
  nav.addEventListener("keydown", function (e) {
    var i = links.indexOf(document.activeElement); if (i === -1) return;
    var j = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? links.length - 1 : null;
    if (j === null) return;
    e.preventDefault();
    var a = links[(j + links.length) % links.length];
    a.focus(); show(a.getAttribute("data-tab"), true);
  });
  // In-page links to a tab ("see the Free agents tab") open it and bring it into view.
  document.addEventListener("click", function (e) {
    var a = e.target.closest("a[href^='#']"); if (!a || nav.contains(a)) return;
    var id = a.getAttribute("href").slice(1);
    if (!ids[id]) return;
    e.preventDefault();
    show(id, true);
    var y = scrollY + wrap.getBoundingClientRect().top - (hdr ? hdr.offsetHeight : 0) - nav.offsetHeight - 8;
    scrollTo({ top: Math.max(0, y), behavior: root.classList.contains("calm") ? "auto" : "smooth" });
  });
  addEventListener("hashchange", function () { show(location.hash.slice(1), false); });
  addEventListener("resize", function () { movePill(false); });
  show(location.hash.slice(1), false);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { movePill(false); });
})();

// Small sub-tabs inside a panel (What's new: New, Also changed, Coming soon).
// Without JavaScript every part shows in order with its label.
(function () {
  document.querySelectorAll(".subtabs").forEach(function (bar) {
    var btns = Array.prototype.slice.call(bar.querySelectorAll("button[data-sub]"));
    var parts = btns.map(function (b) { return document.getElementById(b.getAttribute("data-sub")); });
    function pick(i) {
      btns.forEach(function (b, k) { b.setAttribute("aria-selected", k === i ? "true" : "false"); });
      parts.forEach(function (p, k) { if (p) p.hidden = k !== i; });
    }
    bar.classList.add("js");
    bar.addEventListener("click", function (e) {
      var b = e.target.closest("button[data-sub]"); if (b) pick(btns.indexOf(b));
    });
    pick(0);
  });
})();
