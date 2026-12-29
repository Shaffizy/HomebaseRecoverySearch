const id = location.pathname.split('/')[2];
const endpoint = `/api/borrowers/${encodeURIComponent(id)}`;
const form = document.querySelector('#comment-form');
const text = document.querySelector('#comment-text');
const save = document.querySelector('#save-comment');
const message = document.querySelector('#comment-message');
const historyMessage = document.querySelector('#history-message');
const historyList = document.querySelector('#comment-history');
const older = document.querySelector('#older-comments');
let before;
let pending;
let saving = false;
document.querySelector('#sidebar-comments').href = location.pathname;
document.querySelector('#back-borrower').href = `/?borrower=${encodeURIComponent(id)}`;

async function json(url) {
  const response = await fetch(url, {cache: 'no-store'});
  if (!response.ok) throw new Error('Request failed');
  return response.json();
}

async function loadHistory(cursor) {
  older.disabled = true;
  try {
    const data = await json(`${endpoint}/comments${cursor ? `?before=${cursor}` : ''}`);
    if (!cursor) historyList.replaceChildren();
    for (const item of data.items) {
      const entry = document.createElement('li');
      const date = document.createElement('p');
      date.className = 'comment-meta';
      date.textContent = new Date(item.createdAt).toLocaleString('en-GB', {timeZone: 'Africa/Lagos', dateStyle: 'medium', timeStyle: 'short'}) + ' (Lagos)';
      const body = document.createElement('p');
      body.className = 'comment-body';
      body.textContent = item.text;
      entry.append(date, body);
      historyList.append(entry);
    }
    document.querySelector('#history-title').textContent = `Comment history (${data.total})`;
    historyMessage.textContent = data.total ? '' : 'No comments yet.';
    before = data.nextBefore;
    older.hidden = !before;
  } catch {
    historyMessage.textContent = 'Unable to load history. Refresh the page to retry.';
  } finally {
    older.disabled = false;
  }
}

older.addEventListener('click', () => loadHistory(before));
form.addEventListener('submit', async event => {
  event.preventDefault();
  if (saving) return;
  const body = text.value.trim();
  if (!body) { message.textContent = 'Enter a comment.'; return; }
  if (!pending || pending.text !== body) pending = {text: body, requestId: crypto.randomUUID()};
  saving = true;
  save.disabled = true;
  message.textContent = 'Saving comment…';
  try {
    const response = await fetch(`${endpoint}/comments`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(pending)});
    if (!response.ok) throw new Error('Save failed');
    text.value = '';
    pending = null;
    message.textContent = 'Comment saved.';
    await loadHistory();
  } catch {
    message.textContent = 'Save was not confirmed. Press Save comment to retry; retries will not create duplicates.';
  } finally {
    saving = false;
    save.disabled = false;
  }
});

json(endpoint).then(record => {
  document.querySelector('#borrower-title').textContent = `${record.name} — Comments`;
  save.disabled = false;
  return loadHistory();
}).catch(() => {
  document.querySelector('#borrower-title').textContent = 'Borrower unavailable';
  historyMessage.textContent = 'Unable to open this borrower. Return to search or refresh to retry.';
});
