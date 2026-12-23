// Fair Catch deal builder. Same comp math as pipeline/valuation.py.
(function () {
  var D = null, names = null, example = false;
  var form = document.getElementById("builder");
  var out = document.getElementById("b-result");
  var nameIn = document.getElementById("b-player");
  var list = document.getElementById("b-suggest");
  var TYPE = { rookie_ext: "Rookie extension", free_agent: "Free agent", re_sign: "Re-sign / extension" };
  var yearIn = document.getElementById("b-year"), capIn = document.getElementById("b-cap");
  // Changing the league year fills in that year's estimated cap.
  var CAPS = JSON.parse(yearIn.getAttribute("data-caps") || "{}");
  var MARKET = parseInt(yearIn.getAttribute("data-market"), 10);
  var capKeys = Object.keys(CAPS).map(Number).sort(function (a, b) { return a - b; });
  var capRate = capKeys.length > 1 ? Math.pow(CAPS[capKeys[capKeys.length - 1]] / CAPS[capKeys[0]], 1 / (capKeys.length - 1)) - 1 : 0.07;
  function capFor(y) { return CAPS[y] || CAPS[capKeys[capKeys.length - 1]] * Math.pow(1 + capRate, y - capKeys[capKeys.length - 1]); }
  yearIn.addEventListener("change", function () {
    var y = parseInt(yearIn.value, 10);
    capIn.value = CAPS[y] ? (+CAPS[y]).toFixed(1) : capIn.defaultValue;
    // a picked player is older when he signs later
    if (picked && picked[0] === nameIn.value.trim() && !isNaN(MARKET)) document.getElementById("b-age").value = (+picked[2] + y - MARKET).toFixed(1);
  });
  var POS = {};
  Array.prototype.forEach.call(document.getElementById("b-pos").options, function (o) { POS[o.value] = o.text; });

  fetch("/data/builder.json").then(function (r) { return r.json(); }).then(function (d) {
    D = d;
    names = d.players.map(function (p) { return [p[0], p[1] + " \u00b7 ", p]; });
    // /builder/?player=Name fills in that player and runs the builder
    var q = new URLSearchParams(location.search).get("player");
    if (q) {
      var p = D.players.filter(function (x) { return x[0].toLowerCase() === q.toLowerCase(); })[0];
      if (p) { pick(p); run(); }
    }
    // nothing asked for: show a real player, so the page explains itself
    if (!picked && !nameIn.value) {
      var eg = D.players.filter(function (x) { return x[0] === D.example; })[0];
      if (eg) { pick(eg); example = true; run(true); }
    }
    out.setAttribute("aria-live", "polite"); // from here on, read out what the visitor's own choices change
  });
  function run(eg) { example = !!eg; form.requestSubmit ? form.requestSubmit() : form.dispatchEvent(new Event("submit")); }
  var picked = null;
  function pick(p) {
    picked = p;
    nameIn.value = p[0];
    document.getElementById("b-pos").value = p[1];
    var yy = parseInt(yearIn.value, 10);
    document.getElementById("b-age").value = (+p[2] + (isNaN(MARKET) || isNaN(yy) ? 0 : yy - MARKET)).toFixed(1);
    document.getElementById("b-prod").value = (+p[3]).toFixed(1);
  }

  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function money(m) { return m >= 1 ? "$" + m.toFixed(1) + "M" : "$" + Math.round(m * 1000) + "K"; }

  function wquantile(v, w, qs) {
    var idx = v.map(function (_, i) { return i; }).sort(function (a, b) { return v[a] - v[b]; });
    var sv = idx.map(function (i) { return v[i]; }), sw = idx.map(function (i) { return w[i]; });
    var tot = sw.reduce(function (a, b) { return a + b; }, 0), cum = 0, cw = [];
    for (var i = 0; i < sw.length; i++) { cw.push((cum + sw[i] / 2) / tot); cum += sw[i]; }
    return qs.map(function (q) {
      if (q <= cw[0]) return sv[0];
      for (var i = 1; i < cw.length; i++) if (q <= cw[i]) {
        var t = (q - cw[i - 1]) / (cw[i] - cw[i - 1]); return sv[i - 1] + t * (sv[i] - sv[i - 1]);
      }
      return sv[sv.length - 1];
    });
  }

  function solve(A, y) {  // small Gauss-Jordan solve for the normal equations
    var n = y.length, M = A.map(function (row, i) { return row.concat([y[i]]); });
    for (var c = 0; c < n; c++) {
      var piv = c;
      for (var r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[piv][c])) piv = r;
      var tmp = M[c]; M[c] = M[piv]; M[piv] = tmp;
      if (Math.abs(M[c][c]) < 1e-12) return null;
      for (r = 0; r < n; r++) if (r !== c) {
        var f = M[r][c] / M[c][c];
        for (var k = c; k <= n; k++) M[r][k] -= f * M[c][k];
      }
    }
    return M.map(function (row, i) { return row[n] / row[i]; });
  }
  function avg(v, w) { var s = 0, t = 0; for (var i = 0; i < v.length; i++) { s += v[i] * w[i]; t += w[i]; } return s / t; }
  function ptp(v) { return Math.max.apply(null, v) - Math.min.apply(null, v); }

  // Same as fit_slopes in valuation.py: weighted least squares of log pay on production and age.
  function fitSlopes(x, ages, ly, w, neff, P) {
    if (neff < 6) return [0, 0];
    var useP = ptp(x) > 8, useA = ptp(ages) > 2;
    if (!useP && !useA) return [0, 0];
    var xm = avg(x, w), am = avg(ages, w), cols = [];
    for (var i = 0; i < w.length; i++) {
      var row = [1]; if (useP) row.push(x[i] - xm); if (useA) row.push(ages[i] - am); cols.push(row);
    }
    var k = cols[0].length, A = [], y = [];
    for (var r = 0; r < k; r++) {
      A.push([]); var s = 0;
      for (var c = 0; c < k; c++) { var t = 0; for (i = 0; i < w.length; i++) t += w[i] * cols[i][r] * cols[i][c]; A[r].push(t); }
      for (i = 0; i < w.length; i++) s += w[i] * cols[i][r] * ly[i];
      y.push(s);
    }
    var beta = solve(A, y); if (!beta) return [0, 0];
    var j = 1, sp = 0, sa = 0;
    if (useP) { sp = Math.min(Math.max(beta[j], 0), P.MAX_SLOPE); j++; }
    if (useA) sa = Math.min(Math.max(beta[j], -P.MAX_AGE_SLOPE), 0);
    return [sp, sa];
  }
  function band(r) { return r == null ? 2 : r; }

  function weights(t, P, ageBw, prodBw, years, mix) {
    var comps = [], yrs = years || P.COMP_YEARS, mx = mix || 0.15;
    D.deals.forEach(function (d) {
      var pos = d[1], year = d[2];
      if (year > t.year || year <= t.year - yrs) return;
      if (pos !== t.pos && pos !== P.SIBLINGS[t.pos]) return;
      var typeW = d[3] === t.type ? 1 : ((d[3] === "rookie_ext") !== (t.type === "rookie_ext") ? mx : 0.4);
      var gap = Math.abs(band(d[11]) - band(t.band));
      if (t.type === "rookie_ext" && d[3] === "rookie_ext") typeW *= gap === 0 ? 1 : (gap === 1 ? 0.5 : 0.25);
      if (t.first) typeW *= d[12] ? (gap === 0 ? 1 : (gap === 1 ? 0.6 : 0.35)) : P.FIRST_DEAL_W;
      // role: lean on comps who played a similar role (production 30+ is a regular)
      if (t.role === "starter") typeW *= d[5] >= 45 ? 1 : 0.35;
      else if (t.role === "rotation") typeW *= (d[5] >= 25 && d[5] < 60) ? 1 : 0.5;
      else if (t.role === "backup") typeW *= d[5] < 35 ? 1 : 0.35;
      var w = (pos === t.pos ? 1 : 0.5) *
        Math.exp(-0.5 * Math.pow((d[4] - t.age) / ageBw, 2)) *
        Math.exp(-0.5 * Math.pow((d[5] - t.prod) / prodBw, 2)) *
        typeW * Math.pow(P.RECENCY, t.year - year);
      // contract length (valuation.comp_weights): same length counts fully
      if (t.len && P.LEN_DECAY < 1) w *= Math.pow(P.LEN_DECAY, Math.abs(d[13] - Math.min(t.len, 5)));
      if (w > 0.01) comps.push({ d: d, w: w });
    });
    return comps;
  }

  // Same smoothing as valuation.fair_for: average (log scale) the fair middle
  // at his production and 4 and 8 points either side, weights 1-2-3-2-1.
  function computeSmooth(t) {
    var r = compute(t);
    if (!r || !(r.mid > 0)) return r;
    var offs = [[-8, 1], [-4, 2], [4, 2], [8, 1]], sl = 3 * Math.log(r.mid), sw = 3;
    offs.forEach(function (o) {
      var t2 = Object.assign({}, t, { prod: Math.min(100, Math.max(1, t.prod + o[0])) });
      var r2 = compute(t2);
      if (r2 && r2.mid > 0) { sl += o[1] * Math.log(r2.mid); sw += o[1]; }
    });
    var k = Math.exp(sl / sw) / r.mid;
    r.lo *= k; r.mid *= k; r.hi *= k;
    r.adj = r.adj.map(function (v) { return v * k; });
    return r;
  }

  // With a length picked: same as render.length_prices on the free agent
  // pages. The smoothed price for any length, times (price at this length,
  // with the second opinion) / (price for any length), both unsmoothed.
  function computeFor(t) {
    if (!t.len) return computeSmooth(t);
    var any = Object.assign({}, t, { len: 0 });
    var rs = computeSmooth(any), r0 = compute(any), rl = compute(t);
    if (!rl) return rs;
    rl = m2Blend(t, rl);
    if (!rs || !r0 || !(r0.mid > 0)) return rl;
    var k = rs.mid / r0.mid;
    rl.lo *= k; rl.mid *= k; rl.hi *= k;
    rl.adj = rl.adj.map(function (v) { return v * k; });
    return rl;
  }

  // Second opinion (valuation.m2_blend): a formula fit on every deal of the
  // six league years before, blended 25% when the contract length is known.
  function m2Blend(t, r) {
    var M = D.params.M2;
    if (!M || !t.len || M.skip.indexOf(t.pos) !== -1) return r;
    var beta = M.beta[String(t.year)] || M.beta[String(M.last)];
    if (!beta) return r;
    var f = [], pr = t.prod / 100;
    M.pos.forEach(function (p) { var is = p === t.pos ? 1 : 0; f.push(is, is * pr, is * pr * pr); });
    var a = (t.age - 28) / 4; f.push(a, a * a);
    M.types.forEach(function (ty) { f.push(ty === t.type ? 1 : 0); });
    var term = Math.min(t.len, 5);
    for (var n = 1; n <= 5; n++) f.push(term === n ? 1 : 0);
    if (t.prior != null && t.prior > 0) { f.push(Math.log(Math.max(t.prior, 0.2)), 0); } else { f.push(0, 1); }
    f.push(band(t.band)); f.push(t.elite ? 1 : 0); f.push(1);
    var lp = 0; for (var i = 0; i < f.length; i++) lp += f[i] * beta[i];
    var sc = (t.type === "free_agent" && t.scarce > 1) ? t.scarce : 1;
    var k = Math.pow(Math.exp(lp) / (r.mid / sc), M.w);
    r.lo *= k; r.mid *= k; r.hi *= k;
    r.adj = r.adj.map(function (v) { return v * k; });
    r.notes.push("With the length set, a formula fit on every deal of the last six league years counts " + Math.round(M.w * 100) + "% (it says " + Math.exp(lp).toFixed(1) + "% of the cap).");
    return r;
  }

  function compute(t) {
    var P = D.params, g = D.growth[t.pos] || 0, notes = [];
    var comps = weights(t, P, 2.5, P.PROD_BW);
    var sw0 = 0, sq0 = 0;
    comps.forEach(function (c) { sw0 += c.w; sq0 += c.w * c.w; });
    if (comps.length && sw0 * sw0 / sq0 < P.THIN_N) {
      // thin market: two more league years, other deal types count more (valuation._fair_at)
      comps = weights(t, P, 2.5, P.PROD_BW, P.COMP_YEARS + 2, 0.4);
      notes.push("Thin market: only a few close deals, so the search looked back two more years and leaned more on other kinds of deals.");
    }
    if (comps.length < 5) { comps = weights(t, P, 5, P.PROD_BW * 1.5); if (comps.length >= 5) notes.push("Thin market: the comp search was widened."); }
    if (comps.length < 5) return null;
    comps.sort(function (a, b) { return b.w - a.w; });
    var w = comps.map(function (c) { return c.w; });
    var x = comps.map(function (c) { return c.d[5]; });
    var ages = comps.map(function (c) { return c.d[4]; });
    var ly = comps.map(function (c) { return Math.log(Math.max(c.d[6], 0.05)) + (t.year - c.d[2]) * Math.log(1 + g); });
    var sw = w.reduce(function (a, b) { return a + b; }, 0);
    var neff = sw * sw / w.reduce(function (a, b) { return a + b * b; }, 0);
    var sl = fitSlopes(x, ages, ly, w, neff, P);
    var adj = ly.map(function (l, i) {
      var s = Math.min(Math.max(sl[0] * (t.prod - x[i]) + sl[1] * (t.age - ages[i]), -P.MAX_SHIFT), P.MAX_SHIFT); return Math.exp(l + s);
    });
    var q = wquantile(adj, w, [0.25, 0.5, 0.75]), lo = q[0], mid = q[1], hi = q[2];
    var samePos = comps.map(function (c) { return c.d[1] === t.pos; });
    var lySame = ly.filter(function (_, i) { return samePos[i]; });
    var ceiling = (P.CEIL_LIFT || 1) * Math.exp(Math.max.apply(null, lySame.length ? lySame : ly));
    var raw = comps.map(function (c) { return c.d[6]; });
    var rawSame = raw.filter(function (_, i) { return samePos[i]; });
    var ceilingRaw = Math.max.apply(null, rawSame.length ? rawSame : raw);
    mid = Math.min(mid, ceiling); hi = Math.min(hi, ceiling * 1.05); lo = Math.min(lo, mid);
    var spread = Math.min(Math.max(lo > 0 ? Math.log(hi / lo) / 1.35 : P.MAX_SPREAD, P.MIN_SPREAD), P.MAX_SPREAD);
    lo = Math.min(lo, mid * Math.exp(-0.5 * spread)); hi = Math.max(hi, mid * Math.exp(0.5 * spread));
    hi = Math.min(hi, Math.max(ceiling * 1.05, mid * 1.05));
    // market checks, same order as valuation.market_checks
    var k;
    // the floor fades out between TOP_FLOOR_FADE_FROM and TOP_FLOOR_FADE_TO (valuation.market_checks)
    var ageK = P.TOP_FLOOR_FADE_TO ? Math.min(1, Math.max(0, (P.TOP_FLOOR_FADE_TO - t.age) / (P.TOP_FLOOR_FADE_TO - P.TOP_FLOOR_FADE_FROM)))
      : (t.age <= P.TOP_FLOOR_MAX_AGE ? 1 : 0);
    var ramp = P.TOP_FLOOR_RAMP ? Math.min(1, Math.max(0, (t.prod - (P.TOP_FLOOR_FROM - P.TOP_FLOOR_RAMP)) / P.TOP_FLOOR_RAMP)) : (t.prod >= P.TOP_FLOOR_FROM ? 1 : 0);
    if (ramp > 0 && t.elite && ageK > 0) {
      var floor = ageK * ramp * (0.70 + 0.20 * Math.max(0, t.prod - P.TOP_FLOOR_FROM) / (100 - P.TOP_FLOOR_FROM)) * ceilingRaw;
      if (floor > mid) { k = floor / mid; lo *= k; hi = Math.max(hi * k, floor); mid = floor;
        spread = Math.min(spread, P.MIN_SPREAD); lo = Math.max(lo, mid * Math.exp(-0.675 * spread)); hi = Math.min(hi, mid * Math.exp(0.675 * spread));
        notes.push("Top of the market: a proven star's fair middle can't fall below " + floor.toFixed(1) + "% of the cap."); }
    }
    var anchored = false;
    if (t.anchor != null && t.anchor > 0) {
      k = Math.pow(t.anchor / mid, P.ANCHOR_WEIGHT); lo *= k; mid *= k; hi *= k; anchored = true;
      notes.push("Released from a veteran deal in the last two years: the contract he signed after (" + t.anchor.toFixed(2) + "% of cap) counts " + Math.round(P.ANCHOR_WEIGHT * 100) + "%.");
    }
    if (!anchored && t.prior != null && t.prior > 0) {
      var pw = P.PRIOR_WEIGHT * Math.pow(P.PRIOR_FADE, Math.max(0, (t.priorAgo || 0) - 2));
      k = Math.pow(t.prior / mid, pw); lo *= k; mid *= k; hi *= k;
      notes.push("His last veteran contract (" + t.prior.toFixed(1) + "% of cap) counts " + Math.round(pw * 100) + "%.");
    }
    if (t.type === "free_agent" && t.scarce > 1) {
      lo *= t.scarce; mid *= t.scarce; hi *= t.scarce;
      notes.push("One of the top 3 free agents at his position this year: the open-market price includes a " + Math.round((t.scarce - 1) * 100) + "% premium for the bidding.");
    }
    var scale = mid / q[1];
    var spreadFinal = spread;
    return {
      comps: comps, adj: adj.map(function (v) { return v * scale; }), lo: lo, mid: mid, hi: hi, n: comps.length, notes: notes, spread: spreadFinal,
      gtd: wquantile(comps.map(function (c) { return c.d[7]; }), w, [0.25, 0.5, 0.75]),
      yrs: wquantile(comps.map(function (c) { return c.d[8]; }), w, [0.25, 0.5, 0.75])
    };
  }

  function render(t, r) {
    if (!r) {
      out.innerHTML = '<p class="note">Fewer than 5 comparable deals. Try a nearby age or production level, or another kind of deal.</p>';
      return;
    }
    var m = function (p) { return money(p * t.cap / 100); };
    var rows = r.comps.slice(0, 12).map(function (c, i) {
      var d = c.d;
      return "<tr><td>" + esc(d[0]) + "</td><td>" + esc(d[9]) + "</td><td class='num'>" + d[2] + "</td><td>" + TYPE[d[3]] +
        "</td><td class='num'>" + d[4].toFixed(1) + "</td><td class='num'>" + d[5].toFixed(0) + "</td><td class='num'>" + money(d[10]) +
        "</td><td class='num'>" + d[6].toFixed(1) + "%</td><td class='num'>" + r.adj[i].toFixed(1) + "%</td><td><span class='weight' style='width:" +
        Math.round(60 * c.w / r.comps[0].w) + "px'></span></td></tr>";
    }).join("");
    var smart = r.mid * Math.exp(-0.30 * r.spread), ask = r.mid * Math.exp(0.30 * r.spread);
    var y25 = Math.max(1, Math.round(r.yrs[0])), y50 = Math.max(1, Math.round(r.yrs[1])), y75 = Math.max(1, Math.round(r.yrs[2]));
    var sy, why;
    if (t.dir === "contend") { sy = Math.min(y50, 3); why = "Contending: keep it short and spend now, while the window is open."; }
    else if (t.dir === "rebuild") {
      if (t.age <= 27) { sy = y75; why = "Rebuilding with a young player: lock in a longer deal at a below-middle price; he'll still be good when the team is."; }
      else { sy = Math.min(y25, 2); why = "Rebuilding with a veteran: one or two years at most, or let him walk."; }
    } else { sy = y50; why = "In the middle: a normal length at a price a bit under the middle."; }
    var cards = "<div class='deal-cards'>" +
      "<div class='deal-card smart'><p class='kicker'>Smart deal for the team</p><p class='result-figure'>" + m(smart) + "</p><p>" + sy + " year" + (sy > 1 ? "s" : "") + ", about " + r.gtd[0].toFixed(0) + "% guaranteed</p><p class='small'>" + esc(why) + "</p></div>" +
      "<div class='deal-card fair'><p class='kicker'>Fair deal</p><p class='result-figure'>" + m(r.mid) + "</p><p>" + y50 + " year" + (y50 > 1 ? "s" : "") + ", about " + r.gtd[1].toFixed(0) + "% guaranteed</p><p class='small'>The middle of what comparable players signed for.</p></div>" +
      "<div class='deal-card ask'><p class='kicker'>Strong ask for the player</p><p class='result-figure'>" + m(ask) + "</p><p>" + y75 + " year" + (y75 > 1 ? "s" : "") + ", about " + r.gtd[2].toFixed(0) + "% guaranteed</p><p class='small'>Top of what's defensible from the comps.</p></div></div>";
    // the fair deal across the seasons it covers, against each season's cap
    var span = t.len ? Math.min(t.len, 5) : y50, capRows = "";
    for (var k = 0; k < span; k++) {
      var yy = t.signYear + k, cy = k === 0 ? t.cap : t.cap * capFor(yy) / capFor(t.signYear), apyM = r.mid * t.cap / 100;
      capRows += "<tr><td>" + yy + "</td><td class='num'>" + money(cy) + (k === 0 && t.capTyped ? "" : " <span class='small'>est.</span>") + "</td><td class='num'>" + money(apyM) +
        "</td><td class='num'>" + (100 * apyM / cy).toFixed(1) + "%</td></tr>";
    }
    var capTable = "<h3>The fair deal against future caps</h3><p class='small'>A flat " + money(r.mid * t.cap / 100) + " a year over " + span + " season" + (span > 1 ? "s" : "") +
      (span > 1 ? ". As the cap grows, the same money takes a smaller share of it." : ".") + (t.signYear > MARKET - 1 ? " Caps not yet set are estimates." : "") + "</p>" +
      "<div class='table-wrap' style='max-width:520px'><table><thead><tr><th>Season</th><th class='num'>Cap</th><th class='num'>APY</th><th class='num'>Share of cap</th></tr></thead><tbody>" + capRows + "</tbody></table></div>";
    out.innerHTML =
      (example && t.name ? "<p class='cmp-eg'><strong>An example.</strong> Type any player above, or describe one, to price your own.</p>" : "") +
      "<h2>Fair deal" + (t.name ? " for " + esc(t.name) : "") + "</h2>" + cards +
      "<p class='small'>Smart deal and strong ask are the model's starting points, 0.3 spreads below and above the fair middle, not advice for a particular team or player.</p>" +
      "<p class='small'>" + esc(POS[t.pos]) + ", age " + t.age.toFixed(1) + ", production " + t.prod.toFixed(0) + ", " + TYPE[t.type].toLowerCase() + ", " + t.signYear + " league year, " + money(t.cap) + " cap.</p>" +
      "<div class='grid-2'><div><p class='kicker'>APY</p><p class='result-figure'>" + m(r.lo) + " &ndash; " + m(r.hi) + "</p>" +
      "<p>Middle: <span class='money'>" + m(r.mid) + "</span> (<span class='money'>" + r.mid.toFixed(1) + "%</span> of the cap)</p></div>" +
      "<div><p class='kicker'>Full guarantee at signing</p><p class='result-figure'>" + r.gtd[0].toFixed(0) + "% &ndash; " + r.gtd[2].toFixed(0) + "%</p>" +
      "<p>of total value. Length: <span class='money'>" + (r.yrs[0].toFixed(0) === r.yrs[2].toFixed(0) ? r.yrs[0].toFixed(0) : r.yrs[0].toFixed(0) + "&ndash;" + r.yrs[2].toFixed(0)) + "</span> " + (r.yrs[2].toFixed(0) === "1" ? "year" : "years") + ".</p></div></div>" +
      capTable +
      (r.notes.length ? "<h3>Market checks</h3><ul class='checks'>" + r.notes.map(function (n) { return "<li>" + esc(n) + "</li>"; }).join("") + "</ul>" : "") +
      "<h3>The comps behind it</h3><p class='small'>The 12 closest of " + r.n + " comparable deals. \"Adjusted\" moves each one to this production level and age, the market checks, and the " + t.year + " market.</p>" +
      "<div class='table-wrap'><table><thead><tr><th>Player</th><th>Team</th><th class='num'>Signed</th><th>Type</th><th class='num'>Age</th><th class='num'>Prod.</th><th class='num'>APY</th><th class='num'>% cap</th><th class='num'>Adjusted</th><th>Closeness</th></tr></thead><tbody>" +
      rows + "</tbody></table></div>";
  }

  form.addEventListener("input", function () { example = false; });
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    if (!D) { out.innerHTML = "<p>Loading data, try again in a second.</p>"; return; }
    var t = {
      name: nameIn.value.trim(),
      pos: document.getElementById("b-pos").value,
      age: parseFloat(document.getElementById("b-age").value),
      prod: parseFloat(document.getElementById("b-prod").value),
      type: document.getElementById("b-type").value,
      signYear: parseInt(document.getElementById("b-year").value, 10),
      cap: parseFloat(document.getElementById("b-cap").value),
      role: document.getElementById("b-role").value,
      len: parseInt(document.getElementById("b-len").value, 10) || 0,
      dir: document.getElementById("b-dir").value,
      band: 2, first: document.getElementById("b-type").value === "rookie_ext", elite: false, prior: null, priorAgo: null, anchor: null, scarce: 1
    };
    // Prices come from the coming league year's market; a later signing year changes the cap, not the share.
    t.year = isNaN(MARKET) ? t.signYear : Math.min(t.signYear, MARKET);
    t.capTyped = Math.abs(t.cap - capFor(t.signYear)) > 0.05;
    if (isNaN(t.age) || isNaN(t.prod)) {
      out.innerHTML = '<p class="note">Enter an age and a production percentile (0 to 100), or pick a player.</p>';
      return;
    }
    if (!(t.cap > 0)) {  // blank or zero cap: use the estimate for that year
      t.cap = capFor(t.signYear) || +capIn.defaultValue;
      capIn.value = t.cap.toFixed(1);
      t.capTyped = false;
    }
    if (picked && picked[0] === t.name) {
      t.elite = !!picked[4]; t.band = picked[5]; t.prior = picked[6]; t.priorAgo = picked[7]; t.anchor = picked[8]; t.scarce = picked[9] || 1;
      t.first = picked[6] == null;
    }
    render(t, computeFor(t));
  });

  FC.suggest(nameIn, list, {
    entries: function () { return names; },
    row: function (h) { var p = h[2]; return esc(p[0]) + " <span class='small'>" + esc(p[1]) + ", age " + p[2] + ", production " + p[3].toFixed(0) + "</span>"; },
    pick: function (h) { pick(h[2]); run(); },
    none: "No player by that name. You can still describe one below."
  });
  // typing over the example replaces it instead of adding to it
  nameIn.addEventListener("focus", function () { if (example) nameIn.select(); });
})();
