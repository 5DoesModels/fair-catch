---
name: check-pages
description: Check Fair Catch pages on phone and desktop before opening a pull request that touches pages, CSS or JavaScript.
---

# Check pages

1. For each CSS class you added or changed, search `pipeline/` and `site/static/` for its name. If another
   page type uses it, rename yours or scope it to its own container.
2. Build the site (reuse `cache/`), then run `python -m pytest tests` and
   `python tests/check_share_photo.py site/public`.
3. Run `node tests/check_site.js site/public <screenshot-folder>`. It reads every page for dead links and for
   "NaN", "undefined" or "-0.0%", then opens one of each page type on a phone and a desktop and looks for sideways
   scrolling, a title or summary that is squeezed or under a grade stamp, and script errors. It also warns from 18,000 files;
   that doesn't stop a release, so tell JC when you see it.
   When you add a page type, add it to `pageList()`. When a layout bug gets past it, add a check for that bug.
4. Look at the screenshots of every page type you changed, after animations settle (about 3 seconds).
   Compare with the live site. Ask of each: is the answer visible first, does it match the look in CLAUDE.md,
   would a fan with no contract knowledge understand it.
5. Try the changed controls with a keyboard, and with blank, zero and huge values.
6. Put before and after screenshots of phone and desktop in the shared folder and link them for JC.

Fix what you find and rerun only the failing check.
