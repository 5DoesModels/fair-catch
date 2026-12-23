// Check the built site before it ships: run after a build.
//
//     node tests/check_site.js site/public [screenshot-folder]
//     node tests/check_site.js site/public --files-only      no browser needed
//
// Every page: links that go nowhere, and "NaN", "undefined" or "-0%" in the text.
// One of each page type, on a phone and a desktop: sideways scrolling, a page
// title or summary under a grade stamp or squeezed into a sliver, a main table
// with columns past the edge, a chart wider than the screen, script errors.
// Things to use: the search, arrow keys on charts and in name boxes, and the tools' examples.
// The whole site: a warning from 18,000 files, a failure past Cloudflare's limit of 20,000.
// The browser part needs Playwright: run "npm ci" and "npm run browser" in tests/ once.
const fs = require("fs"), http = require("http"), path = require("path");

const FILE_LIMIT = 20000, FILE_WARNING = 18000; // Cloudflare's free plan stops at 20,000
const SETTLE = 2500; // ms for opening animations to finish
const MIN_TEXT = 150; // px: narrower than this and the summary reads one word a line
const SIZES = { phone: { width: 390, height: 844 }, desktop: { width: 1366, height: 850 } };
const TYPES = { ".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".json": "application/json", ".svg": "image/svg+xml" };

const args = process.argv.slice(2), filesOnly = args.includes("--files-only");
const [folder = "site/public", shots] = args.filter((a) => !a.startsWith("--"));
const root = path.resolve(folder);
const problems = [];
const bad = (where, what) => problems.push(where + ": " + what);
const has = (p) => fs.existsSync(path.join(root, p));

function walk(dir, out = []) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const f = path.join(dir, e.name);
    if (e.isDirectory()) walk(f, out); else out.push(f);
  }
  return out;
}

