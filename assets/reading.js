const shelf = document.querySelector('.shelf');
const tools = document.querySelector('.shelf-tools');
const views = tools.querySelectorAll('button');
const search = tools.querySelector('input');
const category = tools.querySelector('select');
const message = document.querySelector('.shelf-status');
const books = Array.from(shelf.querySelectorAll('.volume'), element => ({
  element,
  text: Array.from(element.querySelectorAll('h2, .volume-meta, .reason, .critique'),
                   part => part.textContent).join(' ').toLowerCase()
}));

function switchView(view) {
  shelf.dataset.view = view;
  views.forEach(button => button.setAttribute('aria-pressed', button.dataset.view === view));
}

function filterBooks() {
  const query = search.value.trim().toLowerCase();
  const type = category.value;
  let count = 0;
  books.forEach(({element, text}) => {
    element.hidden = !text.includes(query) || (type !== 'all' && !element.hasAttribute('data-' + type));
    if (!element.hidden) count++;
  });
  message.textContent = !count ? '没有符合条件的书，试试其他关键词或分类。' :
    query || type !== 'all' ? `找到 ${count} 本` : '';
}

function openBook() {
  const target = document.getElementById(location.hash.slice(1));
  if (!target || !shelf.contains(target)) return;
  if (target.hidden) {
    category.value = 'all';
    search.value = '';
    filterBooks();
  }
  switchView('reviews');
  target.scrollIntoView({block: 'start'});
}

for (const option of Array.from(category.options)) {
  if (option.value !== 'all' && !shelf.querySelector(`[data-${option.value}]`)) option.remove();
}
views.forEach(button => button.addEventListener('click', () => {
  if (location.hash) history.replaceState(null, '', location.pathname + location.search);
  switchView(button.dataset.view);
}));
category.addEventListener('change', filterBooks);
search.addEventListener('input', filterBooks);
window.addEventListener('hashchange', openBook);
tools.hidden = false;
filterBooks();
if (location.hash) openBook();
