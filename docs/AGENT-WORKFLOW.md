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

- **PASS**: every check in that set ran and passed on that commit.
- **FAIL**: at least one check failed.
- **INCOMPLETE**: something could not run, for example the Windows installer on Linux. Never read this as a pass.

## What needs you or an independent reviewer

| Can run without supervision | Needs the owner | Needs an independent scientific review |
|---|---|---|
| All checks, repeats and checkpoints | Merge, release, licence, new dependency | New or changed method, formula, model or default |
| A draft PR that corrects documents | Tests with real laboratory files | Changed threshold, tolerance or expected value |
| Fixes that a failing test proves, as a draft PR | Starting a schedule or a paid service | Whether a reference case is really independent |
| Lists of flaky or slow tests | Changes to CI or permissions | Uncertainty, aggregation and pooling rules |

The reviewer must be a person, or a fresh session that did not write the change and gets only the diff, the claim and the sources. A `numeric` PASS is material for that review, not its result.

Could be automated later, in this order: the routines in [MAINTENANCE-ROUTINES.md](MAINTENANCE-ROUTINES.md); a fresh-session review of each draft PR; a check in CI that `AGENTS.md` still points at existing files. Do not automate merging, scientific acceptance or releases.

## Keeping the copies equal

The Library copy of `tools/verify.mjs` is the original; `tests/verify-runner.test.mjs` tests it in CI. To update another repository, copy that file. The skill and the block "Shared principles" in `AGENTS.md` are also the same everywhere. `tools/verify.json` and the rest of `AGENTS.md` belong to each repository.

Full output and JSON records stay in `.git/kpa-verify/` on the machine that ran the check. They are never committed. Delete that folder at any time.

Measurements and the inventory behind this design: [AGENT-WORKFLOW-BENCHMARK.md](AGENT-WORKFLOW-BENCHMARK.md).
