// Negotiation Game: negotiate a real free agent's next deal against a scripted
// opponent. Shared facts come from /data/arena.json (Fair Catch's numbers);
// each side's private facts, the opponent's hidden style and the events that
// break in the middle of talks are drawn here with a seeded random roll, so
// "Replay this exact packet" gives the same game back and a new game is different.
//
// The economics: each side scores a deal in points, 0 at its walk-away and
// 100 at its goal. Yearly pay, length, guarantees, incentives and the cap
// structure all count, with weights each side keeps private. The two sides
// weigh them differently, which is where creative trades come from.
//
// Tactics are judged in context: what the move is, when it's used, what you
// know, and who is across the table. The same move can be strong in one game
// and backfire in the next, and repeating a move wears it out.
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
  function cap1(s) { return s.charAt(0).toUpperCase() + s.slice(1); }
  function shuffle(a, R) { for (var i = a.length - 1; i > 0; i--) { var j = Math.floor(R() * (i + 1)), x = a[i]; a[i] = a[j]; a[j] = x; } return a; }

  var D, S;  // data, game state
  var LEVELS = [
    { n: 1, name: "Easy", odds: "A deal almost always gets done",
      blurb: "There's always room for a deal and they'll meet you most of the way. The question is how good your terms are.",
      floor: 0.0, beta: 0.8, z0: 0.30, zc: 0.30, zs: 0.06, blend: 0.5, patience: 6, press: 1.3, tol: 0.06 },
    { n: 2, name: "Medium", odds: "About a coin flip",
      blurb: "Sometimes the gap is real and no deal is the right answer. Guards the bottom line and wants a reason for every move.",
      floor: 0.25, beta: 1.4, z0: 0.015, zc: -0.01, zs: 0.12, blend: 0.35, patience: 3, press: 1.0, tol: 0.03 },
    { n: 3, name: "Hard", odds: "Most talks end without a deal",
      blurb: "Often there's little or no room. Concedes late and little, tests bluffs, walks out if pushed wrong. Only sharp tactics close it.",
      floor: 0.45, beta: 3.0, z0: 0.003, zc: -0.03, zs: 0.09, blend: 0.15, patience: 2, press: 0.7, tol: 0.015 }
  ];
  // the opponent's hidden style: what moves them. Drawn fresh every game.
  var STYLES = {
    analyst: { name: "The Analyst", tell: "wants numbers and comps for everything", evidence: 1.6, connect: 0.5, pressure: 0.8, deadline: 0.8 },
    rapport: { name: "The Relationship builder", tell: "responds to being understood and dislikes hardball", evidence: 0.8, connect: 1.7, pressure: 0.6, deadline: 0.5 },
    competitor: { name: "The Competitor", tell: "respects strength, tests bluffs and pockets every concession", evidence: 1.0, connect: 0.6, pressure: 1.5, deadline: 1.0 },
    closer: { name: "The Deadline closer", tell: "barely moves early, then wants it done before the clock runs out", evidence: 0.9, connect: 1.0, pressure: 1.0, deadline: 1.8 }
  };
  var OPP = {
    team: ["Casey Lund, assistant cap analyst", "Morgan Hale, VP of football administration", "Dex Whitaker, the GM's lead negotiator"],
    player: ["Jordan Pike, a first-year agent", "Lena Brooks, a veteran agent", "Victor Sand, agent to a dozen Pro Bowlers"]
  };
  var ROUNDS = 8;
  var Q_LABEL = { 2: "Strong", 1: "Fine", 0: "Weak", "-1": "Backfired" };
  var SHAPES = { front: "Front-loaded", flat: "Even", back: "Back-loaded" };

  // ------------------------------------------------------------ the playbook
  var SRC = {
    pon_meso: ["Harvard Program on Negotiation: MESOs", "https://www.pon.harvard.edu/daily/dealmaking-daily/the-benefits-of-multiple-offers/"],
    pon_cont: ["Harvard Program on Negotiation: contingent agreements", "https://www.pon.harvard.edu/daily/negotiation-skills-daily/a-contingent-agreement-can-allow-negotiators-to-agree-to-disagree"],
    gty: ["Fisher, Ury and Patton, Getting to Yes", ""],
    voss: ["Chris Voss, Never Split the Difference", ""],
    rule41: ["ABA Model Rule 4.1, comment 2 (as discussed by PLI)", "https://patentlawcenter.pli.edu/?p=4482"],
    nfl: ["NFL Football Operations: contract language", "https://operations.nfl.com/inside-football-ops/nfl-operations/nfl-free-agency/contract-language"]
  };
  var T = {
    evidence: { name: "Argue from evidence", group: "Argue", what: "Make your case with facts from the packet: production, comps, age, WAR, the tag.", when: "Any time, when the fact actually helps your side.", watch: "Claims the packet doesn't support. They have the same packet.", src: "gty" },
    criterion: { name: "Objective yardstick", group: "Argue", what: "Propose a fair standard both sides can accept, like Fair Catch's fair middle.", when: "When the standard is better for you than what's on the table.", watch: "Invoking a yardstick that's worse for you than their current offer.", src: "gty" },
    ask: { name: "Ask questions", group: "Ask", what: "Learn their interests, alternatives and limits.", when: "Early and often. What you learn decides what to trade.", watch: "Tough opponents won't answer until you've earned some trust.", src: "gty" },
    calibrated: { name: "Calibrated question", group: "Ask", what: "A 'how' or 'what' question that makes them solve your problem: \"How am I supposed to do that?\"", when: "Right after an offer you can't take.", watch: "Overused, it sounds like stalling.", src: "voss" },
    label: { name: "Label their concern", group: "Connect", what: "Name what you think is driving them: \"It sounds like...\"", when: "When you know, or can read, what they care about.", watch: "A wrong label shows you weren't listening.", src: "voss" },
    audit: { name: "Accusation audit", group: "Connect", what: "Say the worst thing they think about you before they can.", when: "At the start, to lower their guard.", watch: "Late in talks it sounds like an excuse.", src: "voss" },
    acknowledge: { name: "Acknowledge their constraints", group: "Connect", what: "Show you understand the problem they have to solve.", when: "Any time, especially with a relationship builder.", watch: "It builds trust but doesn't move numbers by itself.", src: "gty" },
    meso: { name: "Several equal offers (MESO)", group: "Create value", what: "Make three offers that are worth the same to you. Which one they pick tells you what they value.", when: "Once you have a first read of the market, usually rounds 2 to 5.", watch: "All three have to be fine for you.", src: "pon_meso" },
    contingent: { name: "Contingent deal (incentives)", group: "Create value", what: "Turn guaranteed pay into incentives he earns if he performs. When the sides disagree about how good he'll be, both can win.", when: "When the player is more confident than the team.", watch: "Not-likely-to-be-earned incentives don't count on this year's cap, which is part of their appeal.", src: "pon_cont" },
    structure: { name: "Shape the cap structure", group: "Create value", what: "Front-load or back-load the money (signing bonus, void years) to fit the team's cap.", when: "When the team's cap space makes one shape much cheaper for them.", watch: "A signing bonus prorates over at most five seasons. Back-loading helps this year's cap and hurts later ones.", src: "nfl" },
    trade: { name: "Trade across issues", group: "Create value", what: "Give on what matters less to you for what matters more.", when: "Once you know their priorities.", watch: "Trading blind can give away the wrong thing.", src: "gty" },
    flinch: { name: "Flinch", group: "Pressure", what: "React visibly to a number that's too low (or too high).", when: "Right after they make an offer.", watch: "Only works once, and only right after a number.", src: "voss" },
    silence: { name: "Strategic silence", group: "Pressure", what: "Say nothing and let their number sit.", when: "Right after they make an offer. People rush to fill silence.", watch: "Competitors are comfortable with silence too.", src: "voss" },
    batna: { name: "Point to your alternative", group: "Pressure", what: "Remind them you have a real option if this fails.", when: "When your alternative is genuinely close to, or better than, their offer.", watch: "A weak alternative is a bluff, and good negotiators call it.", src: "gty" },
    deadline: { name: "Set a deadline", group: "Pressure", what: "Put a clock on the offer.", when: "Late, and only if you'll really walk.", watch: "If the deadline passes and you keep talking, you've lost credibility.", src: "gty" },
    firm: { name: "Hold firm", group: "Pressure", what: "Stand on your offer and wait for them to move.", when: "When you have a good offer out and they haven't answered it.", watch: "Used too often, it wears out their patience.", src: "gty" },
    summarize: { name: "Summarize and close", group: "Close", what: "Lay out what's agreed and what's left, and ask for the yes.", when: "Late, when the gap is small.", watch: "Too early it sounds like pressure.", src: "gty" },
    split: { name: "Split the difference", group: "Close", what: "Meet in the middle of the two last offers.", when: "Only when your last offer was more ambitious than theirs, so the middle favors you.", watch: "Splitting rewards whoever anchored more extremely.", src: "voss" },
    nibble: { name: "Nibble", group: "Close", what: "Say yes, if they add one small thing.", when: "At the very end, when they're ready to close.", watch: "Hard-liners and relationship builders resent it.", src: "gty" },
    answer: { name: "Answer their question", group: "Answer", what: "Be honest and guarded: share interests, protect your bottom line, never invent facts.", when: "Whenever they ask.", watch: "Overstating what you'll pay or take is usually treated as puffery. Inventing an offer that doesn't exist is a misrepresentation of fact.", src: "rule41" }
  };
  var GROUP_ORDER = ["Answer", "Argue", "Ask", "Connect", "Create value", "Pressure", "Close"];

  fetch("/data/arena.json").then(function (r) { return r.json(); }).then(function (d) { D = d; setup(); })
    .catch(function () { root.innerHTML = '<p class="note">The game\'s data didn\'t load. Try reloading the page.</p>'; });

  function playbookHTML() {
    var groups = {};
    Object.keys(T).forEach(function (k) { (groups[T[k].group] = groups[T[k].group] || []).push(T[k]); });
    return '<div class="ar-book">' + GROUP_ORDER.filter(function (g) { return groups[g]; }).map(function (g) {
      return "<h4>" + esc(g) + "</h4><dl>" + groups[g].map(function (t) {
        var s = SRC[t.src];
        return "<dt>" + esc(t.name) + "</dt><dd>" + esc(t.what) + " <b>Works:</b> " + esc(t.when) + " <b>Watch:</b> " + esc(t.watch) +
          (s ? ' <span class="small">Source: ' + (s[1] ? '<a href="' + s[1] + '" target="_blank" rel="noopener">' + esc(s[0]) + "</a>" : "<i>" + esc(s[0]) + "</i>") + "</span>" : "") + "</dd>";
      }).join("") + "</dl>";
    }).join("") + "</div>";
  }

  // ============================================================ setup screen
  var pick = { side: "player", level: 2, pos: "", rand: 50 };
  function randName(k) { return k < 0.2 ? "Low" : k < 0.65 ? "Normal" : "High"; }
  function setup() {
    var cases = D.cases, posOpts = {};
    cases.forEach(function (c) { posOpts[c.pos] = c.posName; });
    root.innerHTML = "";
    var w = el("div", "ar-setup");
    w.innerHTML =
      '<ol class="ar-steps">' +
      '<li><h2>Pick your side</h2><div class="ar-sides" role="radiogroup" aria-label="Your side">' +
      side("player", "The player's agent", "Get your client the most you can: money, security and the length he wants.") +
      side("team", "The team", "Keep him at a price that fits the cap and the plan, without losing him.") +
      "</div></li>" +
      '<li><h2>Pick a difficulty</h2><div class="ar-levels" role="radiogroup" aria-label="Opponent level">' +
      LEVELS.map(function (L) {
        return '<button type="button" class="ar-level" role="radio" data-level="' + L.n + '" aria-checked="' + (pick.level === L.n) + '">' +
          '<span class="ar-pips">' + "<i></i><i></i><i></i>".slice(0, 7 * L.n) + "</span><b>" + L.name + '</b><em class="ar-odds">' + L.odds + "</em><span>" + L.blurb + "</span></button>";
      }).join("") + '</div>' +
      '<div class="ar-rand"><label for="ar-rand"><b>Randomness</b> <span id="ar-rand-v"></span></label>' +
      '<input type="range" id="ar-rand" min="0" max="100" step="5" value="' + pick.rand + '" aria-describedby="ar-rand-h">' +
      '<div class="ar-rand-ends small"><span>Steady</span><span>Wild</span></div>' +
      '<p class="small" id="ar-rand-h">How much changes from one deal to the next: how big the gap between the sides is, how good his other offer is, and how much news breaks while you talk. At zero, a deal always exists but the room is tight, so your tactics decide it. Turn it up and sometimes there\'s no deal to find at all.</p></div>' +
      '<p class="small">Every opponent also has a hidden style, drawn fresh each game: some want data, some want to be understood, some only respect strength, some only move near the deadline. Read how they talk and adjust.</p></li>' +
      '<li><h2>Pick your client</h2><p class="small">Every ' + D.year + ' free agent with starter-level production. Or let the game assign one, the way a competition would.</p>' +
      '<div class="ar-client-row"><button type="button" class="ar-btn primary" id="ar-random">Assign me a random client</button>' +
      '<label class="ar-pos">Position <select id="ar-pos"><option value="">All</option>' +
      Object.keys(posOpts).map(function (p) { return '<option value="' + p + '">' + esc(posOpts[p]) + "</option>"; }).join("") +
      '</select></label><input type="search" id="ar-q" placeholder="Search players" aria-label="Search players"></div>' +
      '<ul class="ar-cases" id="ar-cases"></ul></li></ol>' +
      '<details class="ar-how ar-playbook"><summary>The playbook: every tactic in the arena, when it works, and where it comes from</summary>' + playbookHTML() + "</details>";
    root.appendChild(w);
    function side(k, t, d) {
      return '<button type="button" class="ar-side ' + k + '" role="radio" data-side="' + k + '" aria-checked="' + (pick.side === k) + '"><b>' + t + "</b><span>" + d + "</span></button>";
    }
    w.querySelectorAll(".ar-side").forEach(function (b) {
      b.addEventListener("click", function () { pick.side = b.getAttribute("data-side"); w.querySelectorAll(".ar-side").forEach(function (x) { x.setAttribute("aria-checked", x === b); }); });
    });
    w.querySelectorAll(".ar-level").forEach(function (b) {
      b.addEventListener("click", function () { pick.level = +b.getAttribute("data-level"); w.querySelectorAll(".ar-level").forEach(function (x) { x.setAttribute("aria-checked", x === b); }); });
    });
    var rs = w.querySelector("#ar-rand"), rv = w.querySelector("#ar-rand-v");
    function rdraw() { pick.rand = +rs.value; rv.textContent = randName(pick.rand / 100) + " (" + pick.rand + ")"; }
    rs.addEventListener("input", rdraw); rdraw();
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
    list.addEventListener("click", function (e) { var b = e.target.closest("button[data-id]"); if (b) start(b.getAttribute("data-id"), null, false); });
    w.querySelector("#ar-random").addEventListener("click", function () {
      var pool = cases.filter(function (c) { return !pos.value || c.pos === pos.value; });
      start(pool[Math.floor(Math.random() * Math.min(pool.length, 120))].id, null, true);
    });
  }

  // ============================================================ a new game
  function start(id, seed, random) {
    var c = D.cases.filter(function (x) { return x.id === id; })[0];
    seed = seed || Math.floor(Math.random() * 1e9);
    var R = rng(seed);
    var L = LEVELS[pick.level - 1];
    var M = c.stay[1], k = pick.rand / 100;
    var pk = function (a) { return a[Math.floor(R() * a.length)]; };

    var persona = c.age >= 29 ? pk(["security", "security", "headline", "short"]) : c.age <= 26 ? pk(["short", "short", "headline", "security"]) : pk(["security", "headline", "short"]);
    var P = { security: { gw: 0.05, py: 5, yw: 0.03 }, short: { gw: 0.02, py: 2, yw: 0.05 }, headline: { gw: 0.015, py: 4, yw: 0.015 } }[persona];
    P.ip = Math.round((0.55 + 0.2 * R()) * 100) / 100;  // how much a dollar of incentives is worth to him
    P.sh = { front: 0.02, flat: 0, back: -0.015 };
    // the team: tight cap space makes back-loading worth a lot to them
    var tight = c.space != null ? (c.space < 15 || (c.space < 35 && R() < 0.5)) : R() < 0.5;
    var Tm = { gw: 0.02, yw: 0.04, py: c.age >= 30 ? 2 : c.age >= 28 ? 3 : 4, ip: Math.round((0.2 + 0.15 * R()) * 100) / 100, tight: tight,
      sh: tight ? { front: 0.035, flat: 0, back: -0.035 } : { front: -0.01, flat: 0, back: 0.015 } };
    var teams = Object.keys(D.spaces).filter(function (t) { return t !== c.team && D.spaces[t] != null; })
      .sort(function (a, b) { return D.spaces[b] - D.spaces[a]; }).slice(0, 10);
    var out = { team: pk(teams), y: pk([2, 3, 3, 4]), g: r5(clamp(c.gtdShare[1], 20, 70)), inc: 0, shape: "flat" };
    out.apy = r1(lerp(c.stay[0], c.stay[1], 0.375 + 0.45 * k * (2 * R() - 1)));

    S = {
      c: c, seed: seed, random: random, side: pick.side, level: pick.level, L: L, M: M, R: R, pk: pk, k: k, rand: pick.rand,
      P: P, T: Tm, persona: persona, out: out,
      style: pk(Object.keys(STYLES)), secretP: pk(["stay", "health", "none"]), secretT: pk(["priority", "squeeze"]), alt: c.alts[0] || null,
      round: 1, log: [], moves: [], mine: [], theirs: [], learned: {}, asked: [], pending: null,
      pressure: 0, patience: L.patience, cred: 0, rapport: 0, lies: 0, revealedWalk: false, revealedWeak: false,
      blendBonus: 0, uses: {}, usedCards: {}, done: null, first: null, lastTheirRound: 0, events: [], deadline: null,
      coach: pick.level < 3
    };
    S.incMax = Math.max(r1(0.25 * M), 0.1);
    S.wpEff = out.apy + adjP(out);
    // the zone of agreement: how far apart the walk-aways are at the best possible terms.
    // Set by the level and the randomness slider. With no randomness every deal has the same,
    // level-set gap (and a deal always exists); as randomness rises the gap is drawn from a
    // wider spread, and below zero no deal exists at all.
    var zr = L.zc + L.zs * (0.5 + k) * (2 * R() - 1);
    var Z = M * lerp(L.z0, zr, Math.min(1, 2 * k));
    var best = -1e9, mid = adjP({ y: 3, g: 45 }) - adjT({ y: 3, g: 45 });
    grid(function (t) { best = Math.max(best, adjP(t) - adjT(t)); });
    S.Z = Z / M;
    S.Wt = r1(Z >= 0 ? Math.max(S.wpEff + Z - best, S.wpEff + 0.5 * Z - mid) : S.wpEff + Z - best);
    S.Tt = r1(Math.min(c.stay[0], out.apy - 0.12 * M, S.Wt - 0.15 * M));
    S.Tp = r1(Math.max(c.stay[2], S.Wt + 0.12 * M));
    S.qPlan = [1].concat(shuffle([2, 3, 4, 5, 6], R).slice(0, 2));
    S.eventPlan = [];
    var evs = eventPool();
    // news: none when randomness is low, up to three when it's high
    var nEv = k < 0.15 ? 0 : k < 0.45 ? 1 : k < 0.75 ? (R() < 0.6 ? 2 : 1) : (R() < 0.5 ? 3 : 2);
    var evRounds = [3 + Math.floor(R() * 2), 6, 5];
    shuffle(evs.slice(), R).slice(0, nEv).forEach(function (e, i) { S.eventPlan.push({ round: evRounds[i], ev: e }); });
    S.terms = S.side === "player"
      ? { apy: r1(c.stay[2]), y: P.py, g: r5(c.gtdShare[1]), inc: 0, shape: "flat" }
      : { apy: S.Tt, y: Tm.py, g: r5(c.gtdShare[0]), inc: 0, shape: tight ? "back" : "flat" };
    S.touched = false;
    packetScreen();
  }
  function adjP(t) { return S.M * (S.P.gw * (t.g - 45) / 10 - S.P.yw * Math.abs(t.y - S.P.py) + S.P.sh[t.shape || "flat"]) + S.P.ip * (t.inc || 0); }
  function adjT(t) { return S.M * (S.T.gw * (t.g - 45) / 10 + S.T.yw * Math.abs(t.y - S.T.py) + S.T.sh[t.shape || "flat"]) + S.T.ip * (t.inc || 0); }
  function grid(f) {
    var incs = [0, 0.5 * S.incMax, S.incMax], shapes = ["front", "flat", "back"];
    for (var y = 1; y <= 6; y++) for (var g = 0; g <= 100; g += 10) for (var i = 0; i < 3; i++) for (var s = 0; s < 3; s++) f({ y: y, g: g, inc: incs[i], shape: shapes[s] });
  }

  // points: 0 at the walk-away, 100 at the goal
  function uP(t) { return (t.apy + adjP(t) - S.wpEff) / (S.Tp - S.out.apy); }
  function uT(t) { return (S.Wt - t.apy - adjT(t)) / (S.Wt - S.Tt); }
  function uMe(t) { return S.side === "player" ? uP(t) : uT(t); }
  function uThem(t) { return S.side === "player" ? uT(t) : uP(t); }
  function pts(u) { return Math.round(u * 100); }
  function walkApyP(t) { return S.wpEff - adjP(t); }
  function walkApyT(t) { return S.Wt - adjT(t); }
  function myWalk(t) { return S.side === "player" ? walkApyP(t) : walkApyT(t); }
  function termsLine(o) { return fmt(o.apy) + " a year, " + yrs(o.y) + ", " + o.g + "% guaranteed" + (o.inc ? ", plus " + fmt(o.inc) + " a year in incentives" : "") + (o.shape && o.shape !== "flat" ? ", " + SHAPES[o.shape].toLowerCase() : ""); }
  function first() { return S.c.player.split(" ")[0]; }
  function them() { return S.side === "player" ? "team" : "player"; }
  function oppName() { return OPP[them()][S.level - 1].split(",")[0]; }
  function sty() { return STYLES[S.style]; }
  function R3(a) { return a[S.level - 1]; }

  // ============================================================ the packet
  function sharedHTML() {
    var c = S.c, sea = D.season;
    var bl = Object.keys(c.byLen).sort();
    var war = function (v) { return v == null ? "\u2013" : v.toFixed(1); };
    return '<section class="ar-shared"><h3>Shared facts <span class="small">both sides have these</span></h3>' +
      "<p><strong>" + esc(c.player) + "</strong>, " + esc(c.posName.toLowerCase()) + ", " + esc(c.city ? c.city + " " + c.team : c.team) +
      ". His contract runs out after the " + (D.year - 1) + " season and the two sides are talking about a new one before free agency opens.</p>" +
      '<div class="facts ar-facts">' +
      "<div><span>Age next season</span><b>" + c.age.toFixed(1) + "</b></div>" +
      "<div><span>Production</span><b>" + ord(c.prod) + "</b><em>percentile at his position, last two seasons</em></div>" +
      "<div><span>WAR " + (sea - 1) + " \u2192 " + sea + "</span><b>" + war(c.war[0]) + " \u2192 " + war(c.war[1]) + "</b><em>wins above replacement</em></div>" +
      "<div><span>Current deal</span><b>" + fmt(c.cur.apy) + "</b><em>a year, signed " + c.cur.signed + (c.rookie ? " (rookie deal)" : "") + "</em></div>" +
      "</div><h4>Fair Catch's numbers</h4><ul class=\"ar-list\">" +
      "<li>Fair re-signing range: <b class=\"mono\">" + fmt(c.stay[0]) + "\u2013" + fmt(c.stay[2]) + "</b>, middle <b class=\"mono\">" + fmt(c.stay[1]) + "</b> a year.</li>" +
      "<li>Open-market range: <b class=\"mono\">" + fmt(c.open[0]) + "\u2013" + fmt(c.open[2]) + "</b>, middle <b class=\"mono\">" + fmt(c.open[1]) + "</b>.</li>" +
      "<li>Comparable deals were " + c.yearsRange[0] + " to " + c.yearsRange[2] + " years long, with " + c.gtdShare[0] + "% to " + c.gtdShare[2] + "% of the money guaranteed.</li>" +
      (bl.length ? "<li>Open-market price by length: " + bl.map(function (k) { return k + (k === bl[bl.length - 1] ? "+" : "") + " yr " + fmt(c.byLen[k]); }).join(" \u00b7 ") + ".</li>" : "") +
      (c.tag ? "<li>Franchise tag for him: <b class=\"mono\">" + fmt(c.tag) + "</b> for one year" + (c.tagRead ? " (" + esc(c.tagRead.toLowerCase()) + ")" : "") + ".</li>" : "") +
      (c.space != null ? "<li>" + esc(c.team) + " cap space next year: <b class=\"mono\">" + fmt(c.space) + "</b> before any new deals." + (c.record ? " Last season: " + c.record[0] + "\u2013" + c.record[1] + "." : "") + "</li>" : "") +
      "<li>On the table: yearly pay, length, the guaranteed share, incentives (not likely to be earned, so they don't count on this year's cap), and the structure: front-loaded, even, or back-loaded with a bigger signing bonus.</li>" +
      "</ul><h4>Comparable deals</h4><div class=\"table-wrap\"><table class=\"ar-comps\"><thead><tr><th>Player</th><th class=\"num\">Signed</th><th class=\"num\">Age</th><th class=\"num\">Prod.</th><th class=\"num\">APY</th><th class=\"num\">In " + D.year + " dollars</th><th class=\"num\">Yrs</th><th class=\"num\">Gtd</th></tr></thead><tbody>" +
      c.comps.map(function (x) {
        return "<tr><td>" + esc(x.player) + ' <span class="small">' + esc(x.team) + "</span></td><td class=\"num\">" + x.year + "</td><td class=\"num\">" + Math.round(x.age) +
          "</td><td class=\"num\">" + x.prod + "</td><td class=\"num\">" + fmt(x.apy) + "</td><td class=\"num\">" + fmt(x.today) + "</td><td class=\"num\">" + (x.years || "\u2013") + "</td><td class=\"num\">" + (x.gtd == null ? "\u2013" : x.gtd + "%") + "</td></tr>";
      }).join("") + "</tbody></table></div>" +
      '<p class="small"><a href="' + c.url + '" target="_blank" rel="noopener">His full free agent page</a> opens in a new tab.</p></section>';
  }

  // ============================================================ the stat sheet
  function poolName() {
    var p = S.c.pos;
    return /^(ED|IDL|DL|DE|DT)$/.test(p) ? "defensive linemen, edge and interior" : /^(LT|LG|C|RG|RT|OL|G|T)$/.test(p) ? "offensive linemen" : S.c.posName.toLowerCase() + "s";
  }
  function sheetLine() {
    var ss = seasons(), x = ss[ss.length - 1];
    if (!x) return "";
    var top = x.s.filter(function (st) { return st[2]; }).sort(function (a, b) { return a[2] / a[3] - b[2] / b[3]; })[0];
    return x.season + ": " + x.g + "/" + x.sg + " games" + (x.prod != null ? ", " + ord(x.prod) + " pct" : "") + (top ? ", " + top[1] + " " + top[0].toLowerCase() : "");
  }
  function seasons() { return (S.c.stats || []).slice().sort(function (a, b) { return a.season - b.season; }); }
  function rankTxt(r, n) { return r && n ? ord(r) + " of " + n : ""; }
  function statsHTML(compact) {
    var ss = seasons(), c = S.c;
    if (!ss.length) return '<p class="small">No box-score history for him in our data.</p>';
    var labels = [];
    ss.forEach(function (x) { x.s.forEach(function (st) { if (labels.indexOf(st[0]) < 0) labels.push(st[0]); }); });
    var head = "<tr><th></th>" + ss.map(function (x) {
      return '<th class="num">' + x.season + (x.team ? " " + esc(x.team) : "") + (x.sg < 17 && x.season === D.season ? '<br><span class="small">so far</span>' : "") + "</th>";
    }).join("") + "</tr>";
    var row = function (lab, f, tip) { return "<tr><th scope=\"row\">" + lab + (tip ? ' <span class="small">' + tip + "</span>" : "") + "</th>" + ss.map(function (x) { return '<td class="num">' + f(x) + "</td>"; }).join("") + "</tr>"; };
    var rk = function (r, n) { return r && n ? '<span class="ar-rk' + (r <= Math.max(3, n * 0.1) ? " top" : r > n * 0.75 ? " low" : "") + '">' + ord(r) + "/" + n + "</span>" : ""; };
    var body =
      row("Games", function (x) { return x.g + '<span class="small">/' + x.sg + "</span>"; }) +
      row("Starts", function (x) { return x.gs; }) +
      (ss.some(function (x) { return x.snap != null; }) ? row("Snap share", function (x) { return x.snap == null ? "\u2013" : x.snap + "%"; }) : "") +
      row("Missed hurt", function (x) { return x.inj ? '<b class="ar-inj">' + x.inj + "</b>" : "0"; }) +
      row("Production", function (x) { return x.prod == null ? "\u2013" : ord(x.prod) + (x.ap ? ' <span class="ar-ap">All-Pro ' + (x.ap === 1 ? "1st" : "2nd") + "</span>" : ""); }, compact ? "" : "pct") +
      labels.map(function (lab) {
        return row(esc(lab), function (x) {
          var st = x.s.filter(function (y) { return y[0] === lab; })[0];
          return st ? st[1] + (compact ? "" : " ") + (compact ? "" : rk(st[2], st[3])) : "\u2013";
        });
      }).join("");
    var pts = statPoints();
    return '<div class="table-wrap"><table class="ar-stats-t' + (compact ? " compact" : "") + '"><thead>' + head + "</thead><tbody>" + body + "</tbody></table></div>" +
      (compact ? "" : '<p class="small">Ranks are among ' + esc(poolName()) + " who played at least half the season. Box-score stats are regular season only.</p>") +
      (pts = pts.filter(function (p) { return !p.bluff; }), pts.length ? '<h4>Talking points</h4><ul class="ar-list ar-points">' + pts.map(function (p) { return '<li class="' + p.side + '"><span class="ar-pt-side">' + (p.side === "player" ? "Helps the player" : "Helps the team") + "</span> " + esc(p.text) + "</li>"; }).join("") + "</ul>" : "");
  }
  // what the numbers say, for each side. Used for the talking points and the evidence cards.
  function statPoints() {
    if (S.points) return S.points;
    var ss = seasons(), c = S.c, F = first(), out = [], pn = poolName().replace(", edge and interior", "");
    var full = ss.filter(function (x) { return x.g >= x.sg / 2; });
    var last = full[full.length - 1], prev = full[full.length - 2];
    if (last) {
      var ranked = last.s.filter(function (st) { return st[2] && st[3] >= 10; });
      var best = ranked.slice().sort(function (a, b) { return a[2] / a[3] - b[2] / b[3]; })[0];
      var worst = ranked.slice().sort(function (a, b) { return b[2] / b[3] - a[2] / a[3]; })[0];
      var nice = function (st) { return st[0].toLowerCase(); };
      if (best && best[2] <= best[3] * 0.25) out.push({ id: "st-best", side: "player", q: best[2] <= Math.max(5, best[3] * 0.1) ? 2 : 1, stat: best,
        text: F + " was " + ord(best[2]) + " of " + best[3] + " " + pn + " in " + nice(best) + " in " + last.season + " (" + best[1] + ")." });
      if (worst && worst !== best && worst[2] > worst[3] * 0.6) out.push({ id: "st-worst", side: "team", q: worst[2] > worst[3] * 0.8 ? 2 : 1, stat: worst,
        text: "He ranked " + ord(worst[2]) + " of " + worst[3] + " " + pn + " in " + nice(worst) + " in " + last.season + " (" + worst[1] + ")." });
      if (best && best[2] <= best[3] * 0.25) out.push({ id: "st-bluff-t", side: "team", q: -1, stat: best, bluff: true,
        text: "His numbers are ordinary for a " + c.posName.toLowerCase() + ".", rebut: ord(best[2]) + " in " + nice(best) + " out of " + best[3] + " is ordinary?" });
      if (worst && worst[2] > worst[3] * 0.6) out.push({ id: "st-bluff-p", side: "player", q: -1, stat: worst, bluff: true,
        text: "He's one of the best " + pn + " in the league at " + nice(worst) + ".", rebut: "He was " + ord(worst[2]) + " of " + worst[3] + " in " + nice(worst) + ". We have the same stat sheet." });
    }
    var ironman = ss.length >= 2 && ss.slice(-2).every(function (x) { return x.g >= x.sg - 1; });
    if (ironman) out.push({ id: "st-iron", side: "player", q: 1, text: F + " has played " + ss.slice(-2).map(function (x) { return x.g + " of " + x.sg; }).join(" and ") + " games the last two seasons. You can count on him." });
    var hurt = ss.filter(function (x) { return x.inj >= 3; });
    if (hurt.length) {
      var h = hurt[hurt.length - 1];
      out.push({ id: "st-hurt", side: "team", q: hurt.length >= 2 || h.inj >= 6 ? 2 : 1, text: "He missed " + h.inj + " games hurt in " + h.season + (hurt.length >= 2 ? ", and " + hurt[hurt.length - 2].inj + " in " + hurt[hurt.length - 2].season : "") + ". We have to protect ourselves on guarantees." });
    }
    if (last && prev && last.prod != null && prev.prod != null) {
      if (last.prod >= prev.prod + 8) out.push({ id: "st-up", side: "player", q: 1, text: "His production went from the " + ord(prev.prod) + " percentile in " + prev.season + " to the " + ord(last.prod) + " in " + last.season + ". He's trending up." });
      if (last.prod <= prev.prod - 8) out.push({ id: "st-down", side: "team", q: 2, text: "His production fell from the " + ord(prev.prod) + " percentile in " + prev.season + " to the " + ord(last.prod) + " in " + last.season + "." });
    }
    var ap = ss.filter(function (x) { return x.ap; });
    if (ap.length) out.push({ id: "st-ap", side: "player", q: 2, text: F + " was a " + (ap[ap.length - 1].ap === 1 ? "first" : "second") + "-team All-Pro in " + ap[ap.length - 1].season + "." });
    var snapLast = last && last.snap, snapPrev = prev && prev.snap;
    if (snapLast != null && snapPrev != null && snapLast <= snapPrev - 15) out.push({ id: "st-snap", side: "team", q: 1, text: "His snap share dropped from " + snapPrev + "% to " + snapLast + "%. The coaches are already playing him less." });
    S.points = out;
    return out;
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
      h += "<li><b>Your walk-away:</b> the " + esc(S.out.team) + " have offered <span class=\"mono\">" + fmt(S.out.apy) + "</span> a year for " + yrs(S.out.y) + ", " + S.out.g + "% guaranteed. Any deal worth less to him than that one is a no (0 points). The line moves with the terms: a deal closer to what he wants can pay a bit less per year and still beat it. The terms panel shows your walk-away for whatever terms you set.</li>";
      h += "<li><b>What he cares about most:</b> " + PERSONA[S.persona][0].toLowerCase() + ". " + PERSONA[S.persona][1] + "</li>";
      h += "<li><b>Incentives and structure:</b> he's confident, and counts a dollar of incentives as worth about " + Math.round(S.P.ip * 100) + " cents of salary. He likes cash early: front-loaded is worth a little to him, back-loaded costs him a little.</li>";
      if (S.secretP === "stay") h += "<li><b>Keep this to yourself:</b> he told you privately he'd rather stay in " + esc(c.city || c.team) + " and would take a little less to do it. If the team finds out, your leverage goes.</li>";
      if (S.secretP === "health") h += "<li><b>Medical:</b> he had a minor ankle procedure in January. He's fully cleared and the report is clean. You don't have to volunteer it, but you can't lie about it if asked directly.</li>";
    } else {
      h += "<li><b>Your goal:</b> <span class=\"mono\">" + fmt(S.Tt) + "</span> a year. That's 100 points.</li>";
      h += "<li><b>Your walk-away:</b> the owner set a limit on what the deal can cost: the same as <span class=\"mono\">" + fmt(S.Wt) + "</span> a year at " + yrs(S.T.py) + ", 45% guaranteed, no incentives, even structure. Change the terms and the limit moves: a shorter deal or less guaranteed lets you pay more per year; longer or more guaranteed means less. The terms panel shows your limit for whatever terms you set.</li>";
      h += "<li><b>What you care about most:</b> length. At his age you want " + yrs(S.T.py) + "; every year past that is a real risk. Guarantees cost you less than most teams think.</li>";
      h += "<li><b>Incentives:</b> your analysts think he's unlikely to hit them. A dollar of incentives costs you about " + Math.round(S.T.ip * 100) + " cents.</li>";
      h += "<li><b>Your cap:</b> " + (S.T.tight ? "tight this year. Back-loading the money (bigger signing bonus, void years) saves you a lot now; front-loading hurts." : "healthy this year and tighter later. Front-loading suits you a little; back-loading pushes cost into years you're worried about.") + "</li>";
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
      '<div class="ar-brief"><p class="kicker">' + (S.random ? "Your assigned client" : "Your case") + " \u00b7 " + S.L.name + " \u00b7 " + randName(S.k) + " randomness</p>" +
      "<h2>" + esc(c.player) + " <span class=\"small\">" + esc(c.pos) + ", " + esc(c.team) + "</span></h2>" +
      "<p>You are <b>" + me + "</b>. Across the table: <b>" + esc(OPP[them()][S.level - 1]) + "</b>. Their style is hidden; read it from how they talk. You have " + ROUNDS + " rounds, and news may break while you talk.</p></div>" +
      '<div class="ar-packet-grid">' + sharedHTML() +
      '<section class="ar-private ' + S.side + '"><h3>Your private facts <span class="ar-conf">Confidential</span></h3>' + privateHTML(S.side) + "</section></div>" +
      '<section class="ar-sheet"><h3>Stat sheet <span class="small">shared: both sides have it</span></h3>' + statsHTML(false) + "</section>" +
      '<section class="ar-how"><h3>How it works</h3><ol>' +
      "<li><b>Each round, pick one move.</b> You'll see a spread of real tactics: evidence, questions, labels, several equal offers at once, incentives, cap structure, pressure, closing moves. None of them always works. What works depends on timing, on what you know, and on who's across the table, and a move you repeat wears out.</li>" +
      "<li><b>Drag your terms to make an offer.</b> Pay, length, guarantees, incentives and structure. The meter shows what the deal is worth to your side, and your walk-away for those exact terms.</li>" +
      "<li><b>Then the reveal.</b> Their private facts, their style, the most they'd ever have given, and a score out of 100 with a note on every move.</li></ol>" +
      '<label class="ar-coach-opt"><input type="checkbox" id="ar-coach"' + (S.coach ? " checked" : "") + "> Coach notes after each move</label></section>" +
      '<div class="ar-go"><button type="button" class="ar-btn primary big" id="ar-go">Start the negotiation</button> <button type="button" class="ar-btn" id="ar-back">Pick another case</button></div>';
    root.appendChild(w);
    w.querySelector("#ar-coach").addEventListener("change", function (e) { S.coach = e.target.checked; });
    w.querySelector("#ar-go").addEventListener("click", tableScreen);
    w.querySelector("#ar-back").addEventListener("click", setup);
    root.scrollIntoView({ behavior: still() ? "auto" : "smooth", block: "start" });
  }

  // ============================================================ the table
  var V = {};
  function tableScreen() {
    var c = S.c;
    root.innerHTML = "";
    var w = el("div", "ar-table " + S.side);
    w.innerHTML =
      '<div class="ar-bar"><div><b>' + esc(c.player) + '</b> <span class="small">' + esc(c.pos) + ", " + esc(c.team) + " \u00b7 " + S.L.name + "</span></div>" +
      '<div class="ar-clock" aria-live="polite"></div>' +
      '<div class="ar-seg" role="tablist"><button type="button" role="tab" aria-selected="true" data-v="talk">Table</button><button type="button" role="tab" aria-selected="false" data-v="packet">Packet</button><button type="button" role="tab" aria-selected="false" data-v="stats">Stats</button><button type="button" role="tab" aria-selected="false" data-v="notes">Notes</button><button type="button" role="tab" aria-selected="false" data-v="book">Playbook</button></div></div>' +
      '<div class="ar-cols"><div class="ar-left">' +
      '<div class="ar-view" data-v="talk"><div class="ar-log" aria-live="polite"></div><div class="ar-turn"><div class="ar-say-row"><h3 class="ar-say-h">Your move</h3><label class="ar-coach-opt small"><input type="checkbox" id="ar-coach2"' + (S.coach ? " checked" : "") + "> Coach notes</label></div><div class=\"ar-cards\"></div></div></div>" +
      '<div class="ar-view" data-v="packet" hidden>' + sharedHTML() + '<section class="ar-private ' + S.side + '"><h3>Your private facts <span class="ar-conf">Confidential</span></h3>' + privateHTML(S.side) + "</section></div>" +
      '<div class="ar-view" data-v="stats" hidden><section class="ar-sheet">' + statsHTML(false) + "</section></div>" +
      '<div class="ar-view" data-v="notes" hidden><div class="ar-notes"></div></div>' +
      '<div class="ar-view" data-v="book" hidden><section class="ar-how">' + playbookHTML() + "</section></div>" +
      '</div><aside class="ar-right"><details class="ar-sheet-box"><summary>Stat sheet <span class="small">' + esc(sheetLine()) + '</span></summary>' + statsHTML(true) +
      '<button type="button" class="ar-link small" id="ar-allstats">Ranks and talking points</button></details><div class="ar-terms"></div></aside></div>';
    root.appendChild(w);
    V.w = w; V.log = w.querySelector(".ar-log"); V.cards = w.querySelector(".ar-cards"); V.terms = w.querySelector(".ar-terms");
    V.clock = w.querySelector(".ar-clock"); V.notes = w.querySelector(".ar-notes");
    w.querySelector("#ar-coach2").addEventListener("change", function (e) { S.coach = e.target.checked; });
    w.querySelectorAll(".ar-seg button").forEach(function (b) {
      b.addEventListener("click", function () {
        var v = b.getAttribute("data-v");
        w.querySelectorAll(".ar-seg button").forEach(function (x) { x.setAttribute("aria-selected", x === b); });
        w.querySelectorAll(".ar-view").forEach(function (x) { x.hidden = x.getAttribute("data-v") !== v; });
      });
    });
    termsPanel();
    w.querySelector("#ar-allstats").addEventListener("click", function () { w.querySelector('.ar-seg button[data-v="stats"]').click(); w.querySelector(".ar-bar").scrollIntoView({ block: "start" }); });
    var mq = matchMedia("(max-width: 860px)");
    function place() {
      var aside = w.querySelector(".ar-right"), talk = w.querySelector('.ar-view[data-v="talk"]');
      if (mq.matches) { talk.insertBefore(aside, talk.querySelector(".ar-turn")); V.terms.classList.add("fold"); }
      else { w.querySelector(".ar-cols").appendChild(aside); V.terms.classList.remove("fold", "open"); }
    }
    place();
    if (mq.addEventListener) mq.addEventListener("change", place);
    V.terms.querySelector("h3").addEventListener("click", function () { if (V.terms.classList.contains("fold")) V.terms.classList.toggle("open"); });
    say("them", esc(opener()));
    askNext();
    clock(); drawNotes(); drawCards();
  }
  function opener() {
    var F = first(), lv = S.level - 1;
    var O = {
      team: {
        analyst: ["Thanks for coming in. We've run the numbers on " + F + " and we'd like to hear yours.", "We value " + F + ". We also value the comps. Walk me through your view.", "I'll be straight: we'll pay what the data says. What do you have?"],
        rapport: ["Great to see you. Everyone here loves " + F + ". Let's find something that works for both of us.", "Good to see you again. We want " + F + " here long term. Tell me what he needs.", "I respect how you work. Let's do this the right way. Where's his head at?"],
        competitor: ["We know what " + F + " means to this team. We also know who else is out there. Go ahead.", "Let's not dance. What's your number?", "Every year agents come in here with a big number. Let's hear yours."],
        closer: ["No rush on our side. Let's hear where you are.", "We've got time before free agency. Where are you starting?", "We're in no hurry. Make your pitch."]
      },
      player: {
        analyst: ["Hi! I brought the comps. " + F + "'s numbers speak for themselves.", "We've done the work on the market. " + F + " has earned a real deal.", "I've got every comparable deal from the last four years. Shall we go through them?"],
        rapport: ["Hi! " + F + " really wants this to work. What are you thinking?", "We're here to get a deal done that " + F + " feels good about.", F + " trusts me to get this right, and I'd like to get it right with you."],
        competitor: ["Let's be clear: " + F + " is the best player available at his position.", "Every team with cap space has called about " + F + ". Let's see if you're serious.", "Let's not waste each other's time. Every team with cap space knows what " + F + " is worth."],
        closer: ["We're happy to take our time. Free agency isn't far off.", "No pressure from our side. Let's see where you start.", "We can wait. Let's hear it."]
      }
    };
    return O[them()][S.style][lv];
  }

  function say(who, text, offer, tag) {
    var m = { who: who, text: text, offer: offer || null, tag: tag || null, round: S.round };
    S.log.push(m);
    var b = el("div", "ar-msg " + who + (tag ? " " + tag : ""));
    var head = who === "you" ? "You" : who === "them" ? esc(oppName()) : who === "news" ? "News" : who === "coach" ? "Coach" : "";
    var offs = offer ? (offer.length ? offer : [offer]) : [];
    b.innerHTML = (head ? '<span class="ar-who">' + head + "</span>" : "") + "<p>" + text + "</p>" +
      offs.map(function (o, i) {
        return '<div class="ar-offer-chip"><span>' + (who === "you" ? (offs.length > 1 ? "Option " + "ABC"[i] : "Your offer") : "Their offer") + '</span><b class="mono">' + fmt(o.apy) + "</b> \u00b7 " + yrs(o.y) + " \u00b7 " + o.g + "% gtd" +
          (o.inc ? " \u00b7 +" + fmt(o.inc) + " incentives" : "") + (o.shape && o.shape !== "flat" ? " \u00b7 " + SHAPES[o.shape].toLowerCase() : "") + "</div>";
      }).join("");
    V.log.appendChild(b);
    if (!still()) b.classList.add("in");
    b.scrollIntoView({ behavior: still() ? "auto" : "smooth", block: "nearest" });
  }
  function clock() {
    var left = ROUNDS - S.round + 1;
    V.clock.innerHTML = "Round <b>" + Math.min(S.round, ROUNDS) + "</b> of " + ROUNDS + '<span class="ar-ticks">' +
      Array.apply(null, Array(ROUNDS)).map(function (_, i) { return '<i class="' + (i < S.round - 1 ? "used" : i === S.round - 1 ? "now" : "") + '"></i>'; }).join("") + "</span>" +
      (left <= 2 && left > 0 && !S.done ? ' <span class="ar-late">' + (left === 1 ? "last round" : "two rounds left") + "</span>" : "");
  }

  // ------------------------------------------------------------ terms panel
  function termsPanel() {
    var c = S.c;
    var lo = r1(Math.min(c.stay[0], c.open[0], S.Tt) * 0.7), hi = r1(Math.max(c.stay[2], c.open[2], S.Tp, S.Wt) * 1.25);
    S.range = [lo, hi];
    var step = hi > 20 ? 0.1 : 0.05, incMax = Math.max(r1(0.25 * S.M), 0.1), incStep = incMax > 5 ? 0.1 : 0.05;
    S.incMax = incMax;
    V.terms.innerHTML =
      '<h3>Your terms <span class="ar-sum mono" id="ar-sum"></span></h3><p class="small ar-terms-hint">Drag to set an offer. It goes out with your next move.</p>' +
      '<div class="ar-apy"><span class="ar-k">Per year</span><b class="mono" id="ar-apy-v"></b></div>' +
      '<input type="range" class="drag-range ar-range" id="ar-apy" min="' + lo + '" max="' + hi + '" step="' + step + '" aria-label="Yearly pay">' +
      '<div class="ar-scale" id="ar-scale"></div>' +
      '<div class="ar-row"><span class="ar-k">Length</span><div class="ar-years" role="radiogroup" aria-label="Length">' +
      [1, 2, 3, 4, 5, 6].map(function (n) { return '<button type="button" role="radio" data-y="' + n + '">' + n + "</button>"; }).join("") + "</div></div>" +
      '<div class="ar-row"><span class="ar-k">Guaranteed</span><b class="mono" id="ar-g-v"></b></div>' +
      '<input type="range" class="drag-range ar-range" id="ar-g" min="0" max="100" step="5" aria-label="Guaranteed share">' +
      '<div class="ar-row"><span class="ar-k">Incentives a year</span><b class="mono" id="ar-i-v"></b></div>' +
      '<input type="range" class="drag-range ar-range" id="ar-i" min="0" max="' + incMax + '" step="' + incStep + '" aria-label="Incentives per year">' +
      '<div class="ar-row"><span class="ar-k">Structure</span><div class="ar-years ar-shape" role="radiogroup" aria-label="Structure">' +
      ["front", "flat", "back"].map(function (k) { return '<button type="button" role="radio" data-s="' + k + '">' + { front: "Front", flat: "Even", back: "Back" }[k] + "</button>"; }).join("") + "</div></div>" +
      '<p class="ar-total small" id="ar-total"></p>' +
      '<div class="ar-meter"><div class="ar-meter-h"><span>Worth to your side</span><b id="ar-pts"></b></div><div class="ar-meter-bar"><i id="ar-fill"></i></div><p class="small" id="ar-pts-note"></p></div>' +
      '<label class="ar-attach"><input type="checkbox" id="ar-attach"> Send these terms with my next move</label>' +
      '<div class="ar-their" id="ar-their"></div>' +
      '<div class="ar-end-btns"><button type="button" class="ar-btn" id="ar-accept" disabled>Accept their offer</button><button type="button" class="ar-btn ghost" id="ar-walk">Walk away</button></div>';
    var a = V.terms.querySelector("#ar-apy"), g = V.terms.querySelector("#ar-g"), inc = V.terms.querySelector("#ar-i");
    V.setInputs = function () { a.value = S.terms.apy; g.value = S.terms.g; inc.value = S.terms.inc; };
    V.setInputs();
    a.addEventListener("input", function () { S.terms.apy = +a.value; touch(); drawTerms(); });
    g.addEventListener("input", function () { S.terms.g = +g.value; touch(); drawTerms(); });
    inc.addEventListener("input", function () { S.terms.inc = +inc.value; touch(); drawTerms(); });
    V.terms.querySelectorAll(".ar-years button[data-y]").forEach(function (b) { b.addEventListener("click", function () { S.terms.y = +b.getAttribute("data-y"); touch(); drawTerms(); }); });
    V.terms.querySelectorAll(".ar-shape button").forEach(function (b) { b.addEventListener("click", function () { S.terms.shape = b.getAttribute("data-s"); touch(); drawTerms(); }); });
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
  function withLine() {
    var txt = S.touched ? "+ your offer: " + fmt(S.terms.apy) + ", " + S.terms.y + " yr, " + S.terms.g + "%" + (S.terms.inc ? ", +" + fmt(S.terms.inc) + " inc." : "") + (uMe(S.terms) < 0 ? " (below your walk-away!)" : "") : "";
    V.cards.querySelectorAll(".ar-card").forEach(function (b) {
      if (b.hasAttribute("data-own")) return;  // moves that build their own terms
      var w = b.querySelector(".ar-with");
      if (!w) { w = el("span", "ar-with"); b.appendChild(w); }
      w.textContent = txt; w.hidden = !txt;
    });
  }
  function pos(v) { return clamp((v - S.range[0]) / (S.range[1] - S.range[0]) * 100, 0, 100); }
  function drawTerms() {
    var t = S.terms, c = S.c;
    V.terms.querySelector("#ar-apy-v").textContent = fmt(t.apy);
    V.terms.querySelector("#ar-g-v").textContent = t.g + "%";
    V.terms.querySelector("#ar-i-v").textContent = t.inc ? fmt(t.inc) : "none";
    var u = uMe(t), p = pts(u);
    V.terms.querySelector("#ar-sum").textContent = fmt(t.apy) + " \u00b7 " + t.y + " yr \u00b7 " + t.g + "% \u00b7 " + (p < 0 ? "below walk-away" : p + " pts");
    var a = V.terms.querySelector("#ar-apy"), g = V.terms.querySelector("#ar-g"), inc = V.terms.querySelector("#ar-i");
    a.style.setProperty("--fill", pos(t.apy).toFixed(2) + "%");
    g.style.setProperty("--fill", t.g + "%");
    inc.style.setProperty("--fill", (t.inc / S.incMax * 100).toFixed(1) + "%");
    V.terms.querySelectorAll(".ar-years button[data-y]").forEach(function (b) { b.setAttribute("aria-checked", +b.getAttribute("data-y") === t.y); });
    V.terms.querySelectorAll(".ar-shape button").forEach(function (b) { b.setAttribute("aria-checked", b.getAttribute("data-s") === t.shape); });
    V.terms.querySelector("#ar-total").innerHTML = "<b class=\"mono\">" + fmt(t.apy * t.y) + "</b> over " + yrs(t.y) + ", <b class=\"mono\">" + fmt(t.apy * t.y * t.g / 100) + "</b> guaranteed" + (t.inc ? ", up to <b class=\"mono\">" + fmt(t.inc * t.y) + "</b> more in incentives" : "");
    var th = S.theirs[S.theirs.length - 1], mi = S.mine[S.mine.length - 1];
    var walk = myWalk(t);
    V.terms.querySelector("#ar-scale").innerHTML =
      '<div class="ar-band" style="left:' + pos(c.stay[0]) + "%;width:" + (pos(c.stay[2]) - pos(c.stay[0])) + '%" title="Fair re-signing range"></div>' +
      '<i class="ar-walk" style="left:' + pos(walk) + '%"><span>your walk-away</span></i>' +
      (th ? '<i class="ar-mk them" style="left:' + pos(th.apy) + '%"><span>them ' + fmt(th.apy) + "</span></i>" : "") +
      (mi ? '<i class="ar-mk you" style="left:' + pos(mi.apy) + '%"><span>you</span></i>' : "");
    var fill = V.terms.querySelector("#ar-fill");
    fill.style.width = clamp(p, 0, 100) + "%";
    fill.className = p < 0 ? "neg" : "";
    V.terms.querySelector("#ar-pts").textContent = p < 0 ? "Below your walk-away" : p + " points";
    V.terms.querySelector("#ar-pts-note").innerHTML = "Your walk-away for these exact terms: <b class=\"mono\">" + fmt(walk) + "</b> a year" +
      (S.side === "player" ? ". Less than that and he's better off with the other offer." : ". More than that breaks the owner's limit.") +
      (p > 100 ? " These terms are past your goal; they'll need convincing." : "");
    var their = V.terms.querySelector("#ar-their");
    if (th) {
      var up = pts(uMe(th));
      their.innerHTML = '<span class="ar-k">On the table from them</span><b class="mono">' + fmt(th.apy) + "</b> \u00b7 " + yrs(th.y) + " \u00b7 " + th.g + "% gtd" + (th.inc ? " \u00b7 +" + fmt(th.inc) + " inc." : "") + (th.shape !== "flat" ? " \u00b7 " + SHAPES[th.shape].toLowerCase() : "") +
        '<span class="small"> = ' + (up < 0 ? "below your walk-away" : up + " points to you") + '</span> <button type="button" class="ar-link" id="ar-copy">Start from theirs</button>';
      their.querySelector("#ar-copy").addEventListener("click", function () { S.terms = { apy: th.apy, y: th.y, g: th.g, inc: th.inc || 0, shape: th.shape || "flat" }; V.setInputs(); touch(); drawTerms(); });
    } else their.innerHTML = '<span class="small">No offer from them yet.</span>';
    V.terms.querySelector("#ar-accept").disabled = !th || !!S.done;
  }
  function setTerms(t) { S.terms = { apy: r1(t.apy), y: t.y, g: t.g, inc: r1(t.inc || 0), shape: t.shape || "flat" }; V.setInputs(); drawTerms(); }

  // ============================================================ events
  function eventPool() {
    var c = S.c, M = c.stay[1], p = c.posName.toLowerCase();
    var player = S.side === "player";
    return [
      { id: "up", text: "A starting " + p + " on another team just signed for about " + fmt(r1(M * 1.12)) + " a year. The market is moving up.",
        fx: function () { S.out.apy = r1(S.out.apy * 1.05); S.wpEff = S.out.apy + adjP(S.out); S.Wt = r1(S.Wt + 0.04 * S.M); },
        note: player ? "Good for you: his outside offer just went up, and the team knows the market moved." : "Bad for you: his outside options just improved. Your owner gave you a little more room." },
      { id: "down", text: "A starting " + p + " on another team just signed for only about " + fmt(r1(M * 0.86)) + " a year.",
        fx: function () { S.out.apy = r1(S.out.apy * 0.96); S.wpEff = S.out.apy + adjP(S.out); S.Wt = r1(S.Wt - 0.03 * S.M); },
        note: player ? "That comp hurts you. Expect them to quote it." : "That comp helps you. Use it." },
      { id: "leak", text: "A reporter posts that talks between the " + c.team + " and " + c.player + "'s camp have \"stalled.\"",
        fx: function () { if (S.style === "rapport" && S.rapport < 2) S.patience -= 1; if (S.style === "closer") S.pressure += 0.05; },
        note: "Leaks change the mood. A relationship builder takes it personally unless you've built trust; a deadline closer feels the heat." },
      player
        ? { id: "owner", text: "The team's owner told reporters he expects \"to keep our core together.\"", fx: function () { S.Wt = r1(S.Wt + 0.05 * S.M); S.pressure += 0.03; }, note: "Public pressure on the team. They may have more room than they're showing." }
        : { id: "owner", text: "Text from your owner: \"Get it done. I'll go a little higher if I have to.\"", fx: function () { S.Wt = r1(S.Wt + 0.05 * S.M); }, note: "Your limit just went up about " + fmt(0.05 * M) + " a year. They don't know that." },
      player
        ? { id: "expire", text: "Call from the " + S.out.team + ": their offer is off the table if it isn't signed by the end of round 7.", fx: function () { S.expireAt = 7; }, note: "An exploding offer. If talks run past round 7, your walk-away drops." }
        : { id: "expire", text: "The " + S.out.team + " are reported to have put a deadline on their offer to " + c.player + ".", fx: function () { S.expireAt = 7; }, note: "If that's true, his agent gets more eager after round 7. It might also be a plant." }
    ];
  }
  function fireEvents() {
    S.eventPlan.forEach(function (p) {
      if (p.round === S.round && !p.done) {
        p.done = true; p.ev.fx(); S.events.push(p.ev);
        say("news", esc(p.ev.text), null, "news");
        if (S.coach) say("coach", esc(p.ev.note), null, "coach");
      }
    });
    if (S.expireAt && S.round === S.expireAt + 1 && !S.expired) {
      S.expired = true;
      S.out.apy = r1(S.out.apy * 0.85); S.wpEff = S.out.apy + adjP(S.out);
      if (S.side === "player") say("news", esc("The " + S.out.team + "' offer has expired. His fallback now is a smaller deal later in free agency."), null, "news");
      else S.pressure += 0.08;
    }
  }

  // ============================================================ the moves
  function argCards() {
    var c = S.c, me = S.side, out = [], F = first();
    var M = c.stay[1], w0 = c.war[0], w1 = c.war[1];
    var near = c.comps.filter(function (x) { return Math.abs(x.prod - c.prod) <= 12; });
    var hiC = c.comps.slice().sort(function (a, b) { return b.today - a.today; })[0];
    var loC = (near.length ? near : c.comps).slice().sort(function (a, b) { return a.today - b.today; })[0];
    var star = c.comps.filter(function (x) { return x.prod >= c.prod + 15; }).sort(function (a, b) { return b.today - a.today; })[0];
    var A = function (id, q, text, why, rebut) { out.push({ id: id, t: "evidence", q0: q, text: text, why: why, rebut: rebut }); };
    if (me === "player") {
      if (c.prod >= 70) A("prod", 2, F + " is in the " + ord(c.prod) + " percentile at his position over two seasons. That's starter money, not a discount.", "Production is the first thing comps are matched on, and his is high.");
      else if (c.prod >= 58) A("prod", 1, F + "'s production is in the " + ord(c.prod) + " percentile. He's a solid starter and should be paid like one.", "True, but a middling number doesn't move a team much.");
      else A("prod", -1, F + " is one of the better players at his position in the league.", "The packet says he's in the " + ord(c.prod) + " percentile. Claims the facts don't back cost you credibility.", "He's in the " + ord(c.prod) + " percentile. That's not \"one of the better players.\"");
      var good = near.filter(function (x) { return x.today >= M; }).sort(function (a, b) { return b.today - a.today; })[0];
      if (good) A("comp", 2, good.player + " signed for " + fmt(good.today) + " in " + D.year + " dollars at " + Math.round(good.age) + " with " + ord(good.prod) + " percentile production. That's our comp.", "A close comp priced above the middle is the best evidence you have.");
      else if (hiC) A("comp", 1, hiC.player + "'s deal is worth " + fmt(hiC.today) + " in " + D.year + " dollars.", "A real comp, but not a close match on production, so it carries less weight.");
      if (star && star !== good) A("star", -1, "He should be paid like " + star.player + ": " + fmt(star.today) + " a year in next year's dollars.", star.player + " had " + ord(star.prod) + " percentile production against his " + ord(c.prod) + ". A comp that isn't comparable invites an easy rebuttal.", star.player + " was in the " + ord(star.prod) + " percentile. " + F + " is in the " + ord(c.prod) + ". Not the same player.");
      if (c.open[1] > M * 1.04) A("market", 2, "On the open market he'd get about " + fmt(c.open[1]) + ". You're bidding against 31 teams if he gets there.", "The open-market price is above the re-sign price, so the threat of free agency is real leverage.");
      else A("market", 0, "Other teams would love to have him.", "Vague. The open-market price isn't much above the re-sign price, so it adds little pressure.");
      if (c.tag) {
        if (c.tag >= c.stay[1]) A("tag", 2, "Tagging him costs " + fmt(c.tag) + " for one year with no long-term control. A long deal is the better use of your money.", "The tag costs more than the fair re-sign price, so the team's fallback is expensive.");
        else A("tag", -1, "Don't even think about tagging him.", "The tag for him is only " + fmt(c.tag) + ", below the fair re-sign middle. Bringing it up reminds them of a cheap option.", "At " + fmt(c.tag) + "? Honestly, the tag looks pretty good to us.");
      }
      if (w0 != null && w1 != null) {
        if (w1 > w0 + 0.1) A("war", 2, "His WAR went from " + w0.toFixed(1) + " to " + w1.toFixed(1) + ". He's getting better, and you'd be paying for that.", "Rising WAR supports a higher price.");
        else if (w1 < w0 - 0.1) A("war", -1, "He's been as valuable as ever these last two years.", "His WAR fell from " + w0.toFixed(1) + " to " + w1.toFixed(1) + ". The other side has the same packet.", "His WAR dropped from " + w0.toFixed(1) + " to " + w1.toFixed(1) + ". We read the same numbers you do.");
      }
      if (c.age <= 27) A("age", 2, "He's " + Math.round(c.age) + ". You'd be paying for his prime years, not his decline.", "Age is a strong point for a young player.");
      else if (c.age >= 30) A("age", -1, "Age is just a number. He's in his prime.", "At " + c.age.toFixed(0) + ", age is the team's argument, not yours.", "He'll be " + c.age.toFixed(0) + ". The aging curve at his position isn't kind, and you know it.");
      if (c.space != null && c.space > 25) A("space", 1, "You have " + fmt(c.space) + " in cap space next year. This fits.", "True and relevant, though teams rarely like being told how to spend.");
      A("fluff", 0, "He's a leader in the locker room and the fans love him.", "Nice, but nothing in it changes a price.");
    } else {
      if (c.prod < 62) A("prod", 2, F + " is in the " + ord(c.prod) + " percentile at his position. That's a middle-of-the-market price.", "His production is middling: the strongest fact on your side.");
      else if (c.prod >= 82) A("prod", -1, "His production doesn't justify top money.", "He's in the " + ord(c.prod) + " percentile. Arguing against the obvious costs credibility.", "He's in the " + ord(c.prod) + " percentile. Which part doesn't justify it?");
      else A("prod", 1, "His production is good, not elite: " + ord(c.prod) + " percentile.", "Fair, but it's a soft argument.");
      if (loC) A("comp", loC.today <= c.stay[1] && Math.abs(loC.prod - c.prod) <= 12 ? 2 : 1, loC.player + " signed for " + fmt(loC.today) + " in " + D.year + " dollars with " + ord(loC.prod) + " percentile production.", loC.today <= c.stay[1] ? "A close comp priced at or below the middle." : "A real comp, but not a great one for your side.");
      if (c.age >= 29) A("age", 2, "He'll be " + c.age.toFixed(0) + " next season. Players at his position usually decline from here.", "Age is the team's best argument for an older player.");
      else if (c.age <= 26 && c.prod >= 70) A("age", -1, "He's young and still unproven.", "He's " + Math.round(c.age) + " with " + ord(c.prod) + " percentile production. That's proven.", "Unproven? Look at his production.");
      if (w0 != null && w1 != null) {
        if (w1 < w0 - 0.1) A("war", 2, "His WAR dropped from " + w0.toFixed(1) + " to " + w1.toFixed(1) + ". We have to price that in.", "A falling WAR supports a lower price.");
        else if (w1 > w0 + 0.1) A("war", -1, "His value has slipped this year.", "His WAR rose from " + w0.toFixed(1) + " to " + w1.toFixed(1) + ".", "Slipped? His WAR went from " + w0.toFixed(1) + " to " + w1.toFixed(1) + ".");
      }
      if (c.open[1] >= c.stay[1]) A("resign", 2, "Re-signings run below open-market prices. The fair re-signing middle is " + fmt(c.stay[1]) + ".", "Re-sign prices are the right yardstick for this table, and they help you.");
      if (c.tag) {
        if (c.tag <= c.stay[2]) A("tag", 2, "We can tag him at " + fmt(c.tag) + " and revisit next year.", "The tag is within the fair range, so it's a credible fallback.");
        else A("tag", -1, "We could always tag him.", "The tag costs " + fmt(c.tag) + ", more than his fair range. The threat isn't credible.", "At " + fmt(c.tag) + "? Go ahead. That's more than we're asking.");
      }
      if (S.alt) A("alt", 1, S.alt.player + " is on the market this spring and should cost about " + fmt(S.alt.open) + ".", "A real alternative is leverage, and it's public.");
      if (c.space != null && c.space < 15) A("space", 1, "We have " + fmt(c.space) + " in cap space next year, and a roster to fill.", "True, and the agent can check it.");
      else if (c.space != null && c.space > 35) A("space", -1, "Our cap is tight next year.", "The packet shows " + fmt(c.space) + " in space. The agent has the same packet.", "You have " + fmt(c.space) + " in cap space. Tight is not the word.");
      A("fluff", 0, "We're building something special here, and we want him to be a part of it.", "Nice, but nothing in it changes a price.");
    }
    statPoints().forEach(function (p) {
      if (p.side !== me) return;
      var why = p.bluff ? "The stat sheet says otherwise, and they have it too. A claim the numbers contradict costs you credibility."
        : p.q === 2 ? "A specific, ranked number from the stat sheet is hard to argue with." : "A real number, but not a decisive one.";
      out.push({ id: p.id, t: "evidence", q0: p.q, text: p.text, why: why, rebut: p.rebut || "", stat: true });
    });
    return out.filter(function (x) { return !S.usedCards[x.id]; });
  }

  var PROBES = {
    player: [
      { id: "p-pri", text: "What's driving this on your side: the yearly number, the length, the guarantees, or the cap hit?", learn: "pri" },
      { id: "p-plan", text: "If we can't get there, what's your plan at the position?", learn: "plan" },
      { id: "p-budget", text: "What's the most you're authorized to spend?", learn: "budget" },
      { id: "p-time", text: "Is anything pushing you to get this done now?", learn: "secret" },
      { id: "p-sell", text: "What would you need to be able to sell this deal to your owner?", learn: "style" },
      { id: "p-cap", text: "How does this year's cap look compared with next year's?", learn: "cap" }
    ],
    team: [
      { id: "t-pri", text: "What matters most to him: the yearly number, the guarantees, or the length?", learn: "pri" },
      { id: "t-offer", text: "Has another team made an offer?", learn: "plan" },
      { id: "t-where", text: "Where does he want to play long term?", learn: "secret" },
      { id: "t-med", text: "Anything on the medical side we should know before we sign?", learn: "medical" },
      { id: "t-sell", text: "What would he need to hear to feel good about signing here?", learn: "style" },
      { id: "t-inc", text: "How confident is he that he'll keep producing at this level?", learn: "inc" }
    ]
  };

  function theirQuestions() {
    var F = first(), qs = [];
    if (S.side === "player") {
      qs.push({ id: "q-offers", q: "Does " + F + " have other offers?", a: [
        { text: "Other teams have called, and we're taking those talks seriously.", q: 2, why: "Honest and guarded: it signals an alternative without giving away the number." },
        { text: "Yes. The " + S.out.team + " are at " + fmt(S.out.apy) + " a year.", q: 0, reveal: "walk", why: "That's your walk-away. Now they know the least you'll take, and they'll offer just above it." },
        { text: "We have an offer well north of " + fmt(r1(S.out.apy * 1.3)) + ".", q: -1, lie: true, why: "Not true. Inventing an offer is a misrepresentation of a material fact, not puffery, and a good negotiator will test it." },
        { text: "Honestly, he'd rather be here.", q: -1, reveal: "weak", why: S.secretP === "stay" ? "That was your secret. It tells them he won't leave over a few dollars." : "It tells them you won't walk. Even when it's true, it costs you leverage." }
      ] });
      qs.push({ id: "q-number", q: "What number gets this done?", a: [
        { text: "The comps point well above the middle of the range. Put a serious number down and we'll talk.", q: 1, why: "It pushes them to move first without naming a number." },
        { text: "Anything over " + fmt(S.out.apy) + " and we're close.", q: 0, reveal: "walk", why: "You just told them your walk-away." },
        { text: "Look at the deals for players like him. We'll get you terms that reflect them.", q: 2, why: "Points them to the evidence and keeps your number private. Pair it with an offer." },
        { text: "He won't sign for less than " + fmt(S.Tp) + ".", q: 1, puff: true, why: "Puffery: overstating what he'll take is generally not a statement of fact. Allowed, but a hard-liner will test it." }
      ] });
      if (S.secretP === "health") qs.push({ id: "q-med", q: "Anything on the medical side we should know?", a: [
        { text: "He had a minor ankle procedure in January. He's fully cleared; we'll send the report.", q: 2, honest: true, why: "Honest, and it builds trust. They'd have found it at the physical anyway." },
        { text: "Our medical file is open to your doctors. Have them look at anything they want.", q: 1, why: "Honest and careful: you didn't volunteer it, but you didn't hide it." },
        { text: "He's never been healthier. Nothing to report.", q: -1, lie: true, med: true, why: "A lie about a material fact. It surfaces at the physical, and in a real negotiation it can void the deal." }
      ] });
      qs.push({ id: "q-len", q: "How important is the length to him?", a: [
        { text: "He's open on length if the guarantees are right.", q: S.persona === "security" ? 2 : 1, share: true, why: "Sharing interests, not positions, lets both sides find trades." },
        { text: "Everything's on the table.", q: 0, why: "Safe, but it gives them nothing to trade with." },
        { text: "Length is non-negotiable.", q: S.persona === "headline" ? -1 : 0, why: "A hard line on an issue you could trade loses room to make the deal better for both sides." }
      ] });
      qs.push({ id: "q-inc", q: "Would he take part of this in incentives?", a: [
        { text: "If the benchmarks are ones he controls, yes. He bets on himself.", q: 2, share: true, why: "He values incentives more than the team expects to pay for them. That trade helps both sides." },
        { text: "No. We want it all guaranteed.", q: 0, why: "Closes off one of the best value-creating trades available." },
        { text: "Make us an offer and we'll look at it.", q: 1, why: "Keeps the door open without giving anything away." }
      ] });
    } else {
      qs.push({ id: "q-budget", q: "What's your budget for this?", a: [
        { text: "We have a number that fits our cap plan, and it's built on the comps.", q: 2, why: "Guarded and grounded in evidence." },
        { text: "We can go to " + fmt(S.Wt) + ".", q: 0, reveal: "walk", why: "That's your walk-away. They'll take every dollar of it." },
        { text: "Honestly, we're stretched past " + fmt(r1(S.c.stay[0])) + ".", q: 1, puff: true, why: "Puffery: statements about how much you'll pay are generally not statements of fact. Allowed, but a good agent will test it." }
      ] });
      qs.push({ id: "q-backup", q: "Do you have a backup plan at the position?", a: [
        { text: "We like our options.", q: 1, why: "Guarded. Fine." },
        S.alt ? { text: S.alt.player + " will be on the market, and he fits what we do.", q: 2, why: "Naming a real alternative is leverage, and it's public information." } : { text: "We'll draft one if we have to.", q: 1, why: "A credible fallback." },
        { text: "Honestly, he's our top priority.", q: -1, reveal: "weak", why: S.secretT === "priority" ? "That was your secret. Now they know you need this deal." : "It tells them you need this deal. That costs leverage." },
        { text: "We have two other players lined up who'd sign tomorrow.", q: -1, lie: true, why: "Not true. Inventing alternatives is a misrepresentation of fact, and agents check." }
      ] });
      qs.push({ id: "q-len", q: "Is the length a deal-breaker for you?", a: [
        { text: "At his age, we're most comfortable at " + yrs(S.T.py) + ". We can be flexible on guarantees to get there.", q: 2, share: true, why: "Sharing what you care about, and what you'd trade, is how both sides find a better deal." },
        { text: "Everything's on the table.", q: 0, why: "Safe, but it gives them nothing to trade with." },
        { text: "We won't go a day past " + yrs(S.T.py) + ".", q: 1, why: "Clear, if rigid." }
      ] });
      qs.push({ id: "q-cap", q: "How's your cap this year?", a: [
        { text: S.T.tight ? "Tight this year. If we can keep the first-year hit down, we can do more overall." : "We're fine this year. It's the later years we watch.", q: 2, share: true, why: "Telling them which structure helps you invites them to trade on it." },
        { text: "That's our business.", q: 0, why: "Safe, but you lose a chance to trade on structure." },
        { text: "We're out of room.", q: S.T.tight ? 1 : -1, puff: !S.T.tight, why: S.T.tight ? "True, if blunt." : "The packet shows " + fmt(S.c.space) + " in space. They can check." }
      ] });
    }
    return qs;
  }
  function askNext() {
    if (S.round > 6 || S.qPlan.indexOf(S.round) < 0) { S.pending = null; return; }
    var qs = theirQuestions().filter(function (q) { return S.asked.indexOf(q.id) < 0; });
    if (!qs.length) { S.pending = null; return; }
    S.pending = S.round === 1 ? qs[0] : S.pk(qs);
    S.asked.push(S.pending.id);
    say("them", esc(S.pending.q), null, "ask");
  }

  // the creative and situational moves, built fresh each round
  function moveCards() {
    var out = [], c = S.c, me = S.side, th = S.theirs[S.theirs.length - 1], fresh = !!th && S.lastTheirRound === S.round - 1;
    var add = function (o) { if (!S.usedCards[o.id]) out.push(o); };
    var concerns = them() === "team"
      ? { length: "It sounds like you're worried about paying for decline years at the back end.", cap: "It seems like this year's cap hit is what's really squeezing you.", owner: "It sounds like you need a number you can defend to your owner." }
      : { security: "It sounds like he's mostly worried about what happens if he gets hurt.", short: "It sounds like he wants to bet on himself and hit the market again.", headline: "It sounds like he wants to be paid like one of the best at his position." };
    var truth = them() === "team" ? (S.T.tight ? "cap" : "length") : S.persona;
    var keys = Object.keys(concerns);
    var guess = S.learned.pri ? truth : keys[Math.floor(S.R() * keys.length)];
    add({ id: "label-" + S.round, t: "label", text: concerns[guess], correct: guess === truth });
    if (S.round <= 2) add({ id: "audit", t: "audit", text: me === "player" ? "You probably think we're here to ask for the moon and won't listen to your cap problems." : "You probably think we're here to lowball him and don't value what he's done." });
    else add({ id: "ack-" + S.round, t: "acknowledge", text: me === "player" ? "I know you have a whole roster to pay. We want a deal you can defend." : "I know he's earned this, and I know you have a job to do for him." });
    shuffle(PROBES[me].filter(function (p) { return !S.usedCards[p.id]; }), S.R).slice(0, 2).forEach(function (p) { out.push({ id: p.id, t: "ask", text: p.text, learn: p.learn }); });
    if (fresh) add({ id: "calib-" + S.round, t: "calibrated", text: "How am I supposed to sell that to " + (me === "player" ? "him" : "my owner") + "?" });
    if (S.round >= 2) add({ id: "meso-" + S.round, t: "meso", own: true, text: "Offer three packages worth the same to you, built from your terms: one as is, one with a different length or guarantee, one with more in incentives. Let them pick." });
    add({ id: "cont", t: "contingent", own: true, text: me === "player" ? "Move some of his yearly pay into incentives he earns by hitting benchmarks. He bets on himself; you only pay if he performs." : "Lower the guaranteed pay a little, and add bigger incentives he earns if he keeps producing." });
    add({ id: "struct", t: "structure", own: true, text: me === "player" ? "Offer to take more as a signing bonus spread over the years (void years if needed) to keep their first-year cap hit low." : "Offer to front-load his cash: more of the money in the first two years." });
    if (S.round >= 2) add({ id: "trade-" + S.round, t: "trade", text: me === "player" ? "We can move on the yearly number if you move on what matters most to him." : "We can move on guarantees if you move on the length." });
    add({ id: "crit", t: "criterion", text: "Let's use an objective yardstick: Fair Catch's fair re-signing middle is " + fmt(c.stay[1]) + " a year. Build from there." });
    if (fresh) add({ id: "flinch", t: "flinch", text: "(Visibly) " + fmt(th.apy) + "? That's a long way from where this market is." });
    if (fresh) add({ id: "silence-" + S.round, t: "silence", text: "(Say nothing. Let their number sit.)" });
    add({ id: "batna-" + S.round, t: "batna", text: me === "player" ? "If this is where you are, he has a real offer elsewhere, and he'll take it." : (S.alt ? "If we can't get there, we'll sign " + S.alt.player + "." : "If we can't get there, we have other ways to fill the spot.") });
    if (S.round >= 5 && !S.deadline) add({ id: "deadline", t: "deadline", text: "We need an answer by the end of next round, or we move on." });
    add({ id: "firm-" + S.round, t: "firm", text: "We've made our case. Your move." });
    if (S.round >= 4 && th && S.mine.length) {
      add({ id: "summ-" + S.round, t: "summarize", text: "Let me lay out where we agree and what's left, and see if we can close today." });
      add({ id: "split-" + S.round, t: "split", own: true, text: "Let's split the difference between your last offer and ours." });
    }
    if (th && uMe(th) >= 0 && S.round >= 3) add({ id: "nibble-" + S.round, t: "nibble", own: true, text: "We'll say yes to your offer, if you add 5% more guaranteed." });
    return out;
  }

  function drawCards() {
    if (S.done) { V.cards.innerHTML = ""; return; }
    if (S.round > ROUNDS) { V.cards.innerHTML = '<p class="small">That was the last round. Accept their final offer or walk away.</p>'; return; }
    var cards = [];
    if (S.pending) S.pending.a.forEach(function (a, i) { cards.push({ id: S.pending.id + "-" + i, t: "answer", q0: a.q, text: a.text, why: a.why, a: a }); });
    var byG = {};
    moveCards().forEach(function (m) { var g = T[m.t].group; (byG[g] = byG[g] || []).push(m); });
    var cap = { Ask: 2, Connect: 1, "Create value": S.pending ? 2 : 3, Pressure: S.pending ? 1 : 2, Close: 1, Argue: 1 };
    Object.keys(byG).forEach(function (g) { cards = cards.concat(shuffle(byG[g], S.R).slice(0, cap[g] || 1)); });
    cards = cards.concat(shuffle(argCards(), S.R).slice(0, S.pending ? 1 : 2));
    var groups = {};
    cards.forEach(function (c) { var g = T[c.t].group; (groups[g] = groups[g] || []).push(c); });
    V.cards.innerHTML = GROUP_ORDER.filter(function (g) { return groups[g]; }).map(function (g) {
      return '<div class="ar-group"><h4>' + g + (g === "Answer" ? ": their question" : "") + '</h4><div class="ar-group-cards">' + groups[g].map(function (c) {
        return '<button type="button" class="ar-card k-' + c.t + " g-" + g.replace(/ /g, "").toLowerCase() + '" data-i="' + cards.indexOf(c) + '"' + (c.own ? " data-own" : "") + '><span class="ar-tag">' + esc(T[c.t].name) + "</span>" + esc(c.text) + "</button>";
      }).join("") + "</div></div>";
    }).join("");
    V.cards.querySelectorAll(".ar-card").forEach(function (b) { b.addEventListener("click", function () { if (!V.busy) play(cards[+b.getAttribute("data-i")]); }); });
    if (!still()) V.cards.querySelectorAll(".ar-card").forEach(function (b, i) { b.style.animationDelay = (i * 0.025) + "s"; b.classList.add("in"); });
    withLine();
  }

  // ============================================================ a round
  function cur() { var t = S.terms; return { apy: r1(t.apy), y: t.y, g: t.g, inc: r1(t.inc || 0), shape: t.shape || "flat" }; }
  function play(card) {
    S.usedCards[card.id] = true;
    S.uses[card.t] = (S.uses[card.t] || 0) + 1;
    var offer = S.touched ? cur() : null, offers = null;
    if (card.t === "meso") { offers = meso(cur()); offer = null; }
    if (card.t === "contingent") offer = contingent(cur());
    if (card.t === "structure") { offer = cur(); offer.shape = S.side === "player" ? "back" : "front"; }
    if (card.t === "split") offer = split();
    if (card.t === "nibble") { var th = S.theirs[S.theirs.length - 1]; offer = { apy: th.apy, y: th.y, g: r5(th.g + 5), inc: th.inc || 0, shape: th.shape || "flat" }; }
    if (offer && card.own) setTerms(offer);
    say("you", esc(card.text), offers || offer);
    var mv = { round: S.round, card: card, offer: offer, offers: offers };
    S.moves.push(mv);
    var sent = offers ? offers[0] : offer;
    if (sent) {
      if (!S.first) S.first = { who: "you", u: uMe(sent), far: -uThem(sent) * (them() === "team" ? S.Wt - S.Tt : S.Tp - S.out.apy) > [0.45, 0.32, 0.28][S.level - 1] * S.M };
      S.mine.push(sent);
    }
    S.touched = false;
    V.terms.querySelector("#ar-attach").checked = false;
    V.busy = true;
    V.cards.innerHTML = '<div class="ar-typing" aria-label="' + esc(oppName()) + ' is thinking"><i></i><i></i><i></i></div>';
    setTimeout(function () { respond(mv, offer, offers); V.busy = false; }, still() ? 50 : 650);
  }
  // three packages worth the same to you
  function meso(base) {
    var u0 = uMe(base);
    var solve = function (t) {
      var lo = 0.1, hi = S.range[1] * 2;
      for (var i = 0; i < 40; i++) { var m = (lo + hi) / 2; t.apy = m; var d = uMe(t) - u0; if ((S.side === "player") === (d > 0)) hi = m; else lo = m; }
      t.apy = r1(t.apy); return t;
    };
    var copy = function () { return { apy: base.apy, y: base.y, g: base.g, inc: base.inc || 0, shape: base.shape }; };
    var a = copy();
    if (S.R() < 0.5) a.y = clamp(base.y + (S.side === "player" ? 1 : -1), 1, 6); else a.g = r5(base.g + (S.side === "player" ? 15 : -15));
    var b = copy(); b.inc = r1(Math.min((base.inc || 0) + 0.12 * S.M, S.incMax));
    return [base, solve(a), solve(b)];
  }
  function contingent(base) {
    var x = Math.max(r1(0.1 * S.M), 0.1);
    var o = { apy: base.apy, y: base.y, g: base.g, inc: base.inc || 0, shape: base.shape };
    if (S.side === "player") { o.apy = r1(base.apy - x); o.inc = r1(Math.min(o.inc + 1.6 * x, S.incMax)); }
    else { o.apy = r1(base.apy - 0.5 * x); o.g = r5(base.g - 10); o.inc = r1(Math.min(o.inc + 1.5 * x, S.incMax)); }
    return o;
  }
  function split() {
    var a = S.mine[S.mine.length - 1], b = S.theirs[S.theirs.length - 1];
    return { apy: r1((a.apy + b.apy) / 2), y: Math.round((a.y + b.y) / 2), g: r5((a.g + b.g) / 2), inc: r1(((a.inc || 0) + (b.inc || 0)) / 2), shape: b.shape || "flat" };
  }

  function asp(r) {
    var L = S.L, tt = clamp(r / ROUNDS, 0, 1);
    var beta = L.beta * (S.style === "closer" ? 1.6 : 1);
    var a = 1 - (1 - L.floor) * Math.pow(tt, beta) - S.pressure;
    a = Math.max(a, 0.02);
    if (S.revealedWalk) a = Math.max(a, S.knownFloor || 0);
    if (S.revealedWeak) a = Math.max(a, 0.15 + 0.3 * (1 - tt));
    return Math.min(a, 1.05);
  }
  // their counter: terms near their preference, pulled toward yours, priced at their aspiration
  function counter(r, from) {
    var who = them();
    var b = clamp(S.L.blend + S.blendBonus + 0.04 * S.rapport, 0, 0.85);
    var last = from || S.mine[S.mine.length - 1];
    var py = who === "team" ? S.T.py : S.P.py;
    var pg = who === "team" ? r5(S.c.gtdShare[0]) : r5(Math.min(85, S.c.gtdShare[2] + 10));
    var t = { y: Math.round(last ? lerp(py, last.y, b) : py), g: r5(last ? lerp(pg, last.g, b) : pg) };
    if (who === "team") {
      t.inc = r1(Math.min(Math.max(last ? last.inc || 0 : 0, S.level >= 2 && r >= 3 ? 0.08 * S.M : 0), S.incMax));
      var best = S.T.tight ? "back" : "front";
      t.shape = last && b > 0.45 && S.T.sh[last.shape] <= 0.012 ? last.shape : best;
    } else {
      t.inc = r1(last ? (last.inc || 0) * clamp(b + 0.3, 0, 1) : 0);
      t.shape = last && b > 0.45 ? last.shape : "front";
    }
    var u = asp(r);
    t.apy = r1(Math.max(who === "team" ? (S.Wt - u * (S.Wt - S.Tt)) - adjT(t) : (S.wpEff + u * (S.Tp - S.out.apy)) - adjP(t), 0.5));
    var prev = S.theirs[S.theirs.length - 1];
    if (prev && uMe(t) < uMe(prev)) t = { apy: prev.apy, y: prev.y, g: prev.g, inc: prev.inc, shape: prev.shape };
    return t;
  }

  // ------------------------------------------------------------ judging a move
  // Rates the move in context and applies its effect. Returns { q, line, coach }.
  function judge(mv, offer, offers) {
    var card = mv.card, st = sty(), L = S.L, lvl = S.level;
    var n = S.uses[card.t], wear = Math.pow(0.55, n - 1);
    var th = S.theirs[S.theirs.length - 1], fresh = !!th && S.lastTheirRound === S.round - 1;
    var res = { q: 0, line: "", coach: "" };
    var push = function (x) { S.pressure += x * L.press * wear; };
    switch (card.t) {
      case "evidence": {
        var q = card.q0;
        if (q === -1) { res.line = card.rebut; S.cred--; if (S.style === "analyst") S.patience -= 0.5; S.pressure -= 0.03; }
        else {
          push({ 2: 0.06, 1: 0.03, 0: 0 }[q] * st.evidence);
          if (q === 2) S.cred++;
          res.line = q === 2 ? R3(["That's fair. I can't argue with that one.", "Noted. That's a real point.", "We've seen that number too."]) : q === 1 ? R3(["Okay, I hear you.", "Sure, but that only goes so far.", "Everyone says that."]) : R3(["That's nice to hear!", "That's not what moves a number.", "I don't pay for adjectives."]);
          if (q === 2 && S.style === "analyst") res.line += " " + R3(["I like that you brought numbers.", "Good. Numbers I can work with.", "At least you did your homework."]);
        }
        res.q = q === 2 && wear < 0.5 ? 1 : q;
        res.coach = card.why + (wear < 0.6 && q > 0 ? " You've leaned on evidence a lot already; each new argument moves them less." : "");
        break;
      }
      case "criterion": {
        var ref = th || { y: 3, g: 45, inc: 0, shape: "flat" };
        var mid = { apy: S.c.stay[1], y: ref.y, g: ref.g, inc: ref.inc || 0, shape: ref.shape || "flat" };
        if (!th || uMe(mid) > uMe(th) + 0.05) { push(0.06 * st.evidence); S.cred++; res.q = 2; res.line = R3(["That seems fair, actually.", "Fine. The middle is a reasonable place to talk from.", "Your yardstick, not mine. But I'll look at it."]); res.coach = "An objective standard that's better for you than what's on the table makes their position look unreasonable."; }
        else { res.q = -1; S.revealedWalk = true; S.knownFloor = Math.max(S.knownFloor || 0, uThem(mid) - 0.05); res.line = R3(["Oh, great! The middle works for us.", "Happy to use that yardstick. It's better for us than our last offer.", "Gladly. That's better than what I offered you."]); res.coach = "Their offer was already better for you than the fair middle. Proposing that yardstick moved your own target the wrong way."; }
        break;
      }
      case "answer": {
        var a = card.a;
        res.q = a.q; res.coach = a.why;
        if (a.q === 2) S.cred++;
        if (a.reveal === "walk") { S.revealedWalk = true; S.knownFloor = estFloor(); res.line = R3(["Oh, good to know. Thanks for being upfront.", "Good to know.", "Interesting. That helps."]); }
        else if (a.reveal === "weak") { S.revealedWeak = true; res.line = R3(["That's great to hear. We feel the same way.", "Good. Then let's not fight over small things.", "Then I'm sure we can find a number that works. For us."]); }
        else if (a.lie) {
          S.lies++;
          var caught = a.med || lvl === 3 || S.style === "competitor" || (lvl === 2 && S.R() < 0.5);
          if (caught) { S.patience -= 1; S.cred -= 2; S.pressure -= 0.05; res.line = a.med ? "Our doctors read the imaging this morning. There's an ankle procedure from January. We need to talk about that, and about trust." : R3(["Really? I'd like to see that.", "I'd want to see that in writing before I believe it.", "Then take it. I'll wait. No? That's what I thought."]); res.coach = a.why + " And they caught it."; }
          else { push(0.06); res.line = "Hm. That changes things a bit."; res.coach = a.why + " It worked this time, but it would void a real deal if it came out."; }
        } else if (a.puff) {
          if (lvl === 3 || S.style === "competitor") { res.line = R3(["Hm.", "I doubt that.", "No it isn't. I've seen the numbers."]); S.pressure -= 0.02; res.q = 0; res.coach = a.why + " They tested it."; }
          else { res.line = "Understood."; push(0.03); }
        } else if (a.share) { S.blendBonus += 0.15; S.rapport += 1; res.line = R3(["That helps! Let's work with that.", "That's useful. We can work with that.", "Fine. Then let's talk about a trade."]); }
        else if (a.honest) { S.cred += 1; S.rapport += 1; res.line = "Thanks for telling us. We'll have our doctors look, but that's a good-faith answer."; }
        else res.line = R3(["Okay.", "Fair enough.", "Hm."]);
        S.pending = null;
        break;
      }
      case "ask": {
        var ans = answerProbe(card.learn); res.line = ans.text; res.q = ans.learned ? 2 : (lvl === 3 ? 0 : 1);
        res.coach = ans.learned ? "They answered. It's in your notes, and it should shape your next offer." : "They didn't give it up. Tougher opponents open up after you've built trust or made strong arguments.";
        break;
      }
      case "calibrated": {
        if (fresh && wear > 0.5) {
          push(0.05); S.rapport += 0.5; res.q = 2;
          res.line = R3(["Hm. Okay, let me see what I can do.", "Fair question. Let me see what I can move.", "You tell me what you'd need, and I'll tell you if it's possible."]);
          res.coach = "Asking how makes them solve your problem without you conceding anything.";
          if (S.rapport >= 1 && !S.learned.pri) { var a2 = answerProbe("pri"); if (a2.learned) res.line += " " + a2.text; }
        } else { res.q = 0; res.line = "Same way as last time."; res.coach = "It works right after an offer, and only once or twice."; }
        break;
      }
      case "label": {
        var mult = st.connect * wear;
        if (card.correct) {
          S.rapport += 2 * mult; S.blendBonus += 0.1; push(0.03 * mult); res.q = mult > 0.5 ? 2 : 1;
          res.line = R3(["Yes! Exactly.", "That's right. That's exactly it.", "...That's fair. That is the issue."]);
          if (!S.learned.pri) res.line += " " + answerProbe("pri", true).text;
          res.coach = "An accurate label makes people feel understood, and they tend to tell you more.";
        } else { res.q = 0; S.rapport -= 0.5; res.line = R3(["Not really, no.", "That's not it.", "You're guessing."]); res.coach = "A wrong label shows you haven't found what drives them. Ask first, then label."; }
        break;
      }
      case "audit": {
        if (S.round <= 2) { S.rapport += 1.5 * st.connect; push(0.02 * st.connect); res.q = st.connect >= 1 ? 2 : 1; res.line = R3(["Ha, maybe a little. Thanks for saying it.", "I'll admit it crossed my mind.", "It did cross my mind."]); res.coach = "Naming their worst assumption early lowers their guard."; }
        else { res.q = 0; res.line = "Okay..."; res.coach = "Late in talks, an accusation audit sounds like an excuse."; }
        break;
      }
      case "acknowledge": {
        S.rapport += st.connect * wear; res.q = st.connect > 1.2 ? 2 : 1;
        res.line = R3(["Thank you. That means a lot.", "I appreciate that.", "Appreciated."]);
        res.coach = S.style === "rapport" ? "This opponent cares about being understood. Rapport makes them more flexible on terms." : "It builds a little trust, but this opponent cares more about other things.";
        break;
      }
      case "meso": {
        var ups = offers.map(uThem), bi = ups.indexOf(Math.max.apply(null, ups));
        var what = bi === 0 ? "the yearly pay as you had it" : offers[bi].y !== offers[0].y ? "a different length" : offers[bi].inc !== offers[0].inc ? "more of the money in incentives" : "a different guaranteed share";
        if (!S.learned.pri) S.learned.pri = "From your three offers they picked option " + "ABC"[bi] + ": " + what + ". That's what they value.";
        S.mesoPick = offers[bi];
        S.cred += 1; S.rapport += 0.5;
        res.q = wear > 0.5 ? 2 : 1;
        res.line = R3(["Ooh, options! I like option " + "ABC"[bi] + " best.", "Option " + "ABC"[bi] + " is the closest to working for us.", "If I had to pick, " + "ABC"[bi] + ". Don't read anything into it."]);
        res.coach = "Their pick tells you what they value: " + what + ". Build your next offer around it.";
        break;
      }
      case "contingent": {
        S.blendBonus += 0.05;
        res.q = wear > 0.5 ? 2 : 1;
        res.line = them() === "team" ? R3(["Incentives? Sure, that's easier for us.", "Incentives we can do. Our numbers say he won't hit them all.", "Incentives are cheap for us. Fine."]) : R3(["He'd like that. He believes in himself!", "He'll bet on himself. We can look at that.", "He'll take that bet. Make the benchmarks real."]);
        res.coach = "Each side values the incentives differently: the player expects to earn them, the team expects to pay little. Moving money into incentives can make both sides better off.";
        break;
      }
      case "structure": {
        var good = S.side === "player" ? S.T.tight : !S.T.tight;
        if (good) { res.q = 2; S.rapport += 0.5; res.line = R3(["That really helps our cap!", "That helps us. That's real money this year.", "That's useful. I'll give you something for it."]); res.coach = S.side === "player" ? "Their cap is tight this year, so a back-loaded structure is worth a lot to them and costs him little." : "Your cap situation makes front-loading cheap for you, and players like early cash."; }
        else { res.q = S.side === "player" ? 0 : -1; res.line = R3(["Hm, that doesn't help us much.", "That doesn't do much for us.", "Structure isn't our problem."]); res.coach = S.side === "player" ? "Their cap isn't tight this year (check the cap space in the packet), so back-loading isn't worth much to them, and he gets paid later." : "Your cap is tight this year. Front-loading puts more of the cost where it hurts you most."; }
        break;
      }
      case "trade": {
        S.blendBonus += 0.15 * wear; S.traded = true;
        res.q = S.learned.pri ? 2 : 1;
        res.line = R3(["Sure, let's see what that looks like.", "I'm listening. Show me terms.", "Trades are fine. Show me one that helps us."]);
        res.coach = S.learned.pri ? "Good: you know what they value, so you can trade on it." : "Trading is right, but you're trading blind. Ask what matters to them first.";
        break;
      }
      case "flinch": {
        if (fresh) { push(0.05 * (S.style === "competitor" ? 0.5 : 1.2)); res.q = S.style === "competitor" ? 1 : 2; res.line = S.style === "competitor" ? "That's the number." : R3(["Oh! Is it that far off?", "I hear you. Maybe there's a little room.", "Everyone flinches."]); res.coach = "A visible reaction right after a number tells them it missed. Competitors shrug it off."; }
        else { res.q = 0; res.line = "Okay."; res.coach = "A flinch only works right after they make an offer."; }
        break;
      }
      case "silence": {
        if (fresh && S.style !== "competitor") { push(0.05); res.q = 2; res.silent = true; res.line = R3(["...Okay, okay. Let me see what I can do.", "...Look, maybe we can move a little.", "...Fine. A little."]); res.coach = "People rush to fill silence, often with a concession."; }
        else { res.q = 0; res.line = "..."; res.coach = S.style === "competitor" ? "Competitors are comfortable with silence. You just used a round." : "Silence works right after their offer, not before it."; }
        break;
      }
      case "batna": {
        var strong = S.side === "player" ? (!th || uMe(th) < 0.15) : !!(S.alt && th && S.alt.open < th.apy * 0.9);
        if (strong) { push(0.07 * st.pressure); res.q = 2; res.line = R3(["Oh no, we don't want that!", "Understood. Let's not let it come to that.", "Then let's see if we can close the gap."]); res.coach = "Your alternative really is close to what's on the table, so the threat is credible."; if (S.style === "rapport") S.rapport -= 0.5; }
        else { res.q = lvl === 1 ? 0 : -1; if (lvl > 1) S.cred -= 1; res.line = R3(["Hm, okay.", "Then go take it.", "Go ahead. I'll wait."]); res.coach = "Their offer is already better than your alternative, and they can probably tell. That's a bluff."; if (S.style === "competitor") S.patience -= 1; }
        break;
      }
      case "deadline": {
        var credible = S.side === "player" ? (!th || uMe(th) < 0.2) : !!S.alt;
        S.deadline = S.round + 1;
        if (credible) { push(0.06 * st.deadline); res.q = st.deadline > 1.2 ? 2 : 1; res.line = R3(["Oh, okay. We'll move fast.", "Understood. Let's get there.", "Deadlines cut both ways. But fine."]); res.coach = S.style === "closer" ? "This opponent moves when the clock runs. A credible deadline is the strongest thing you can do." : "A credible deadline focuses them. Now you have to keep it."; }
        else { res.q = -1; S.cred -= 1; res.line = R3(["Oh. Okay.", "We'll see.", "Then I guess we're done next round."]); res.coach = "Your alternative isn't strong enough to back that deadline. If it passes and you keep talking, they'll know."; }
        if (S.style === "rapport") S.patience -= 1;
        break;
      }
      case "firm": {
        S.firmCount = (S.firmCount || 0) + 1;
        if (S.mine.length && S.firmCount < 3) { if (S.style !== "closer") push(0.02); res.q = 1; res.line = R3(["Okay, let me think about it.", "Fine.", "Then we'll sit here."]); res.coach = "Holding firm is fine once, with a good offer out."; }
        else if (!S.mine.length) { res.q = 0; res.line = "Our move? You haven't put anything on the table."; res.coach = "Hold firm only after you've made an offer."; }
        else { S.patience -= 1; res.q = -1; res.line = "We keep hearing that. At some point you have to move."; res.coach = "Overused, holding firm wears out their patience."; }
        break;
      }
      case "summarize": {
        var gap = th && S.mine.length ? Math.abs(uThem(S.mine[S.mine.length - 1]) - uThem(th)) : 1;
        if (gap < 0.25 && S.round >= 5) { push(0.05); S.rapport += 0.5; res.q = 2; res.line = R3(["Yes, let's close it!", "We're close. Let's finish it.", "We're close. Don't blow it."]); res.coach = "Summarizing when the gap is small builds momentum toward a yes."; }
        else { res.q = 0; res.line = "We're not there yet."; res.coach = "Summarizing works late, when the gap is small. Too early it reads as pressure."; }
        break;
      }
      case "split": {
        var mine = S.mine.length > 1 ? S.mine[S.mine.length - 2] : null;
        var favor = mine ? uMe(offer) > (uMe(mine) + uMe(th)) / 2 - 0.02 : false;
        res.q = favor ? 1 : 0;
        res.coach = favor ? "Splitting worked in your favor because your last offer was further from the middle than theirs." : "Splitting rewards whoever anchored more extremely. Here that wasn't you.";
        break;
      }
      case "nibble": { res.q = 1; res.coach = "A nibble at the very end can win a little more. Hard-liners and relationship builders resent it."; break; }
    }
    return res;
  }

  function respond(mv, offer, offers) {
    var lvl = S.level, card = mv.card;
    var j = judge(mv, offer, offers);
    mv.q = j.q; mv.why = j.coach;
    var lines = j.line ? [j.line] : [];
    var r = S.round, tol = S.L.tol;
    if (S.patience <= 0) { if (lines.length) say("them", esc(lines.join(" ")), null, "pushback"); coachNote(mv); return theyWalk(); }
    if (card.t === "nibble") {
      if (uThem(offer) >= asp(r) - tol - 0.05 && lvl < 3 && S.style !== "competitor") {
        if (S.style === "rapport") { S.rapport -= 1; mv.q = 0; mv.why = "They agreed, but a relationship builder remembers being nibbled."; }
        say("them", esc(R3(["Fine, it's a deal!", "Okay. Five more points guaranteed. Deal.", "Fine. Deal."])));
        coachNote(mv); return finish(offer, "accepted");
      }
      mv.q = 0; mv.why = "They wouldn't budge. Their last offer still stands if you want it.";
      S.mine.pop();
      say("them", esc(R3(["Sorry, we can't add that.", "No. The offer stands as it is.", "No. Take it or leave it."])), null, "pushback");
      coachNote(mv); return next();
    }
    if (card.t === "split") {
      if (uThem(offer) >= asp(r) - tol - (lvl === 1 ? 0.12 : lvl === 2 ? 0.05 : 0) && S.style !== "competitor") {
        say("them", esc(R3(["Sure, let's meet in the middle!", "Fine. Middle it is.", "Fine. Done."])));
        coachNote(mv); return finish(offer, "accepted");
      }
      var cs = counter(r, offer); S.theirs.push(cs); S.lastTheirRound = r;
      say("them", esc(R3(["Hmm, can we split it again? ", "Close, but not quite. How about ", "Split it again, closer to my number: "]) + termsLine(cs) + "."), cs);
      coachNote(mv); return next();
    }
    if (offers) {
      var pk = S.mesoPick;
      if (uThem(pk) >= asp(r) - tol && !(lvl === 3 && r <= 2)) { say("them", esc(lines.join(" ") + " " + R3(["Let's do that one!", "We can live with that one. Deal.", "Fine. That one. Deal."]))); coachNote(mv); return finish(pk, "accepted"); }
      var cm = counter(r, pk); S.theirs.push(cm); S.lastTheirRound = r;
      lines.push(counterLine(cm, r));
      say("them", esc(lines.join(" ")), cm);
      coachNote(mv); return next();
    }
    if (offer) {
      var u = uThem(offer);
      if (u >= asp(r) - tol && !(lvl === 3 && r === 1 && u < 1)) {
        lines.push(R3(["Done! Let's shake on it.", "We can live with that. Deal.", "Fine. You have a deal."]));
        say("them", esc(lines.join(" "))); coachNote(mv);
        return finish(offer, "accepted");
      }
      var span = them() === "team" ? S.Wt - S.Tt : S.Tp - S.out.apy;
      if (-u * span > [0.45, 0.32, 0.28][lvl - 1] * S.M) {
        S.insults = (S.insults || 0) + 1;
        S.patience -= (S.insults === 1 ? 1 : lvl === 3 ? 2 : lvl === 2 ? 1 : 0.5) * (S.style === "rapport" ? 1.5 : S.style === "competitor" ? 0.7 : 1) * (lvl === 1 ? 0.5 : 1);
        var yGap = them() === "team" ? Math.abs(offer.y - S.T.py) : Math.abs(offer.y - S.P.py);
        var why = them() === "team" && yGap >= 2 ? yrs(offer.y) + " at his age? That's a non-starter for us." : them() === "player" && yGap >= 2 ? yrs(offer.y) + "? That's not what he wants at all." : "";
        lines.push(why || R3(["Wow, that's a lot further than we can go.", "That's not a serious number.", "That's not a serious number."]));
        if (S.insults === 1 && lvl > 1) lines.push(R3(["", "Come back with something real.", "Do that again and we're done."]));
        mv.why = (mv.why ? mv.why + " " : "") + "Your offer was so far past their limit it cost you patience.";
        if (S.patience <= 0) { say("them", esc(lines.join(" ")), null, "pushback"); coachNote(mv); return theyWalk(); }
      }
      var nx = counter(r); S.theirs.push(nx); S.lastTheirRound = r;
      lines.push(counterLine(nx, r));
      say("them", esc(lines.join(" ")), nx);
    } else {
      var moved = false;
      if (!S.theirs.length && (r >= 2 || S.revealedWalk)) {
        var o = counter(r); S.theirs.push(o); S.lastTheirRound = r;
        if (!S.first) S.first = { who: "them" };
        lines.push("Let me put a number down, then. " + counterLine(o, r)); say("them", esc(lines.join(" ")), o); moved = true;
      } else if (S.theirs.length && (j.silent || lvl === 1 || S.revealedWalk || (S.style === "closer" && r >= 6)) && r > 1) {
        var o2 = counter(r), p2 = S.theirs[S.theirs.length - 1];
        if (o2.apy !== p2.apy || o2.y !== p2.y || o2.g !== p2.g) { S.theirs.push(o2); S.lastTheirRound = r; lines.push("Here's where we are now. " + counterLine(o2, r)); say("them", esc(lines.join(" ")), o2); moved = true; }
      }
      if (!moved) say("them", esc(lines.join(" ") || "..."));
    }
    coachNote(mv);
    next();
  }
  function coachNote(mv) {
    if (!S.coach || !mv.why) return;
    say("coach", "<b>" + esc(T[mv.card.t].name) + ":</b> " + esc((mv.q == null ? "" : Q_LABEL[mv.q] + ". ") + mv.why), null, "coach q" + mv.q);
  }
  function next() {
    if (S.done) return;
    if (S.deadline && S.round >= S.deadline && !S.deadlineBroken) {
      S.deadlineBroken = true; S.cred -= 2;
      S.moves.forEach(function (m) { if (m.card.t === "deadline") { m.q = -1; m.why = "You set a deadline and let it pass. That costs you credibility for the rest of the talks."; } });
      if (S.coach) say("coach", "Your deadline just passed and you're still talking. They noticed.", null, "coach q-1");
    }
    S.round++;
    if (S.round > ROUNDS) {
      var fin = counter(ROUNDS);
      if (S.theirs.length && uMe(fin) < uMe(S.theirs[S.theirs.length - 1])) fin = S.theirs[S.theirs.length - 1];
      S.theirs.push(fin); S.lastTheirRound = ROUNDS;
      say("them", esc(R3(["That's all the time we have. Here's our final offer.", "We're out of time. This is our last and best.", "Clock's out. Last and best. Take it or don't."])), fin, "final");
    } else { fireEvents(); askNext(); }
    clock(); drawTerms(); animateMarker(); drawCards(); drawNotes();
  }
  function counterLine(o, r) {
    var base = termsLine(o) + ".";
    var pre = { analyst: "By our numbers: ", rapport: "Here's what we can do for you: ", competitor: "Here's the number: ", closer: "For now: " }[S.style];
    if (r <= 2) return R3(["How about " + base, "Here's where we'd start: " + base, pre + base]);
    if (r >= ROUNDS - 1) return R3(["We can do " + base + " That's close to all we have.", "We can get to " + base + " There isn't much left.", base + " We're near the end of what we'll do."]);
    return pre + base;
  }
  function animateMarker() {
    var m = V.terms.querySelector(".ar-mk.them");
    if (!m || still()) return;
    m.classList.remove("pop"); void m.offsetWidth; m.classList.add("pop");
  }
  function estFloor() {
    var t = S.theirs[S.theirs.length - 1] || { y: S.side === "player" ? S.T.py : S.P.py, g: 45, inc: 0, shape: "flat" };
    var apy = S.side === "player" ? walkApyP(t) + 0.03 * (S.Tp - S.out.apy) : walkApyT(t) - 0.03 * (S.Wt - S.Tt);
    return Math.max(0, uThem({ apy: apy, y: t.y, g: t.g, inc: t.inc || 0, shape: t.shape || "flat" }) - 0.02);
  }

  function answerProbe(k, free) {
    var lvl = S.level, who = them();
    var open = free || lvl === 1 || (lvl === 2 && (S.rapport >= 1 || S.cred >= 1 || S.R() < 0.6)) || (lvl === 3 && (S.rapport >= 2.5 || S.cred >= 2));
    var learn = function (key, text) { S.learned[key] = text; return { text: text, learned: true }; };
    var no = function (t) { return { text: t, learned: false }; };
    if (k === "pri") {
      if (!open) return no("What matters to us is a fair deal. Make your case.");
      S.blendBonus += 0.1;
      if (who === "team") return learn("pri", S.T.tight ? "Honestly, this year's cap hit. Back-load it and we can do more. Length matters too: we'd like " + yrs(S.T.py) + "." : "Length. At " + Math.round(S.c.age) + " we're most comfortable at " + yrs(S.T.py) + ". Guarantees we can talk about.");
      return learn("pri", { security: "Security. He wants as much of it guaranteed as possible, and he'd take a longer deal.", short: "He wants a shorter deal, two years or so, so he can hit the market again.", headline: "The yearly number. He wants to be paid like a top player at his position." }[S.persona]);
    }
    if (k === "plan") {
      if (who === "team") { if (!open) return no("We always have options."); return learn("plan", S.alt ? "If it comes to that, we'd look at " + S.alt.player + " in free agency." : "We'd draft someone."); }
      if (lvl === 1) return learn("plan", "The " + S.out.team + " offered " + fmt(S.out.apy) + " a year for " + yrs(S.out.y) + ".");
      if (open) return learn("plan", "There's an offer, somewhere around " + fmt(r1(S.out.apy * (0.92 + 0.2 * S.R()))) + ". I won't say who.");
      return no("He has options. I won't negotiate against another team for you.");
    }
    if (k === "budget") {
      if (lvl === 1) return learn("budget", "Between us, I've been told not to go over about " + fmt(S.Wt) + " a year on a normal structure. Oops, I probably shouldn't have said that.");
      return no(R3(["", "That's not something I'll share.", "Nice try."]));
    }
    if (k === "secret") {
      if (who === "team") {
        if (!open) return no("We're never in a hurry.");
        if (S.secretT === "priority") return learn("secret", lvl === 1 ? "Coach really wants him back, honestly. It's the top priority." : "He's an important piece for us. I'll leave it there.");
        return learn("secret", "We have other players to pay out of the same space, so the money is tight.");
      }
      if (!open) return no("He'll play wherever he's paid fairly.");
      if (S.secretP === "stay") return learn("secret", lvl === 1 ? "He loves it here. He'd like to stay if it's close." : "His family's settled. All else equal, he'd stay.");
      return learn("secret", "He'll go where the deal is best.");
    }
    if (k === "medical") return learn("medical", S.secretP === "health" ? "He had a minor ankle procedure in January. He's fully cleared. We'll send the report." : "Nothing to report. Clean bill of health.");
    if (k === "style") {
      if (!open && lvl === 3) return no("A good deal.");
      return learn("style", { analyst: "Numbers. Show me the comps that justify it, and I can sell it.", rapport: "Trust. I need to feel like we're solving this together.", competitor: "A win. I need to walk out of here having gotten the better end.", closer: "Time. I'll know what I can do when we're close to the deadline." }[S.style]);
    }
    if (k === "cap") { if (!open) return no("Our cap is our business."); return learn("cap", S.T.tight ? "This year is tight. Next year opens up." : "This year's fine. It's the later years we watch."); }
    if (k === "inc") { if (!open) return no("He'll keep producing. Pay him like it."); return learn("inc", "He's sure of it. He'd bet on himself with incentives if the benchmarks are fair."); }
    return no("");
  }

  function drawNotes() {
    var keys = Object.keys(S.learned);
    var lab = { pri: "What they care about", plan: S.side === "player" ? "Their plan B" : "Other offers", budget: "Their budget", secret: S.side === "player" ? "Their situation" : "Where he wants to be", medical: "Medical", style: "How to win them over", cap: "Their cap", inc: "Incentives" };
    V.notes.innerHTML = "<h3>What you've learned</h3>" + (keys.length ? '<ul class="ar-list">' + keys.map(function (k) { return "<li><b>" + lab[k] + ":</b> " + esc(S.learned[k]) + "</li>"; }).join("") + "</ul>" :
      '<p class="small">Nothing yet. Ask questions, label what you think drives them, or offer several packages and see which they pick.</p>') +
      (S.events.length ? "<h3>News</h3><ul class=\"ar-list\">" + S.events.map(function (e) { return "<li>" + esc(e.text) + "</li>"; }).join("") + "</ul>" : "") +
      "<h3>Offers so far</h3>" + (S.mine.length || S.theirs.length ? '<ol class="ar-hist">' + S.log.filter(function (m) { return m.offer && (m.who === "you" || m.who === "them"); }).map(function (m) {
        var o = m.offer.length ? m.offer[0] : m.offer;
        return '<li class="' + m.who + '">' + (m.who === "you" ? "You" : "Them") + ": <b class=\"mono\">" + fmt(o.apy) + "</b>, " + yrs(o.y) + ", " + o.g + "%" + (o.inc ? ", +" + fmt(o.inc) + " inc." : "") + " <span class=\"small\">(" + pts(uMe(o)) + " pts to you)</span></li>";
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
    say("them", esc(R3(["Great! We have a deal.", "Good. We have a deal.", "Smart. Deal."])));
    finish(th, "you accepted");
  }
  function walkAway() {
    say("you", "We're going to walk away.");
    say("them", esc(R3(["Oh no. Okay, good luck.", "Understood. The door's open if anything changes.", "Your call."])));
    finish(null, "you walked");
  }
  function theyWalk() {
    say("them", esc(R3(["I think we need a break. We're done for today.", "We're too far apart. We're done for now.", "We're done here."])), null, "pushback");
    finish(null, "they walked");
  }

  // ============================================================ score + reveal
  function finish(deal, how) {
    S.done = { deal: deal, how: how };
    clock(); drawTerms(); drawCards();
    setTimeout(debrief, still() ? 0 : 700);
  }
  function frontier() {
    var best = -1e9, bestT = null, joint = -1e9;
    grid(function (t) {
      var a1 = S.side === "player" ? walkApyT(t) : walkApyP(t);  // the other side's walk-away
      var tt = { apy: a1, y: t.y, g: t.g, inc: t.inc, shape: t.shape };
      var u = uMe(tt);
      if (u > best) { best = u; bestT = tt; }
      var a2 = S.side === "player" ? walkApyP(t) : walkApyT(t);
      if ((S.side === "player" && a2 <= a1) || (S.side === "team" && a2 >= a1)) joint = Math.max(joint, uP(tt) + uT(tt));
    });
    bestT.apy = r1(bestT.apy); bestT.inc = r1(bestT.inc);
    return { best: best, bestT: bestT, joint: joint };
  }
  function score() {
    var d = S.done.deal, out = { parts: [] }, fr = frontier();
    out.fr = fr;
    var res, resNote;
    if (d) {
      var u = uMe(d); out.uMe = u; out.uThem = uThem(d);
      if (u < 0) { res = 0; resNote = "You took a deal worth less to your side than walking away. That's the one result worse than no deal."; }
      else { res = Math.round(40 * clamp(u / Math.max(fr.best, 0.01), 0, 1)); resNote = "You got " + pts(u) + " points. The most they would ever have given you was about " + pts(fr.best) + " points, at " + termsLine(fr.bestT) + "."; }
    } else {
      var lastT = S.theirs[S.theirs.length - 1];
      if (fr.best < 0) { res = 34; resNote = "There was no deal to be had. At every mix of pay, length, guarantees, incentives and structure, the most they could give was worse for you than walking away. Ending without a deal was the right result."; }
      else if (lastT && uMe(lastT) < 0) { res = 18; resNote = "No deal, and their last offer was below your walk-away, so walking was right. But a deal was possible: the most they'd have given was " + termsLine(fr.bestT) + "."; }
      else { res = 4; resNote = "No deal, but there was one to be made." + (lastT ? " Their last offer was worth " + pts(uMe(lastT)) + " points to you, more than walking away." : ""); }
    }
    out.parts.push(["The deal", res, 40, resNote]);
    var qs = S.moves.map(function (m) { return m.q == null ? 0 : m.q; });
    while (qs.length < 3) qs.push(0);
    var avg = qs.reduce(function (a, b) { return a + b; }, 0) / qs.length;
    out.parts.push(["Tactics and timing", Math.round(20 * clamp((avg + 1) / 3, 0, 1)), 20, "Average move rating " + avg.toFixed(1) + " on a scale from \u22121 (backfired) to 2 (strong). Each move is rated by when you used it, what you knew, and who you used it on."]);
    var info = 10, notes = [], learnedN = Object.keys(S.learned).length;
    info += Math.min(9, learnedN * 2.5);
    notes.push(learnedN ? "learned " + learnedN + " of their private facts" : "you didn't learn anything private about them");
    if (S.revealedWalk) { info -= 8; notes.push("gave away your walk-away"); }
    if (S.revealedWeak) { info -= 4; notes.push("gave away a weakness"); }
    if (S.lies) { info -= 6 * S.lies; notes.push(S.lies === 1 ? "misrepresented a fact" : "misrepresented facts " + S.lies + " times"); }
    out.parts.push(["Information", Math.round(clamp(info, 0, 20)), 20, cap1(notes.join("; ")) + "."]);
    var pr = 0, pn = [];
    if (S.first && S.first.who === "you") {
      if (S.first.far) { pr += 1; pn.push("your first offer was so far out it hurt you"); }
      else if (S.first.u >= 0.7) { pr += 5; pn.push("you anchored first and aimed high"); }
      else if (S.first.u >= 0.4) { pr += 3; pn.push("you made the first offer, but it could have been bolder"); }
      else { pr += 1; pn.push("your first offer was timid"); }
    } else { pr += 1; pn.push("they put the first number down, so their anchor framed the talks"); }
    var cs = [];
    for (var i = 1; i < S.mine.length; i++) cs.push(uMe(S.mine[i - 1]) - uMe(S.mine[i]));
    if (S.mine.length <= 1) pr += 2;
    else if (cs.some(function (x) { return x > 0.35; })) { pr += 1; pn.push("one concession was a big jump"); }
    else if (cs.length >= 2 && cs[cs.length - 1] <= cs[0] + 0.02) { pr += 5; pn.push("your concessions shrank as you went, which signals you're near your limit"); }
    else { pr += 2; pn.push("your concessions didn't shrink, which tells them there's more"); }
    if (d && fr.joint > 0) {
      var jr = clamp((uP(d) + uT(d)) / fr.joint, 0, 1);
      pr += Math.round(6 * jr);
      pn.push(jr > 0.85 ? "the deal left little value on the table for either side" : "a different mix of length, guarantees, incentives or structure would have made both sides better off");
    }
    var creative = {};
    S.moves.forEach(function (m) { if (["meso", "contingent", "structure", "trade", "label", "calibrated"].indexOf(m.card.t) >= 0 && m.q >= 1) creative[m.card.t] = 1; });
    var nc = Object.keys(creative).length;
    pr += Math.min(4, nc * 2);
    pn.push(nc ? "you used " + nc + " creative move" + (nc > 1 ? "s" : "") + " well" : "try the value-creating moves: several offers at once, incentives, cap structure, trades");
    out.parts.push(["Offers and strategy", pr, 20, cap1(pn.join("; ")) + "."]);
    out.total = out.parts.reduce(function (a, p) { return a + p[1]; }, 0);
    return out;
  }
  function verdict(apy) {
    var c = S.c, sp = Math.max(Math.log(c.stay[2] / c.stay[1]), 0.08);
    var m = 50 + 50 * Math.tanh(Math.log(apy / c.stay[1]) / sp / 1.5);
    return m >= 80 ? ["OVERPAID", "v-over"] : m >= 62 ? ["PLAYER-FRIENDLY", "v-pf"] : m >= 38 ? ["FAIR", "v-fair"] : m >= 20 ? ["TEAM-FRIENDLY", "v-tf"] : ["BARGAIN", "v-bar"];
  }

  function debrief() {
    var sc = score(), d = S.done.deal, c = S.c, st = sty();
    var w = el("section", "ar-debrief");
    var head = d ? "Deal: " + fmt(d.apy) + " a year, " + yrs(d.y) + ", " + d.g + "% guaranteed" + (d.inc ? ", +" + fmt(d.inc) + " incentives" : "") : (S.done.how === "they walked" ? "They walked out" : "No deal");
    var v = d ? verdict(d.apy) : null;
    var t = d || S.theirs[S.theirs.length - 1] || { y: 3, g: 45, inc: 0, shape: "flat", apy: c.stay[1] };
    var pMin = walkApyP(t), tMax = walkApyT(t);
    var lo = Math.min(pMin, tMax, c.stay[0], t.apy) * 0.85, hi = Math.max(pMin, tMax, c.stay[2], t.apy) * 1.12;
    var X = function (v) { return clamp((v - lo) / (hi - lo) * 100, 0, 100).toFixed(2) + "%"; };
    var zone = tMax > pMin;
    var groups = {};
    S.moves.forEach(function (m) { var g = T[m.card.t].group; groups[g] = (groups[g] || 0) + 1; });
    var room = sc.fr.best * (S.side === "player" ? S.Tp - S.out.apy : S.Wt - S.Tt);
    var roomLine = '<p class="ar-room ' + (room >= 0 ? "yes" : "no") + '"><span class="ar-k">How much room there was</span> ' +
      (room >= 0 ? "At the best possible terms, the two walk-aways overlapped by about <b>" + fmt(r1(room)) + "</b> a year." : "None. Even at the best possible terms, the two sides' walk-aways were about <b>" + fmt(r1(-room)) + "</b> a year apart.") +
      ' <span class="small">' + S.L.name + " level, " + randName(S.k).toLowerCase() + " randomness.</span></p>";
    w.innerHTML =
      '<div class="ar-result"><div><p class="kicker">' + esc({ accepted: "They accepted", "you accepted": "You accepted", "you walked": "You walked away", "they walked": "They walked away" }[S.done.how]) + "</p><h2>" + head + "</h2>" +
      (d ? '<p class="small">' + fmt(d.apy * d.y) + " total, " + fmt(d.apy * d.y * d.g / 100) + " guaranteed" + (d.shape !== "flat" ? ", " + SHAPES[d.shape].toLowerCase() : "") + ". To you: <b>" + pts(sc.uMe) + " points</b>. To them: <b>" + pts(sc.uThem) + " points</b>.</p>" : "") + "</div>" +
      '<div class="stamps ar-stamps"><div class="stamp ar-score"><span class="side">Score</span><span class="grade">' + sc.total + '</span><span class="side">of 100</span></div>' +
      (v ? '<div class="stamp verdict ' + v[1] + '">' + v[0] + "</div>" : "") + "</div></div>" +
      (v ? '<p class="small">The stamp is Fair Catch\'s quick read on the yearly pay alone, against the fair re-signing range of ' + fmt(c.stay[0]) + "\u2013" + fmt(c.stay[2]) + ".</p>" : "") +
      roomLine + '<p class="ar-style"><span class="ar-k">Who you were up against</span> <b>' + esc(st.name) + "</b>: " + esc(st.tell) + "." + (S.learned.style ? " You found that out." : "") + "</p>" +
      "<h3>Where the deal could land</h3><div class=\"ar-zone\">" +
      '<div class="ar-zone-track">' + (zone ? '<div class="ar-zone-fill" style="left:' + X(pMin) + ";width:calc(" + X(tMax) + " - " + X(pMin) + ')"></div>' : "") +
      '<div class="ar-band" style="left:' + X(c.stay[0]) + ";width:calc(" + X(c.stay[2]) + " - " + X(c.stay[0]) + ')"></div>' +
      '<i class="ar-z p" style="left:' + X(pMin) + '"><span>player\'s walk-away ' + fmt(pMin) + "</span></i>" +
      '<i class="ar-z t" style="left:' + X(tMax) + '"><span>team\'s limit ' + fmt(tMax) + "</span></i>" +
      (d ? '<i class="ar-z deal" style="left:' + X(d.apy) + '"><span>deal ' + fmt(d.apy) + "</span></i>" : "") + "</div>" +
      "<p class=\"small\">" + (zone ? "At " + yrs(t.y) + ", " + t.g + "% guaranteed" + (t.inc ? ", " + fmt(t.inc) + " in incentives" : "") + " and a" + (t.shape === "front" ? " front-loaded" : t.shape === "back" ? " back-loaded" : "n even") + " structure, any yearly pay in the shaded zone worked for both sides." : "At these terms there was no overlap: a different length, guarantee, incentive or structure was needed.") +
      " Both lines move when the terms change. The most they would ever have given you: <b>" + esc(termsLine(sc.fr.bestT)) + "</b>. Gray: Fair Catch's fair re-signing range.</p></div>" +
      "<h3>Your score</h3><div class=\"ar-parts\">" + sc.parts.map(function (p) {
        return '<div class="ar-part"><div class="ar-part-h"><b>' + p[0] + '</b><span class="mono">' + p[1] + " / " + p[2] + '</span></div><div class="ar-part-bar"><i style="--w:' + (p[1] / p[2] * 100).toFixed(1) + '%"></i></div><p class="small">' + esc(p[3]) + "</p></div>";
      }).join("") + "</div>" +
      (S.events.length ? "<h3>What happened along the way</h3><ul class=\"ar-list\">" + S.events.map(function (e) { return "<li>" + esc(e.text) + " <span class=\"small\">" + esc(e.note) + "</span></li>"; }).join("") + "</ul>" : "") +
      "<h3>The reveal</h3><div class=\"ar-reveal\">" +
      '<section class="ar-private player"><h4>The player\'s private facts</h4>' + privateHTML("player", true) + "</section>" +
      '<section class="ar-private team"><h4>The team\'s private facts</h4>' + privateHTML("team", true) + "</section></div>" +
      "<h3>Move by move</h3><p class=\"small\">You used " + Object.keys(groups).length + " of " + GROUP_ORDER.length + " kinds of moves: " + Object.keys(groups).map(function (g) { return g.toLowerCase() + " (" + groups[g] + ")"; }).join(", ") + ".</p><ol class=\"ar-review\">" + S.moves.map(function (m) {
        var q = m.q;
        return '<li><span class="ar-q q' + (q == null ? "n" : q) + '">' + (q == null ? "Move" : Q_LABEL[q]) + "</span> <b class=\"small\">" + esc(T[m.card.t].name) + "</b> <span class=\"small\">Round " + m.round + "</span><p>" + esc(m.card.text) + "</p>" +
          (m.offer ? '<p class="small mono">Offer: ' + esc(termsLine(m.offer)) + " (" + pts(uMe(m.offer)) + " pts to you)</p>" : "") + '<p class="small">' + esc(m.why || "") + "</p></li>";
      }).join("") + "</ol>" +
      '<div class="ar-go"><button type="button" class="ar-btn primary" id="ar-new2">Same client, new deal</button> ' +
      '<button type="button" class="ar-btn" id="ar-again">Replay this exact packet</button> ' +
      (S.level < 3 ? '<button type="button" class="ar-btn" id="ar-harder">Try ' + LEVELS[S.level].name + "</button> " : "") +
      '<button type="button" class="ar-btn" id="ar-swap">Switch sides</button> <button type="button" class="ar-btn" id="ar-new">New client</button></div>';
    V.cards.innerHTML = "";
    V.w.querySelector(".ar-turn").appendChild(w);
    V.w.querySelector(".ar-say-h").textContent = "The reveal";
    w.scrollIntoView({ behavior: still() ? "auto" : "smooth", block: "start" });
    if (!still()) requestAnimationFrame(function () { w.classList.add("in"); }); else w.classList.add("in");
    var keepCoach = S.coach;
    w.querySelector("#ar-new2").addEventListener("click", function () { start(c.id, null, S.random); });
    w.querySelector("#ar-again").addEventListener("click", function () { start(c.id, S.seed, S.random); S.coach = keepCoach; tableScreen(); });
    var h = w.querySelector("#ar-harder");
    if (h) h.addEventListener("click", function () { pick.level = S.level + 1; start(c.id, null, S.random); });
    w.querySelector("#ar-swap").addEventListener("click", function () { pick.side = S.side === "player" ? "team" : "player"; start(c.id, null, S.random); });
    w.querySelector("#ar-new").addEventListener("click", function () { setup(); root.scrollIntoView({ behavior: "auto", block: "start" }); });
  }
})();
