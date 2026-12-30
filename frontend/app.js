const form = document.querySelector('#search-form');
const search = document.querySelector('#search');
const count = document.querySelector('#result-count');
const emptyState = document.querySelector('#empty-state');
const resultsTable = document.querySelector('#results-table');
const records = document.querySelector('#records');
const dialog = document.querySelector('#record-dialog');
const message = document.querySelector('#request-message');
const previous = document.querySelector('#previous-page');
const next = document.querySelector('#next-page');
const pageLabel = document.querySelector('#page-label');
const positionSelect = document.querySelector('#account-position');
const sortSelect = document.querySelector('#account-sort');
const tableScrollHint = document.querySelector('#table-scroll-hint');
let currentPage = 1;
let activeQuery = '';
let listController;
let detailController;
let searchTimer;

async function readJson(url, signal) {
  const response = await fetch(url, {signal, cache: 'no-store'});
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    throw new Error(problem.retryAfter ? `${problem.error} Retry in about ${Math.ceil(problem.retryAfter / 60)} minute(s).` : typeof problem.error === 'string' ? problem.error : 'Request failed');
  }
  return response.json();
}

async function showDetails(record) {
  dialog.classList.remove('balance-negative', 'balance-nonnegative');
  detailController?.abort();
  const controller = new AbortController();
  detailController = controller;
  document.querySelector('#record-title').textContent = record.name || 'Name not supplied';
  const details = document.querySelector('#record-details');
  details.replaceChildren();
  details.textContent = 'Loading contact information…';
  const completenessNote = document.querySelector('#completeness-note');
  completenessNote.hidden = true;
  document.querySelector('#borrower-navigation').hidden = true;
  document.querySelector('#open-history').hidden = true;
  dialog.showModal();
  try {
    const expected = record.customerCode ? `?customerCode=${encodeURIComponent(record.customerCode)}` : '';
    const contact = await readJson(`/api/borrowers/${encodeURIComponent(record.id)}${expected}`, controller.signal);
    if (controller.signal.aborted) return;
    document.querySelector('#borrower-navigation').hidden = false;
    document.querySelector('#sidebar-comments').href = `/borrowers/${encodeURIComponent(record.id)}/comments`;
    document.querySelector('#record-title').textContent = contact.name || record.name;
    document.querySelector('#open-history').hidden = false;
    openActivity(record.id, controller);
    if (contact.balanceTone === 'negative') dialog.classList.add('balance-negative');
    if (contact.balanceTone === 'nonnegative') dialog.classList.add('balance-nonnegative');
    details.replaceChildren();
    completenessNote.hidden = !contact.isIncomplete;
    completenessNote.textContent = `Incomplete information. Missing: ${contact.missingFields.join(', ')}.`;
    if (contact.supplementNote) {
      const note = document.createElement('p');
      note.textContent = contact.supplementNote;
      details.append(note);
    }
    for (const [label, value] of [
      ['Account number', contact.account],
      ...(contact.source === 'fintrak' ? [
        ['Customer code', contact.customerCode], ['Account product', contact.productName],
        ['Account balance', contact.balance], ['Currency', contact.currency],
      ] : []),
      ['Home phone', contact.homePhone], ['Mobile phone', contact.mobilePhone],
      ['Email', contact.email], ['Other email', contact.otherEmail],
      ['Residential address', contact.address], ['Employer', contact.employer],
      ['Employer address', contact.office],
      ...[
        ['Work phone', contact.workPhone],
        ['Contact address', contact.contactAddress],
        ['Correspondence address', contact.correspondenceAddress],
        ['Registered office', contact.registeredOffice],
      ].filter(([, value]) => value),
    ]) {
      const row = document.createElement('div');
      const term = document.createElement('dt');
      const description = document.createElement('dd');
      term.textContent = label;
      description.textContent = value || 'Not supplied';
      row.append(term, description);
      details.append(row);
    }
  } catch (error) {
    if (!controller.signal.aborted && detailController === controller && error.name !== 'AbortError') details.textContent = error.message === 'Request failed' ? 'Unable to load contact information. Close and try again.' : error.message;
  }
}

function updateSortOptions(position, selectedSort = sortSelect.value) {
  const debit = position === 'debit';
  const highestDebt = sortSelect.querySelector('[value="highest-debt"]');
  highestDebt.hidden = !debit;
  highestDebt.disabled = !debit;
  sortSelect.value = !debit && selectedSort === 'highest-debt' ? 'name-asc' : selectedSort;
  sortSelect.querySelector('[value="balance-asc"]').textContent = debit ? 'Debt: low to high' : 'Balance: low to high';
  sortSelect.querySelector('[value="balance-desc"]').textContent = debit ? 'Debt: high to low' : 'Balance: high to low';
}

