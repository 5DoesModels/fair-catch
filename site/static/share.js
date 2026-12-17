// "Save deal photo": draws a one-image summary of a contract page on a
// canvas (1080 x 1350, the 4:5 shape phones and social feeds show whole),
// then offers Share, Save and Copy. Every number comes from the page's own
// data-share payload, written by pipeline/render.py share_card().
(function () {
  var btn = document.querySelector(".share-btn");
  if (!btn || !window.HTMLCanvasElement) return;
  var c;
  try { c = JSON.parse(btn.getAttribute("data-share")); } catch (e) { btn.hidden = true; return; }

  var W = 1080, H = 1350, L = 104, R = W - 64, CW = R - L;
  var INK = "#1d1b18", INK2 = "#4a463f", INK3 = "#6e685d", RED = "#b3261e", PAPER = "#f5efe0", CARD = "#fffcf4", LINE = "#d9ceb4";
  var VC = { "OVERPAID": "#2a5ea8", "PLAYER-FRIENDLY": "#3d74c4", "FAIR": "#5e594f", "TEAM-FRIENDLY": "#c7783e", "BARGAIN": "#8a4b22" };
  var SERIF = '"Libre Caslon Text", Georgia, serif', SANS = '"IBM Plex Sans", system-ui, sans-serif', MONO = '"IBM Plex Mono", ui-monospace, Menlo, monospace';

  function fontsReady() {
    if (!document.fonts || !document.fonts.load) return Promise.resolve();
    var want = ["84px " + SERIF, "400 30px " + SANS, "700 24px " + SANS, "600 30px " + SANS, "700 60px " + MONO, "400 28px " + MONO];
    var all = Promise.all(want.map(function (f) { return document.fonts.load(f).catch(function () {}); }));
    return Promise.race([all, new Promise(function (r) { setTimeout(r, 2500); })]);
  }

  function track(x, px) { if ("letterSpacing" in x) x.letterSpacing = px + "px"; }
  function fit(x, text, font, size, max, min) {
    var s = size;
    do { x.font = font.replace("{s}", s); } while (x.measureText(text).width > max && --s > (min || 10));
    return s;
  }
  function clipText(x, text, max) {
    if (x.measureText(text).width <= max) return text;
    while (text.length > 1 && x.measureText(text + "\u2026").width > max) text = text.slice(0, -1);
    return text.replace(/\s+$/, "") + "\u2026";
  }
  function wrap(x, text, max) {
    var words = text.split(" "), lines = [], cur = "";
    words.forEach(function (w) {
      var t = cur ? cur + " " + w : w;
      if (x.measureText(t).width > max && cur) { lines.push(cur); cur = w; } else cur = t;
    });
    if (cur) lines.push(cur);
    return lines;
  }
  function rrect(x, a, b, w, h, r) {
    x.beginPath(); x.moveTo(a + r, b); x.arcTo(a + w, b, a + w, b + h, r); x.arcTo(a + w, b + h, a, b + h, r);
    x.arcTo(a, b + h, a, b, r); x.arcTo(a, b, a + w, b, r); x.closePath();
  }
  // A rubber stamp like the page's: double border, slight turn, ink at 90%.
  function stamp(x, cx, cy, w, h, rot, color, top, big, bigFont) {
    x.save(); x.translate(cx, cy); x.rotate(rot * Math.PI / 180); x.globalAlpha = 0.92;
    x.strokeStyle = color; x.fillStyle = color;
    x.lineWidth = 6; rrect(x, -w / 2, -h / 2, w, h, 10); x.stroke();
    x.lineWidth = 2; rrect(x, -w / 2 + 9, -h / 2 + 9, w - 18, h - 18, 6); x.stroke();
    x.textAlign = "center"; x.textBaseline = "alphabetic";
    if (top) {
      x.font = "700 22px " + SANS; track(x, 3); x.fillText(top.toUpperCase(), 0, -h / 2 + 46); track(x, 0);
      x.font = bigFont; x.fillText(big, 0, h / 2 - 26);
    } else {
      track(x, 3); x.textBaseline = "middle"; x.font = bigFont; x.fillText(big, 0, 2); track(x, 0);
    }
    x.restore();
  }

  function draw() {
    var cv = document.createElement("canvas");
    cv.width = W; cv.height = H;
    var x = cv.getContext("2d");

    // Content first, then the card and the paper go in behind it
    // ("destination-over"), so the card always ends just below the last row.
    var top = 136;
    var y0 = top + 58;
    x.font = "600 22px " + SANS; x.fillStyle = INK3; track(x, 2.5);
    x.fillText(clipText(x, c.kicker.toUpperCase(), CW), L, y0); track(x, 0);

    // name (shrinks to fit), then team and the verdict line
    var ns = fit(x, c.player, "{s}px " + SERIF, 86, CW, 44);
    x.fillStyle = INK; x.fillText(c.player, L, y0 + 22 + ns);
    var yy = y0 + 22 + ns + 52;
    x.font = "30px " + SANS; x.fillStyle = INK2;
    var lines = wrap(x, c.team + ". " + c.line, CW);
    lines.slice(0, 2).forEach(function (t, i) { x.fillText(t, L, yy + i * 42); });
    yy += (Math.min(lines.length, 2) - 1) * 42 + 40;

    // stamps: player grade, team grade, verdict
    var sy = yy + 84, vcol = VC[c.v] || INK2;
    stamp(x, L + 96, sy, 188, 140, -3, RED, "Player", c.pg, "84px " + SERIF);
    stamp(x, L + 316, sy, 188, 140, 2.5, RED, "Team", c.tg, "84px " + SERIF);
    // the verdict stamp gets the room right of the grades, turned 6 degrees
    var room = R - (L + 440) - 16;
    track(x, 3); var vs = fit(x, c.v, "700 {s}px " + SANS, 40, room - 76, 22);
    var vw = Math.min(room, x.measureText(c.v).width + 76); track(x, 0);
    stamp(x, L + 440 + room / 2, sy, vw, 104, -6, vcol, null, c.v, "700 " + vs + "px " + SANS);

    // three numbers
    var ny = sy + 100, col = (CW - 48) / 3;
    [[c.apy, "a year"], [String(c.yrs), c.yrs === 1 ? "year" : "years"], [c.diff, "vs the fair price"]].forEach(function (n, i) {
      var nx = L + i * (col + 24);
      x.fillStyle = INK; x.fillRect(nx, ny, col, 4);
      fit(x, n[0], "700 {s}px " + MONO, 62, col, 30); x.fillText(n[0], nx, ny + 76);
      x.font = "26px " + SANS; x.fillStyle = INK3; x.fillText(n[1], nx, ny + 114);
    });

    // fair range strip, same scale rule as the page's range_strip()
    var ry = ny + 170;
    x.font = "600 28px " + SANS; x.fillStyle = INK;
    x.fillText(clipText(x, "Fair price from " + c.nComps + " comparable deals", CW), L, ry);
    x.font = "26px " + SANS; x.fillStyle = INK2;
    x.fillText(clipText(x, c.lo + " to " + c.hi + ", middle " + c.mid, CW), L, ry + 38);
    var v = c.r, lo = v[0], mid = v[1], hi = v[2], act = v[3];
    var a = Math.min(lo, act), b = Math.max(hi, act), pad = (b - a) * 0.08 || 1;
    a = Math.max(0, a - pad); b = b + pad;
    var px = function (val) { return L + 10 + (CW - 20) * (val - a) / (b - a); };
    var by = ry + 120;
    x.fillStyle = INK3; x.fillRect(L, by - 1, CW, 2);
    x.fillStyle = "rgba(110,104,93,0.28)"; x.fillRect(px(lo), by - 18, px(hi) - px(lo), 36);
    x.strokeStyle = INK2; x.lineWidth = 2; x.setLineDash([6, 5]);
    x.beginPath(); x.moveTo(px(mid), by - 24); x.lineTo(px(mid), by + 24); x.stroke(); x.setLineDash([]);
    x.fillStyle = RED; x.fillRect(px(act) - 3, by - 34, 6, 68);
    x.font = "700 26px " + MONO; x.textAlign = "center";
    var lab = c.apy + " signed", lw = x.measureText(lab).width;
    x.fillText(lab, Math.min(R - lw / 2, Math.max(L + lw / 2, px(act))), by - 46);
    x.font = "24px " + MONO; x.fillStyle = INK3;
    var tl = x.measureText(c.lo).width / 2, th = x.measureText(c.hi).width / 2;
    var tlo = Math.max(L + tl, px(lo)), thi = Math.min(R - th, px(hi));
    if (thi - tlo < tl + th + 16) { tlo = (tlo + thi) / 2 - (tl + th + 16) / 2; thi = tlo + tl + th + 16; }
    x.fillText(c.lo, tlo, by + 56); x.fillText(c.hi, thi, by + 56);
    x.textAlign = "left";

    // terms
    var ty = by + 104, tw = (CW - 36) / 4;
    [["Total value", c.value], ["Guaranteed", c.gtd], ["Of " + c.capYear + " cap", c.capPct], ["Age signed", c.age]].forEach(function (t, i) {
      var tx = L + i * (tw + 12);
      x.font = "22px " + SANS; x.fillStyle = INK3; x.fillText(t[0], tx, ty);
      var pend = t[1] === "not reported yet";
      x.fillStyle = INK; fit(x, t[1], (pend ? "400 {s}px " + SANS : "700 {s}px " + MONO), pend ? 24 : 34, tw - 6, 18);
      x.fillText(t[1], tx, ty + 42);
    });

    // closest comps
    var cy = ty + 92;
    x.fillStyle = LINE; x.fillRect(L, cy - 34, CW, 2);
    x.font = "600 24px " + SANS; x.fillStyle = INK3; track(x, 2);
    x.fillText("CLOSEST COMPARABLE DEALS, AS SIGNED", L, cy); track(x, 0);
    (c.comps || []).forEach(function (p, i) {
      var y = cy + 46 + i * 44;
      x.font = "700 26px " + MONO; x.fillStyle = INK; x.textAlign = "right";
      var right = p.apy + "  " + p.pc + " of cap";
      x.fillText(right, R, y);
      var rw = x.measureText(right).width;
      x.textAlign = "left"; x.font = "28px " + SANS; x.fillStyle = INK;
      var who = p.p + ", " + p.t + " " + p.y;
      x.fillText(clipText(x, who, CW - rw - 28), L, y);
    });

    var cardH = cy + 46 + 2 * 44 + 40 - top;
    x.globalCompositeOperation = "destination-over";
    x.fillStyle = CARD; rrect(x, L - 24, top, CW + 48, cardH, 18); x.fill();
    x.fillStyle = LINE; rrect(x, L - 24 + 10, top + 10, CW + 48, cardH, 18); x.fill();
    x.fillStyle = "rgba(179,38,30,0.30)"; x.fillRect(66, 0, 3, H);
    x.fillStyle = "rgba(56,94,140,0.10)";
    for (var y = 46; y < H; y += 46) x.fillRect(0, y, W, 2);
    x.fillStyle = PAPER; x.fillRect(0, 0, W, H);
    x.globalCompositeOperation = "source-over";
    x.strokeStyle = INK; x.lineWidth = 3; rrect(x, L - 24, top, CW + 48, cardH, 18); x.stroke();

    // wordmark, label, footer
    x.textBaseline = "alphabetic"; x.textAlign = "left";
    x.font = "44px " + SERIF; x.fillStyle = INK; x.fillText("Fair Catch", L, 98);
    var wm = x.measureText("Fair Catch").width; x.fillStyle = RED; x.fillText(".", L + wm, 98);
    x.font = "600 22px " + SANS; x.fillStyle = INK3; x.textAlign = "right"; track(x, 2);
    x.fillText("CONTRACT GRADE", R, 94); track(x, 0); x.textAlign = "left";
    var fy = Math.max(top + cardH + 62, H - 84);
    x.font = "22px " + SANS; x.fillStyle = INK3;
    x.fillText("Grades are opinion and analysis, judged at signing.", L, fy);
    x.font = "24px " + MONO; x.fillStyle = INK2;
    x.fillText(clipText(x, location.host + location.pathname, CW), L, fy + 38);
    return cv;
  }

  // ---- the dialog
  var dlg, img, blob, url;
  function toBlob(cv) {
    return new Promise(function (res) {
      if (cv.toBlob) cv.toBlob(res, "image/png");
      else { var d = atob(cv.toDataURL("image/png").split(",")[1]), u = new Uint8Array(d.length); for (var i = 0; i < d.length; i++) u[i] = d.charCodeAt(i); res(new Blob([u], { type: "image/png" })); }
    });
  }
  function file() { try { return new File([blob], c.file, { type: "image/png" }); } catch (e) { return null; } }
  function canShare() { var f = file(); return !!(f && navigator.canShare && navigator.canShare({ files: [f] })); }
  function say(t) { dlg.querySelector(".share-msg").textContent = t; }

  function build() {
    dlg = document.createElement("div");
    dlg.className = "share-dlg"; dlg.hidden = true;
    dlg.innerHTML = '<div class="share-box" role="dialog" aria-modal="true" aria-labelledby="share-h">' +
      '<div class="share-top"><h2 id="share-h">Deal photo</h2><button type="button" class="share-x" aria-label="Close">\u00d7</button></div>' +
      '<div class="share-img"><img alt=""></div>' +
      '<div class="share-acts"><button type="button" data-act="share" hidden>Share</button><button type="button" data-act="save">Save image</button>' +
      '<button type="button" data-act="copy" hidden>Copy image</button></div><p class="share-msg small" aria-live="polite"></p></div>';
    document.body.appendChild(dlg);
    img = dlg.querySelector("img");
    dlg.addEventListener("click", function (e) {
      if (e.target === dlg || e.target.closest(".share-x")) return close();
      var b = e.target.closest("[data-act]");
      if (b) act(b.getAttribute("data-act"));
    });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !dlg.hidden) close(); });
  }
  function close() { dlg.hidden = true; document.documentElement.classList.remove("share-open"); btn.focus(); }
  function act(a) {
    if (a === "share") {
      navigator.share({ files: [file()], title: c.player + " " + c.capYear + " | Fair Catch", text: location.href })
        .catch(function (e) { if (e && e.name !== "AbortError") say("Sharing didn't work here. Use Save image instead."); });
    } else if (a === "save") {
      var l = document.createElement("a"); l.href = url; l.download = c.file;
      document.body.appendChild(l); l.click(); l.remove(); say("Saved as " + c.file + ".");
    } else if (a === "copy") {
      navigator.clipboard.write([new ClipboardItem({ "image/png": blob })])
        .then(function () { say("Copied. Paste it into a text or a post."); }, function () { say("Couldn't copy here. Use Save image instead."); });
    }
  }

  btn.addEventListener("click", function () {
    if (!dlg) build();
    btn.disabled = true;
    fontsReady().then(function () { return toBlob(draw()); }).then(function (b) {
      blob = b; if (url) URL.revokeObjectURL(url); url = URL.createObjectURL(b);
      img.src = url;
      img.alt = c.player + "'s " + c.capYear + " deal: player grade " + c.pg + ", team grade " + c.tg + ", " + c.v + ". " + c.apy + " a year for " + c.yrs + " years.";
      dlg.querySelector('[data-act="share"]').hidden = !canShare();
      dlg.querySelector('[data-act="copy"]').hidden = !(window.ClipboardItem && navigator.clipboard && navigator.clipboard.write);
      say(""); dlg.hidden = false; document.documentElement.classList.add("share-open");
      (dlg.querySelector('[data-act="share"]:not([hidden])') || dlg.querySelector('[data-act="save"]')).focus();
    }).catch(function () { btn.title = "Couldn't make the photo in this browser."; }).then(function () { btn.disabled = false; });
  });
})();
