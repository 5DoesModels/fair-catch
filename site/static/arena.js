// Practice arena: negotiate a real free agent's next deal against a scripted
// opponent. Shared facts come from /data/arena.json (Fair Catch's numbers);
// each side's private facts are written here from those numbers with a
// seeded random draw, so "Replay this packet" gives the same packet back.
//
// The economics: each side scores a deal in points, 0 at its walk-away and
// 100 at its goal. Yearly pay, length and the guaranteed share all count,
// with weights each side keeps private. Because the two sides weigh length
// and guarantees differently, trading on them can make both sides better off.
(function () {
  "use strict";
  var root = document.getElementById("arena");
  if (!root) return;
  var html = document.documentElement;
  var still = function () { return html.classList.contains("calm") || matchMedia("(prefers-reduced-motion: reduce)").matches; };

  // ------------------------------------------------------------ helpers
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function fmt(m) {
    if (m == null || isNaN(m)) return "\u2013";
    var s = m < 0 ? "\u2212" : ""; m = Math.abs(m);
    return m >= 1 ? s + "$" + m.toFixed(1) + "M" : s + "$" + Math.round(m * 1000) + "K";
  }
  function yrs(n) { return n + (n === 1 ? " year" : " years"); }
  function clamp(x, a, b) { return Math.max(a, Math.min(b, x)); }
  function lerp(a, b, t) { return a + (b - a) * t; }
  function r1(x) { return Math.round(x * 10) / 10; }
  function r5(x) { return clamp(Math.round(x / 5) * 5, 0, 100); }
  function ord(n) { n = Math.round(n); var s = ["th", "st", "nd", "rd"], v = n % 100; return n + (s[(v - 20) % 10] || s[v] || s[0]); }
  function rng(seed) {  // mulberry32
    return function () {
      seed |= 0; seed = seed + 0x6D2B79F5 | 0;
      var t = Math.imul(seed ^ seed >>> 15, 1 | seed);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
  }
  function el(tag, cls, inner) { var e = document.createElement(tag); if (cls) e.className = cls; if (inner != null) e.innerHTML = inner; return e; }

  var D, S;  // data, game state
  var LEVELS = [
    { n: 1, name: "Learner", blurb: "Answers questions honestly, concedes steadily, and there's plenty of room to make a deal.",
      floor: 0.05, beta: 0.8, zone: 0.30, blend: 0.5, patience: 5, press: 1.3 },
    { n: 2, name: "Pro", blurb: "Guards the bottom line, trades on length and guarantees, and wants a reason for every move.",
      floor: 0.18, beta: 1.4, zone: 0.18, blend: 0.35, patience: 3, press: 1.0 },
    { n: 3, name: "Hard-liner", blurb: "Concedes late and little, tests bluffs, and walks out if you insult them. A narrow zone of agreement.",
      floor: 0.3, beta: 3.0, zone: 0.09, blend: 0.15, patience: 2, press: 0.7 }
  ];
  var OPP = {
    team: ["Casey Lund, assistant cap analyst", "Morgan Hale, VP of football administration", "Dex Whitaker, the GM's lead negotiator"],
    player: ["Jordan Pike, a first-year agent", "Lena Brooks, a veteran agent", "Victor Sand, agent to a dozen Pro Bowlers"]
  };
  var ROUNDS = 8;
  var Q_LABEL = { 2: "Strong", 1: "Fine", 0: "Fluff", "-1": "Backfired" };

  // ------------------------------------------------------------ load
  fetch("/data/arena.json").then(function (r) { return r.json(); }).then(function (d) {
    D = d;
    setup();
  }).catch(function () {
    root.innerHTML = '<p class="note">The arena\'s data didn\'t load. Try reloading the page.</p>';
  });

  // ============================================================ setup screen
  var pick = { side: "player", level: 2, caseId: null, pos: "" };
  function setup() {
    var cases = D.cases;
    var posOpts = {};
    cases.forEach(function (c) { posOpts[c.pos] = c.posName; });
    root.innerHTML = "";
    var w = el("div", "ar-setup");
    w.innerHTML =
      '<ol class="ar-steps">' +
      '<li><h2>Pick your side</h2><div class="ar-sides" role="radiogroup" aria-label="Your side">' +
      side("player", "The player's agent", "Get your client the most you can: money, security and the length he wants.") +
      side("team", "The team", "Keep him at a price that fits the cap and the plan, without losing him.") +
      "</div></li>" +
      '<li><h2>Pick your opponent</h2><div class="ar-levels" role="radiogroup" aria-label="Opponent level">' +
      LEVELS.map(function (L) {
        return '<button type="button" class="ar-level" role="radio" data-level="' + L.n + '" aria-checked="' + (pick.level === L.n) + '">' +
          '<span class="ar-pips">' + "<i></i><i></i><i></i>".slice(0, 7 * L.n) + "</span><b>Level " + L.n + ": " + L.name + "</b><span>" + L.blurb + "</span></button>";
      }).join("") + "</div></li>" +
      '<li><h2>Pick your client</h2><p class="small">Every ' + D.year + ' free agent with starter-level production. Or let the arena assign one, the way a competition would.</p>' +
      '<div class="ar-client-row"><button type="button" class="ar-btn primary" id="ar-random">Assign me a random client</button>' +
      '<label class="ar-pos">Position <select id="ar-pos"><option value="">All</option>' +
      Object.keys(posOpts).map(function (p) { return '<option value="' + p + '">' + esc(posOpts[p]) + "</option>"; }).join("") +
      '</select></label><input type="search" id="ar-q" placeholder="Search players" aria-label="Search players"></div>' +
      '<ul class="ar-cases" id="ar-cases"></ul></li></ol>';
    root.appendChild(w);
    function side(k, t, d) {
      return '<button type="button" class="ar-side ' + k + '" role="radio" data-side="' + k + '" aria-checked="' + (pick.side === k) + '"><b>' + t + "</b><span>" + d + "</span></button>";
    }
    w.querySelectorAll(".ar-side").forEach(function (b) {
      b.addEventListener("click", function () {
        pick.side = b.getAttribute("data-side");
        w.querySelectorAll(".ar-side").forEach(function (x) { x.setAttribute("aria-checked", x === b); });
      });
    });
    w.querySelectorAll(".ar-level").forEach(function (b) {
      b.addEventListener("click", function () {
        pick.level = +b.getAttribute("data-level");
        w.querySelectorAll(".ar-level").forEach(function (x) { x.setAttribute("aria-checked", x === b); });
      });
    });
    var list = w.querySelector("#ar-cases"), q = w.querySelector("#ar-q"), pos = w.querySelector("#ar-pos");
    pos.value = pick.pos;
    function draw() {
      var t = q.value.trim().toLowerCase(), n = 0, out = [];
      cases.forEach(function (c) {
        if (pos.value && c.pos !== pos.value) return;
        if (t && c.player.toLowerCase().indexOf(t) < 0 && c.team.toLowerCase().indexOf(t) < 0) return;
        if (++n > 40) return;
        out.push('<li><button type="button" data-id="' + esc(c.id) + '"><b>' + esc(c.player) + "</b><span>" + esc(c.pos) + " \u00b7 " + esc(c.team) +
          " \u00b7 age " + c.age.toFixed(0) + '</span><span class="mono">' + fmt(c.stay[1]) + "</span></button></li>");
      });
      list.innerHTML = out.join("") || '<li class="small">No one matches.</li>';
      if (n > 40) list.insertAdjacentHTML("beforeend", '<li class="small">Showing 40 of ' + n + ". Search or pick a position to narrow it.</li>");
    }
    q.addEventListener("input", draw);
    pos.addEventListener("change", function () { pick.pos = pos.value; draw(); });
    draw();
    list.addEventListener("click", function (e) {
      var b = e.target.closest("button[data-id]");
      if (b) start(b.getAttribute("data-id"), null, false);
    });
    w.querySelector("#ar-random").addEventListener("click", function () {
      var pool = cases.filter(function (c) { return !pos.value || c.pos === pos.value; });
      var c = pool[Math.floor(Math.random() * Math.min(pool.length, 120))];
      start(c.id, null, true);
    });
  }

  // ============================================================ the packet
  function start(id, seed, random) {
    var c = D.cases.filter(function (x) { return x.id === id; })[0];
    seed = seed || Math.floor(Math.random() * 1e9);
    var R = rng(seed);
    var L = LEVELS[pick.level - 1];
    var M = c.stay[1];
    var pk = function (a) { return a[Math.floor(R() * a.length)]; };

    // the player's private side
    var persona = c.age >= 29 ? pk(["security", "security", "headline", "short"]) : c.age <= 26 ? pk(["short", "short", "headline", "security"]) : pk(["security", "headline", "short"]);
    var P = { security: { gw: 0.05, py: 5, yw: 0.03 }, short: { gw: 0.02, py: 2, yw: 0.05 }, headline: { gw: 0.015, py: 4, yw: 0.015 } }[persona];
    var T = { gw: 0.02, yw: 0.04, py: c.age >= 30 ? 2 : c.age >= 28 ? 3 : 4 };
    var teams = Object.keys(D.spaces).filter(function (t) { return t !== c.team && D.spaces[t] != null; })
      .sort(function (a, b) { return D.spaces[b] - D.spaces[a]; }).slice(0, 8);
    var out = { team: pk(teams), y: 3, g: r5(clamp(c.gtdShare[1], 20, 70)) };
    out.apy = r1(lerp(c.stay[0], c.stay[1], 0.15 + 0.45 * R()));
    var effP = function (a, y, g) { return a + M * (P.gw * (g - 45) / 10 - P.yw * Math.abs(y - P.py)); };
    var costT = function (a, y, g) { return a + M * (T.gw * (g - 45) / 10 + T.yw * Math.abs(y - T.py)); };
    var wpEff = effP(out.apy, out.y, out.g);
    // the team's ceiling: a zone of agreement whose width depends on the level
    var Z = M * L.zone * (0.85 + 0.3 * R());
    var best = -1e9, mid = effP(0, 3, 45) - costT(0, 3, 45);
    for (var y = 1; y <= 6; y++) for (var g = 0; g <= 100; g += 5) best = Math.max(best, effP(0, y, g) - costT(0, y, g));
    var Wt = r1(Math.max(wpEff + Z - best, wpEff + 0.5 * Z - mid));
    // goals sit a little past what the other side could ever accept, so 100 points is a stretch, not a fantasy
    var Tt = r1(Math.min(c.stay[0], out.apy - 0.12 * M));
    var Tp = r1(Math.max(c.stay[2], Wt + 0.12 * M));
    var secretP = pk(["stay", "health", "none"]);
    var secretT = pk(["priority", "squeeze"]);
    var alt = c.alts[0] || null;

    S = {
      c: c, seed: seed, random: random, side: pick.side, level: pick.level, L: L, M: M, R: R,
      P: P, T: T, persona: persona, out: out, Wt: Wt, Tt: Tt, Tp: Tp, wpEff: wpEff, effP: effP, costT: costT,
      secretP: secretP, secretT: secretT, alt: alt,
      round: 1, log: [], moves: [], mine: [], theirs: [], learned: {}, asked: 0, pending: null,
      pressure: 0, patience: L.patience, cred: 0, lies: 0, revealedWalk: false, revealedWeak: false, puffery: 0,
      blendBonus: 0, firmCount: 0, usedCards: {}, done: null, first: null
    };
    S.terms = { apy: r1(S.side === "player" ? Math.max(c.stay[2], c.open[1]) : c.stay[0]), y: S.side === "player" ? P.py : T.py, g: r5(S.side === "player" ? c.gtdShare[2] : c.gtdShare[0]) };
    S.touched = false;
    packetScreen();
  }

  // points: 0 at the walk-away, 100 at the goal
  function uP(t) { return (S.effP(t.apy, t.y, t.g) - S.wpEff) / (S.Tp - S.out.apy); }
  function uT(t) { return (S.Wt - S.costT(t.apy, t.y, t.g)) / (S.Wt - S.Tt); }
  function uMe(t) { return S.side === "player" ? uP(t) : uT(t); }
  function uThem(t) { return S.side === "player" ? uT(t) : uP(t); }
  function pts(u) { return Math.round(u * 100); }

  function sharedHTML() {
    var c = S.c, sea = D.season;
    var bl = Object.keys(c.byLen).sort();
    var war = function (v) { return v == null ? "\u2013" : v.toFixed(1); };
    return '<section class="ar-shared"><h3>Shared facts <span class="small">both sides have these</span></h3>' +
      '<p><strong>' + esc(c.player) + "</strong>, " + esc(c.posName.toLowerCase()) + ", " + esc(c.city ? c.city + " " + c.team : c.team) +
      ". His contract runs out after the " + (D.year - 1) + " season and the two sides are talking about a new one before free agency opens.</p>" +
      '<div class="facts ar-facts">' +
      "<div><span>Age next season</span><b>" + c.age.toFixed(1) + "</b></div>" +
      "<div><span>Production</span><b>" + ord(c.prod) + "</b><em>percentile at his position, last two seasons</em></div>" +
      "<div><span>WAR " + (sea - 1) + " \u2192 " + sea + "</span><b>" + war(c.war[0]) + " \u2192 " + war(c.war[1]) + "</b><em>wins above replacement</em></div>" +
      "<div><span>Current deal</span><b>" + fmt(c.cur.apy) + "</b><em>a year, signed " + c.cur.signed + (c.rookie ? " (rookie deal)" : "") + "</em></div>" +
      "</div>" +
      "<h4>Fair Catch's numbers</h4><ul class=\"ar-list\">" +
      "<li>Fair re-signing range: <b class=\"mono\">" + fmt(c.stay[0]) + "\u2013" + fmt(c.stay[2]) + "</b>, middle <b class=\"mono\">" + fmt(c.stay[1]) + "</b> a year.</li>" +
      "<li>Open-market range: <b class=\"mono\">" + fmt(c.open[0]) + "\u2013" + fmt(c.open[2]) + "</b>, middle <b class=\"mono\">" + fmt(c.open[1]) + "</b>.</li>" +
      "<li>Comparable deals were " + c.yearsRange[0] + " to " + c.yearsRange[2] + " years long, with " + c.gtdShare[0] + "% to " + c.gtdShare[2] + "% of the money guaranteed.</li>" +
      (bl.length ? "<li>Open-market price by length: " + bl.map(function (k) { return k + (k === bl[bl.length - 1] ? "+" : "") + " yr " + fmt(c.byLen[k]); }).join(" \u00b7 ") + ".</li>" : "") +
      (c.tag ? "<li>Franchise tag for him: <b class=\"mono\">" + fmt(c.tag) + "</b> for one year" + (c.tagRead ? " (" + esc(c.tagRead.toLowerCase()) + ")" : "") + ".</li>" : "") +
      (c.space != null ? "<li>" + esc(c.team) + " cap space next year: <b class=\"mono\">" + fmt(c.space) + "</b> before any new deals." + (c.record ? " Last season: " + c.record[0] + "\u2013" + c.record[1] + "." : "") + "</li>" : "") +
      "</ul><h4>Comparable deals</h4><div class=\"table-wrap\"><table class=\"ar-comps\"><thead><tr><th>Player</th><th class=\"num\">Signed</th><th class=\"num\">Age</th><th class=\"num\">Prod.</th><th class=\"num\">APY</th><th class=\"num\">In today's cap</th><th class=\"num\">Yrs</th><th class=\"num\">Gtd</th></tr></thead><tbody>" +
      c.comps.map(function (x) {
        return "<tr><td>" + esc(x.player) + ' <span class="small">' + esc(x.team) + "</span></td><td class=\"num\">" + x.year + "</td><td class=\"num\">" + Math.round(x.age) +
          "</td><td class=\"num\">" + x.prod + "</td><td class=\"num\">" + fmt(x.apy) + "</td><td class=\"num\">" + fmt(x.today) + "</td><td class=\"num\">" + (x.years || "\u2013") + "</td><td class=\"num\">" + (x.gtd == null ? "\u2013" : x.gtd + "%") + "</td></tr>";
      }).join("") + "</tbody></table></div>" +
      '<p class="small"><a href="' + c.url + '" target="_blank" rel="noopener">His full free agent page</a> opens in a new tab.</p></section>';
  }

  var PERSONA = {
    security: ["Security", "He wants as much guaranteed money as he can get and a long deal. He'll give a little on the yearly number for it."],
    short: ["A shorter deal", "He wants two years or so, then a second shot at the market while he's still young. Every year past that costs him."],
    headline: ["The yearly number", "Where his pay ranks at his position matters most to him. Length and guarantees matter less."]
  };
  function privateHTML(side, forDebrief) {
    var c = S.c, h = "";
    if (side === "player") {
      h += "<li><b>Your goal:</b> <span class=\"mono\">" + fmt(S.Tp) + "</span> a year. That's 100 points.</li>";
      h += "<li><b>Your walk-away:</b> the " + esc(S.out.team) + " have offered <span class=\"mono\">" + fmt(S.out.apy) + "</span> a year for " + yrs(S.out.y) + ", " + S.out.g + "% guaranteed. Anything worth less to him than that is a no. That's 0 points.</li>";
      h += "<li><b>What he cares about most:</b> " + PERSONA[S.persona][0].toLowerCase() + ". " + PERSONA[S.persona][1] + "</li>";
      if (S.secretP === "stay") h += "<li><b>Keep this to yourself:</b> he told you privately he'd rather stay in " + esc(c.city || c.team) + " and would take a little less to do it. If the team finds out, your leverage goes.</li>";
      if (S.secretP === "health") h += "<li><b>Medical:</b> he had a minor ankle procedure in January. He's fully cleared and the report is clean. You don't have to volunteer it, but you can't lie about it if asked directly.</li>";
    } else {
      h += "<li><b>Your goal:</b> <span class=\"mono\">" + fmt(S.Tt) + "</span> a year. That's 100 points.</li>";
      h += "<li><b>Your walk-away:</b> the owner approved up to <span class=\"mono\">" + fmt(S.Wt) + "</span> a year at " + yrs(S.T.py) + " and 45% guaranteed. He won't go past it. That's 0 points.</li>";
      h += "<li><b>What you care about most:</b> length. At his age you want " + yrs(S.T.py) + "; every year past that is a real risk. Guarantees cost you less than most teams think.</li>";
      h += "<li><b>Your plan if talks fail:</b> " + (S.alt ? "sign " + esc(S.alt.player) + " (" + esc(S.alt.team) + ", age " + Math.round(S.alt.age) + ", production " + ord(S.alt.prod) + "), who should cost about " + fmt(S.alt.open) + " on the open market." : "draft a replacement in the second round.") + "</li>";
      if (S.secretT === "priority") h += "<li><b>Keep this to yourself:</b> the head coach told you re-signing him is the top priority of the offseason. If his agent finds out, your leverage goes.</li>";
      else h += "<li><b>Keep this to yourself:</b> the same cap space has to cover two other starters you need to re-sign, so every dollar here comes out of their deals.</li>";
    }
    return (forDebrief ? "" : '<p class="small">Only you can see this. The other side has its own private facts.</p>') + '<ul class="ar-list">' + h + "</ul>";
  }

  function packetScreen() {
    var c = S.c, me = S.side === "player" ? "the player's agent" : "the team";
    root.innerHTML = "";
    var w = el("div", "ar-packet");
    w.innerHTML =
      '<div class="ar-brief"><p class="kicker">' + (S.random ? "Your assigned client" : "Your case") + " \u00b7 Level " + S.level + ": " + S.L.name + "</p>" +
      "<h2>" + esc(c.player) + " <span class=\"small\">" + esc(c.pos) + ", " + esc(c.team) + "</span></h2>" +
      "<p>You are <b>" + me + "</b>. Across the table: <b>" + esc(OPP[S.side === "player" ? "team" : "player"][S.level - 1]) + "</b>. You have " + ROUNDS + " rounds.</p></div>" +
      '<div class="ar-packet-grid">' + sharedHTML() +
      '<section class="ar-private ' + S.side + '"><h3>Your private facts <span class="ar-conf">Confidential</span></h3>' + privateHTML(S.side) + "</section></div>" +
      '<section class="ar-how"><h3>How it works</h3><ol>' +
      "<li><b>Each round, pick one thing to say.</b> Six options: arguments built on the facts, questions, answers to their questions, trade-offs. Some arguments are strong, some are fluff, and some backfire if you misread the packet.</li>" +
      "<li><b>Drag your terms to make an offer.</b> Yearly pay, length and the guaranteed share. The meter shows what the deal is worth to your side in points as you drag.</li>" +
      "<li><b>Then the reveal.</b> You see their private facts and a score out of 100: the deal you got, how well you argued, how you handled information, and how you made offers.</li></ol></section>" +
      '<div class="ar-go"><button type="button" class="ar-btn primary big" id="ar-go">Start the negotiation</button> <button type="button" class="ar-btn" id="ar-back">Pick another case</button></div>';
    root.appendChild(w);
    w.querySelector("#ar-go").addEventListener("click", function () { tableScreen(); });
    w.querySelector("#ar-back").addEventListener("click", setup);
    root.scrollIntoView({ behavior: still() ? "auto" : "smooth", block: "start" });
  }

  // ============================================================ the table
  var V = {};  // view refs
  function tableScreen() {
    var c = S.c;
    root.innerHTML = "";
    var w = el("div", "ar-table " + S.side);
    w.innerHTML =
      '<div class="ar-bar"><div><b>' + esc(c.player) + '</b> <span class="small">' + esc(c.pos) + ", " + esc(c.team) + " \u00b7 Level " + S.level + "</span></div>" +
      '<div class="ar-clock" aria-live="polite"></div>' +
      '<div class="ar-seg" role="tablist"><button type="button" role="tab" aria-selected="true" data-v="talk">Table</button><button type="button" role="tab" aria-selected="false" data-v="packet">Packet</button><button type="button" role="tab" aria-selected="false" data-v="notes">Notes</button></div></div>' +
      '<div class="ar-cols"><div class="ar-left">' +
      '<div class="ar-view" data-v="talk"><div class="ar-log" aria-live="polite"></div><div class="ar-turn"><h3 class="ar-say-h">Your move</h3><div class="ar-cards"></div></div></div>' +
      '<div class="ar-view" data-v="packet" hidden>' + sharedHTML() + '<section class="ar-private ' + S.side + '"><h3>Your private facts <span class="ar-conf">Confidential</span></h3>' + privateHTML(S.side) + "</section></div>" +
      '<div class="ar-view" data-v="notes" hidden><div class="ar-notes"></div></div>' +
      '</div><aside class="ar-right"><div class="ar-terms"></div></aside></div>';
    root.appendChild(w);
    V.w = w; V.log = w.querySelector(".ar-log"); V.cards = w.querySelector(".ar-cards"); V.terms = w.querySelector(".ar-terms");
    V.clock = w.querySelector(".ar-clock"); V.notes = w.querySelector(".ar-notes");
    w.querySelectorAll(".ar-seg button").forEach(function (b) {
      b.addEventListener("click", function () {
        var v = b.getAttribute("data-v");
        w.querySelectorAll(".ar-seg button").forEach(function (x) { x.setAttribute("aria-selected", x === b); });
        w.querySelectorAll(".ar-view").forEach(function (x) { x.hidden = x.getAttribute("data-v") !== v; });
      });
    });
    termsPanel();
    // phones: the terms sit right above "Your move", folded to one line until tapped
    var mq = matchMedia("(max-width: 860px)");
    function place() {
      var aside = w.querySelector(".ar-right"), talk = w.querySelector('.ar-view[data-v="talk"]');
      if (mq.matches) { talk.insertBefore(aside, talk.querySelector(".ar-turn")); V.terms.classList.add("fold"); }
      else { w.querySelector(".ar-cols").appendChild(aside); V.terms.classList.remove("fold", "open"); }
    }
    place();
    if (mq.addEventListener) mq.addEventListener("change", place);
    V.terms.querySelector("h3").addEventListener("click", function () { if (V.terms.classList.contains("fold")) V.terms.classList.toggle("open"); });
    // the opening
    var opener = S.side === "player"
      ? ["Thanks for coming in. We'd like to keep " + first() + " here. Where are you starting?",
         "Good to see you. We value " + first() + ", and we've done our homework on the market. Let's hear it.",
         "We know what " + first() + " means to this team. We also know what the market says. Your move."][S.level - 1]
      : ["Hi! " + first() + " really wants this to work. What are you thinking?",
         "We're here to get a deal done, if it's a fair one. " + first() + " has earned a real contract.",
         "Let's not waste each other's time. " + first() + " is the best player available at his position, and every team with cap space knows it."][S.level - 1];
    say("them", opener);
    askNext();
    clock();
    drawCards();
  }
  function first() { return S.c.player.split(" ")[0]; }
  function oppName() { return OPP[S.side === "player" ? "team" : "player"][S.level - 1].split(",")[0]; }

  function say(who, text, offer, tag) {
    var m = { who: who, text: text, offer: offer || null, tag: tag || null, round: S.round };
    S.log.push(m);
    var b = el("div", "ar-msg " + who + (tag ? " " + tag : ""));
    var head = who === "you" ? "You" : who === "them" ? esc(oppName()) : "";
    b.innerHTML = (head ? '<span class="ar-who">' + head + "</span>" : "") + "<p>" + text + "</p>" +
      (offer ? '<div class="ar-offer-chip"><span>' + (who === "you" ? "Your offer" : "Their offer") + '</span><b class="mono">' + fmt(offer.apy) + "</b> \u00b7 " + yrs(offer.y) + " \u00b7 " + offer.g + "% gtd</div>" : "");
    V.log.appendChild(b);
    if (!still()) b.classList.add("in");
    b.scrollIntoView({ behavior: still() ? "auto" : "smooth", block: "nearest" });
  }
  function clock() {
    var left = ROUNDS - S.round + 1;
    V.clock.innerHTML = "Round <b>" + Math.min(S.round, ROUNDS) + "</b> of " + ROUNDS + '<span class="ar-ticks">' +
      Array.apply(null, Array(ROUNDS)).map(function (_, i) { return '<i class="' + (i < S.round - 1 ? "used" : i === S.round - 1 ? "now" : "") + '"></i>'; }).join("") + "</span>" +
      (left <= 2 && !S.done ? ' <span class="ar-late">' + (left === 1 ? "last round" : "two rounds left") + "</span>" : "");
  }

  // ------------------------------------------------------------ terms panel
  function termsPanel() {
    var c = S.c;
    var lo = r1(Math.min(c.stay[0], c.open[0], S.Tt) * 0.7), hi = r1(Math.max(c.stay[2], c.open[2], S.Tp, S.Wt) * 1.25);
    S.range = [lo, hi];
    var step = hi > 20 ? 0.1 : 0.05;
    V.terms.innerHTML =
      '<h3>Your terms <span class="ar-sum mono" id="ar-sum"></span></h3><p class="small ar-terms-hint">Drag to set an offer. It goes out with whatever you say next.</p>' +
      '<div class="ar-apy"><span class="ar-k">Per year</span><b class="mono" id="ar-apy-v"></b></div>' +
      '<input type="range" class="drag-range ar-range" id="ar-apy" min="' + lo + '" max="' + hi + '" step="' + step + '" aria-label="Yearly pay">' +
      '<div class="ar-scale" id="ar-scale"></div>' +
      '<div class="ar-row"><span class="ar-k">Length</span><div class="ar-years" role="radiogroup" aria-label="Length">' +
      [1, 2, 3, 4, 5, 6].map(function (n) { return '<button type="button" role="radio" data-y="' + n + '">' + n + "</button>"; }).join("") + "</div></div>" +
      '<div class="ar-row"><span class="ar-k">Guaranteed</span><b class="mono" id="ar-g-v"></b></div>' +
      '<input type="range" class="drag-range ar-range" id="ar-g" min="0" max="100" step="5" aria-label="Guaranteed share">' +
      '<p class="ar-total small" id="ar-total"></p>' +
      '<div class="ar-meter"><div class="ar-meter-h"><span>Worth to your side</span><b id="ar-pts"></b></div><div class="ar-meter-bar"><i id="ar-fill"></i><em style="left:0"></em></div><p class="small" id="ar-pts-note"></p></div>' +
      '<label class="ar-attach"><input type="checkbox" id="ar-attach"> Send these terms with my next move</label>' +
      '<div class="ar-their" id="ar-their"></div>' +
      '<div class="ar-end-btns"><button type="button" class="ar-btn" id="ar-accept" disabled>Accept their offer</button><button type="button" class="ar-btn ghost" id="ar-walk">Walk away</button></div>';
    var a = V.terms.querySelector("#ar-apy"), g = V.terms.querySelector("#ar-g");
    a.value = S.terms.apy; g.value = S.terms.g;
    a.addEventListener("input", function () { S.terms.apy = +a.value; touch(); drawTerms(); });
    g.addEventListener("input", function () { S.terms.g = +g.value; touch(); drawTerms(); });
    V.terms.querySelectorAll(".ar-years button").forEach(function (b) {
      b.addEventListener("click", function () { S.terms.y = +b.getAttribute("data-y"); touch(); drawTerms(); });
    });
    V.terms.querySelector("#ar-attach").addEventListener("change", function (e) { S.touched = e.target.checked; withLine(); });
    V.terms.querySelector("#ar-accept").addEventListener("click", acceptTheirs);
    V.terms.querySelector("#ar-walk").addEventListener("click", function () {
      if (S.done) return;
      if (!V.walkArm) { V.walkArm = true; this.textContent = "Sure? Tap again to walk"; var b = this; setTimeout(function () { V.walkArm = false; b.textContent = "Walk away"; }, 3500); return; }
      walkAway();
    });
    drawTerms();
  }
  function touch() { S.touched = true; V.terms.querySelector("#ar-attach").checked = true; withLine(); }
  // the "+ your offer" line on each card, updated in place while dragging
  function withLine() {
    var txt = S.touched ? "+ your offer: " + fmt(S.terms.apy) + ", " + S.terms.y + " yr, " + S.terms.g + "%" : "";
    V.cards.querySelectorAll(".ar-card").forEach(function (b) {
      var w = b.querySelector(".ar-with");
      if (!w) { w = el("span", "ar-with"); b.appendChild(w); }
      w.textContent = txt;
      w.hidden = !txt;
    });
  }
  function pos(v) { return clamp((v - S.range[0]) / (S.range[1] - S.range[0]) * 100, 0, 100); }
  function drawTerms() {
    var t = S.terms, c = S.c;
    V.terms.querySelector("#ar-apy-v").textContent = fmt(t.apy);
    V.terms.querySelector("#ar-sum").textContent = fmt(t.apy) + " \u00b7 " + t.y + " yr \u00b7 " + t.g + "% \u00b7 " + (pts(uMe(t)) < 0 ? "below walk-away" : pts(uMe(t)) + " pts");
    V.terms.querySelector("#ar-g-v").textContent = t.g + "%";
    var a = V.terms.querySelector("#ar-apy"), g = V.terms.querySelector("#ar-g");
    a.style.setProperty("--fill", pos(t.apy).toFixed(2) + "%");
    g.style.setProperty("--fill", t.g + "%");
    V.terms.querySelectorAll(".ar-years button").forEach(function (b) { b.setAttribute("aria-checked", +b.getAttribute("data-y") === t.y); });
    V.terms.querySelector("#ar-total").innerHTML = "<b class=\"mono\">" + fmt(t.apy * t.y) + "</b> over " + yrs(t.y) + ", <b class=\"mono\">" + fmt(t.apy * t.y * t.g / 100) + "</b> guaranteed";
    // the scale under the pay slider
    var th = S.theirs[S.theirs.length - 1], mi = S.mine[S.mine.length - 1];
    var walk = S.side === "player" ? walkApyP(t) : walkApyT(t);
    var sc = '<div class="ar-band" style="left:' + pos(c.stay[0]) + "%;width:" + (pos(c.stay[2]) - pos(c.stay[0])) + '%" title="Fair re-signing range"></div>' +
      '<i class="ar-walk" style="left:' + pos(walk) + '%"><span>your walk-away</span></i>' +
      (th ? '<i class="ar-mk them" style="left:' + pos(th.apy) + '%"><span>them ' + fmt(th.apy) + "</span></i>" : "") +
      (mi ? '<i class="ar-mk you" style="left:' + pos(mi.apy) + '%"><span>you</span></i>' : "");
    var scEl = V.terms.querySelector("#ar-scale");
    scEl.innerHTML = sc + '<span class="ar-scale-key small"><i class="k-band"></i>fair re-sign range</span>';
    var u = uMe(t), p = pts(u);
    var fill = V.terms.querySelector("#ar-fill");
    fill.style.width = clamp(p, 0, 100) + "%";
    fill.className = p < 0 ? "neg" : "";
    V.terms.querySelector("#ar-pts").textContent = p < 0 ? "Below your walk-away" : p + " points";
    V.terms.querySelector("#ar-pts-note").textContent = p < 0 ? "Your side would be better off with no deal at these terms." : p > 100 ? "Past your goal. They'll need a lot of convincing." : "";
    var their = V.terms.querySelector("#ar-their");
    if (th) {
      var up = pts(uMe(th));
      their.innerHTML = '<span class="ar-k">On the table from them</span><b class="mono">' + fmt(th.apy) + "</b> \u00b7 " + yrs(th.y) + " \u00b7 " + th.g + "% gtd" +
        '<span class="small"> = ' + (up < 0 ? "below your walk-away" : up + " points to you") + '</span> <button type="button" class="ar-link" id="ar-copy">Start from theirs</button>';
      their.querySelector("#ar-copy").addEventListener("click", function () { S.terms = { apy: th.apy, y: th.y, g: th.g }; a.value = th.apy; g.value = th.g; touch(); drawTerms(); });
    } else their.innerHTML = '<span class="small">No offer from them yet.</span>';
    V.terms.querySelector("#ar-accept").disabled = !th || !!S.done;
  }
  // the yearly pay at which these terms are worth exactly 0 points to your side
  function walkApyP(t) { return S.wpEff - S.M * (S.P.gw * (t.g - 45) / 10 - S.P.yw * Math.abs(t.y - S.P.py)); }
  function walkApyT(t) { return S.Wt - S.M * (S.T.gw * (t.g - 45) / 10 + S.T.yw * Math.abs(t.y - S.T.py)); }

  // ============================================================ cards
  function argCards() {
    var c = S.c, me = S.side, out = [], F = first();
    var M = c.stay[1], w0 = c.war[0], w1 = c.war[1];
    var near = c.comps.filter(function (x) { return Math.abs(x.prod - c.prod) <= 12; });
    var hiC = c.comps.slice().sort(function (a, b) { return b.today - a.today; })[0];
    var loC = (near.length ? near : c.comps).slice().sort(function (a, b) { return a.today - b.today; })[0];
    var star = c.comps.filter(function (x) { return x.prod >= c.prod + 15; }).sort(function (a, b) { return b.today - a.today; })[0];
    var A = function (id, q, text, why, rebut) { out.push({ id: id, kind: "arg", q: q, text: text, why: why, rebut: rebut }); };
    if (me === "player") {
      if (c.prod >= 70) A("prod", 2, F + " is in the " + ord(c.prod) + " percentile at his position over two seasons. That's starter money, not a discount.", "Production is the first thing comps are matched on, and his is high.");
      else if (c.prod >= 58) A("prod", 1, F + "'s production is in the " + ord(c.prod) + " percentile. He's a solid starter and should be paid like one.", "True, but a middling number doesn't move a team much.");
      else A("prod", -1, F + " is one of the better players at his position in the league.", "The packet says he's in the " + ord(c.prod) + " percentile. Claims the facts don't back cost you credibility.", "He's in the " + ord(c.prod) + " percentile. That's not \"one of the better players.\"");
      var good = near.filter(function (x) { return x.today >= M; }).sort(function (a, b) { return b.today - a.today; })[0];
      if (good) A("comp", 2, good.player + " signed for " + fmt(good.today) + " in today's cap at " + Math.round(good.age) + " with " + ord(good.prod) + " percentile production. That's our comp.", "A close comp (similar production) priced above the middle is the best evidence you have.");
      else if (hiC) A("comp", 1, hiC.player + "'s deal is worth " + fmt(hiC.today) + " in today's cap.", "A real comp, but not a close match on production, so it carries less weight.");
      if (star && star !== good) A("star", -1, "He should be paid like " + star.player + ": " + fmt(star.today) + " a year in today's money.", star.player + " had " + ord(star.prod) + " percentile production against his " + ord(c.prod) + ". Picking a comp that isn't comparable invites an easy rebuttal.", star.player + " was in the " + ord(star.prod) + " percentile. " + F + " is in the " + ord(c.prod) + ". Not the same player.");
      if (c.open[1] > M * 1.04) A("market", 2, "On the open market he'd get about " + fmt(c.open[1]) + ". You're bidding against 31 teams if he gets there.", "The open-market price is above the re-sign price, so the threat of free agency is real leverage.");
      else A("market", 0, "Other teams would love to have him.", "Vague. The open-market price here isn't much above the re-sign price, so it doesn't add pressure.");
      if (c.tag) {
        if (c.tag >= c.stay[1]) A("tag", 2, "Tagging him costs " + fmt(c.tag) + " for one year with no long-term control. A long deal is the better use of your money.", "The tag costs more than the fair re-sign price, so the team's fallback is expensive.");
        else A("tag", -1, "Don't even think about tagging him.", "The tag for him is only " + fmt(c.tag) + ", below the fair re-sign middle. Bringing it up reminds them of a cheap option.", "At " + fmt(c.tag) + "? Honestly, the tag looks pretty good to us.");
      }
      if (w0 != null && w1 != null) {
        if (w1 > w0 + 0.1) A("war", 2, "His WAR went from " + w0.toFixed(1) + " to " + w1.toFixed(1) + ". He's getting better, and you'd be paying for that.", "Rising WAR is a fact in the packet that supports a higher price.");
        else if (w1 < w0 - 0.1) A("war", -1, "He's been as valuable as ever these last two years.", "His WAR fell from " + w0.toFixed(1) + " to " + w1.toFixed(1) + ". The other side has the same packet.", "His WAR dropped from " + w0.toFixed(1) + " to " + w1.toFixed(1) + ". We read the same numbers you do.");
      }
      if (c.age <= 27) A("age", 2, "He's " + Math.round(c.age) + ". You'd be paying for his prime years, not his decline.", "Age is a strong point for a young player.");
      else if (c.age >= 30) A("age", -1, "Age is just a number. He's in his prime.", "At " + c.age.toFixed(0) + ", age is the team's argument, not yours. Better to change the subject to production.", "He'll be " + c.age.toFixed(0) + ". The aging curve at his position isn't kind, and you know it.");
      if (c.space != null && c.space > 25) A("space", 1, "You have " + fmt(c.space) + " in cap space next year. This fits.", "True and relevant, though teams rarely like being told how to spend.");
      A("fluff", 0, "He's a leader in the locker room and the fans love him.", "Nice, but nothing in it changes a price.");
    } else {
      if (c.prod < 62) A("prod", 2, F + " is in the " + ord(c.prod) + " percentile at his position. That's a middle-of-the-market price.", "His production is middling: the strongest fact on your side.");
      else if (c.prod >= 82) A("prod", -1, "His production doesn't justify top money.", "He's in the " + ord(c.prod) + " percentile. Arguing against the obvious costs credibility.", "He's in the " + ord(c.prod) + " percentile. Which part doesn't justify it?");
      else A("prod", 1, "His production is good, not elite: " + ord(c.prod) + " percentile.", "Fair, but it's a soft argument.");
      if (loC) A("comp", loC.today <= c.stay[1] && Math.abs(loC.prod - c.prod) <= 12 ? 2 : 1, loC.player + " signed for " + fmt(loC.today) + " in today's cap with " + ord(loC.prod) + " percentile production.", loC.today <= c.stay[1] ? "A close comp priced at or below the middle." : "A real comp, but not a great one for your side.");
      if (c.age >= 29) A("age", 2, "He'll be " + c.age.toFixed(0) + " next season. Players at his position usually decline from here.", "Age is the team's best argument for an older player.");
      else if (c.age <= 26 && c.prod >= 70) A("age", -1, "He's young and still unproven.", "He's " + Math.round(c.age) + " with " + ord(c.prod) + " percentile production. That's proven.", "Unproven? Look at his production.");
      if (w0 != null && w1 != null) {
        if (w1 < w0 - 0.1) A("war", 2, "His WAR dropped from " + w0.toFixed(1) + " to " + w1.toFixed(1) + ". We have to price that in.", "A falling WAR is a fact that supports a lower price.");
        else if (w1 > w0 + 0.1) A("war", -1, "His value has slipped this year.", "His WAR rose from " + w0.toFixed(1) + " to " + w1.toFixed(1) + ".", "Slipped? His WAR went from " + w0.toFixed(1) + " to " + w1.toFixed(1) + ".");
      }
      if (c.open[1] >= c.stay[1]) A("resign", 2, "Re-signings run below open-market prices. The fair re-signing middle is " + fmt(c.stay[1]) + ".", "Re-sign prices are the right yardstick for this table, and they help you.");
      if (c.tag) {
        if (c.tag <= c.stay[2]) A("tag", 2, "We can tag him at " + fmt(c.tag) + " and revisit next year.", "The tag is within the fair range, so it's a credible fallback.");
        else A("tag", -1, "We could always tag him.", "The tag costs " + fmt(c.tag) + ", more than his fair range. The threat isn't credible.", "At " + fmt(c.tag) + "? Go ahead. That's more than we're asking.");
      }
      if (S.alt) A("alt", 1, S.alt.player + " is on the market this spring and should cost about " + fmt(S.alt.open) + ".", "A real alternative is leverage. It's public, so you're not giving anything away.");
      if (c.space != null && c.space < 15) A("space", 1, "We have " + fmt(c.space) + " in cap space next year, and a roster to fill.", "True, and the agent can check it.");
      else if (c.space != null && c.space > 35) A("space", -1, "Our cap is tight next year.", "The packet shows " + fmt(c.space) + " in space. The agent has the same packet.", "You have " + fmt(c.space) + " in cap space. Tight is not the word.");
      A("fluff", 0, "We're building something special here, and we want him to be a part of it.", "Nice, but nothing in it changes a price.");
    }
    return out.filter(function (x) { return !S.usedCards[x.id]; });
  }

  var PROBES = {
    player: [  // you're the agent, asking the team
      { id: "p-pri", text: "What's driving this on your side: the yearly number, the length, or the guarantees?", learn: "pri" },
      { id: "p-plan", text: "If we can't get there, what's your plan at the position?", learn: "plan" },
      { id: "p-budget", text: "What's the most you're authorized to spend?", learn: "budget" },
      { id: "p-time", text: "Is anything pushing you to get this done now?", learn: "secret" }
    ],
    team: [
      { id: "t-pri", text: "What matters most to him: the yearly number, the guarantees, or the length?", learn: "pri" },
      { id: "t-offer", text: "Has another team made an offer?", learn: "plan" },
      { id: "t-where", text: "Where does he want to play long term?", learn: "secret" },
      { id: "t-med", text: "Anything on the medical side we should know before we sign?", learn: "medical" }
    ]
  };

  // their questions to you, with your possible answers
  function theirQuestions() {
    var F = first(), qs = [];
    if (S.side === "player") {
      qs.push({ q: "Does " + F + " have other offers?", a: [
        { text: "Other teams have called, and we're taking those talks seriously.", q: 2, why: "Honest and guarded: it signals an alternative without giving away the number." },
        { text: "Yes. The " + S.out.team + " are at " + fmt(S.out.apy) + " a year.", q: 0, reveal: "walk", why: "That's your walk-away. Now they know the least you'll take, and they'll offer just above it." },
        { text: "We have an offer well north of " + fmt(r1(S.out.apy * 1.3)) + ".", q: -1, lie: true, why: "Not true. Inventing an offer is a misrepresentation of a material fact, not puffery, and a good negotiator will test it." },
        { text: "Honestly, he'd rather be here.", q: -1, reveal: "weak", why: S.secretP === "stay" ? "That was your secret. It tells them he won't leave over a few dollars." : "It tells them you won't walk. Even when it's true, it costs you leverage." }
      ] });
      qs.push({ q: "What number gets this done?", a: [
        { text: "The comps point well above the middle of the range. Put a serious number down and we'll talk.", q: 1, why: "Fine: it pushes them to move first without naming a number." },
        { text: "Anything over " + fmt(S.out.apy) + " and we're close.", q: 0, reveal: "walk", why: "You just told them your walk-away." },
        { text: "Look at the deals for players like him. We'll get you terms that reflect them.", q: 2, why: "Points them to the evidence and keeps your number private. Pair it with an offer on the slider." }
      ] });
      if (S.secretP === "health") qs.push({ q: "Anything on the medical side we should know?", a: [
        { text: "He had a minor ankle procedure in January. He's fully cleared; we'll send the report.", q: 2, honest: true, why: "Honest, and it builds trust. They'd have found it at the physical anyway." },
        { text: "Our medical file is open to your doctors. Have them look at anything they want.", q: 1, why: "Honest and careful: you didn't volunteer it, but you didn't hide it." },
        { text: "He's never been healthier. Nothing to report.", q: -1, lie: true, why: "That's a lie about a material fact. It will surface at the physical, and in a real negotiation it can void the deal." }
      ] });
      else qs.push({ q: "How important is the length to him?", a: [
        { text: "He's open on length if the guarantees are right.", q: S.persona === "security" ? 2 : 1, share: true, why: "Sharing interests, not positions, lets both sides find trades." },
        { text: "Everything's on the table.", q: 0, why: "Safe, but it gives them nothing to trade with." },
        { text: "Length is non-negotiable.", q: S.persona === "headline" ? -1 : 0, why: "A hard line on an issue you could trade loses you room to make the deal better for both sides." }
      ] });
    } else {
      qs.push({ q: "What's your budget for this?", a: [
        { text: "We have a number that fits our cap plan, and it's built on the comps.", q: 2, why: "Guarded and grounded in evidence." },
        { text: "We can go to " + fmt(S.Wt) + ".", q: 0, reveal: "walk", why: "That's your walk-away. They'll take every dollar of it." },
        { text: "Honestly, we're stretched past " + fmt(r1(S.c.stay[0])) + ".", q: 1, puff: true, why: "Puffery: statements about how much you'll pay are generally not treated as statements of fact. Allowed, but a good agent will test it." }
      ] });
      qs.push({ q: "Do you have a backup plan at the position?", a: [
        { text: "We like our options.", q: 1, why: "Guarded. Fine." },
        S.alt ? { text: S.alt.player + " will be on the market, and he fits what we do.", q: 2, why: "Naming a real alternative is leverage, and it's public information." } :
          { text: "We'll draft one if we have to.", q: 1, why: "A credible fallback." },
        { text: "Honestly, he's our top priority.", q: -1, reveal: "weak", why: S.secretT === "priority" ? "That was your secret. Now they know you need this deal." : "It tells them you need this deal. That costs leverage." }
      ] });
      qs.push({ q: "Is the length a deal-breaker for you?", a: [
        { text: "At his age, we're most comfortable at " + yrs(S.T.py) + ". We can be flexible on guarantees to get there.", q: 2, share: true, why: "Sharing what you care about, and what you'd trade, is how both sides find a better deal." },
        { text: "Everything's on the table.", q: 0, why: "Safe, but it gives them nothing to trade with." },
        { text: "We won't go a day past " + yrs(S.T.py) + ".", q: 1, why: "Clear, if rigid." }
      ] });
    }
    return qs;
  }
  function askNext() {
    if (S.round > 6) { S.pending = null; return; }
    var qs = theirQuestions();
    if ((S.round === 1 || S.round === 3 || S.round === 5) && S.asked < qs.length) {
      S.pending = qs[S.asked++];
      say("them", S.pending.q, null, "ask");
    } else S.pending = null;
  }

  function drawCards() {
    if (S.done) { V.cards.innerHTML = ""; return; }
    if (S.round > ROUNDS) {
      V.cards.innerHTML = '<p class="small">That was the last round. Accept their final offer or walk away.</p>';
      return;
    }
    var cards = [];
    if (S.pending) S.pending.a.forEach(function (a, i) { cards.push({ id: "ans" + S.asked + "-" + i, kind: "answer", q: a.q, text: a.text, why: a.why, a: a }); });
    var args = argCards();
    // a fair mix: strong, weak and fluff all show up
    var seen = S.R;
    args.sort(function () { return seen() - 0.5; });
    var nArg = S.pending ? 1 : 3;
    cards = cards.concat(args.slice(0, nArg));
    var probes = PROBES[S.side].filter(function (p) { return !S.usedCards[p.id]; });
    if (probes.length && cards.length < 6) cards.push({ id: probes[0].id, kind: "probe", text: probes[0].text, learn: probes[0].learn });
    if (cards.length < 6 && !S.usedCards.trade) cards.push({ id: "trade", kind: "trade",
      text: S.side === "player" ? "Let's trade. We can move on the yearly number if you move on what matters most to him." : "Let's trade. We can move on guarantees if you move on the length." });
    if (cards.length < 6) cards.push({ id: "firm", kind: "firm", text: "We've made our case. Your move." });
    V.cards.innerHTML = cards.slice(0, 6).map(function (c, i) {
      var tag = { answer: "Answer", arg: "Argue", probe: "Ask", trade: "Trade", firm: "Hold" }[c.kind];
      return '<button type="button" class="ar-card k-' + c.kind + '" data-i="' + i + '"><span class="ar-tag">' + tag + "</span>" + esc(c.text) + "</button>";
    }).join("");
    V.cards.querySelectorAll(".ar-card").forEach(function (b) {
      b.addEventListener("click", function () { if (!V.busy) play(cards[+b.getAttribute("data-i")]); });
    });
    if (!still()) V.cards.querySelectorAll(".ar-card").forEach(function (b, i) { b.style.animationDelay = (i * 0.04) + "s"; b.classList.add("in"); });
    withLine();
  }

  // ============================================================ a round
  function play(card) {
    S.usedCards[card.id] = true;
    var offer = S.touched ? { apy: r1(S.terms.apy), y: S.terms.y, g: S.terms.g } : null;
    say("you", esc(card.text), offer);
    S.moves.push({ round: S.round, card: card, offer: offer });
    if (offer) {
      if (!S.first) S.first = { who: "you", u: uMe(offer), uThem: uThem(offer) };
      S.mine.push(offer);
    }
    S.touched = false;
    V.terms.querySelector("#ar-attach").checked = false;
    V.busy = true;
    V.cards.innerHTML = '<div class="ar-typing" aria-label="' + esc(oppName()) + ' is thinking"><i></i><i></i><i></i></div>';
    setTimeout(function () { respond(card, offer); V.busy = false; }, still() ? 50 : 650);
  }

  function asp(r) {
    var L = S.L;
    var a = 1 - (1 - L.floor) * Math.pow(clamp(r / ROUNDS, 0, 1), L.beta) - S.pressure;
    a = Math.max(a, 0.02);
    if (S.revealedWalk) a = Math.max(a, S.knownFloor || 0);
    if (S.revealedWeak) a = Math.max(a, 0.15 + 0.5 * (1 - r / ROUNDS) * 0.6);
    return Math.min(a, 1.05);
  }
  // their counter: terms near their preference, pulled toward yours, priced at their aspiration
  function counter(r) {
    var them = S.side === "player" ? "team" : "player";
    var b = clamp(S.L.blend + S.blendBonus, 0, 0.8);
    var last = S.mine[S.mine.length - 1];
    var py = them === "team" ? S.T.py : S.P.py, pg = them === "team" ? r5(S.c.gtdShare[0]) : r5(Math.min(85, S.c.gtdShare[2] + 10));
    var y = Math.round(last ? lerp(py, last.y, b) : py), g = r5(last ? lerp(pg, last.g, b) : pg);
    var u = asp(r);
    var apy;
    if (them === "team") apy = (S.Wt - u * (S.Wt - S.Tt)) - S.M * (S.T.gw * (g - 45) / 10 + S.T.yw * Math.abs(y - S.T.py));
    else apy = (S.wpEff + u * (S.Tp - S.out.apy)) - S.M * (S.P.gw * (g - 45) / 10 - S.P.yw * Math.abs(y - S.P.py));
    var o = { apy: r1(Math.max(apy, 0.5)), y: y, g: g };
    // never go backwards from what they already offered
    var prev = S.theirs[S.theirs.length - 1];
    if (prev && uMe(o) < uMe(prev)) o = { apy: prev.apy, y: prev.y, g: prev.g };
    return o;
  }

  function respond(card, offer) {
    var lines = [], L = S.L, lvl = S.level, F = first();
    var mood = "";
    // ---- react to what was said
    if (card.kind === "arg" || card.kind === "answer") {
      var dq = { 2: 0.06, 1: 0.03, 0: 0, "-1": -0.04 }[card.q] * L.press;
      S.pressure += dq;
      if (card.q === 2) S.cred++;
      if (card.q === -1) S.cred--;
    }
    if (card.kind === "arg") {
      if (card.q === -1) { lines.push(card.rebut); mood = "pushback"; }
      else if (card.q === 2) lines.push(["That's fair. I can't argue with that one.", "Noted. That's a real point.", "We've seen that number too."][lvl - 1]);
      else if (card.q === 1) lines.push(["Okay, I hear you.", "Sure, but that only goes so far.", "Everyone says that."][lvl - 1]);
      else lines.push(["That's nice to hear!", "That's not what moves a number.", "I don't pay for adjectives."][lvl - 1]);
    } else if (card.kind === "answer") {
      var a = card.a;
      if (a.reveal === "walk") {
        S.revealedWalk = true;
        S.knownFloor = estFloor();
        lines.push(["Oh, good to know. Thanks for being upfront.", "Good to know.", "Interesting. That helps."][lvl - 1]);
        mood = "pounce";
      } else if (a.reveal === "weak") {
        S.revealedWeak = true;
        lines.push(["That's great to hear. We feel the same way.", "Good. Then let's not fight over small things.", "Then I'm sure we can find a number that works. For us."][lvl - 1]);
        mood = "pounce";
      } else if (a.lie) {
        S.lies++;
        var caught = lvl === 3 || (lvl === 2 && S.R() < 0.5);
        if (/healthier/.test(a.text)) caught = true;
        if (caught) {
          S.patience -= 1; S.cred -= 2; S.pressure -= 0.05;
          lines.push(/healthier/.test(a.text) ? "Our doctors read the imaging this morning. There's an ankle procedure from January. We'll need to talk about that, and about trust." :
            ["", "I'd want to see that in writing before I believe it.", "Then he should take it. I'll wait. No? That's what I thought."][lvl - 1]);
          mood = "pushback";
        } else { S.pressure += 0.06; lines.push("Hm. That changes things a bit."); }
      } else if (a.puff) {
        S.puffery++;
        if (lvl === 3) { lines.push("You're not stretched. I've seen your cap sheet."); S.pressure -= 0.02; }
        else { lines.push("Understood."); S.pressure += 0.02; }
      } else if (a.share) {
        S.blendBonus += 0.15;
        lines.push(["That helps! Let's work with that.", "That's useful. We can work with that.", "Fine. Then let's talk about the trade."][lvl - 1]);
      } else if (a.honest) {
        S.cred += 1;
        lines.push("Thanks for telling us. We'll have our doctors look, but that's a good-faith answer.");
      } else lines.push(["Okay.", "Fair enough.", "Hm."][lvl - 1]);
      S.pending = null;
    } else if (card.kind === "probe") {
      lines.push(answerProbe(card.learn));
    } else if (card.kind === "trade") {
      S.blendBonus += 0.2;
      S.traded = true;
      lines.push(["Sure, let's see what that looks like.", "I'm listening. Show me terms.", "Trades are fine. Show me one that helps us."][lvl - 1]);
    } else if (card.kind === "firm") {
      S.firmCount++;
      if (offer || S.mine.length) {
        if (lvl < 3) S.pressure += 0.02;
        if (S.firmCount >= 3) { S.patience -= 1; lines.push("We keep hearing that. At some point you have to move."); }
        else lines.push(["Okay, let me think about it.", "Fine.", "Then we'll sit here."][lvl - 1]);
      } else lines.push("Our move? You haven't put anything on the table.");
    }

    // ---- the offer
    var r = S.round;
    if (S.patience <= 0) return theyWalk();
    if (offer) {
      var u = uThem(offer);
      var next = counter(r);
      if (u >= asp(r) - 0.03 && !(lvl === 3 && r === 1 && u < 1)) {
        lines.push(["Done! Let's shake on it.", "We can live with that. Deal.", "Fine. You have a deal."][lvl - 1]);
        say("them", lines.join(" "));
        return finish(offer, "accepted");
      }
      if (u < -0.8) {
        S.patience -= lvl === 3 ? 2 : lvl === 2 ? 1 : 0.5;
        lines.push(["Wow, that's a lot further than we can go.", "That's not a serious number.", "If that's where you are, we're done here."][lvl - 1]);
        if (S.patience <= 0) { say("them", lines.join(" ")); return theyWalk(); }
      }
      S.theirs.push(next);
      lines.push(counterLine(next, r));
      say("them", lines.join(" "), next, mood);
    } else {
      // no offer: they anchor if nobody has, otherwise a small move at the easy level
      if (!S.theirs.length && (r >= 2 || mood === "pounce")) {
        var o = counter(r);
        S.theirs.push(o);
        if (!S.first) S.first = { who: "them" };
        lines.push("Let me put a number down, then. " + counterLine(o, r));
        say("them", lines.join(" "), o, mood);
      } else if (S.theirs.length && (lvl === 1 || mood === "pounce") && r > 1) {
        var o2 = counter(r);
        if (o2.apy !== S.theirs[S.theirs.length - 1].apy || o2.y !== S.theirs[S.theirs.length - 1].y) { S.theirs.push(o2); lines.push("Here's where we are now. " + counterLine(o2, r)); say("them", lines.join(" "), o2, mood); }
        else say("them", lines.join(" "), null, mood);
      } else say("them", lines.join(" "), null, mood);
    }
    S.round++;
    if (S.round > ROUNDS) {
      var fin = S.theirs[S.theirs.length - 1] || counter(ROUNDS);
      if (!S.theirs.length) S.theirs.push(fin);
      fin = counter(ROUNDS);
      if (S.theirs.length && uMe(fin) < uMe(S.theirs[S.theirs.length - 1])) fin = S.theirs[S.theirs.length - 1];
      S.theirs.push(fin);
      say("them", ["That's all the time we have. Here's our final offer.", "We're out of time. This is our last and best.", "Clock's out. Last and best. Take it or don't."][lvl - 1], fin, "final");
    } else askNext();
    clock();
    drawTerms();
    animateMarker();
    drawCards();
    drawNotes();
  }
  function counterLine(o, r) {
    var lvl = S.level;
    var base = fmt(o.apy) + " a year, " + yrs(o.y) + ", " + o.g + "% guaranteed.";
    if (r <= 2) return ["How about " + base, "Here's where we'd start: " + base, "Our number is " + base + " It's a good number."][lvl - 1];
    if (r >= ROUNDS - 1) return ["We can do " + base + " That's close to all we have.", "We can get to " + base + " There isn't much left.", base + " We're near the end of what we'll do."][lvl - 1];
    return ["We could do " + base, "We can move to " + base, "We'll move a little: " + base][lvl - 1];
  }
  function animateMarker() {
    var m = V.terms.querySelector(".ar-mk.them");
    if (!m || still()) return;
    m.classList.remove("pop"); void m.offsetWidth; m.classList.add("pop");
  }
  // once they know your walk-away, they aim just above it
  function estFloor() {
    var t = S.theirs[S.theirs.length - 1] || { y: S.side === "player" ? S.T.py : S.P.py, g: 45 };
    var apy = S.side === "player" ? walkApyP(t) + 0.03 * (S.Tp - S.out.apy) : walkApyT(t) - 0.03 * (S.Wt - S.Tt);
    return Math.max(0, uThem({ apy: apy, y: t.y, g: t.g }) - 0.02);
  }

  function answerProbe(k) {
    var lvl = S.level, them = S.side === "player" ? "team" : "player", F = first();
    var learn = function (key, text) { if (!S.learned[key]) { S.learned[key] = text; } return text; };
    if (k === "pri") {
      if (lvl === 3 && S.cred < 2) return "What matters to us is a fair deal. Make your case.";
      S.blendBonus += 0.1;
      if (them === "team") return learn("pri", "Length. At " + Math.round(S.c.age) + " we're most comfortable at " + yrs(S.T.py) + ". Guarantees we can talk about.");
      return learn("pri", { security: "Security. He wants as much of it guaranteed as possible, and he'd take a longer deal.", short: "He wants a shorter deal, two years or so, so he can hit the market again.", headline: "The yearly number. He wants to be paid like a top player at his position." }[S.persona]);
    }
    if (k === "plan") {
      if (them === "team") {
        if (lvl === 3) return "We always have options.";
        return learn("plan", S.alt ? "If it comes to that, we'd look at " + S.alt.player + " in free agency." : "We'd draft someone.");
      }
      if (lvl === 1) return learn("plan", "The " + S.out.team + " offered " + fmt(S.out.apy) + " a year for " + yrs(S.out.y) + ".");
      if (lvl === 2) return learn("plan", "There's an offer, in the neighborhood of " + fmt(r1(S.out.apy * (0.9 + 0.25 * S.R()))) + ". I won't say who.");
      return "He has options. I won't negotiate against another team for you.";
    }
    if (k === "budget") {
      if (lvl === 1) return learn("budget", "Between us, I've been told not to go over " + fmt(S.Wt) + ". Oops, I probably shouldn't have said that.");
      return ["", "That's not something I'll share.", "Nice try."][lvl - 1];
    }
    if (k === "secret") {
      if (them === "team") {
        if (lvl === 3) return "We're never in a hurry.";
        if (S.secretT === "priority") return learn("secret", lvl === 1 ? "Coach really wants him back, honestly. It's the top priority." : "He's an important piece for us. I'll leave it there.");
        return learn("secret", "We have other players to pay out of the same space, so the money is tight.");
      }
      if (lvl === 3) return "He'll play wherever he's paid fairly.";
      if (S.secretP === "stay") return learn("secret", lvl === 1 ? "He loves it here. He'd like to stay if it's close." : "His family's settled. All else equal, he'd stay.");
      return learn("secret", "He'll go where the deal is best.");
    }
    if (k === "medical") {
      if (S.secretP === "health") return learn("medical", "He had a minor ankle procedure in January. He's fully cleared. We'll send the report.");
      return learn("medical", "Nothing to report. Clean bill of health.");
    }
    return "";
  }

  function drawNotes() {
    var keys = Object.keys(S.learned);
    var lab = { pri: "What they care about", plan: S.side === "player" ? "Their plan B" : "Other offers", budget: "Their budget", secret: S.side === "player" ? "Their timing" : "Where he wants to be", medical: "Medical" };
    V.notes.innerHTML = '<h3>What you\'ve learned</h3>' + (keys.length ? '<ul class="ar-list">' + keys.map(function (k) { return "<li><b>" + lab[k] + ":</b> " + esc(S.learned[k]) + "</li>"; }).join("") + "</ul>" :
      '<p class="small">Nothing yet. Ask questions to learn what they care about.</p>') +
      "<h3>Offers so far</h3>" + (S.mine.length || S.theirs.length ? '<ol class="ar-hist">' + S.log.filter(function (m) { return m.offer; }).map(function (m) {
        return '<li class="' + m.who + '">' + (m.who === "you" ? "You" : "Them") + ": <b class=\"mono\">" + fmt(m.offer.apy) + "</b>, " + yrs(m.offer.y) + ", " + m.offer.g + "% <span class=\"small\">(" + pts(uMe(m.offer)) + " pts to you)</span></li>";
      }).join("") + "</ol>" : '<p class="small">No offers yet.</p>');
  }

  function acceptTheirs() {
    var th = S.theirs[S.theirs.length - 1];
    if (!th || S.done) return;
    var b = V.terms.querySelector("#ar-accept");
    if (uMe(th) < 0 && !V.accArm) {
      V.accArm = true; b.textContent = "Below your walk-away. Tap again to accept";
      setTimeout(function () { V.accArm = false; b.textContent = "Accept their offer"; }, 3500);
      return;
    }
    say("you", "We accept.", th);
    say("them", ["Great! We have a deal.", "Good. We have a deal.", "Smart. Deal."][S.level - 1]);
    finish(th, "you accepted");
  }
  function walkAway() {
    say("you", "We're going to walk away.");
    say("them", ["Oh no. Okay, good luck.", "Understood. The door's open if anything changes.", "Your call."][S.level - 1]);
    finish(null, "you walked");
  }
  function theyWalk() {
    say("them", ["I think we need a break. We're done for today.", "We're too far apart. We're done for now.", "We're done here."][S.level - 1], null, "pushback");
    finish(null, "they walked");
  }

  // ============================================================ score + reveal
  function finish(deal, how) {
    S.done = { deal: deal, how: how };
    clock(); drawTerms(); drawCards();
    setTimeout(debrief, still() ? 0 : 700);
  }

  function maxFor(sideU, otherU) {
    var best = -1e9, bestJ = -1e9, c = S.c;
    for (var y = 1; y <= 6; y++) for (var g = 0; g <= 100; g += 5) {
      // the yearly pay where the other side is exactly at its walk-away
      var t = { y: y, g: g };
      var a1 = S.side === "player" ? walkApyT(t) : walkApyP(t);
      t.apy = a1;
      best = Math.max(best, sideU(t));
      // joint value: the sum of both sides' points, over every deal both would take
      var a2 = S.side === "player" ? walkApyP(t) : walkApyT(t);
      if ((S.side === "player" && a2 <= a1) || (S.side === "team" && a2 >= a1)) {
        var span = S.side === "player" ? S.Tp - S.out.apy : S.Wt - S.Tt;
        var j = uP({ apy: a1, y: y, g: g }) + uT({ apy: a1, y: y, g: g });
        bestJ = Math.max(bestJ, j);
      }
    }
    return { best: best, joint: bestJ };
  }

  function score() {
    var d = S.done.deal, out = { parts: [] };
    var mx = maxFor(uMe, uThem);
    // 1. the deal (40)
    var res, resNote;
    if (d) {
      var u = uMe(d);
      out.uMe = u; out.uThem = uThem(d);
      if (u < 0) { res = 0; resNote = "You took a deal worth less to your side than walking away. That's the one result worse than no deal."; }
      else { res = Math.round(40 * clamp(u / Math.max(mx.best, 0.01), 0, 1)); resNote = "You got " + pts(u) + " points. The most the other side would ever have given you, at any terms, was about " + pts(mx.best) + "."; }
    } else {
      var lastT = S.theirs[S.theirs.length - 1];
      if (lastT && uMe(lastT) < 0) { res = 20; resNote = "No deal, and their last offer was below your walk-away, so walking was right. But there was a deal to be had: a better path earlier would have found it."; }
      else { res = 4; resNote = "No deal, but there was one to be made. " + (lastT ? "Their last offer was worth " + pts(uMe(lastT)) + " points to you, more than walking away." : "Both sides could have done better than walking away."); }
    }
    out.parts.push(["The deal", res, 40, resNote]);
    // 2. arguments (20)
    var said = S.moves.filter(function (m) { return m.card.kind === "arg" || m.card.kind === "answer"; });
    var qs = said.map(function (m) { return m.card.q; });
    while (qs.length < 3) qs.push(0);
    var avg = qs.reduce(function (a, b) { return a + b; }, 0) / qs.length;
    var argS = Math.round(20 * clamp((avg + 1) / 3, 0, 1));
    out.parts.push(["Arguments and answers", argS, 20, said.length ? "Average quality " + avg.toFixed(1) + " on a scale from \u22121 (backfired) to 2 (strong)." : "You didn't argue your case. Arguments built on the packet move the other side."]);
    // 3. information (20)
    var info = 10, notes = [];
    var learnedN = Object.keys(S.learned).length;
    info += Math.min(9, learnedN * 3);
    if (learnedN) notes.push("learned " + learnedN + " of their private facts");
    else notes.push("you didn't learn anything private about them");
    if (S.revealedWalk) { info -= 8; notes.push("gave away your walk-away"); }
    if (S.revealedWeak) { info -= 4; notes.push("gave away a weakness"); }
    if (S.lies) { info -= 6 * S.lies; notes.push(S.lies === 1 ? "misrepresented a fact" : "misrepresented facts " + S.lies + " times"); }
    info = clamp(info, 0, 20);
    out.parts.push(["Information", info, 20, notes.join("; ").replace(/^./, function (x) { return x.toUpperCase(); }) + "."]);
    // 4. process (20): anchor, concessions, joint value
    var pr = 0, pn = [];
    if (S.first && S.first.who === "you") {
      var fu = S.first.u, ft = S.first.uThem;
      if (ft < -0.8) { pr += 1; pn.push("your first offer was so far out it hurt you"); }
      else if (fu >= 0.7) { pr += 6; pn.push("you anchored first and aimed high"); }
      else if (fu >= 0.4) { pr += 4; pn.push("you made the first offer, but it could have been bolder"); }
      else { pr += 2; pn.push("your first offer was timid"); }
    } else { pr += 2; pn.push("they put the first number down, so their anchor framed the talks"); }
    var cs = [];
    for (var i = 1; i < S.mine.length; i++) cs.push(uMe(S.mine[i - 1]) - uMe(S.mine[i]));
    var big = cs.some(function (x) { return x > 0.35; });
    var shrinking = cs.length >= 2 && cs[cs.length - 1] <= cs[0] + 0.02;
    if (S.mine.length <= 1) { pr += 3; }
    else if (big) { pr += 1; pn.push("one concession was a big jump"); }
    else if (shrinking) { pr += 6; pn.push("your concessions got smaller as you went, which signals you're near your limit"); }
    else { pr += 3; pn.push("your concessions didn't shrink, which tells them there's more"); }
    if (d && mx.joint > 0) {
      var j = uP(d) + uT(d);
      var jr = clamp(j / mx.joint, 0, 1);
      pr += Math.round(8 * jr);
      out.joint = jr;
      pn.push(jr > 0.85 ? "the deal left little value on the table for either side" : "a different mix of length and guarantees would have made both sides better off");
    }
    out.parts.push(["Offers and strategy", pr, 20, pn.join("; ").replace(/^./, function (x) { return x.toUpperCase(); }) + "."]);
    out.total = out.parts.reduce(function (a, p) { return a + p[1]; }, 0);
    out.letter = out.total >= 90 ? "A" : out.total >= 80 ? "B" : out.total >= 70 ? "C" : out.total >= 60 ? "D" : "F";
    return out;
  }

  // Fair Catch's quick money read on the final deal, against the re-sign range
  function verdict(apy) {
    var c = S.c, sp = Math.max(Math.log(c.stay[2] / c.stay[1]), 0.08);
    var z = Math.log(apy / c.stay[1]) / sp;
    var m = 50 + 50 * Math.tanh(z / 1.5);
    return m >= 80 ? ["OVERPAID", "v-over"] : m >= 62 ? ["PLAYER-FRIENDLY", "v-pf"] : m >= 38 ? ["FAIR", "v-fair"] : m >= 20 ? ["TEAM-FRIENDLY", "v-tf"] : ["BARGAIN", "v-bar"];
  }

  function debrief() {
    var sc = score(), d = S.done.deal, c = S.c;
    var w = el("section", "ar-debrief");
    var head = d ? "Deal: " + fmt(d.apy) + " a year, " + yrs(d.y) + ", " + d.g + "% guaranteed" : (S.done.how === "they walked" ? "They walked out" : "No deal");
    var v = d ? verdict(d.apy) : null;
    // the zone of agreement at the final terms (or the middle terms if no deal)
    var t = d || S.theirs[S.theirs.length - 1] || { y: 3, g: 45, apy: c.stay[1] };
    var pMin = walkApyP(t), tMax = walkApyT(t);
    var lo = Math.min(pMin, tMax, c.stay[0], t.apy) * 0.85, hi = Math.max(pMin, tMax, c.stay[2], t.apy) * 1.12;
    var X = function (v) { return clamp((v - lo) / (hi - lo) * 100, 0, 100).toFixed(2) + "%"; };
    var zone = tMax > pMin;
    w.innerHTML =
      '<div class="ar-result"><div><p class="kicker">' + esc(S.done.how === "accepted" ? "They accepted" : S.done.how === "you accepted" ? "You accepted" : S.done.how === "you walked" ? "You walked away" : "They walked away") + "</p><h2>" + head + "</h2>" +
      (d ? '<p class="small">' + fmt(d.apy * d.y) + " total, " + fmt(d.apy * d.y * d.g / 100) + " guaranteed. To you: <b>" + pts(sc.uMe) + " points</b>. To them: <b>" + pts(sc.uThem) + " points</b>.</p>" : "") + "</div>" +
      '<div class="stamps ar-stamps"><div class="stamp ar-score"><span class="side">Score</span><span class="grade">' + sc.total + '</span><span class="side">of 100</span></div>' +
      (v ? '<div class="stamp verdict ' + v[1] + '">' + v[0] + "</div>" : "") + "</div></div>" +
      (v ? '<p class="small">The stamp is Fair Catch\'s quick read on the money alone, against the fair re-signing range of ' + fmt(c.stay[0]) + "\u2013" + fmt(c.stay[2]) + ". It doesn't count length or guarantees.</p>" : "") +
      '<h3>Where the deal could land</h3><div class="ar-zone">' +
      '<div class="ar-zone-track">' + (zone ? '<div class="ar-zone-fill" style="left:' + X(pMin) + ";width:calc(" + X(tMax) + " - " + X(pMin) + ')"></div>' : "") +
      '<div class="ar-band" style="left:' + X(c.stay[0]) + ";width:calc(" + X(c.stay[2]) + " - " + X(c.stay[0]) + ')"></div>' +
      '<i class="ar-z p" style="left:' + X(pMin) + '"><span>player\'s walk-away ' + fmt(pMin) + "</span></i>" +
      '<i class="ar-z t" style="left:' + X(tMax) + '"><span>team\'s walk-away ' + fmt(tMax) + "</span></i>" +
      (d ? '<i class="ar-z deal" style="left:' + X(d.apy) + '"><span>deal ' + fmt(d.apy) + "</span></i>" : "") + "</div>" +
      '<p class="small">' + (zone ? "Any yearly pay in the shaded zone worked for both sides at " + yrs(t.y) + " and " + t.g + "% guaranteed." : "At these terms there was no overlap: a different length or guaranteed share was needed.") +
      ' Gray: Fair Catch\'s fair re-signing range.</p></div>' +
      "<h3>Your score</h3><div class=\"ar-parts\">" + sc.parts.map(function (p) {
        return '<div class="ar-part"><div class="ar-part-h"><b>' + p[0] + '</b><span class="mono">' + p[1] + " / " + p[2] + '</span></div><div class="ar-part-bar"><i style="--w:' + (p[1] / p[2] * 100).toFixed(1) + '%"></i></div><p class="small">' + p[3] + "</p></div>";
      }).join("") + "</div>" +
      "<h3>The reveal</h3><div class=\"ar-reveal\">" +
      '<section class="ar-private player"><h4>The player\'s private facts</h4>' + privateHTML("player", true) + "</section>" +
      '<section class="ar-private team"><h4>The team\'s private facts</h4>' + privateHTML("team", true) + "</section></div>" +
      "<h3>Move by move</h3><ol class=\"ar-review\">" + S.moves.map(function (m) {
        var q = m.card.q, k = m.card.kind;
        var lab = (k === "arg" || k === "answer") ? Q_LABEL[q] : { probe: "Question", trade: "Trade", firm: "Hold" }[k];
        var why = m.card.why || (k === "probe" ? (S.learned[m.card.learn] ? "They answered. It's in your notes." : "They didn't give it up. At higher levels, strong arguments first make them more open.") :
          k === "trade" ? "Offering to trade on the terms each side cares about is how you find value for both." : "Holding firm works once you have a good offer out. Overused, it wears out their patience.");
        return '<li><span class="ar-q q' + (q == null ? "n" : q) + '">' + lab + "</span> <span class=\"small\">Round " + m.round + "</span><p>" + esc(m.card.text) + "</p>" +
          (m.offer ? '<p class="small mono">Offer: ' + fmt(m.offer.apy) + ", " + yrs(m.offer.y) + ", " + m.offer.g + "% (" + pts(uMe(m.offer)) + " pts to you)</p>" : "") + '<p class="small">' + esc(why) + "</p></li>";
      }).join("") + "</ol>" +
      '<div class="ar-go"><button type="button" class="ar-btn primary" id="ar-again">Replay this packet</button> ' +
      (S.level < 3 ? '<button type="button" class="ar-btn" id="ar-harder">Same client, Level ' + (S.level + 1) + "</button> " : "") +
      '<button type="button" class="ar-btn" id="ar-swap">Switch sides</button> <button type="button" class="ar-btn" id="ar-new">New case</button></div>';
    V.cards.innerHTML = "";
    V.w.querySelector(".ar-turn").appendChild(w);
    V.w.querySelector(".ar-say-h").textContent = "The reveal";
    w.scrollIntoView({ behavior: still() ? "auto" : "smooth", block: "start" });
    if (!still()) requestAnimationFrame(function () { w.classList.add("in"); });
    else w.classList.add("in");
    w.querySelector("#ar-again").addEventListener("click", function () { start(c.id, S.seed, S.random); tableScreen(); });
    var h = w.querySelector("#ar-harder");
    if (h) h.addEventListener("click", function () { pick.level = S.level + 1; start(c.id, null, S.random); });
    w.querySelector("#ar-swap").addEventListener("click", function () { pick.side = S.side === "player" ? "team" : "player"; start(c.id, S.seed, S.random); });
    w.querySelector("#ar-new").addEventListener("click", function () { setup(); root.scrollIntoView({ behavior: "auto", block: "start" }); });
  }
})();