function updateTableScrollHint() {
  const overflowing = !resultsTable.hidden && resultsTable.scrollWidth > resultsTable.clientWidth + 1;
  tableScrollHint.hidden = !overflowing;
  resultsTable.tabIndex = overflowing ? 0 : -1;
  resultsTable.setAttribute('aria-describedby', overflowing ? 'table-scroll-hint' : '');
}

function renderResults(data) {
  resultsTable.classList.toggle('with-balances', Boolean(data.positionFilter));
  document.querySelector('#sort-filter').hidden = !data.positionFilter;
  document.querySelector('#balance-heading').hidden = !data.positionFilter;
  document.querySelector('#position-filter').hidden = !data.positionFilter;
  document.querySelector('#position-heading').hidden = !data.positionFilter;
  if (data.position) positionSelect.value = data.position;
  updateSortOptions(positionSelect.value, data.sort || sortSelect.value);
  const live = data.source === 'fintrak';
  const namesAllowed = !live || data.searchByName;
  document.querySelector('label[for="search"]').textContent = namesAllowed ? 'Name or account number' : 'Account number';
  search.placeholder = namesAllowed ? 'Enter a borrower name or account number' : 'Enter the full account number';
  search.setAttribute('inputmode', namesAllowed ? 'search' : 'numeric');
  document.querySelector('#search-description').textContent = namesAllowed ? 'Find borrower contact details by name or account number.' : 'Find live customer details using the full account number.';
  records.replaceChildren();
  const noun = live ? 'account' : 'borrower';
  count.textContent = data.prompt ? '' : `${data.total.toLocaleString()} ${noun}${data.total === 1 ? '' : 's'} found`;
  emptyState.querySelector('h3').textContent = data.prompt || (data.positionFilter ? `No matching ${data.position === 'all' ? '' : data.position + ' '}accounts` : live ? 'No matching account' : 'No matching borrower');
  emptyState.querySelector('p').textContent = data.message || (data.positionFilter ? 'Try another name or account number, or choose All accounts.' : live ? 'Check the full account number, including all leading zeros.' : 'Try fewer name parts or check the spelling.');
  document.querySelector('.pagination').hidden = data.total <= data.pageSize;
  resultsTable.hidden = data.items.length === 0;
  emptyState.hidden = data.items.length > 0;
  previous.disabled = data.page <= 1;
  next.disabled = data.page * data.pageSize >= data.total;
  pageLabel.textContent = `Page ${data.page} of ${Math.max(1, Math.ceil(data.total / data.pageSize))}`;
  for (const record of data.items) {
    const row = document.createElement('tr');
    for (const value of [record.name || 'Name not supplied', record.account || 'Not supplied']) {
      const cell = document.createElement('td');
      cell.textContent = value;
      row.append(cell);
    }
    if (record.isIncomplete || record.detailWarning) {
      const flag = document.createElement('small');
      flag.className = 'status status-incomplete';
      flag.textContent = record.detailWarning ? 'Details unavailable' : 'Incomplete information';
      flag.title = record.detailWarning || `Missing: ${record.missingFields.join(', ')}`;
      row.firstElementChild.append(document.createElement('br'), flag);
    }
    if (data.positionFilter) {
      const cell = document.createElement('td');
      const indicator = document.createElement('span');
      indicator.className = `status ${record.accountPosition === 'Debit' ? 'status-in-debt' : record.accountPosition === 'Credit' ? 'status-complete' : 'status-unconfirmed'}`;
      indicator.textContent = record.accountPosition || 'Unverified';
      cell.append(indicator);
      row.append(cell);
    }
    if (data.positionFilter) {
      const cell = document.createElement('td');
      cell.className = `balance-cell ${record.accountPosition === 'Debit' ? 'balance-debit' : record.accountPosition === 'Credit' ? 'balance-credit' : ''}`;
      cell.textContent = record.balanceDisplay ?? 'Not supplied';
      if (record.balance !== null && record.balance !== undefined) cell.title = `Exact balance: ${record.balance}`;
      row.append(cell);
    }
    const actionCell = document.createElement('td');
    const view = document.createElement('button');
    view.type = 'button';
    view.className = 'record-link';
    view.textContent = 'View details';
    view.disabled = Boolean(record.viewDisabled);
    view.setAttribute('aria-label', `View ${record.name || 'unnamed borrower'}`);
    view.addEventListener('click', () => showDetails(record));
    actionCell.append(view);
    row.append(actionCell);
    records.append(row);
  }
  updateTableScrollHint();
}

