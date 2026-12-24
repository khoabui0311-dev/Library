# Agent workflow: inventory and measurements

Measured on 24 December 2026 in one Linux container (4 processors, Python 3.13, Node 22, Chromium 159). Times are single runs unless a number of runs is given. Commits: Library `c063f97`, VitriFit c1db493, KPA Electrochemistry 604caf1 (candidate; `main` has no app), PolyLab f6a132c.

## Inventory before this change

| Repository | Agent instructions | Checks | How work was resumed |
|---|---|---|---|
| Library | `AGENTS.md`, 7.8 KB. The second half contradicts the first (roles, claims and gates that the first half cancels) and asks for `ROADMAP.md`, `CATALOG.md` and `MANIFEST.json`: 194 KB more | `tools/run_tests.sh`, CI on each PR | Issues and PR texts |
| VitriFit | None | Commands only in CI files and old notes; 33 browser scripts in `validation/` | `RESUME.md`: all 12 branches it names are gone. Issue #39: 46 comments, 133,000 characters |
| KPA Electrochemistry | `AGENTS.md`, 1.8 KB, clear | Commands in `AGENTS.md` and `app.yml` | `PLAN.md` and stacked PRs |
| PolyLab | None | npm scripts, 34 KB `VALIDATION_REPORT.md` | `PROGRESS.md`: describes 1.3.0-rc.1, the code is 1.4.0-rc.1 |

No repository had a skill, a common verdict or a checkpoint format.

**Unnecessary work found**
- VitriFit's `Project checks` run the whole suite four times per PR push (two systems, two Python versions). Successful runs took 24 minutes (median of 16). PR #65 already works on this; nothing here changes CI.
- PolyLab: 77 of the last 96 `Visual preview validation` runs were cancelled.
- `node tools/verify.mjs stale` finds 55 dead references in VitriFit (28 links, 27 branches) and none in the other three. In VitriFit it also lists 36 commits that are not in that repository; some may be Library commits.
- Test output that nobody reads: KPA's unit tests print 38 KB when they all pass.

## Checks: time and output

The same tests ran before and after: the pass counts are equal.

| Release set on Linux | Tests and steps | Before | After | Output before | Output after |
|---|---|---|---|---|---|
| Library `full` | 987 pytest, all Node scripts | 242 s | 125 s | 6.6 KB | 0.4 KB |
| VitriFit `full` | 3078 passed and 4 expected failures, 9 browser scripts, web build | 478 s | 246 s | 16.9 KB | 1.4 KB |
| KPA `full` | 173 unit tests, 100 browser steps, package | 106 s | 73 s | 47.2 KB | 1.0 KB |
| PolyLab `full` | 165 unit tests, 53 browser steps, build | 41 s | 26 s (one flaky check stopped 2 s early) | 10.0 KB | 1.1 KB |

| Smaller sets | Library | VitriFit | KPA | PolyLab |
|---|---|---|---|---|
| `quick` | 39 s | 14 s | 26 s | 5 s |
| `numeric` | 30 s | 14 s, 360 tests | 19 s | 1 s |
| `browser` | 71 s | 128 s | 45 s | 22 s |

VitriFit's test suite alone went from 349 s to 102 s. Four parts were *slower* than one process at first, because each part started four maths threads; with one thread per part they are faster. Another program ran for about two minutes during the 349 s run. The Library time was measured before the one-thread setting was added there. KPA's `package` check failed in the timed run because of a mistake in the new settings; corrected, it passes in 0.7 s.

"Before" is the sum of the commands run one after the other. The saving comes from running independent parts side by side. On a machine with fewer processors it is smaller.

## Fresh sessions: tokens

Each line is the median of three new headless Claude Code sessions with the same model, the same prompt and the same machine. "Before" is the repository without the new files. MCP servers, web access, editing and subagents were off. The counts come from the usage report of the session, not from an estimate.

| Task | | Before | After |
|---|---|---|---|
| PolyLab: "Verify types, unit tests and browser workflows" | Context at the end | 39,500 tokens | 26,500 tokens |
| | of which before the first action | 22,000 | 23,400 |
| | Tool output read | 39,600 characters | 2,400 characters |
| | Input tokens, all requests added | 123,000 | 127,000 |
| | Output tokens | 1,660 | 940 |
| | Time | 57 s | 42 s |
| VitriFit: "Verify one uncommitted change" (a planted error) | Context at the end | 34,100 tokens | 32,300 tokens |
| | of which before the first action | 22,000 | 23,400 |
| | Tool output read | 25,500 characters | 15,400 characters |
| | Input tokens, all requests added | 115,000 | 112,000 |
| | Output tokens | 1,690 | 2,030 |
| | Time | 54 s | 56 s |

**What this shows**
- Verifying a whole repository leaves much more room in the context: beyond the fixed start, 3,200 tokens were added instead of 17,400. This matters when verification is one step of a longer session.
- The input tokens added over all requests did not fall: the sessions made one more request. So this is *not* evidence of a lower bill.
- Checking one small change costs about the same. All six sessions found the planted error. The benefit there is the fixed form: every "after" answer named the commit, what did not run, and the need for a scientific review.
- The new instructions and the skill's description add 1,300 tokens to the start of every session.
- All six "after" sessions used the skill without being told to.

An earlier set was thrown away: Claude Code does not load `AGENTS.md` in the temporary folder that was used first. After the measurement one line of the skill changed: it now asks for several sets in one command, to save the extra request.

## Problems the new command found in existing tests

Nothing was changed; each needs its own small PR.

1. **PolyLab `e2e:human` is flaky.** It passed 4 of 10 times through the runner and 4 of 10 times when started directly. `e2e/human.e2e.mjs:156` reads the ratio field (`0.9`, expected `0.91`) without waiting for it to update.
2. **Library `tests/test_shared_graph.py`** needs a browser at exactly `/usr/bin/chromium` and ignores `CHROMIUM_PATH`. It fails on any machine that has Chromium elsewhere, and passes 3 of 3 times when that path exists.
3. **VitriFit `RESUME.md`** sends a new session to 12 branches that no longer exist.

## Limits

- Three sessions per case and two tasks are a small sample. Differences below about 20 % mean nothing here.
- Codex was not measured: it is not installed here and `developers.openai.com` is blocked. The skill follows the open Agent Skills format; its location `.agents/skills` comes from OpenAI's documentation as shown in search results.
- Windows was not tested. The runner has code for Windows, but it has only run on Linux.
- Token counts are not quota or price: cached input counts differently. No saving in quota is claimed.

**Note, 2026-12-24.** These numbers were measured with the first version of the runner. Since then a single browser check also rebuilds `dist` first, so it takes longer than before. The numbers were not measured again.
