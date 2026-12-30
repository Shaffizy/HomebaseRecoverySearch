const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

class Element {
  constructor() {
    this.value = ''; this.textContent = ''; this.hidden = false;
    this.events = {}; this.children = new Map();
    this.classList = {add() {}, remove() {}, toggle() {}};
  }
  querySelector(selector) {
    if (!this.children.has(selector)) this.children.set(selector, new Element());
    return this.children.get(selector);
  }
  addEventListener(name, handler) { this.events[name] = handler; }
  replaceChildren() {}
  setAttribute(name, value) { this[name] = value; }
  showModal() {}
}

function setup() {
  const elements = new Map();
  const el = selector => {
    if (!elements.has(selector)) elements.set(selector, new Element());
    return elements.get(selector);
  };
  el('#account-position').value = 'debit';
  el('#account-sort').value = 'highest-debt';
  const requests = [], timers = new Map();
  let timerId = 0;
  const context = vm.createContext({
    document: {querySelector: el, createElement: () => new Element()},
    location: {search: ''}, URLSearchParams, AbortController,
    setTimeout: callback => { timers.set(++timerId, callback); return timerId; },
    clearTimeout: id => timers.delete(id),
    fetch: (url, options) => new Promise((resolve, reject) => {
      requests.push({url, options, resolve, reject});
    }),
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname, 'app.js'), 'utf8'), context);
  return {el, requests, timers, context};
}

const page = (position = 'debit', extra = {}) => ({
  source: 'fintrak', positionFilter: true, searchByName: true, position,
  sort: position === 'debit' ? 'highest-debt' : 'name-asc',
  total: 0, items: [], page: 1, pageSize: 25, mode: 'listing', ...extra,
});
const respond = (request, data, ok = true) => request.resolve({ok, json: async () => data});
const flush = () => new Promise(resolve => setImmediate(resolve));

test('highest debt is available only for Debit; changing filter captures the visible query', async () => {
  const app = setup();
  respond(app.requests[0], page()); await flush();
  const highest = app.el('#account-sort').querySelector('[value="highest-debt"]');
  assert.equal(highest.hidden, false);
  app.el('#search').value = 'Visible name';
  app.el('#search').events.input({isComposing: false});
  app.el('#account-position').value = 'credit';
  app.el('#account-position').events.change();
  const params = new URL(app.requests[1].url, 'http://example.test').searchParams;
  assert.equal(params.get('q'), 'Visible name');
  assert.equal(params.get('sort'), 'name-asc');
  assert.equal(params.get('page'), '1');
  assert.equal(highest.hidden, true);
  assert.equal(highest.disabled, true);
  assert.equal(app.timers.size, 0);
  respond(app.requests[1], page('credit')); await flush();
  app.el('#account-position').value = 'all';
  app.el('#account-sort').value = 'highest-debt';
  app.el('#account-position').events.change();
  assert.equal(app.el('#account-sort').value, 'name-asc');
  respond(app.requests[2], page('all')); await flush();
  app.el('#account-position').value = 'debit';
  app.el('#account-position').events.change();
  assert.equal(highest.hidden, false);
  assert.equal(highest.disabled, false);
});

test('an obsolete network error cannot overwrite a newer successful result', async () => {
  const app = setup();
  app.el('#account-position').value = 'credit';
  app.el('#account-position').events.change();
  respond(app.requests[1], page('credit', {total: 42})); await flush();
  const message = app.el('#request-message').textContent;
  app.requests[0].reject(new TypeError('Old network failure')); await flush();
  assert.equal(app.el('#result-count').textContent, '42 accounts found');
  assert.equal(app.el('#request-message').textContent, message);
});

test('identity mismatch shows refresh guidance without opening comment navigation', async () => {
  const app = setup();
  respond(app.requests[0], page()); await flush();
  const pending = vm.runInContext("showDetails({id:'ft-0000000001',name:'Fictional',customerCode:'TEST'})", app.context);
  const warning = 'The customer attached to this account has changed. Refresh the account list.';
  respond(app.requests[1], {error: warning}, false); await pending;
  assert.equal(app.el('#record-details').textContent, warning);
  assert.equal(app.el('#borrower-navigation').hidden, true);
  assert.equal(app.el('#open-history').hidden, true);
  assert.equal(app.requests.length, 2);
});

test('the sideways-scroll instruction appears only when the visible table overflows', () => {
  const app = setup();
  const table = app.el('#results-table');
  table.hidden = false;
  table.clientWidth = 500;
  table.scrollWidth = 900;
  vm.runInContext('updateTableScrollHint()', app.context);
  assert.equal(app.el('#table-scroll-hint').hidden, false);
  assert.equal(table.tabIndex, 0);
  assert.equal(table['aria-describedby'], 'table-scroll-hint');
  table.clientWidth = 900;
  vm.runInContext('updateTableScrollHint()', app.context);
  assert.equal(app.el('#table-scroll-hint').hidden, true);
  assert.equal(table.tabIndex, -1);
  table.clientWidth = 500;
  table.hidden = true;
  vm.runInContext('updateTableScrollHint()', app.context);
  assert.equal(app.el('#table-scroll-hint').hidden, true);
});