function checkFiles() {
  const files = walk(root);
  const known = new Set(files.map((f) => "/" + path.relative(root, f).split(path.sep).join("/")));
  const found = (u) => known.has(u) || known.has(u.replace(/\/?$/, "/index.html")) || known.has(u + ".html");
  const dead = new Map();
  let pages = 0;
  for (const f of files) {
    if (!f.endsWith(".html")) continue;
    pages++;
    const rel = "/" + path.relative(root, f), html = fs.readFileSync(f, "utf8");
    for (const m of html.matchAll(/(?:href|src)="(\/[^"#?]*)/g)) {
      if (m[1].startsWith("//")) continue;
      let u = m[1]; try { u = decodeURI(u); } catch (e) { /* keep as written */ }
      if (!found(u) && !dead.has(u)) dead.set(u, rel);
    }
    const text = html.replace(/<(script|style)[\s\S]*?<\/\1>/g, " ").replace(/<[^>]*>/g, " ");
    const m = text.match(/\bNaN\b|\bundefined\b|(?<![\d.])[-\u2212]0(?:\.0+)?%/);
    if (m) bad(rel, 'shows "' + m[0] + '"');
  }
  for (const [u, from] of dead) bad(from, "links to " + u + ", which doesn't exist");
  console.log(pages + " pages and " + files.length + " files (" + Math.round(files.length / FILE_LIMIT * 100) + "% of Cloudflare's limit)");
  if (files.length > FILE_LIMIT) bad("site", files.length + " files. Cloudflare's free plan stops at " + FILE_LIMIT + " and won't publish more");
  else if (files.length >= FILE_WARNING) {
    const note = files.length + " files, past the " + FILE_WARNING + " warning line. Cloudflare's free plan stops at " + FILE_LIMIT + ". See the file limit notes in CLAUDE.md.";
    console.log("WARNING  " + note);
    if (process.env.GITHUB_ACTIONS) console.log("::warning title=File limit::" + note); // shows on the run's summary page
  }
}

// The folder with the longest name, since long names are what break a layout.
function longest(section, test = () => true) {
  const names = fs.readdirSync(path.join(root, section), { withFileTypes: true })
    .filter((e) => e.isDirectory() && has(`${section}/${e.name}/index.html`) && test(e.name)).map((e) => e.name);
  if (!names.length) { bad(section, "has no pages to check"); return null; }
  return `/${section}/${names.sort((a, b) => b.length - a.length || (a < b ? -1 : 1))[0]}/`;
}

function pageList() {
  const fixed = ["/", "/free-agents/", "/positions/wr/", "/teams/", "/builder/", "/compare/", "/tools/", "/arena/", "/track-record/", "/methods/"];
  for (const p of fixed) if (!has(p + "index.html")) bad(p, "is missing");
  const agent = (n) => fs.readFileSync(path.join(root, "free-agents", n, "index.html"), "utf8").includes('class="deal-head"');
  return [...fixed.filter((p) => has(p + "index.html")), longest("deals"), longest("free-agents", agent), longest("teams"), longest("players"), "/players/patrick-mahomes-qb/"].filter(Boolean);
}

// Runs in the page.
function look(minText) {
  const out = [];
  const extra = document.documentElement.scrollWidth - window.innerWidth;
  if (extra > 1) out.push("scrolls sideways by " + extra + "px");
  const board = document.getElementById("board"), wrap = board && board.closest(".table-wrap");
  if (wrap && wrap.scrollWidth - wrap.clientWidth > 1) out.push("has a main table cut off by " + (wrap.scrollWidth - wrap.clientWidth) + "px");
  for (const svg of document.querySelectorAll(".chart.in > svg")) {
    const r = svg.getBoundingClientRect();
    if (!r.width) continue;
    const label = '"' + svg.getAttribute("aria-label").split(".")[0] + '" chart';
    if (r.right > window.innerWidth + 1) out.push("has a " + label + " cut off by " + Math.round(r.right - window.innerWidth) + "px");
    for (const t of svg.querySelectorAll("text")) {
      const b = t.getBoundingClientRect();
      if (b.width && (b.right > window.innerWidth + 1 || b.left < -1)) { out.push("has words off the edge in the " + label + ': "' + t.textContent + '"'); break; }
    }
  }
  const tiny = [...document.querySelectorAll("body *")].find((e) => e.getClientRects().length && !e.closest("svg") &&
    [...e.childNodes].some((n) => n.nodeType === 3 && n.data.trim()) && parseFloat(getComputedStyle(e).fontSize) < 12);
  if (tiny) out.push('has text under 12px: "' + tiny.textContent.trim().slice(0, 40) + '"');
  const h1 = document.querySelector("h1");
  if (!h1) return out.concat("has no page title");
  const stamps = [...document.querySelectorAll(".stamp")].map((e) => e.getBoundingClientRect()).filter((r) => r.width);
  const next = h1.nextElementSibling;
  for (const [name, el] of [["title", h1], ["summary", next && next.matches("p") ? next : null]]) {
    if (!el || !el.textContent.trim()) continue;
    const range = document.createRange(); range.selectNodeContents(el);
    const lines = [...range.getClientRects()].filter((r) => r.width);
    if (el.textContent.trim().length > 25 && el.getBoundingClientRect().width < minText) out.push(name + " is squeezed to " + Math.round(el.getBoundingClientRect().width) + "px wide");
    if (lines.some((a) => stamps.some((s) => Math.min(a.right, s.right) - Math.max(a.left, s.left) > 2 && Math.min(a.bottom, s.bottom) - Math.max(a.top, s.top) > 2))) out.push(name + " runs under a stamp");
  }
  return out;
}

// What a visitor types, and the entry that must come first.
const SEARCHES = [["jsn", "Jaxon Smith-Njigba"], ["pat mahomes", "Patrick Mahomes"], ["mahommes", "Patrick Mahomes"], ["dead cap", "Dead money"],
  ["qb", "Quarterbacks"], ["chiefs", "Kansas City Chiefs"], ["kc", "Kansas City Chiefs"], ["josh allen", "Josh Allen"], ["salary cap", "Salary cap"]];

async function checkUse(browser, base) {
  const page = await browser.newPage({ viewport: SIZES.desktop }), type = (sel, text) => page.fill(sel, "").then(() => page.type(sel, text));
  page.on("pageerror", (e) => bad("search and tools", "script error: " + e.message));
  await page.goto(base + "/");
  await page.keyboard.press("/");
  for (const [q, want] of SEARCHES) {
    await type("#pal-q", q);
    const got = await page.waitForSelector("#pal-r li[role=option]", { timeout: 5000 }).then((el) => el.evaluate((e) => e.firstChild.textContent)).catch(() => "nothing");
    if (got !== want) bad("search", '"' + q + '" finds ' + got + " first, not " + want);
  }
  const lost = await page.evaluate(() => fetch("/data/search.json").then((r) => r.json()).then((d) => {
    const names = new Set(d.map((x) => x[0]));
    return Object.entries(FC.nicknames).filter((x) => !names.has(x[1])).map((x) => x.join(" -> "));
  }));
  // a retired player can drop out of the data, so this warns and doesn't stop a release
  if (lost.length) console.log("WARNING  search nicknames (site/static/find.js) that lead nowhere: " + lost.join(", "));

  const boxes = [["/builder/", "#b-player", "#b-suggest", "#b-result"], ["/compare/", "#cmp-1", "#cmp-1-list", "#cmp-out"]];
  for (const [url, box, list, result] of boxes) {
    await page.goto(base + url);
    if (!await page.waitForSelector(result + " table", { timeout: 5000 }).catch(() => null)) { bad(url, "doesn't open with an example"); continue; }
    await type(box, "allen");
    await page.waitForSelector(list + " li[role=option]");
    await page.keyboard.press("ArrowDown");
    const want = await page.$eval(list + " .active", (e) => e.firstChild.textContent.trim());
    await page.keyboard.press("Enter");
    if (!(await page.inputValue(box)).startsWith(want) || !(await page.textContent(result)).includes(want)) bad(url, "arrow keys and Enter don't pick " + want);
  }

  await page.goto(base + "/positions/wr/");
  await page.focus(".chart > svg:not(.ph)");
  await page.keyboard.press("ArrowRight");
  await page.waitForTimeout(200);
  if (!await page.isVisible("#tip")) bad("/positions/wr/", "arrow keys don't read the chart");
  const stops = await page.$$eval(".chart [tabindex='0'], .chart a:not([tabindex='-1'])", (all) => all.filter((e) => e.getClientRects().length).length);
  if (stops !== 1) bad("/positions/wr/", "the chart takes " + stops + " presses of Tab to pass");
  await page.close();
}

async function checkLayout() {
  const { chromium } = require("playwright");
  const server = http.createServer((q, r) => {
    let f = path.join(root, decodeURI(q.url.split("?")[0]));
    if (f.endsWith(path.sep)) f = path.join(f, "index.html");
    fs.readFile(f, (e, d) => { r.writeHead(e ? 404 : 200, { "content-type": TYPES[path.extname(f)] || "application/octet-stream" }); r.end(e ? "" : d); });
  });
  await new Promise((ok) => server.listen(0, "127.0.0.1", ok));
  const base = "http://127.0.0.1:" + server.address().port, browser = await chromium.launch(), pages = pageList();
  if (shots) fs.mkdirSync(shots, { recursive: true });
  for (const [size, viewport] of Object.entries(SIZES)) {
    const context = await browser.newContext({ viewport, isMobile: size === "phone", hasTouch: size === "phone", deviceScaleFactor: 2 });
    // Web fonts come from Google. Without them the check still runs, on fallback fonts.
    const queue = pages.slice();
    await Promise.all([1, 2, 3, 4].map(async () => {
      for (let p; (p = queue.shift());) {
        const page = await context.newPage(), where = p + " on " + size;
        page.on("pageerror", (e) => bad(where, "script error: " + e.message));
        page.on("response", (r) => { if (r.url().startsWith(base) && r.status() >= 400) bad(where, "couldn't load " + r.url().slice(base.length)); });
        try {
          await page.goto(base + p, { waitUntil: "load", timeout: 45000 });
          await page.waitForTimeout(SETTLE);
          for (const w of await page.evaluate(look, MIN_TEXT)) bad(where, w);
          if (shots) await page.screenshot({ path: path.join(shots, (p.replace(/^\/|\/$/g, "").replace(/\//g, "-") || "home") + "-" + size + ".png") });
        } catch (e) { bad(where, "didn't open: " + e.message.split("\n")[0]); }
        await page.close();
      }
    }));
    await context.close();
  }
  await checkUse(browser, base).catch((e) => bad("search and tools", e.message.split("\n")[0]));
  await browser.close(); server.close();
  console.log(pages.length + " page types checked on phone and desktop");
}

(async () => {
  if (!has("index.html")) { console.error("No built site at " + root); process.exit(2); }
  if (!filesOnly) await checkLayout(); // first, so layout problems top the list
  checkFiles();
  problems.slice(0, 40).forEach((p) => console.log("PROBLEM  " + p));
  if (problems.length > 40) console.log("...and " + (problems.length - 40) + " more");
  console.log(problems.length ? problems.length + " problems" : "All clear");
  process.exit(problems.length ? 1 : 0);
})();
