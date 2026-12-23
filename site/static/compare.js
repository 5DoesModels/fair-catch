// Compare two graded deals side by side. Data: /data/deals.json
// row: [player, pos, team, year, apy, apy_pct, years, gtd_share, verdict, pgrade, tgrade, fair_mid, fair_lo, fair_hi, prod, age, url, type]
(function () {
  var D = null, names = null, example = false, picked = [null, null], out = document.getElementById("cmp-out");
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function money(m) { return m == null ? "–" : (m >= 1 ? "$" + m.toFixed(1) + "M" : "$" + Math.round(m * 1000) + "K"); }
  var VC = { "OVERPAID": "v-over", "PLAYER-FRIENDLY": "v-pf", "FAIR": "v-fair", "TEAM-FRIENDLY": "v-tf", "BARGAIN": "v-bar" };
  fetch("/data/deals.json").then(function (r) { return r.json(); }).then(function (d) {
    D = d;
    names = d.map(function (r) { return [r[0] + " " + r[3], r[1] + " \u00b7 " + r[2].replace("/", " "), r]; });
    var q = new URLSearchParams(location.search);
    ["a", "b"].forEach(function (k, i) {
      var u = q.get(k); if (!u) return;
      var hit = D.filter(function (r) { return r[16] === u; })[0];
      if (hit) { picked[i] = hit; document.getElementById("cmp-" + (i + 1)).value = label(hit); }
    });
    // nothing picked yet: show a real pair, so the page explains itself
    if (!picked[0] && !picked[1]) {
      picked = (out.getAttribute("data-example") || "").split("|").map(function (u) { return D.filter(function (r) { return r[16] === u; })[0] || null; });
      example = !!(picked[0] && picked[1]);
      if (!example) picked = [null, null];
    }
    render();
    out.setAttribute("aria-live", "polite"); // from here on, read out what the visitor's own pick changes
  });
  function label(r) { return r[0] + ", " + r[3] + " " + r[2].split("/").pop(); }
  // [name, "position · team · year", the deal]: the shape FC.find reads
  function entries() { return names; }
  [1, 2].forEach(function (i) {
    var inp = document.getElementById("cmp-" + i);
    FC.suggest(inp, document.getElementById("cmp-" + i + "-list"), {
      entries: entries,
      row: function (h) { var r = h[2]; return esc(r[0]) + " <span class='small'>" + esc(r[1]) + ", " + r[3] + " " + esc(r[2].split("/").pop()) + ", " + money(r[4]) + "/yr</span>"; },
      pick: function (h) {
        if (example) { example = false; picked = [null, null]; }
        picked[i - 1] = h[2]; inp.value = label(h[2]); render();
      },
      none: "No graded deal for that name. Players on rookie or minimum deals aren't graded."
    });
  });
  function bar(r) {
    // position of the actual deal inside its fair range, as a share of cap
    var lo = r[12], hi = r[13], v = r[5], a = Math.min(lo, v) * 0.8, b = Math.max(hi, v) * 1.15;
    var x = function (p) { return ((p - a) / (b - a) * 100).toFixed(1) + "%"; };
    return "<div class='cmp-bar'><span class='cmp-range' style='left:" + x(lo) + ";width:calc(" + x(hi) + " - " + x(lo) + ")'></span>" +
      "<span class='cmp-dot' style='left:" + x(v) + "' title='Signed: " + v.toFixed(1) + "% of cap'></span></div>";
  }
  function render() {
    if (!picked[0] && !picked[1]) { out.innerHTML = ""; return; }
    var rows = [
      ["Signed", function (r) { return r[3] + ", " + esc(r[2]) + " (" + esc(r[17]) + ")"; }],
      ["APY", function (r) { return "<span class='money'>" + money(r[4]) + "</span>"; }],
      ["Share of the cap", function (r) { return r[5].toFixed(1) + "%"; }],
      ["Years", function (r) { return r[6] == null ? "–" : r[6]; }],
      ["Guaranteed", function (r) { return r[7] == null ? "–" : r[7] + "% of total"; }],
      ["Age, production", function (r) { return (+r[15]).toFixed(1) + ", " + Math.round(r[14]); }],
      ["Fair range (cap share)", function (r) { return r[12].toFixed(1) + "–" + r[13].toFixed(1) + "%, middle " + r[11].toFixed(1) + "%"; }],
      ["vs fair middle", function (r) { var d = Math.round((r[5] / r[11] - 1) * 100); return (d >= 0 ? "+" : "") + (d + 0) + "%"; }],
      ["Where it landed", function (r) { return bar(r); }],
      ["Verdict", function (r) { return "<span class='chip " + (VC[r[8]] || "") + "'>" + esc(r[8]) + "</span>"; }],
      ["Grade: player / team", function (r) { return esc(r[9]) + " / " + esc(r[10]); }],
      ["", function (r) { return "<a href='" + esc(r[16]) + "'>Full grade</a>"; }]
    ];
    var head = "<tr><th></th>" + picked.map(function (r) { return "<th>" + (r ? esc(r[0]) + " <span class='small'>" + esc(r[1]) + "</span>" : "Pick a deal") + "</th>"; }).join("") + "</tr>";
    var body = rows.map(function (row) {
      return "<tr><th scope='row'>" + row[0] + "</th>" + picked.map(function (r) { return "<td>" + (r ? row[1](r) : "") + "</td>"; }).join("") + "</tr>";
    }).join("");
    var share = picked[0] && picked[1] && !example ? "<p class='small'>Link to this comparison: <a href='?a=" + encodeURIComponent(picked[0][16]) + "&b=" + encodeURIComponent(picked[1][16]) + "'>copy this link</a>.</p>" : "";
    var intro = example ? "<p class='cmp-eg'><strong>An example:</strong> two of the biggest " + esc(picked[0][1]) + " deals. Type a name above to compare your own.</p>" : "";
    out.innerHTML = intro + "<div class='table-wrap'><table class='cmp'><thead>" + head + "</thead><tbody>" + body + "</tbody></table></div>" + share;
  }
})();
