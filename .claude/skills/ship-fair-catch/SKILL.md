---
name: ship-fair-catch
description: Merge an approved Fair Catch change, confirm it is live, and recover if the Cloudflare build fails.
---

# Ship Fair Catch

Only start when JC has said to merge or push this change.

1. Confirm `check-pages` passed, and that both checks on the pull request are green on its latest commit, merged with
   current `main`: "Tests and page check" (GitHub) and "Workers Builds: fair-catch" (Cloudflare). Never merge past a red one. If other pull requests are open,
   merge one at a time so a failure points to one change.
2. Merge. Note the commit id.
3. Watch the "Workers Builds: fair-catch" check on that `main` commit. It normally takes 10 to 14 minutes and
   Cloudflare's documented limit is 20. Use a reminder; don't poll in a loop.
4. When it passes, open the live page that changed and confirm the new text or number is there. A passed check
   alone is not proof. Then tell JC in one or two lines what a visitor sees now, with the link.
5. If it fails, the old site stays up. Tell JC that first. Then:
   - Get the last 30 lines of the build log (JC can copy them from the link on the check).
   - Took over 20 minutes: a stall or a build that has grown too slow.
   - Failed within 5 minutes: setup, dependencies or a missing data file.
   - Don't merge a guess. Reproduce it with a local build first.
6. If the live site is wrong after a good build, open a pull request that reverts the merge and ask JC to approve it.
