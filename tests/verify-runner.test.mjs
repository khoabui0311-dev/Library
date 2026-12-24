// tools/verify.mjs must never call something a pass that did not run. Each test uses its own small git repository.
import test from 'node:test';
import assert from 'node:assert/strict';
import { execFile, execFileSync, spawn, spawnSync } from 'node:child_process';
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import path from 'node:path';

const RUNNER = process.env.VERIFY_RUNNER || new URL('../tools/verify.mjs', import.meta.url), POSIX = { skip: process.platform === 'win32' };
const pass = n => `node -e "console.log('# pass ${n}')"`;
const checks = {
  ok: { run: pass(3), tests: true }, bad: { run: `node -e "console.log('AssertionError: 1 vs 2');process.exit(1)"` },
  empty: { run: pass(0), tests: true }, missing: { run: 'node -v', needs: 'no/such/file', setup: 'make it' }, absent: { run: 'node -v', exists: 'later' },
  slow: { run: 'node -e "setTimeout(()=>{},60000)"', timeout: 1 }, steps: { run: `node -e "console.log('all 4 steps passed');console.log('all 5 steps passed')"`, steps: 'all (\\d+) steps' },
  windows: { external: 'CI only' }, ci: { external: 'CI only', ci: ['^win a$', '^win b$'] }, head: { external: 'CI only', ci: '^win a$', ciHead: true },
  sets: { external: 'CI only', ci: [[{ job: '^win a$' }, { job: '^win' }], [{ job: '^win 1/2$' }, { job: '^win 2/2$' }, { job: '^win' }]] }, setup: { external: 'CI only', ci: [{ workflow: 'installer.yml', job: '^installer$' }, { job: 'native$', optional: true }] }, any: { external: 'CI only', ci: '^win' }, build: { run: `node -e "require('fs').mkdirSync(process.argv[1],{recursive:true})" {out}` }, edits: { run: `node -e "require('fs').writeFileSync('src/new.mjs','1')"` },
  flaky: { run: `node -e "const fs=require('fs'),f='.git/ran',n=fs.existsSync(f);fs.writeFileSync(f,'');if(!n)console.log('AssertionError: first');process.exit(n?0:1)"` },
  make: { run: 'node src/make.mjs' }, page: { run: `node -e "console.log(require('fs').readFileSync('.git/built','utf8'))"`, after: 'make' },
  options: { run: `node -e "process.exit(process.env.PYTEST_ADDOPTS||process.env.PYTHONOPTIMIZE?1:0)"` }, liar: { run: `node -e "console.log('# pass 2');console.log('# fail 1')"`, tests: true }, python: { run: '{python} -V' },
  server: { run: `node -e "const c=require('child_process').spawn(process.execPath,['-e','setTimeout(()=>{},60000)'],{stdio:'ignore'});require('fs').writeFileSync('.git/pid',''+c.pid);c.unref()"` },
  py: { run: '{python} -m pytest -q -p no:cacheprovider {files}', glob: 'tests/test_*.py', tests: true, expect: ['^tests/test_known\\.py'] },
  fixed: { run: 'node --test --test-reporter=tap tests/other.test.mjs tests/third.test.mjs', tests: true, expect: ['known gap'] }, seen: { run: `node -e "console.log(['APP_COMMAND','E2E_ONLY','NODE_OPTIONS','MINE'].filter(k=>process.env[k]).join()||'nothing');"` },
  npm: { run: 'npm run -s t', tests: true }, vite: { run: `node -e "console.log(' ✓ tests/one.test.ts (2 tests) 5ms');console.log(' Tests  2 passed'+(process.argv[1]||''))"`, tests: true, covers: 'tests/*.test.ts' },
  vskip: { run: `node -e "console.log(' Test Files  1 passed (1)');console.log(' Tests  2 passed | 1 skipped (3)')"`, tests: true }, port: { run: 'node -v', port: 47613 },
  wait: { run: `node -e "const f=require('fs'),i=setInterval(()=>{if(f.existsSync('.git/go'))clearInterval(i)},30)"` }, side1: { run: 'node src/flaky.mjs', lane: 's' }, side2: { run: 'node src/wait.mjs', lane: 's' },
  spec: { run: 'node --test --test-reporter=spec tests/other.test.mjs tests/third.test.mjs', tests: true, expect: ['known gap'] },
  unit: { run: 'node --test --test-reporter=tap {files}', glob: 'tests/*.test.mjs', shards: 2, lane: 'u', tests: true, needsFor: [{ match: 'screen', needs: 'no/browser' }] },
};
const config = { name: 'demo', base: 'main', pass: ['MINE'], setup: 'nothing', checks, tiers: { quick: ['ok'], full: ['ok', 'windows'] },
  focus: { ignore: '\\.md$|^(tools|docs)/|^\\.git', suites: [{ check: 'unit', match: '^tests/', run: 'node --test --test-reporter=tap {files}' }], rules: [{ match: 'style\\.mjs$', checks: ['ok'] }] } };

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
  write('README.md', 'x'); r = run('focus', '--base', 'HEAD'); assert.equal(r.code, 2); assert.match(r.out, /no change to check/);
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
  // each run: [job, conclusion, other fields]; "behind" is what GitHub says about the base branch, "short" leaves results out of its answer
  const gate = (runs, { check = 'ci', behind = 0, pageSize = 100, events = [], short = 0 } = {}) => {
    const flows = runs.map((r, i) => ({ id: 100 + i, path: '.github/workflows/tests.yml', event: 'push', status: r[1] ? 'completed' : 'in_progress', created_at: '2026-01-02', head_sha: git('rev-parse', 'HEAD'), pull_requests: [], ...r[2]?.flow }));
    const jobs = runs.map(([name, conclusion, more], i) => { const { flow, say = [], count = say.length, ...rest } = more || {}; return { say, output: { annotations_count: count }, id: i + 1, name, status: conclusion ? 'completed' : 'in_progress', conclusion, head_sha: flows[i].head_sha, app: { slug: 'github-actions' }, details_url: `https://github.com/o/r/actions/runs/${100 + i}/job/${i}`, ...rest }; }).filter(x => x.name);
    writeFileSync(path.join(bin, 'data.json'), JSON.stringify({ jobs, flows, events, behind, pageSize, short }));
    writeFileSync(path.join(bin, 'gh'), `#!${process.execPath}\nconst d = JSON.parse(require('fs').readFileSync(${JSON.stringify(path.join(bin, 'data.json'))})), u = process.argv[3], q = new URLSearchParams(u.split('?')[1]), p = +q.get('page') || 1, cut = (l, key) => ({ total_count: l.length, [key]: l.slice(0, l.length - d.short).slice((p - 1) * d.pageSize, p * d.pageSize) });
// like GitHub: without filter=all only the last attempt of a job in one run
const last = d.jobs.filter((x, i) => !d.jobs.some((y, k) => k > i && y.name === x.name && y.details_url.split('/job/')[0] === x.details_url.split('/job/')[0]));
if (/annotations/.test(u)) console.log(JSON.stringify(d.jobs.find(x => x.id === +u.match(/check-runs\\/(\\d+)/)[1]).say.slice((p - 1) * 100, p * 100))); else if (/check-runs/.test(u)) console.log(JSON.stringify(cut(q.get('filter') === 'all' ? d.jobs : last, 'check_runs'))); else if (/actions\\/runs/.test(u)) console.log(JSON.stringify(cut(d.flows, 'workflow_runs')));
else if (/events/.test(u)) console.log(JSON.stringify(d.events)); else if (/compare\\/main\\.\\.\\./.test(u)) console.log(process.argv.includes('-q') ? d.behind : JSON.stringify({ behind_by: d.behind })); else process.exit(1);\n`, { mode: 0o755 });
    const r = spawnSync(process.execPath, ['tools/verify.mjs', check], { cwd: dir, env: { ...process.env, PATH: `${bin}:${process.env.PATH}` }, encoding: 'utf8' }); gate.out = r.stdout; return r.status; };
  const a = ['win a', 'success'], b = ['win b', 'success'], pr = { flow: { event: 'pull_request', pull_requests: [{ number: 5, base: { ref: 'main' } }] } };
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
  assert.equal(gate([['win a', 'success', pr], ['win b', 'success', pr]], { behind: 2 }), 2, 'a merge with a newer base is not'); assert.equal(gate([['win a', 'success', pr]], { behind: 2, check: 'head' }), 2, 'the setting alone proves nothing');
  assert.equal(gate([['win a', 'success', pr], ['win b', 'success', pr]], { events: [{ event: 'base_ref_changed', created_at: '2026-01-03' }] }), 2, 'the base was changed after the run'); assert.equal(gate([['win a', 'success', pr], ['win b', 'success', pr]], { events: [{ event: 'base_ref_changed', created_at: '2026-01-01' }] }), 0);
  assert.equal(gate([a, b, ['mac', 'failure']], { short: 1 }), 2, 'GitHub announced more results than it gave'); assert.match(gate.out, /announced 3 check runs and gave 2/);
  // attempts of one run share its number
  const same = { details_url: 'https://github.com/o/r/actions/runs/100/job/9' };
  assert.equal(gate([['win a', 'failure', same], ['win a', 'success', same], b]), 0); assert.match(gate.out, /1 earlier attempt\(s\) failed/); assert.match(gate.out, /NOTE +a CI job failed at first/); gate([a, b]); assert.doesNotMatch(gate.out, /earlier attempt|CI job failed/);
  assert.equal(gate([a, b, [null, null]]), 2, 'a newer run has started and lists no jobs yet'); assert.equal(gate([a, b, [null, null, { flow: { path: '.github/workflows/docs.yml' } }]]), 0, 'another workflow does not matter');
  assert.equal(gate([a, b, ['win a', 'success', { flow: { path: '.github/workflows/tests.yml', event: 'pull_request_target' } }]]), 0); assert.equal(gate([a, ['win b', 'success', { flow: { event: 'pull_request_target' } }]]), 2, 'does not run the code of this commit');
  // GitHub calls a job that ran into its time limit "cancelled", like one that a newer run replaced: only the message tells
  const m = (message, more) => ({ path: '.github', annotation_level: 'failure', message, ...more }), limit = m('The job has exceeded the maximum execution time of 30m0s'), gone = m('Canceling since a higher priority waiting request for tests-x exists'), end = m('The operation was canceled.'), warn = m('Node.js 20 is deprecated.', { annotation_level: 'warning' });
  assert.equal(gate([['win a', 'cancelled', { ...same, say: [limit, warn, end] }], ['win a', 'success', same], b]), 0); assert.match(gate.out, /win a: success \(1 earlier attempt\(s\) ran into the time limit\); win b: success/); assert.match(gate.out, /NOTE +a CI job failed at first or ran into its time limit/);
  assert.equal(gate([['win a', 'cancelled', { say: [m('The job running on runner GitHub Actions 4 has exceeded the maximum execution time of 360 minutes.')] }], a, b]), 0, 'also in an earlier run'); assert.match(gate.out, /ran into the time limit/);
  assert.equal(gate([['win a', 'failure', same], ['win a', 'cancelled', { ...same, say: [limit] }], ['win a', 'success', same], b]), 0); assert.match(gate.out, /\(1 earlier attempt\(s\) failed; 1 earlier attempt\(s\) ran into the time limit\)/);
  assert.equal(gate([['win a', 'cancelled', { say: [...Array(100).fill(warn), limit] }], a, b]), 0); assert.match(gate.out, /time limit/, 'reads all pages of messages');
  assert.equal(gate([a, b, ['win a', 'cancelled', { say: [limit] }]]), 1, 'the newest attempt ran into the limit'); assert.match(gate.out, /win a: timed_out/); assert.equal(gate([['win a', 'cancelled', { say: [limit] }], b]), 1);
  assert.equal(gate([a, b, ['win a', 'cancelled', { say: [gone] }]]), 0, 'replaced by a newer run: says nothing'); assert.doesNotMatch(gate.out, /attempt|NOTE +a CI/); assert.equal(gate([['win a', 'cancelled', { say: [gone] }], b]), 2);
  for (const say of [[end], [], [m('limit: The job has exceeded the maximum execution time of 1s', { path: 'src/a.py' })], [m(limit.message, { path: 'src/a.py' })], [m(limit.message, { annotation_level: 'warning' })]]) {
    assert.equal(gate([['win a', 'cancelled', { say }], a, b]), 0); assert.match(gate.out, /win a: success \(1 other attempt\(s\) cancelled, GitHub gives no clear reason\)/); assert.doesNotMatch(gate.out, /time limit|NOTE +a CI/, 'no time limit is claimed without evidence');
  }
  assert.equal(gate([['win a', 'cancelled', { say: [end], count: 2 }], a, b]), 2, 'GitHub announced more messages than it gave'); assert.match(gate.out, /announced 2 messages/);
  // renamed jobs: one complete set is needed, and no job of either set may have failed
  const one = ['win 1/2', 'success'], two = ['win 2/2', 'success'], sets = { check: 'sets' };
  assert.equal(gate([a], sets), 0); assert.equal(gate([one, two], sets), 0); assert.equal(gate([one], sets), 2); assert.equal(gate([one, ['win 2/2', 'failure']], sets), 1); assert.equal(gate([one, two, ['win 3/3', 'failure']], sets), 1);
  // the same job name in two workflows, and a job that was skipped on purpose
  const setup = { check: 'setup' }, inst = (x, name = 'installer') => [name, x, { flow: { path: '.github/workflows/installer.yml' } }];
  assert.equal(gate([inst('success'), inst('skipped', 'native')], setup), 0); assert.equal(gate([inst('success')], setup), 0); assert.equal(gate([inst('skipped'), ['native', 'success']], setup), 2, 'the installer was not built'); assert.equal(gate([['installer', 'success']], setup), 2, 'another workflow');
  assert.equal(gate([inst('success'), ['native', 'failure']], setup), 1); assert.equal(gate([inst('failure')], setup), 1); assert.equal(gate([inst('success'), ['native', 'cancelled', { say: [limit] }]], setup), 1, 'an optional job may be skipped, but not run into its limit');
  mkdirSync(path.join(dir, '.github/workflows'), { recursive: true }); writeFileSync(path.join(dir, '.github/workflows/tests.yml'), 'steps:\n  - uses: actions/checkout@v4\n    with:\n      ref: ${{ github.event.pull_request.head.sha }}\n'); git('add', '-A'); git('commit', '-qm', 'ci');
  assert.equal(gate([['win a', 'success', pr]], { behind: 2, check: 'head' }), 0, 'the workflow file checks out the head');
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
const T = "import test from 'node:test';\n";
test('a file that is missing here never leaves a clean pass', t => {
  for (const hide of [g => g('sparse-checkout', 'set', '--no-cone', '/*', '!tests/bad.test.mjs'), g => g('update-index', '--assume-unchanged', 'tests/bad.test.mjs'), g => g('update-index', '--skip-worktree', 'tests/bad.test.mjs'), () => {}]) {
    const { run, git, write, commit, dir } = repo(t); write('tests/bad.test.mjs', `${T}test('bad', () => { throw new Error('x'); });\n`); commit('bad'); assert.equal(run('unit').code, 1);
    hide(git); rmSync(path.join(dir, 'tests/bad.test.mjs'), { force: true }); const r = run('unit'); assert.equal(r.code, 2, r.out); assert.match(r.out, /uncommitted.*[\s\S]*missing here.*tests\/bad\.test\.mjs/); assert.match(run('handoff', '--done', 'a', '--next', 'b').err, /commit first/);
  }
  const { run, git } = repo(t); git('rm', '-q', 'tests/third.test.mjs'); assert.equal(run('unit').code, 0, 'a deliberate git rm is an ordinary change');
});
test('marks in the index do not hide an edit, also from focus', t => {
  for (const mark of ['--assume-unchanged', '--skip-worktree']) { const { run, git, write } = repo(t); git('update-index', mark, 'src/core.mjs'); assert.match(run('ok').out, /\(clean\)/); write('src/core.mjs', 'export const two = 9;\n'); assert.match(run('ok').out, /uncommitted/); assert.match(run('focus', '--dry').out, /middle\.test\.mjs/); }
});
test('files hidden by a personal exclude file are not hidden here', t => {
  const { run, write } = repo(t); write('.git/info/exclude', 'conftest.py\nextra.mjs\n.idea\n'); write('.idea/x', '1'); assert.match(run('ok').out, /\(clean\)/, 'editor files do not matter');
  write('src/extra.mjs', '1'); assert.match(run('ok').out, /uncommitted/); write('conftest.py', ''); const r = run('ok'); assert.equal(r.code, 2); assert.match(r.out, /can change which tests run: conftest\.py/);
});
test('the shell cannot point Git at another repository, or the checks at another app', t => {
  const a = repo(t), b = repo(t); a.write('src/core.mjs', 'changed'); const env = { ...process.env, GIT_DIR: path.join(b.dir, '.git'), GIT_WORK_TREE: b.dir, GIT_INDEX_FILE: path.join(b.dir, '.git/index') }; delete env.NODE_TEST_CONTEXT;
  const go = (dir, more, ...x) => spawnSync(process.execPath, ['tools/verify.mjs', ...x], { cwd: dir, env: { ...process.env, ...more }, encoding: 'utf8' }); assert.match(go(a.dir, env, 'ok').stdout, /uncommitted/);
  const r = go(b.dir, { APP_COMMAND: 'other', E2E_ONLY: 'one', NODE_OPTIONS: '--no-warnings', MINE: '1' }, 'seen'); assert.equal(r.status, 0); const d = path.join(b.dir, '.git/kpa-verify'), log = readdirSync(path.join(d, readdirSync(d)[0])).find(f => f.endsWith('.log')); assert.equal(readFileSync(path.join(d, readdirSync(d)[0], log), 'utf8').trim(), 'MINE');
});
test('Node options cannot skip or split the tests, from the shell or from .npmrc', t => {
  const { dir, write, commit } = repo(t); write('tests/bad.test.mjs', `${T}test('bad', () => { throw new Error('x'); });\n`); write('package.json', '{"scripts":{"t":"node --test --test-reporter=tap tests/bad.test.mjs tests/other.test.mjs"}}'); commit('bad'); const rc = path.join(tmpdir(), `${path.basename(dir)}.npmrc`); writeFileSync(rc, 'node-options=--test-skip-pattern=bad\n'); t.after(() => rmSync(rc));
  const go = (env, ...a) => { const e = { ...process.env, ...env }; delete e.NODE_TEST_CONTEXT; return spawnSync(process.execPath, ['tools/verify.mjs', ...a], { cwd: dir, env: e, encoding: 'utf8' }).status; };
  assert.equal(go({ NODE_OPTIONS: '--test-skip-pattern=bad' }, 'unit'), 1); assert.equal(go({ NODE_OPTIONS: '--test-shard=2/2' }, 'npm'), 1); assert.equal(go({ NPM_CONFIG_USERCONFIG: rc }, 'npm'), 1);
  rmSync(path.join(dir, 'tests/bad.test.mjs')); write('tests/bad.test.mjs', `${T}test('good', () => {});\n`); assert.equal(go({ NODE_OPTIONS: '--max-old-space-size=2000 --test-shard=2/2', NPM_CONFIG_USERCONFIG: rc }, 'npm'), 0, 'npm itself still works');
});
test('skipped and unfinished tests are not a pass unless the settings expect them', t => {
  const { run, write } = repo(t), put = s => { write('tests/third.test.mjs', `${T}${s}\n`); return run('fixed'); };
  let r = put("test('x', () => {}); test('y', { skip: 'no tool' }, () => {});"); assert.equal(r.code, 2); assert.match(r.out, /PARTIAL fixed .*1 skipped and not expected: y +no tool/); assert.match(r.out, /VERDICT INCOMPLETE/);
  r = put("test('y', { skip: 'known gap' }, () => {});"); assert.equal(r.code, 0, r.out); assert.match(r.out, /1 skipped/); r = put("test('y', { skip: 'known gap' }, () => {}); test('z', { skip: true }, () => {});"); assert.equal(r.code, 2);
  assert.equal(put("test('y', { todo: true }, () => { throw new Error('x'); });").code, 2, 'a failing todo'); assert.equal(put("test('y', { todo: 'known gap' }, () => {});").code, 0); assert.equal(run('vskip').code, 2, 'also in Vitest, for example after ".only"');
});
test('a test file that is gone or gives no result is noticed', t => {
  const { run, git, write } = repo(t); assert.equal(run('fixed').code, 0); git('mv', 'tests/third.test.mjs', 'tests/moved.test.mjs'); let r = run('fixed'); assert.equal(r.code, 2); assert.match(r.out, /NOT_RUN fixed .*not on this commit: tests\/third\.test\.mjs/);
  write('tests/one.test.ts', ''); assert.equal(run('vite').code, 0); write('tests/two.test.ts', ''); r = run('vite'); assert.equal(r.code, 2); assert.match(r.out, /no test ran in tests\/two\.test\.ts/);
});
const PYTEST = ['python', 'python3'].find(p => spawnSync(p, ['-m', 'pytest', '--version']).status === 0);
test('pytest: skips, expected failures, deselection, and files without a test', { skip: !PYTEST && 'pytest is not installed' }, t => {
  const { run, write, commit, dir } = repo(t); write('tests/test_a.py', 'def test_a(): pass\n'); write('tests/test_known.py', "import pytest\n@pytest.mark.xfail(strict=True)\ndef test_k(): assert 0\ndef test_s(): pytest.skip('later')\n"); commit('py');
  let r = run('py'); assert.equal(r.code, 0, r.out); assert.match(r.out, /1 passed, 1 skipped, 1 xfailed/);
  const bad = (file, text, why) => { write(file, text); r = run('py'); assert.equal(r.code, 2, r.out); assert.match(r.out, why); rmSync(path.join(dir, file)); };
  bad('tests/test_b.py', "import pytest\npytest.importorskip('no_such_module')\ndef test_b(): assert 0\n", /1 skipped and not expected: tests\/test_b\.py:2/); bad('tests/test_b.py', "import pytest\n@pytest.mark.xfail\ndef test_b(): assert 0\n", /1 xfailed and not expected: tests\/test_b\.py/);
  bad('tests/test_b.py', 'import pytest\n@pytest.mark.xfail\ndef test_b(): pass\n', /1 xpassed and not expected/); bad('tests/test_b.py', 'def tst_b(): assert 0\n', /no test ran in tests\/test_b\.py/); bad('tests/test_b.py', 'class TestB:\n    def __init__(self): pass\n    def test_b(self): assert 0\n', /no test ran in tests\/test_b\.py/);
  bad('pytest.ini', '[pytest]\naddopts = -k "not test_s"\n', /1 deselected and not expected/); assert.equal(run('py').code, 0);
});
test('a program that already listens on the port of a check blocks it', async t => {
  const { run, dir } = repo(t); assert.equal(run('port').code, 0); const other = createServer((q, r) => r.end('other app')); await new Promise(r => other.listen(47613, '127.0.0.1', r)); t.after(() => other.close());
  const r = await new Promise(done => execFile(process.execPath, ['tools/verify.mjs', 'port'], { cwd: dir }, (e, out) => done({ code: e?.code || 0, out }))); assert.equal(r.code, 2); assert.match(r.out, /another program listens on port 47613/);
});
test('a missing browser blocks only the tests that need it', t => {
  const { run, write, commit } = repo(t); write('tests/screen.test.mjs', `${T}test('s', () => { throw new Error('no browser'); });\n`); commit('screen'); const r = run('unit'); assert.equal(r.code, 2, r.out); assert.match(r.out, /PASS +unit-1\/2/); assert.match(r.out, /NOT_RUN unit-blocked .*missing no\/browser for 1 test files/);
  assert.equal(run('focus', '--files', 'tests/screen.test.mjs').code, 2);
});
test('focus finds the tests that read a changed data file or document', t => {
  const { run, write, commit } = repo(t); write('docs/fix/a.csv', '1'); write('docs/guide.md', '1'); write('docs/deep/b.csv', '1'); write('tests/reads.test.mjs', `${T}import { readFileSync, readdirSync } from 'node:fs';\ntest('r', () => { if (readFileSync('docs/guide.md', 'utf8') + readdirSync('docs/fix').map(f => readFileSync('docs/fix/' + f, 'utf8')).join('') !== '11') throw new Error('changed'); });\n`); commit('data');
  write('docs/fix/a.csv', '2'); let r = run('focus', '--base', 'HEAD'); assert.equal(r.code, 1, r.out); assert.match(r.out, /1 test files/); write('docs/fix/a.csv', '1'); write('docs/guide.md', '2'); assert.equal(run('focus', '--base', 'HEAD').code, 1); write('docs/guide.md', '1');
  write('docs/deep/b.csv', '2'); r = run('focus', '--base', 'HEAD'); assert.equal(r.code, 2, 'a test names a folder above it'); assert.match(r.out, /no test found for: docs\/deep\/b\.csv/); write('docs/deep/b.csv', '1');
  write('docs/notes.md', 'x'); write('src/core.mjs', 'export const two = 1 + 1;\n'); r = run('focus', '--base', 'HEAD'); assert.equal(r.code, 0, r.out); assert.match(r.out, /not looked at.*docs\/notes\.md/);
});
test('a skipped group of Node tests is noticed, although Node counts 0 skipped tests', t => {
  const { run, write } = repo(t), D = "import test, { describe } from 'node:test';\n", bad = "test('a', () => { throw new Error('x'); });", put = (c, s) => { write('tests/third.test.mjs', `${D}${s}\n`); return run(c); };
  for (const c of ['fixed', 'spec']) {
    let r = put(c, `describe('reference cases', { skip: 'fixture missing' }, () => { ${bad} ${bad} });`); assert.equal(r.code, 2, r.out); assert.match(r.out, /PARTIAL .*1 passed, 1 skipped and not expected: reference cases +fixture missing/);
    r = put(c, `describe('all', () => { describe.skip('inner', () => { ${bad} }); test('b', () => {}); });`); assert.equal(r.code, 2, r.out); assert.match(r.out, /1 skipped and not expected: inner/);
    r = put(c, `describe('later', { todo: 'not ready' }, () => { test('b', () => {}); });`); assert.equal(r.code, 2, r.out); assert.match(r.out, /todo and not expected/);
    r = put(c, `describe('cases', { skip: 'known gap' }, () => { ${bad} });`); assert.equal(r.code, 0, r.out); assert.match(r.out, /1 passed, 1 skipped group\(s\), expected/);
    r = put(c, `describe('cases', { skip: 'known gap' }, () => { ${bad} }); describe('others', { skip: true }, () => { ${bad} });`); assert.equal(r.code, 2, r.out); assert.match(r.out, /1 skipped and not expected: others/);
    r = put(c, "describe('group', () => { test('b # SKIP nothing', () => {}); });"); assert.equal(r.code, 0, `an ordinary group, and a name that only looks like a skip: ${r.out}`);
  }
});
// Start a run, stop it when its record (or, for a runner that writes none, its output) shows what was waited for
const stopped = (dir, checks, when, signal) => new Promise((done, fail) => {
  const env = { ...process.env }; delete env.NODE_TEST_CONTEXT; const child = spawn(process.execPath, ['tools/verify.mjs', ...checks], { cwd: dir, env }), at = Date.now(); let out = '';
  child.stdout.on('data', d => { out += d; }); child.on('error', fail); child.on('close', (code, sig) => done({ out, code, sig }));
  const look = setInterval(() => { const d = path.join(dir, '.git/kpa-verify'), text = existsSync(d) ? readdirSync(d, { recursive: true }).filter(f => /\.json$/.test(f)).map(f => readFileSync(path.join(d, f), 'utf8')).join() : ''; if (when(out + text) || Date.now() - at > 25000) { clearInterval(look); child.kill(signal); } }, 20);
});
test('a run that is stopped keeps the failure it had, and says what has no result', async t => {
  for (const signal of ['SIGTERM', 'SIGINT', 'SIGKILL']) {
    const { run, dir, write } = repo(t), all = ['flaky', 'wait', 'ok']; const s = await stopped(dir, all, x => /first/.test(x), signal); write('.git/go', '');
    if (signal !== 'SIGKILL' && process.platform !== 'win32') { assert.equal(s.code, 130); assert.match(s.out, /VERDICT FAIL \| stopped before the end/); }
    let h = run('handoff', '--done', 'a', '--next', 'b').out; assert.match(h, /FAIL `node tools\/verify\.mjs flaky wait ok`: flaky FAIL .*not finished, no result for wait, ok/); assert.doesNotMatch(h, /wait FAIL|SIGKILL/, 'the check that was cut off did not fail');
    const r = run(...all); assert.equal(r.code, 0, r.out); assert.match(r.out, /NOTE +failed 1 time\(s\) before at this same state \(flaky\)/); assert.match(r.out, /NOTE +stopped 1 time\(s\) before the end .*without a result for wait, ok/);
    run(...all); h = run('handoff', '--done', 'a', '--next', 'b').out; assert.match(h, /PASS `node[^\n]*FAILED 1 time\(s\) before at this commit; stopped before the end 1 time/, 'also after one more pass');
    assert.deepEqual(readdirSync(path.join(dir, '.git/kpa-verify'), { recursive: true }).filter(f => /\.tmp$/.test(f)), [], 'no half record is left');
  }
});
test('a run that is stopped without a failure is INCOMPLETE, and an undisturbed run says nothing about it', async t => {
  const { run, dir, write } = repo(t); await stopped(dir, ['ok', 'wait'], x => /3 passed/.test(x), 'SIGTERM'); write('.git/go', ''); assert.match(run('handoff', '--done', 'a', '--next', 'b').out, /- INCOMPLETE `node[^\n]*ok 3 passed; not finished, no result for wait/);
  let r = run('ok', 'wait'); assert.equal(r.code, 0, r.out); assert.doesNotMatch(r.out, /NOTE +failed/); assert.match(r.out, /NOTE +stopped 1 time/);
  r = run('ok'); assert.equal(r.code, 0); assert.doesNotMatch(r.out, /NOTE/); run('ok'); assert.doesNotMatch(run('handoff', '--done', 'a', '--next', 'b').out, /mjs ok`[^\n]*(stopped|not finished|FAILED)/);
});
test('a failure beside a check that still runs is kept too', async t => {
  const { run, dir, write, commit } = repo(t); write('src/flaky.mjs', "import fs from 'node:fs'; const n = fs.existsSync('.git/ran'); fs.writeFileSync('.git/ran', ''); if (!n) console.log('AssertionError: first'); process.exit(n ? 0 : 1);"); write('src/wait.mjs', "import fs from 'node:fs'; const i = setInterval(() => { if (fs.existsSync('.git/go')) clearInterval(i); }, 30);"); commit('side');
  await stopped(dir, ['side1', 'side2'], x => /AssertionError: first/.test(x), 'SIGKILL'); write('.git/go', ''); const r = run('side1', 'side2'); assert.equal(r.code, 0, r.out); assert.match(r.out, /failed 1 time\(s\) before at this same state \(side1\)/);
});
test('two runs of the same command at the same time do not erase each other', async t => {
  let over = false; const { dir, write, run } = repo(t), a = stopped(dir, ['flaky', 'wait'], () => over, 'SIGKILL'); while (!existsSync(path.join(dir, '.git/ran'))) await new Promise(r => setTimeout(r, 20));
  const b = new Promise(done => execFile(process.execPath, ['tools/verify.mjs', 'flaky', 'wait'], { cwd: dir }, (e, out) => done({ code: e?.code || 0, out }))); await new Promise(r => setTimeout(r, 1200)); write('.git/go', ''); assert.equal((await b).code, 0); over = true; await a;
  const r = run('flaky', 'wait'); assert.equal(r.code, 0); assert.match(r.out, /failed 1 time\(s\) before at this same state \(flaky\)/);
});
test('a repository git cannot read gives no verdict', t => { const { run, dir } = repo(t); writeFileSync(path.join(dir, '.git/index'), 'junk'); const r = run('quick'); assert.equal(r.code, 2); assert.match(r.err, /nothing is verified/); });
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
  assert.match(run('focus', '--base', 'HEAD~1', '--dry').out, /unit: tests\/middle\.test\.mjs/); write('README.md', 'x'); assert.match(run('focus', '--base', 'HEAD').out, /not looked at.*README\.md.*no verdict/);
});
test('a check that uses a build gets a new one, or does not run', t => {
  const { run, write, dir } = repo(t); write('src/make.mjs', "import { writeFileSync } from 'node:fs';\nwriteFileSync('.git/built', 'new');\n"); writeFileSync(path.join(dir, '.git/built'), 'old');
  let r = run('page'); assert.equal(r.code, 0, r.out); assert.match(r.out, /PASS +make/); assert.equal(readFileSync(path.join(dir, '.git/built'), 'utf8'), 'new'); assert.match(run('repeat', '2', 'page').out, /3\/3/);
  write('src/make.mjs', 'process.exit(1)'); r = run('page'); assert.equal(r.code, 1); assert.match(r.out, /NOT_RUN +page .*needs make to pass first/);
});
test('settings of the shell cannot thin out the tests, and printed failures count', t => {
  const { dir, run } = repo(t), r = spawnSync(process.execPath, ['tools/verify.mjs', 'options'], { cwd: dir, env: { ...process.env, PYTEST_ADDOPTS: '-k one', PYTHONOPTIMIZE: '1' } }); assert.equal(r.status, 0); assert.equal(run('liar').code, 1);
});
test('missing Python is missing set-up, not a failed check', t => { const { dir } = repo(t), r = spawnSync(process.execPath, ['tools/verify.mjs', 'python'], { cwd: dir, env: { ...process.env, PYTHON: 'no-such-python' }, encoding: 'utf8' }); assert.equal(r.status, 2, r.stdout); assert.match(r.stdout, /missing Python 3/); });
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
