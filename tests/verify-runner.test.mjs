// tools/verify.mjs must never call something a pass that did not run. Each test uses its own small git repository.
import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';

const RUNNER = new URL('../tools/verify.mjs', import.meta.url);
const pass = n => `node -e "console.log('# pass ${n}')"`;
const checks = {
  ok: { run: pass(3), tests: true }, bad: { run: `node -e "console.log('AssertionError: 1 vs 2');process.exit(1)"` },
  empty: { run: pass(0), tests: true }, missing: { run: 'node -v', needs: 'no/such/file', setup: 'make it' }, absent: { run: 'node -v', exists: 'later' },
  slow: { run: 'node -e "setTimeout(()=>{},60000)"', timeout: 1 }, steps: { run: `node -e "console.log('all 4 steps passed');console.log('all 5 steps passed')"`, steps: 'all (\\d+) steps' },
  windows: { external: 'CI only' }, ci: { external: 'CI only', ci: '^win' }, build: { run: `node -e "require('fs').mkdirSync(process.argv[1],{recursive:true})" {out}` }, edits: { run: `node -e "require('fs').writeFileSync('src/new.mjs','1')"` },
  unit: { run: 'node --test --test-reporter=tap {files}', glob: 'tests/*.test.mjs', shards: 2, lane: 'u', tests: true },
};
const config = { name: 'demo', base: 'main', setup: 'nothing', checks, tiers: { quick: ['ok'], full: ['ok', 'windows'] },
  focus: { ignore: '\\.md$|^tools/', suites: [{ check: 'unit', match: '^tests/', run: 'node --test --test-reporter=tap {files}' }], rules: [{ match: 'style\\.mjs$', checks: ['ok'] }] } };

function repo(t) {
  const dir = mkdtempSync(path.join(tmpdir(), 'verify-')); t.after(() => rmSync(dir, { recursive: true, force: true }));
  const write = (f, s) => { mkdirSync(path.dirname(path.join(dir, f)), { recursive: true }); writeFileSync(path.join(dir, f), s); };
  const git = (...a) => execFileSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@example.invalid', '-c', 'commit.gpgsign=false', ...a], { cwd: dir, encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim();
  const commit = m => { git('add', '-A'); git('commit', '-qm', m); return git('rev-parse', 'HEAD'); };
  mkdirSync(path.join(dir, 'tools')); copyFileSync(RUNNER, path.join(dir, 'tools/verify.mjs')); write('tools/verify.json', JSON.stringify(config));
  write('src/core.mjs', 'export const two = 2;\n'); write('src/middle.mjs', "export { two } from './core.mjs';\n"); write('src/lonely.mjs', 'export const x = 1;\n');
  const uses = m => `import test from 'node:test';\nimport '../src/${m}.mjs';\ntest('${m}', () => {});\n`;
  write('tests/middle.test.mjs', uses('middle')); write('tests/other.test.mjs', "import test from 'node:test';\ntest('other', () => {});\n"); write('tests/third.test.mjs', "import test from 'node:test';\ntest('third', () => {});\n");
  git('init', '-qb', 'main'); const first = commit('start');
  const env = { ...process.env }; delete env.NODE_TEST_CONTEXT;                 // or the inner "node --test" reports to this one
  const run = (...a) => { const r = spawnSync(process.execPath, ['tools/verify.mjs', ...a], { cwd: dir, env, encoding: 'utf8' }); return { code: r.status, out: r.stdout, err: r.stderr }; };
  return { dir, write, git, commit, run, first };
}

