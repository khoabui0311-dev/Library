# Working with agents: owner guide

Every KPA repository has the same four things:

| File | Purpose |
|---|---|
| `AGENTS.md` | Short rules and a map. Codex and Claude Code both read it, so there is no `CLAUDE.md` (Claude Code would then ignore `AGENTS.md`) |
| `tools/verify.mjs` | One command that runs checks and prints a short verdict for an exact commit |
| `tools/verify.json` | Which checks this repository has |
| `.claude/skills/kpa-verify/`, `.agents/skills/kpa-verify/` | The same skill for Claude Code and for Codex: when to use which check and how to answer |

## What to type in a fresh session

| You want | Say |
|---|---|
| A quick answer | "Verify this repository." |
| A PR checked | "Verify PR 65." |
| Numbers checked | "Verify the numerical cases." |
| The release gate | "Run the full verification and tell me what is missing." |
| To continue tomorrow | "Hand over." Then, in the new session: "Resume PR 65." |

You get a verdict, the commit, what failed or did not run, and the next action.

- **PASS**: every check in that set ran and passed on that commit. This is a self-check by the session that ran it, not an acceptance.
- **FAIL**: at least one check failed.
- **INCOMPLETE**: something could not run, for example the Windows installer on Linux, a skipped test (shown as PARTIAL) or a file left out by a sparse checkout. Never read this as a pass.

## What needs you or an independent reviewer

| Can run without supervision | Needs the owner | Needs an independent scientific review |
|---|---|---|
| All checks, repeats and checkpoints | Merge, release, licence, new dependency | Numerical correctness: method, formula, threshold, tolerance, expected value |
| A draft PR that corrects documents | Tests with real laboratory files | Units, and the provenance shown with a result |
| Fixes that a failing test proves, as a draft PR | Starting a schedule or a paid service | Pooling, aggregation and uncertainty rules |
| Lists of flaky or slow tests | Changes to CI or permissions | Integrity of saved records, and scientific defaults |

The reviewer must be a person, or a fresh session that did not write the change and gets only the diff, the claim and the sources. A `numeric` PASS is material for that review, not its result. The session that wrote a change cannot approve it. To start a review, open a fresh session and say: "Review PR 65 independently at commit <sha>."

The researcher, not the tool or the agent, chooses models, fit windows, free and fixed parameters and physical assignments. A Library tool that was accepted does not need a second review in each app, but each app still tests how it uses the tool.

## Limits of the runner

- **State:** it names the commit and marks every uncommitted or untracked file. It does not see files that `.gitignore` excludes (`node_modules`, `.env`, `dist`) or the installed package versions. Browser checks therefore rebuild `dist` first.
- **Shell settings:** variables that can deselect tests or start another app (`NODE_OPTIONS`, `PYTEST_ADDOPTS`, `E2E_ONLY`, `APP_COMMAND` and similar) are not passed to the checks, and the runner names what it removed. Memory and certificate options in `NODE_OPTIONS` are kept. A check that needs one sets it under `env` in `verify.json`.
- **CI results:** counted only from GitHub Actions, only for this exact commit, and only when every job named in `verify.json` is there. A pull request run normally tests a merge with the base branch; it counts only while the base has nothing new.
- **Windows:** the tests of an earlier version of the runner ran with the Windows builds of Node 22 and Git under Wine on Linux: 22 passed, and 3 need a POSIX shell and were skipped. It has not been used on a real Windows computer, and no CI job runs it there. Keep one command below about 8,000 characters.
- **`focus`:** follows names, so it can miss tests. `full` is the gate.

Could be automated later, in this order: the routines in [MAINTENANCE-ROUTINES.md](MAINTENANCE-ROUTINES.md); a fresh-session review of each draft PR; a check in CI that `AGENTS.md` still points at existing files. Do not automate merging, scientific acceptance or releases.

## Keeping the copies equal

The Library copy of `tools/verify.mjs` is the original; `tests/verify-runner.test.mjs` tests it in CI. To update another repository, copy that file. The skill and the block "Shared principles" in `AGENTS.md` are also the same everywhere. `tools/verify.json` and the rest of `AGENTS.md` belong to each repository.

Full output and JSON records stay in `.git/kpa-verify/` on the machine that ran the check. They are never committed. Delete that folder at any time.

Measurements and the inventory behind this design: [AGENT-WORKFLOW-BENCHMARK.md](AGENT-WORKFLOW-BENCHMARK.md).
