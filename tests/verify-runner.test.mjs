// tools/verify.mjs must never call something a pass that did not run. Each test uses its own small git repository.
import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';

const RUNNER = process.env.VERIFY_RUNNER || new URL('../tools/verify.mjs', import.meta.url), POSIX = { skip: process.platform === 'win32' };
const pass = n => `node -e "console.log('# pass ${n}')"`;
const checks = {
  ok: { run: pass(3), tests: true }, bad: { run: `node -e "console.log('AssertionError: 1 vs 2');process.exit(1)"` },
  empty: { run: pass(0), tests: true }, missing: { run: 'node -v', needs: 'no/such/file', setup: 'make it' }, absent: { run: 'node -v', exists: 'later' },
  slow: { run: 'node -e "setTimeout(()=>{},60000)"', timeout: 1 }, steps: { run: `node -e "console.log('all 4 steps passed');console.log('all 5 steps passed')"`, steps: 'all (\\d+) steps' },
  windows: { external: 'CI only' }, ci: { external: 'CI only', ci: ['^win a$', '^win b$'] }, head: { external: 'CI only', ci: '^win a$', ciHead: true }, any: { external: 'CI only', ci: '^win' }, build: { run: `node -e "require('fs').mkdirSync(process.argv[1],{recursive:true})" {out}` }, edits: { run: `node -e "require('fs').writeFileSync('src/new.mjs','1')"` },
  flaky: { run: `node -e "const fs=require('fs'),f='.git/ran',n=fs.existsSync(f);fs.writeFileSync(f,'');if(!n)console.log('AssertionError: first');process.exit(n?0:1)"` },
  make: { run: 'node src/make.mjs' }, page: { run: `node -e "console.log(require('fs').readFileSync('.git/built','utf8'))"`, after: 'make' },
  options: { run: `node -e "process.exit(process.env.PYTEST_ADDOPTS||process.env.PYTHONOPTIMIZE?1:0)"` }, liar: { run: `node -e "console.log('# pass 2');console.log('# fail 1')"`, tests: true }, python: { run: '{python} -V' },
  skips: { run: `node -e "console.log(process.argv[1])" "=== 31 passed, 2 skipped in 0.10s ==="`, tests: true }, skipsNode: { run: `node -e "console.log('# pass 3');console.log('# skipped 1')"`, tests: true },
  skipsVitest: { run: `node -e "console.log('      Tests  3 passed | 1 skipped (4)')"`, tests: true }, only: { run: `node -e "process.exit(process.env.E2E_ONLY||process.env.APP_COMMAND||process.env.APP_PATH||process.env.PYTEST_PLUGINS?1:0)"` },
  nodeOptions: { run: `node -e "process.exit(process.env.NODE_OPTIONS==='--max-old-space-size=512'?0:1)"` },
  server: { run: `node -e "const c=require('child_process').spawn(process.execPath,['-e','setTimeout(()=>{},60000)'],{stdio:'ignore'});require('fs').writeFileSync('.git/pid',''+c.pid);c.unref()"` },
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
test('a CI gate: every named job, this exact commit, the newest result', POSIX, t => {
  const { dir, git, first } = repo(t), bin = `${dir}-bin`; mkdirSync(bin); t.after(() => rmSync(bin, { recursive: true, force: true })); git('remote', 'add', 'origin', 'https://example.invalid/o/r.git');
  // each run: [job, conclusion, other fields]; "behind" is what GitHub says about the base branch
  const gate = (runs, { check = 'ci', behind = 0, pageSize = 100, missing = 0 } = {}) => {
    const flows = runs.map((r, i) => ({ id: 100 + i, event: 'push', head_sha: first, pull_requests: [], ...r[2]?.flow }));
    const jobs = runs.map(([name, conclusion, more], i) => { const { flow, ...rest } = more || {}; return { id: i, name, status: conclusion ? 'completed' : 'in_progress', conclusion, head_sha: first, app: { slug: 'github-actions' }, details_url: `https://github.com/o/r/actions/runs/${100 + i}/job/${i}`, ...rest }; });
    const put = (f, key, all) => { for (let p = 1; p <= Math.ceil(all.length / pageSize) + 1; p++) writeFileSync(path.join(bin, `${f}${p}`), JSON.stringify({ total_count: all.length + (key === 'check_runs' ? missing : 0), [key]: all.slice((p - 1) * pageSize, p * pageSize) })); };
    put('jobs', 'check_runs', jobs); put('flows', 'workflow_runs', flows);
    writeFileSync(path.join(bin, 'gh'), `#!/bin/sh\np=\${2##*page=}\ncase "$2" in repos/o/r/commits/${first}/check-runs*) cat ${bin}/jobs$p;; repos/o/r/actions/runs?head_sha=${first}*) cat ${bin}/flows$p;; repos/o/r/compare/main...${first}) echo ${behind};; *) exit 1;; esac\n`, { mode: 0o755 });
    const r = spawnSync(process.execPath, ['tools/verify.mjs', check], { cwd: dir, env: { ...process.env, PATH: `${bin}:${process.env.PATH}` }, encoding: 'utf8' }); return r.status; };
  const a = ['win a', 'success'], b = ['win b', 'success'], pr = { flow: { event: 'pull_request', pull_requests: [{ base: { ref: 'main' } }] } };
  assert.equal(gate([a, b]), 0); assert.equal(gate([a, b, ['mac', 'failure']]), 0, 'jobs that are not named do not count');
  assert.equal(gate([a]), 2, 'a named job that never started'); assert.equal(gate([]), 2);
  assert.equal(gate([a, b, ['win a', 'cancelled']]), 0); assert.equal(gate([a, ['win b', 'cancelled']]), 2); assert.equal(gate([a, ['win b', 'skipped']]), 2);
  assert.equal(gate([['win a', 'failure'], b, a]), 0); assert.equal(gate([a, b, ['win a', 'failure']]), 1); assert.equal(gate([['win a', 'failure'], b, ['win a', 'cancelled']]), 1);
  assert.equal(gate([a, b, ['win a', null]]), 2, 'a newer run has not finished');
  assert.equal(gate([['win a', 'failure'], b], { check: 'any' }), 1, 'one pattern, several jobs: each counts'); assert.equal(gate([a, b], { check: 'any' }), 0);
  assert.equal(gate([a, ['win b', 'success', { head_sha: 'f'.repeat(40) }]]), 2, 'another commit'); assert.equal(gate([a, ['win b', 'success', { flow: { head_sha: 'f'.repeat(40) } }]]), 2);
  assert.equal(gate([a, ['win b', 'success', { app: { slug: 'other' } }]]), 2, 'another app');
  assert.equal(gate([...Array(5).fill(['mac', 'success']), a, b], { pageSize: 3 }), 0, 'reads all pages'); assert.equal(gate([a, b, ['mac', 'success'], ['win a', 'failure']], { pageSize: 3 }), 1);
  assert.equal(gate([['win a', 'success', pr], ['win b', 'success', pr]]), 0, 'a merge with a base that has nothing new is this commit');
  assert.equal(gate([['win a', 'success', pr], ['win b', 'success', pr]], { behind: 2 }), 2, 'a merge with a newer base is not'); assert.equal(gate([['win a', 'success', pr]], { behind: 2, check: 'head' }), 0, 'unless the workflow checks out the head');
  assert.equal(gate([a, b], { missing: 1 }), 2, 'GitHub announced more jobs than it listed');
  writeFileSync(path.join(dir, 'new.txt'), 'x'); assert.equal(gate([a, b]), 2, 'uncommitted changes');
});
test('files with unusual names, links and repositories inside are part of the state', POSIX, t => {
  const { run, write, dir, git } = repo(t), id = () => run('quick').out.match(/changes, (\w+)/)?.[1], ids = new Set();
  write('độ bền "1".dat', '1'); ids.add(id()); write('độ bền "1".dat', '2'); ids.add(id());
  symlinkSync('nowhere', path.join(dir, 'link')); ids.add(id());
  mkdirSync(path.join(dir, 'inner')); execFileSync('git', ['init', '-q'], { cwd: path.join(dir, 'inner') }); write('inner/a', '1'); ids.add(id());
  assert.ok(!ids.has(undefined)); assert.equal(ids.size, 4);
  for (const f of ['inner', 'link', 'độ bền "1".dat']) rmSync(path.join(dir, f), { recursive: true }); git('update-index', '--assume-unchanged', 'src/core.mjs'); assert.match(run('quick').out, /\(clean\)/); write('src/core.mjs', 'changed'); assert.ok(id(), 'a change hidden from git status');
});
test('a repository git cannot read gives no verdict', t => { const { run, dir } = repo(t); writeFileSync(path.join(dir, '.git/index'), 'junk'); const r = run('quick'); assert.equal(r.code, 2); assert.match(r.err, /nothing is verified/); });
test('files of the commit that are missing but hidden from git status give no pass', t => {
  for (const hide of [g => g('update-index', '--assume-unchanged', 'tests/broken.test.mjs'), g => g('update-index', '--skip-worktree', 'tests/broken.test.mjs'), g => g('sparse-checkout', 'set', '--no-cone', '/*', '!/tests/broken.test.mjs')]) {
    const { run, write, commit, git, dir } = repo(t); write('tests/broken.test.mjs', "import test from 'node:test';\ntest('b', () => { throw new Error('x'); });\n"); commit('broken');
    assert.equal(run('unit').code, 1); hide(git); rmSync(path.join(dir, 'tests/broken.test.mjs'), { force: true }); assert.equal(git('status', '--porcelain'), '');
    const r = run('unit'); assert.equal(r.code, 2, r.out); assert.doesNotMatch(r.out, /\(clean\)/); assert.match(r.out, /1 file\(s\) of this commit are not in this checkout.*broken/);
    assert.match(run('handoff', '--done', 'a', '--next', 'b').err, /not complete/);
  }
});
test('focus sees an edit that is hidden from git status', t => { const { run, write, git } = repo(t); git('update-index', '--assume-unchanged', 'src/core.mjs'); write('src/core.mjs', 'export const two = 3;\n'); assert.match(run('focus', '--dry').out, /unit: tests\/middle\.test\.mjs/); });
test('skipped tests did not run: INCOMPLETE, also in the checkpoint', t => {
  const { run } = repo(t); for (const c of ['skips', 'skipsNode', 'skipsVitest']) { const r = run(c); assert.equal(r.code, 2, r.out); assert.match(r.out, /PARTIAL .*skipped/); assert.match(r.out, /VERDICT INCOMPLETE/); }
  assert.match(run('handoff', '--done', 'a', '--next', 'b').out, /INCOMPLETE .*skips.*31 passed, 2 skipped/);
});
test('staged, unstaged and untracked changes are all dirty', t => {
  const { run, write, git } = repo(t);
  for (const change of [() => write('src/core.mjs', 'a'), () => git('add', '-A'), () => { git('stash', '-q'); write('src/u.mjs', 'a'); }]) { change(); assert.match(run('quick').out, /uncommitted/); assert.match(run('handoff', '--done', 'a', '--next', 'b').err, /commit first/); }
});
test('a pass after a failure says so, also in the checkpoint', t => {
  const { run } = repo(t); assert.equal(run('flaky').code, 1); const r = run('flaky'); assert.equal(r.code, 0); assert.match(r.out, /failed 1 time\(s\) before at this same state \(flaky\)/);
  const h = run('handoff', '--done', 'a <!-- /kpa-checkpoint --> b', '--next', 'c').out; assert.match(h, /PASS .*flaky.*FAILED 1 time/); assert.match(h, /not an independent review/); assert.equal(h.split('<!-- /kpa-checkpoint -->').length, 2);
});
test('two different focus runs keep two records', t => {
  const { run, write, commit } = repo(t); write('tests/broken.test.mjs', "import test from 'node:test';\ntest('b', () => { throw new Error('x'); });\n"); commit('broken');
  assert.equal(run('focus', '--files', 'tests/broken.test.mjs').code, 1); assert.equal(run('focus', '--files', 'tests/other.test.mjs').code, 0);
  assert.equal(run('handoff', '--done', 'a', '--next', 'b').out.match(/focus --files/g).length, 2);
});
test('mistyped and incomplete options are refused', t => { const { run } = repo(t); for (const a of [['focus', '--bsae', 'x'], ['focus', '--files'], ['focus', '--base', '--dry'], ['quick', '--dry'], ['repeat', '2', 'ok', 'bad']]) assert.equal(run(...a).code, 2, a.join(' ')); });
test('focus sees the old name of a renamed file, and names what it does not look at', t => {
  const { run, git, write } = repo(t); git('mv', 'src/middle.mjs', 'src/centre.mjs'); git('commit', '-qm', 'mv');
  assert.match(run('focus', '--base', 'HEAD~1', '--dry').out, /unit: tests\/middle\.test\.mjs/); write('README.md', 'x'); assert.match(run('focus', '--base', 'HEAD').out, /not looked at: README\.md.*no verdict/);
});
test('a check that uses a build gets a new one, or does not run', t => {
  const { run, write, dir } = repo(t); write('src/make.mjs', "import { writeFileSync } from 'node:fs';\nwriteFileSync('.git/built', 'new');\n"); writeFileSync(path.join(dir, '.git/built'), 'old');
  let r = run('page'); assert.equal(r.code, 0, r.out); assert.match(r.out, /PASS +make/); assert.equal(readFileSync(path.join(dir, '.git/built'), 'utf8'), 'new'); assert.match(run('repeat', '2', 'page').out, /3\/3/);
  write('src/make.mjs', 'process.exit(1)'); r = run('page'); assert.equal(r.code, 1); assert.match(r.out, /NOT_RUN +page .*needs make to pass first/);
});
test('settings of the shell cannot thin out the tests, and printed failures count', t => {
  const { dir, run } = repo(t), r = spawnSync(process.execPath, ['tools/verify.mjs', 'options'], { cwd: dir, env: { ...process.env, PYTEST_ADDOPTS: '-k one', PYTHONOPTIMIZE: '1' } }); assert.equal(r.status, 0); assert.equal(run('liar').code, 1);
});
test('NODE_OPTIONS cannot deselect a failing test, and variables of an e2e driver do not reach it', t => {
  const { dir, write, commit } = repo(t); write('tests/broken.test.mjs', "import test from 'node:test';\ntest('broken', () => { throw new Error('x'); });\n"); commit('broken');
  const go = (check, extra) => spawnSync(process.execPath, ['tools/verify.mjs', check], { cwd: dir, env: { ...process.env, NODE_TEST_CONTEXT: '', ...extra }, encoding: 'utf8' });
  for (const o of ['--test-skip-pattern=broken', '--test-name-pattern=middle', '--test-shard=1/4']) { const r = go('unit', { NODE_OPTIONS: o }); assert.equal(r.status, 1, r.stdout); assert.match(r.stdout, /not passed to the checks: .*NODE_OPTIONS/); }
  const kept = go('nodeOptions', { NODE_OPTIONS: '--max-old-space-size=512 --test-only' }); assert.equal(kept.status, 0, kept.stdout); assert.match(kept.stdout, /NODE_OPTIONS --test-only/);
  assert.equal(go('only', { E2E_ONLY: 'CV', APP_COMMAND: 'other', APP_PATH: '/x', PYTEST_PLUGINS: 'x' }).status, 0);
});
test('missing Python is missing set-up, not a failed check', t => { const { dir } = repo(t), r = spawnSync(process.execPath, ['tools/verify.mjs', 'python'], { cwd: dir, env: { ...process.env, PYTHON: 'no-such-python' }, encoding: 'utf8' }); assert.equal(r.status, 2, r.stdout); assert.match(r.stdout, /missing Python/); });
test('a server left running by a check is stopped', POSIX, async t => {
  const { run, dir } = repo(t); assert.equal(run('server').code, 0); const pid = +readFileSync(path.join(dir, '.git/pid'), 'utf8'); await new Promise(r => setTimeout(r, 200));
  let alive = true; try { process.kill(pid, 0); alive = !/^\d+ \(.*\) Z/.test(existsSync(`/proc/${pid}/stat`) ? readFileSync(`/proc/${pid}/stat`, 'utf8') : ''); } catch { alive = false; } if (alive) process.kill(pid); assert.equal(alive, false);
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
  r = run('resume', file); assert.equal(r.code, 2); assert.match(r.out, /1 ahead and 0 behind: the self-check does NOT apply/);
  assert.match(run('handoff', '--done', 'x', '--next', 'y').out, /nothing was verified/);
});
test('stale finds dead links, commits and different skill copies', t => {
  const { run, write, commit } = repo(t); assert.equal(run('stale').code, 0);
  write('README.md', '[a](gone.md) [b](src/core.mjs) `deadbee1`\n'); write('.claude/skills/s/SKILL.md', 'a'); write('.agents/skills/s/SKILL.md', 'b'); commit('docs');
  const r = run('stale'); assert.equal(r.code, 1); assert.match(r.out, /links 1, branches 0, commits 1, copies 1/);
});