test('pass, fail and the exit code', t => {
  const { run, first } = repo(t);
  let r = run('quick'); assert.equal(r.code, 0); assert.match(r.out, /PASS +ok .*3 passed/); assert.match(r.out, new RegExp(`${first.slice(0, 12)} \\(clean\\)`));
  r = run('bad'); assert.equal(r.code, 1); assert.match(r.out, /\| AssertionError: 1 vs 2/); assert.match(r.out, /VERDICT FAIL/);
  r = run('steps'); assert.equal(r.code, 0); assert.match(r.out, /9 steps passed in 2 parts/);
});
test('nothing collected and a check that hangs are failures', t => {
  const { run } = repo(t);
  let r = run('empty'); assert.equal(r.code, 1); assert.match(r.out, /no test ran/);
  r = run('slow'); assert.equal(r.code, 1); assert.match(r.out, /stopped after 1 s/);
});
test('what could not run is INCOMPLETE, never a pass', t => {
  const { run } = repo(t);
  let r = run('missing'); assert.equal(r.code, 2); assert.match(r.out, /NOT_RUN .*missing no\/such\/file; set-up: make it/);
  r = run('absent'); assert.equal(r.code, 2); assert.match(r.out, /not on this commit: later/);
  r = run('full'); assert.equal(r.code, 2); assert.match(r.out, /VERDICT INCOMPLETE \| 1\/2 passed/);
  r = run('no-such-tier'); assert.equal(r.code, 2); assert.match(r.err, /unknown tier or check/);
});
test('files that change during the run spoil the verdict', t => { const r = repo(t).run('edits'); assert.equal(r.code, 2); assert.match(r.out, /files changed while/); });
test('uncommitted changes get their own evidence', t => {
  const { run, write, dir } = repo(t); run('quick'); write('src/core.mjs', 'export const two = 3;\n');
  assert.match(run('quick').out, /with uncommitted changes/); assert.equal(readdirSync(path.join(dir, '.git/kpa-verify')).length, 2);
});
test('parts cover every file once', t => {
  const { run, dir, first } = repo(t), r = run('unit'); assert.equal(r.code, 0, r.out);
  const e = JSON.parse(readFileSync(path.join(dir, '.git/kpa-verify', first.slice(0, 12), 'unit.json'), 'utf8'));
  assert.deepEqual(e.results.map(x => x.id), ['unit-1/2', 'unit-2/2']); assert.equal(e.results.reduce((s, x) => s + x.tests, 0), 3);
  assert.deepEqual(e.results.flatMap(x => x.command.match(/tests\/\w+\.test\.mjs/g)).sort(), ['tests/middle.test.mjs', 'tests/other.test.mjs', 'tests/third.test.mjs']);
});
test('focus follows imports, and says when it finds no test', t => {
  const { run, write, commit, first } = repo(t);
  write('src/core.mjs', 'export const two = 1 + 1;\n'); let r = run('focus'); assert.equal(r.code, 0, r.out); assert.match(r.out, /1 changed files, 1 test files/); assert.match(r.out, /1 passed/);
  commit('core'); write('src/lonely.mjs', 'export const x = 2;\n'); commit('lonely');
  r = run('focus', '--base', first); assert.equal(r.code, 2); assert.match(r.out, /no test found for: src\/lonely\.mjs/);
  r = run('focus', '--files', 'src/style.mjs'); assert.equal(r.code, 0); assert.match(r.out, /PASS +ok/);
  write('README.md', 'x'); r = run('focus', '--base', 'HEAD'); assert.equal(r.code, 0); assert.match(r.out, /no code change/);
});
test('focus does not run everything because one file is used everywhere', t => {
  const { run, write, commit } = repo(t);
  write('src/api.mjs', "import './tensile.mjs';\n"); write('src/tensile.mjs', 'export const y = 1;\n');
  for (let i = 0; i < 20; i++) write(`tests/far${i}.test.mjs`, "import test from 'node:test';\nimport '../src/api.mjs';\ntest('far', () => {});\n");
  write('tests/tensile_http.test.mjs', "import test from 'node:test';\nimport '../src/api.mjs';\ntest('t', () => {});\n"); commit('api');
  const r = run('focus', '--files', 'src/tensile.mjs', '--dry'); assert.equal(r.code, 0, r.err);
  assert.match(r.out, /1 changed files, 1 test files/); assert.match(r.out, /20 more test files are reached only through src\/api\.mjs/); assert.match(r.out, /unit: tests\/tensile_http\.test\.mjs/);
});
test('an older checkout without the tool can be checked with the runner of another one', t => {
  const { git, dir, run } = repo(t), old = `${dir}-old`; t.after(() => rmSync(old, { recursive: true, force: true }));
  git('rm', '-rq', '--cached', 'tools'); git('commit', '-qm', 'without tools'); git('worktree', 'add', '-q', '--detach', old); git('checkout', '-q', '-f', 'HEAD~1');
  const r = spawnSync(process.execPath, [path.join(dir, 'tools/verify.mjs'), 'quick'], { cwd: old, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr); assert.match(r.stdout, /PASS +ok/);
  assert.equal(spawnSync(process.execPath, [path.join(dir, 'tools/verify.mjs'), 'build'], { cwd: old }).status, 0, 'build products have a place in a worktree');
  assert.ok(!r.stdout.includes(git('rev-parse', 'HEAD').slice(0, 12)), 'names the commit of the other checkout'); assert.equal(run('quick').code, 0);
});
test('a CI gate counts the newest run of each job, and a missing or running one is not a pass', { skip: process.platform === 'win32' }, t => {
  const { dir, git, first } = repo(t), bin = `${dir}-bin`; mkdirSync(bin); t.after(() => rmSync(bin, { recursive: true, force: true })); git('remote', 'add', 'origin', 'https://example.invalid/o/r.git');
  const gate = (...runs) => { writeFileSync(path.join(bin, 'gh'), `#!/bin/sh\ncase "$2" in repos/o/r/commits/${first}/check-runs*) echo '${JSON.stringify({ check_runs: runs.map(([name, status, conclusion], i) => ({ id: i, name, status, conclusion })) })}';; *) exit 1;; esac\n`, { mode: 0o755 });
    return spawnSync(process.execPath, ['tools/verify.mjs', 'ci'], { cwd: dir, env: { ...process.env, PATH: `${bin}:${process.env.PATH}` }, encoding: 'utf8' }).status; };
  assert.equal(gate(['win a', 'completed', 'success'], ['win a', 'completed', 'cancelled'], ['mac', 'completed', 'failure']), 0);
  assert.equal(gate(['win a', 'completed', 'failure'], ['win a', 'completed', 'success']), 0); assert.equal(gate(['win a', 'completed', 'success'], ['win a', 'completed', 'failure']), 1);
  assert.equal(gate(['win a', 'completed', 'success'], ['win b', 'in_progress', null]), 2); assert.equal(gate(['win a', 'completed', 'cancelled']), 2); assert.equal(gate(['mac', 'completed', 'success']), 2);
});
test('repeat runs a check again and again', t => { const r = repo(t).run('repeat', '3', 'ok'); assert.equal(r.code, 0); assert.match(r.out, /VERDICT PASS \| 3\/3/); });
test('repeat takes one test file too', t => { const r = repo(t).run('repeat', '2', 'tests/other.test.mjs'); assert.equal(r.code, 0, r.out); assert.match(r.out, /VERDICT PASS \| 2\/2/); });
test('a checkpoint carries the exact commit and only what ran there', t => {
  const { run, write, commit, dir, first } = repo(t); run('full');
  const h = run('handoff', '--done', 'A\nB', '--next', 'C'); assert.equal(h.code, 0, h.err);
  assert.match(h.out, new RegExp(`@ \`${first}\``)); assert.match(h.out, /- Done: A B\n/); assert.match(h.out, /INCOMPLETE `node tools\/verify\.mjs full`: ok 3 passed; not run: windows/); assert.match(h.err, /no remote branch/);
  const file = path.join(tmpdir(), `${path.basename(dir)}.md`); writeFileSync(file, `Some text\n${h.out}`); t.after(() => rmSync(file));
  let r = run('resume', file); assert.equal(r.code, 0); assert.match(r.out, /exactly this commit/);
  write('src/core.mjs', 'export const two = 4;\n'); assert.match(run('handoff', '--done', 'x', '--next', 'y').err, /commit first/); commit('more');
  r = run('resume', file); assert.equal(r.code, 2); assert.match(r.out, /1 ahead and 0 behind: the verdict does NOT apply/);
  assert.match(run('handoff', '--done', 'x', '--next', 'y').out, /nothing was verified/);
});
test('stale finds dead links, commits and different skill copies', t => {
  const { run, write, commit } = repo(t); assert.equal(run('stale').code, 0);
  write('README.md', '[a](gone.md) [b](src/core.mjs) `deadbee1`\n'); write('.claude/skills/s/SKILL.md', 'a'); write('.agents/skills/s/SKILL.md', 'b'); commit('docs');
  const r = run('stale'); assert.equal(r.code, 1); assert.match(r.out, /links 1, branches 0, commits 1, copies 1/);
});
