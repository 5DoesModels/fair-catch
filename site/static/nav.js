// Fair Catch site chrome: sticky header and scroll progress, menus, the
// search palette (press /), the phone "More" sheet, Calm motion and the
// Fan / Analyst switch.
(function () {
  var root = document.documentElement;
  var $ = function (s, el) { return (el || document).querySelector(s); };
  var $$ = function (s, el) { return Array.prototype.slice.call((el || document).querySelectorAll(s)); };
  function store(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } }

  // ---- header: shrinks after the first scroll; the ball runs down the field
  var top = $("#top"), field = $(".field", top), ticking = false;
  function onScroll() {
    ticking = false;
    var h = root.scrollHeight - innerHeight;
    var p = h > 0 ? Math.min(100, Math.max(0, scrollY / h * 100)) : 0;
    if (field) field.style.setProperty("--p", p.toFixed(2) + "%");
    if (top) top.classList.toggle("small", scrollY > 40);
  }
  addEventListener("scroll", function () { if (!ticking) { ticking = true; requestAnimationFrame(onScroll); } }, { passive: true });
  addEventListener("resize", onScroll);
  onScroll();

  // ---- "More below" cue on long pages: shows until you're near the end
  var cue = $("#more-cue");
  if (cue) {
    var cueTick = false;
    var setCue = function () {
      cueTick = false;
      var left = root.scrollHeight - (scrollY + innerHeight);
      cue.classList.toggle("on", left > innerHeight * 0.6);
    };
    addEventListener("scroll", function () { if (!cueTick) { cueTick = true; requestAnimationFrame(setCue); } }, { passive: true });
    addEventListener("resize", setCue);
    cue.addEventListener("click", function () {
      scrollBy({ top: innerHeight * 0.8, behavior: root.classList.contains("calm") ? "auto" : "smooth" });
    });
    setTimeout(setCue, 600);
  }

  // ---- menus
  var hover = matchMedia("(hover: hover)").matches;
  function closeAll(except) {
    $$(".dd").forEach(function (d) {
      if (d === except) return;
      d.classList.remove("open");
      $(".dd-btn", d).setAttribute("aria-expanded", "false");
    });
  }
  $$(".dd").forEach(function (d) {
    var b = $(".dd-btn", d), t = null;
    function set(o) { closeAll(d); d.classList.toggle("open", o); b.setAttribute("aria-expanded", o ? "true" : "false"); }
    b.addEventListener("click", function (e) { e.stopPropagation(); set(!d.classList.contains("open")); });
    if (hover) {
      d.addEventListener("mouseenter", function () { clearTimeout(t); set(true); });
      d.addEventListener("mouseleave", function () { t = setTimeout(function () { set(false); }, 160); });
    }
    d.addEventListener("keydown", function (e) {
      if (e.key === "Escape") { set(false); b.focus(); }
      if (e.key === "ArrowDown") { e.preventDefault(); set(true); var as = $$("a", d), i = as.indexOf(document.activeElement); (as[i + 1] || as[0]).focus(); }
      if (e.key === "ArrowUp") { e.preventDefault(); var as2 = $$("a", d), j = as2.indexOf(document.activeElement); (as2[j - 1] || as2[as2.length - 1]).focus(); }
    });
    d.addEventListener("focusout", function (e) { if (!d.contains(e.relatedTarget)) set(false); });
  });
  document.addEventListener("click", function () { closeAll(); });

  // ---- phone "More" sheet
  var more = $("#more"), moreBtn = $("#more-btn");
  function setMore(o) {
    if (!more) return;
    more.hidden = !o;
    moreBtn.setAttribute("aria-expanded", o ? "true" : "false");
    requestAnimationFrame(function () { more.classList.toggle("on", o); });
  }
  if (moreBtn) moreBtn.addEventListener("click", function (e) { e.stopPropagation(); setMore(more.hidden); });
  if (more) more.addEventListener("click", function (e) { if (e.target === more) setMore(false); });

  // ---- search palette
  var pal = $("#pal"), q = $("#pal-q"), list = $("#pal-r"), data = null, loading = false, hits = [], sel = 0, back = null;
  function load() {
    if (data || loading) return;
    loading = true;
    fetch("/data/search.json").then(function (r) { return r.json(); }).then(function (d) { data = d; run(); })
      .catch(function () { loading = false; });
  }
  function norm(s) { return s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/-/g, " ").replace(/[^a-z0-9 ]/g, "").replace(/ +/g, " "); }
  function recent() { try { return JSON.parse(store("fc-recent")) || []; } catch (e) { return []; } }
  function kind(h) { var k = h[1] || ""; return k === "Glossary" ? "Terms" : k === "Team" ? "Teams" : k.indexOf("\u00b7") === -1 ? "Pages" : "Players"; }
  function run() {
    var raw = q.value.trim(), nq = norm(raw);
    list.textContent = "";
    if (nq.length < 2) {
      hits = recent();
      if (!hits.length) { li("pal-grp", "Type a player, team or term. Try " + (data ? "\"Mahomes\" or \"dead money\"" : "a last name") + "."); return; }
      li("pal-grp", "Recent");
    } else if (!data) { li("pal-grp", "Loading…"); return; }
    else {
      var a = [], b = [], c = [];
      for (var i = 0; i < data.length && a.length + b.length < 40; i++) {
        var n = norm(data[i][0]);
        if (n.indexOf(nq) === 0) a.push(data[i]);
        else if (n.indexOf(" " + nq) !== -1 || n.replace(/ /g, "").indexOf(nq.replace(/ /g, "")) === 0) b.push(data[i]);
        else if (nq.length >= 3 && n.indexOf(nq) !== -1) c.push(data[i]);
      }
      hits = a.concat(b, c).slice(0, 14);
      var order = { Players: 0, Teams: 1, Pages: 2, Terms: 3 };
      hits.sort(function (x, y) { return order[kind(x)] - order[kind(y)]; });
      if (!hits.length) { li("pal-grp", "No match. Try a last name or a team."); return; }
    }
    sel = 0;
    var grp = "";
    hits.forEach(function (h, k) {
      if (nq.length >= 2 && kind(h) !== grp) { grp = kind(h); li("pal-grp", grp); }
      var el = document.createElement("li"), name = document.createElement("span"), sm = document.createElement("small");
      el.setAttribute("role", "option"); el.id = "pal-o" + k; el.dataset.k = k;
      el.style.setProperty("--i", Math.min(k, 10));
      name.textContent = h[0]; sm.textContent = h[1] || "";
      el.appendChild(name); el.appendChild(sm); list.appendChild(el);
    });
    mark();
  }
  function li(cls, text) { var el = document.createElement("li"); el.className = cls; el.textContent = text; list.appendChild(el); }
  function mark() {
    $$("li[role=option]", list).forEach(function (o, i) { o.setAttribute("aria-selected", i === sel ? "true" : "false"); });
    var on = $("#pal-o" + sel); if (on) { q.setAttribute("aria-activedescendant", on.id); on.scrollIntoView({ block: "nearest" }); }
  }
  function go(k) {
    var h = hits[k]; if (!h) return;
    var r = recent().filter(function (x) { return x[2] !== h[2]; }); r.unshift(h);
    store("fc-recent", JSON.stringify(r.slice(0, 6)));
    location.href = h[2];
  }
  function open() {
    if (!pal) return;
    back = document.activeElement; setMore(false);
    pal.hidden = false; q.value = ""; q.focus(); load(); run();
    requestAnimationFrame(function () { pal.classList.add("on"); });
  }
  function close() {
    pal.classList.remove("on"); pal.hidden = true;
    if (back && back.focus) back.focus();
  }
  if (pal) {
    q.addEventListener("input", run);
    q.addEventListener("keydown", function (e) {
      var n = hits.length;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); if (n) { sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + n) % n; mark(); } }
      else if (e.key === "Enter") { e.preventDefault(); go(sel); }
      else if (e.key === "Tab") { e.preventDefault(); }
    });
    list.addEventListener("click", function (e) { var o = e.target.closest("li[role=option]"); if (o) go(+o.dataset.k); });
    pal.addEventListener("click", function (e) { if (e.target === pal) close(); });
  }
  $$("#find, [data-find]").forEach(function (b) { b.addEventListener("click", function (e) { e.stopPropagation(); open(); }); });
  addEventListener("keydown", function (e) {
    var t = document.activeElement, typing = t && (/INPUT|TEXTAREA|SELECT/.test(t.tagName) || t.isContentEditable);
    if (e.key === "Escape") { if (pal && !pal.hidden) close(); setMore(false); }
    else if ((e.key === "/" && !typing) || (e.key.toLowerCase() === "k" && (e.metaKey || e.ctrlKey))) { e.preventDefault(); open(); }
  });

  // ---- Calm motion
  var calmBtn = $("#calm-btn");
  function showCalm() {
    var on = root.classList.contains("calm");
    if (calmBtn) { calmBtn.textContent = "Calm motion: " + (on ? "on" : "off"); calmBtn.setAttribute("aria-pressed", on ? "true" : "false"); }
  }
  if (calmBtn) calmBtn.addEventListener("click", function () {
    var on = !root.classList.contains("calm");
    root.classList.toggle("calm", on); store("fc-calm", on ? "1" : "0"); showCalm();
  });
  showCalm();

  // ---- Fan / Analyst view: any [data-mode] buttons on the page
  function showMode() {
    var fan = root.classList.contains("fan");
    $$("[data-mode]").forEach(function (b) { b.setAttribute("aria-pressed", (b.dataset.mode === "fan") === fan ? "true" : "false"); });
    document.dispatchEvent(new CustomEvent("fc-mode", { detail: fan ? "fan" : "deep" }));
  }
  $$("[data-mode]").forEach(function (b) {
    b.addEventListener("click", function () { root.classList.toggle("fan", b.dataset.mode === "fan"); store("fc-mode", b.dataset.mode); showMode(); });
  });
  showMode();
})();
