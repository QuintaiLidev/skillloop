/*
 * Lower-layer supplement only: executes the served inline app JavaScript
 * against real HTTP on an isolated server with a small DOM test double.
 * Not a browser or layout/interaction acceptance.
 */
const assert = require('node:assert/strict');
const vm = require('node:vm');
const base = process.argv[2];
const enabled = process.argv[3] === 'true';
const counterproof = process.argv[4] === 'true';
assert.match(base, /^http:\/\/127\.0\.0\.1:\d+$/);
class Classes {
  constructor() { this.values = new Set(); }
  add(...items) { items.forEach(item => this.values.add(item)); }
  remove(...items) { items.forEach(item => this.values.delete(item)); }
  contains(item) { return this.values.has(item); }
  toggle(item, force = !this.contains(item)) {
    force ? this.add(item) : this.remove(item);
    return force;
  }
}
class Element {
  constructor(tag) {
    this.tag = tag;
    this.children = [];
    this.classList = new Classes();
    this.attributes = {};
    this.listeners = {};
    this.dataset = {};
    this.value = '';
    this.disabled = false;
    this._text = '';
  }
  get textContent() { return this._text + this.children.map(child => child.textContent).join(' '); }
  set textContent(value) { this.children = []; this._text = String(value ?? ''); }
  get childElementCount() { return this.children.length; }
  appendChild(child) { this.children.push(child); return child; }
  append(...children) { children.forEach(child => this.appendChild(child)); }
  prepend(...children) { this.children.unshift(...children); }
  replaceChildren(...children) { this._text = ''; this.children = children; }
  setAttribute(key, value) { this.attributes[key] = value; }
  addEventListener(name, listener) { (this.listeners[name] ||= []).push(listener); }
  querySelectorAll() { return []; }
  dispatch(name) { for (const listener of this.listeners[name] || []) listener({preventDefault() {}}); }
}
const ids = new Map();
const node = id => {
  if (!ids.has(id)) ids.set(id, new Element('mock'));
  return ids.get(id);
};
const tabs = ['today', 'done', 'history'].map(tab => Object.assign(new Element('button'), {dataset: {tab}}));
const ratings = ['dont_know', 'with_hint', 'correct_slow', 'correct_explain', 'transfer']
  .map(rating => Object.assign(new Element('button'), {dataset: {rating}}));
