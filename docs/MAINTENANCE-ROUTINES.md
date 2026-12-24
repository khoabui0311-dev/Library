# Maintenance routines (draft, not active)

Nothing here is scheduled. The owner decides whether to start a routine and in which tool. Each block is a complete prompt for a fresh session.

**Rules for all four**
- Scope: one repository per run, named in the prompt. Read-only, unless the block allows one draft PR.
- One result place: a single issue titled `Maintenance: <routine>`. Update its description; do not add a comment when nothing changed. Create it only if a search for open *and* closed issues finds none.
- Fingerprint: `<routine>|<repository>|<file or test>|<kind>`. Skip a finding whose fingerprint is already in the issue. If the owner marked it "accepted", never raise it again.
- Stop when: the default branch has the same commit as in the last run; a draft PR of this routine is still open; another open PR changes the same file; the time limit is reached; or GitHub or a tool refuses access. Write one line and end. Do not look for other work.
- Never: change engines, tests, tolerances, workflows, permissions or data; rerun CI; merge; start another agent; use a paid service.
- Turn a routine off after four runs in a row without a useful finding.

## 1. Stale documents: monthly, at most 15 minutes

```text
In <repository>, on the default branch: git fetch origin "+refs/heads/*:refs/remotes/origin/*", then run
node tools/verify.mjs stale. Ignore history folders and records of finished work. For the documents that agents or
users are told to read (AGENTS.md, README, and files they link to), decide whether each finding misleads a reader.
At most one draft PR, Markdown files only, at most 5 files: correct or remove the wrong pointer, keep recorded results.
Run "stale" again and put both counts in the PR. Follow the rules at the top of docs/MAINTENANCE-ROUTINES.md in the Library.
```

## 2. Flaky tests: every two weeks, at most 30 minutes

```text
In <repository>: list CI runs of the last 14 days (gh api repos/OWNER/REPO/actions/runs?per_page=100&page=N). Take tests that failed
and then passed on the same commit (another attempt, or another job). Take at most 3, most frequent first.
For each: node tools/verify.mjs repeat 10 <test file> on that commit. Report passes out of 10, the first error line and
one likely cause. 10 passes out of 10 means "not reproduced", not "fixed". Do not change the test and do not add a retry.
Update the issue "Maintenance: flaky tests". Follow the rules at the top of docs/MAINTENANCE-ROUTINES.md in the Library.
```

## 3. CI efficiency: monthly, at most 20 minutes

```text
In <repository>: from the last 100 workflow runs, report for each workflow the number of runs, the median and longest
time of successful runs, the cancelled runs, and the longest time as a share of the job's time limit. Compare with the
table in the issue "Maintenance: CI". Report only a job above 80 % of its limit, a median that grew by more than 25 %
with at least 10 runs on each side, or the same tests running twice for one commit. For each, propose one change as
text with the expected saving, labelled "estimate". Do not edit workflows.
Follow the rules at the top of docs/MAINTENANCE-ROUTINES.md in the Library.
```

## 4. Performance: monthly, or before a release, at most 40 minutes

```text
In <repository>: use the default branch and the commit recorded in the issue "Maintenance: performance", in two separate
worktrees on the same machine. Run node tools/verify.mjs repeat 3 <check> for the slowest check of "numeric" and of "browser", old and
new alternately. Report the medians. Report a slowdown only if the median grew by more than 25 % and every new run is
slower than every old run; otherwise write "no change found". Name the first suspicious commit if git bisect finds it within
the time limit. Do not optimise anything. Follow the rules at the top of docs/MAINTENANCE-ROUTINES.md in the Library.
```

## Before starting one

1. Run its prompt once by hand and read the result.
2. Give it read access only, plus issues; add draft PRs only for routine 1.
3. Check for overlap with the three ChatGPT schedules recorded in [AGENTS-HISTORY.md](AGENTS-HISTORY.md).
4. Start with one routine. Suggested order: 2, 3, 1, 4.