async function loadPage(page = 1) {
  updateSortOptions(positionSelect.value);
  listController?.abort();
  const controller = new AbortController();
  listController = controller;
  records.replaceChildren();
  resultsTable.hidden = true;
  tableScrollHint.hidden = true;
  emptyState.hidden = true;
  previous.disabled = true;
  next.disabled = true;
  count.textContent = '';
  pageLabel.textContent = '';
  message.textContent = 'Searching…';
  resultsTable.setAttribute('aria-busy', 'true');
  try {
    const params = new URLSearchParams({q: activeQuery, page, pageSize: 25, position: positionSelect.value, sort: sortSelect.value});
    const data = await readJson(`/api/borrowers?${params}`, controller.signal);
    if (controller.signal.aborted || listController !== controller) return;
    currentPage = data.page;
    renderResults(data);
    message.textContent = data.mode === 'listing' && data.message ? data.message : data.source === 'fintrak' && !data.prompt ? (data.mode === 'listing' ? 'Live accounts' : data.searchByName ? 'Account search results' : 'Live account lookup') : '';
    if (data.asOf) message.textContent = `Account positions updated ${new Date(data.asOf).toLocaleString('en-GB', {timeZone: 'Africa/Lagos'})}. View details checks the selected account.`;
  } catch (error) {
    if (!controller.signal.aborted && listController === controller && error.name !== 'AbortError') message.textContent = error.message === 'Request failed' ? 'Unable to load borrowers. Check the connection and press Search to retry.' : error.message;
  } finally {
    if (!controller.signal.aborted && listController === controller) resultsTable.setAttribute('aria-busy', 'false');
  }
}

function searchNow() {
  clearTimeout(searchTimer);
  activeQuery = search.value.trim();
  loadPage();
}

search.addEventListener('input', event => {
  clearTimeout(searchTimer);
  listController?.abort();
  previous.disabled = true;
  next.disabled = true;
  if (event.isComposing) return;
  searchTimer = setTimeout(searchNow, 250);
});
search.addEventListener('compositionend', () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(searchNow, 250);
});
form.addEventListener('submit', event => {
  event.preventDefault();
  searchNow();
});
form.addEventListener('reset', () => {
  clearTimeout(searchTimer);
  activeQuery = '';
  loadPage();
});
previous.addEventListener('click', () => loadPage(currentPage - 1));
next.addEventListener('click', () => loadPage(currentPage + 1));
positionSelect.addEventListener('change', searchNow);
sortSelect.addEventListener('change', searchNow);
document.querySelector('#close-dialog').addEventListener('click', () => dialog.close());
document.querySelector('#done-dialog').addEventListener('click', () => dialog.close());
dialog.addEventListener('click', event => {
  if (event.target !== dialog) return;
  const bounds = dialog.getBoundingClientRect();
  if (event.clientX < bounds.left || event.clientX > bounds.right ||
      event.clientY < bounds.top || event.clientY > bounds.bottom) {
    dialog.close();
  }
});
dialog.addEventListener('close', () => detailController?.abort());
if (typeof ResizeObserver !== 'undefined') {
  new ResizeObserver(updateTableScrollHint).observe(resultsTable);
}
loadPage();

// The borrower has a separate comments page, rather than a nested dialog.
async function openActivity(id, controller = detailController) {
  const link = document.querySelector('#open-history');
  link.href = `/borrowers/${encodeURIComponent(id)}/comments`;
  link.textContent = 'Loading comments…';
  try {
    const data = await readJson(`/api/borrowers/${encodeURIComponent(id)}/comments`, controller.signal);
    if (controller.signal.aborted || detailController !== controller || link.getAttribute('href') !== `/borrowers/${encodeURIComponent(id)}/comments`) return;
    link.textContent = data.total ? `${data.total} ${data.total === 1 ? 'comment' : 'comments'}` : 'No comments yet';
  } catch (error) {
    if (!controller.signal.aborted && detailController === controller && error.name !== 'AbortError') link.textContent = 'View comments';
  }
}

const returnBorrower = new URLSearchParams(location.search).get('borrower');
if (returnBorrower) {
  readJson(`/api/borrowers/${encodeURIComponent(returnBorrower)}`).then(showDetails).catch(() => {
    message.textContent = 'Unable to open borrower details. Search for the borrower to retry.';
  });
}