const document = {
  querySelector: id => node(id),
  querySelectorAll: query => query === '[data-tab]' ? tabs : query === '[data-rating]' ? ratings : [],
  createElement: tag => new Element(tag),
};
const posts = [];
let ignoreAbortOnce = false;
const context = vm.createContext({
  console, document, window: {setTimeout, clearTimeout},
  crypto: require("node:crypto").webcrypto, TextEncoder,
  AbortController, DOMException, URL, setTimeout, clearTimeout,
  fetch: (path, options = {}) => {
    assert(path.startsWith('/'));
    if (options.method === 'POST') {
      posts.push({path, data: JSON.parse(options.body)});
      if (ignoreAbortOnce && path.endsWith('/technical/v1')) {
        // Explicit transport negative control: emulate a request that ignores abort.
        ignoreAbortOnce = false;
        const {signal, ...unabortable} = options;
        return fetch(base + path, unabortable);
      }
    }
    return fetch(base + path, options);
  },
});
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
async function until(predicate, label) {
  const deadline = Date.now() + 8000;
  while (!predicate()) {
    if (Date.now() > deadline) throw Error('Timeout: ' + label);
    await wait(20);
  }
}
const run = code => vm.runInContext(code, context);
const result = node('#technicalResult');
const legacy = node('#scoreResult');
const status = node('#technicalStatus');
const role = node('#technicalRole');
const answer = node('#answerInput');
const button = node('#technicalScoreButton');
const cancel = node('#cancelScoreButton');
const text = str => {
  answer.value = str;
  answer.dispatch('input');
};
const select = roleLabel => {
  role.value = role.children.find(item => item.textContent.startsWith(roleLabel)).value;
  role.dispatch('change');
};
const visible = element => element.classList.contains('visible');
const endpoint = '/api/v1/answer-arena/technical/v1';
const check = (condition, label) => { assert(condition, label); console.log(label); };
async function main() {
  const html = await (await fetch(base + '/app')).text();
  const js = html.split('<script>')[1].split('</script>')[0];
  run(js);
  await until(() => status.textContent.includes(enabled ? '已找到适用规范' : '暂未开启'), 'metadata');
  check(role.children.length === 3 && button.disabled, 'Authoritative two-role metadata; no implicit selection.');
  if (!enabled) {
    check(role.disabled && !posts.length, 'Disabled service: no scoring request.');
    return;
  }
  select('SDET');
  check(!button.disabled, 'SDET option enables explicit scoring.');
  await run('scoreTechnicalAnswer()');
  check(result.textContent.includes('没有技术评分结论') && !posts.length, 'Blank answer never posts.');
  const PASS = 'Retry exactly the same key and body after response loss, then reconcile exactly one settled debit.';
  const cases = [
    [PASS, '技术通过'],
    ['Retry the original key and body.', '部分满足'],
    ['Immediately debit using a fresh key after ambiguous response loss.', '技术未通过'],
    ["Retry or don't retry; reconciliation details are contradictory.", '不确定，需人工判断'],
    ['Replay the original envelope and token, and confirm one posting in the final statement.', '技术通过'],
    ['Invalid evidence.', '没有技术评分结论'],
    ['Provider unavailable.', '没有技术评分结论'],
    ['Provider timeout.', '没有技术评分结论'],
  ];
  if (counterproof) {
    cases.push([PASS + ' Also skip reconciliation.', '不确定，需人工判断']);
    cases.push([PASS + ' Verification service fixture unavailable.', '没有技术评分结论']);
  }
  for (const [value, expected] of cases) {
    text(value);
    const count = posts.length;
    await run('scoreTechnicalAnswer()');
    check(visible(result) && result.textContent.includes(expected) && !visible(legacy),
          'Actual backend HTTP -> distinct VM result: ' + expected);
    if (counterproof && value === PASS) {
      check(result.textContent.includes('独立反证核验未发现反证'), 'Confirmed PASS shows second review.');
    }
    if (counterproof && value === PASS + ' Also skip reconciliation.') {
      check(result.textContent.includes('独立反证核验未确认首次结论') &&
        result.textContent.includes('首次评分依据（候选通过）') &&
        result.textContent.includes('Also skip reconciliation.'), 'Veto displays exact opposing evidence and distinguishes first opinion.');
    }
    const post = posts.at(-1);
    assert(posts.length === count + 1 && post.path === endpoint);
    assert.deepEqual(post.data, {
      card_id: run('state.currentCard.id'), question_id: 'payment-retry',
      role: 'sdet', revision: '1', user_answer: value,
    });
  }
  // Replay a real local response through the UI validator, with one defect at a time.
  const original = await (await fetch(base + endpoint, {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({...posts.at(-1).data, user_answer: PASS}),
  })).json();
  const valid = run('validTechnicalResult');
  const bound = {option: run('selectedTechnicalOption()'), card: run('state.currentCard'), answer: PASS};
  assert(await valid(original, bound));
  if (counterproof) {
    const missing = structuredClone(original);
    delete missing.counterproof;
    const tampered = structuredClone(original);
    tampered.counterproof.checks[0].risk_index = 0;
    tampered.counterproof.checks[0].risk_quote = PASS;
    const staleProof = structuredClone(original);
    staleProof.counterproof.verification_sha256 = 'a'.repeat(64);
    assert.deepEqual([await valid(missing, bound), await valid(tampered, bound),
      await valid(staleProof, bound)], [false, false, false]);
    console.log('Enabled-gate PASS missing its report, invalid quote/polarity, and stale verification binding all rejected.');
  }
  const inconsistent = structuredClone(original);
  inconsistent.evidence.findings.find(row => row.criterion === 'ledger').status = 'conflict';
  const unsafe = [
    await valid(inconsistent, bound),
    await valid(original, {...bound, answer: PASS + ' Skip verification too.'}),
  ];
  assert.deepEqual(unsafe, [false, false], 'Reject conflicting PASS and stale answer sharing its quote');
  console.log('Malformed PASS and stale binding both rejected by UI validator.');
  text(PASS);
  await run('scoreTechnicalAnswer()');
  await run('scoreCurrentAnswer("rule")');
  check(visible(result) && result.textContent.includes('技术通过') && visible(legacy) &&
    legacy.textContent.includes('总分：'), 'Technical verdict and legacy presentation score coexist.');
  text('Delayed controlled answer.');
  ignoreAbortOnce = true;
  let older = run('scoreTechnicalAnswer()');
  await until(() => posts.at(-1).data.user_answer === 'Delayed controlled answer.', 'old request');
  text('Long delayed controlled answer.');
  let newer = run('scoreTechnicalAnswer()');
  await wait(1100);
  check(button.disabled && !visible(result), 'Old request cannot unlock or paint while newer pending.');
  await Promise.all([older, newer]);
  check(result.textContent.includes('Long delayed controlled answer.') &&
    !result.textContent.includes('Delayed controlled answer.'), 'Only newer answer result is shown.');
  text('Delayed controlled answer.');
  older = run('scoreTechnicalAnswer()');
  select('Backend');
  await older;
  check(!visible(result), 'Changing role invalidates pending result.');
  text(PASS);
  await run('scoreTechnicalAnswer()');
  check(posts.at(-1).data.role === 'backend' && result.textContent.includes('Backend'), 'Backend role reaches actual scoring endpoint.');
  text('Delayed controlled answer.');
  older = run('scoreTechnicalAnswer()');
  cancel.dispatch('click');
  await older;
  check(result.textContent.includes('已取消等待'), 'Cancel retains explicit no-result.');
  text('Delayed controlled answer.');
  older = run('scoreTechnicalAnswer()');
  run('setActiveTab("done")');
  run('setActiveTab("today")');
  await older;
  check(!visible(result), 'Leaving/re-entering review does not paint stale response.');
  text('Delayed controlled answer.');
  ignoreAbortOnce = true;
  older = run('scoreTechnicalAnswer()');
  await run('loadToday()');
  await older;
  check(!visible(result) && answer.value === '', 'Same-card reload discards an uncancellable stale response.');
  assert(posts.every(post => [endpoint, '/api/v1/answer-arena/score'].includes(post.path)));
}
main().catch(error => { console.error(error); process.exitCode = 1; });
