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
- **INCOMPLETE**: something could not run, for example the Windows installer on Linux. Never read this as a pass.

## What needs you or an independent reviewer

| Can run without supervision | Needs the owner | Needs an independent scientific review |
|---|---|---|
| All checks, repeats and checkpoints | Merge, release, licence, new dependency | Numerical results: method, formula, default, threshold, tolerance, expected value |
| A draft PR that corrects documents | Tests with real laboratory files | Units, and the provenance shown with a result |
| Fixes that a failing test proves, as a draft PR | Starting a schedule or a paid service | Comparisons: pooling, aggregation and uncertainty rules |
| Lists of flaky or slow tests | Changes to CI or permissions | Integrity of saved data |

The reviewer must be a person, or a fresh session that did not write the change and gets only the diff, the claim and the sources. A `numeric` PASS is material for that review, not its result. The session that wrote a change cannot approve it. To start a review, open a fresh session and say: "Review PR 65 independently at commit <sha>."

The owner chooses scientific models, parameters and methods; in an app, the researcher who uses it does. A Library tool without an independent review may be used experimentally if its status is shown; it is not scientifically qualified. Each app tests how it uses the tool. (Confirmed by the owner on 24 December 2026.)

## Limits of the runner

- **State:** it compares every file with the commit, also files that Git was told to skip. A file of the commit that is missing gives INCOMPLETE. It does not see what the repository's own `.gitignore` excludes (`node_modules`, `dist`) or the installed package versions, except files that steer tests (`conftest.py`, `.env`, test settings). Browser checks rebuild `dist` first.
- **Environment:** checks get a short list of shell variables. If a check needs another one, name it under `pass` in `verify.json`, and only if it cannot select tests or another app.
- **Skips:** a skipped, deselected, "todo" or expected-to-fail test gives INCOMPLETE unless `expect` in `verify.json` names it. A skipped group of Node tests counts too, although Node itself reports "skipped 0". For pytest and Vitest each requested file must give a result. Node does not report results by file; there the runner only checks that the files exist. For browser scripts it reads the number of steps that the script prints.
- **Stopped runs:** the record is written after each check. A run that is stopped keeps the results it had, names the checks without a result, and is never a PASS. The next run of the same command at the same state still shows it.
- **CI results:** counted only from GitHub Actions, only for this exact commit, only when GitHub gave all results that it announced, and only when every job named in `verify.json` passed. All attempts are read; a pass after a failed attempt is marked. GitHub also says "cancelled" when a job ran into its time limit: the runner reads the message of the job. A time limit counts as a failed attempt; a run that a newer one replaced says nothing; without a clear message the runner reports the cancellation and claims no reason. A pull request run counts only while its base has nothing new and was not changed.
- **Protection against accidents, not against sabotage:** someone who changes `verify.json`, the runner or the installed tools can still get a PASS. A review looks at those files.
- **Windows:** the runner's tests ran with the Windows builds of Node 22 and Git under Wine on Linux (see the PR for the last result). It has not been used on a real Windows computer, and no CI job runs it there. Keep one command below about 8,000 characters.
- **`focus`:** follows names, so it can miss tests. `full` is the gate.

Could be automated later, in this order: the routines in [MAINTENANCE-ROUTINES.md](MAINTENANCE-ROUTINES.md); a fresh-session review of each draft PR; a check in CI that `AGENTS.md` still points at existing files. Do not automate merging, scientific acceptance or releases.

## Keeping the copies equal

The Library copy of `tools/verify.mjs` is the original; `tests/verify-runner.test.mjs` tests it in CI. To update another repository, copy that file. The skill and the block "Shared principles" in `AGENTS.md` are also the same everywhere. `tools/verify.json` and the rest of `AGENTS.md` belong to each repository.

Full output and JSON records stay in `.git/kpa-verify/` on the machine that ran the check. They are never committed. Delete that folder at any time.

Measurements and the inventory behind this design: [AGENT-WORKFLOW-BENCHMARK.md](AGENT-WORKFLOW-BENCHMARK.md).
