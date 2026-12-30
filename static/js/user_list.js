// Users page. Without JavaScript the page still works with the Search and Save buttons.

// Search while typing: loads the same page with ?q= and swaps in only the results,
// so the search field keeps its focus.
const form = document.getElementById('user-search');
const input = form.elements.q;
const clearLink = document.getElementById('user-search-clear');
let timer;
let controller;

async function search() {
    const url = new URL(form.action);
    if (input.value.trim()) {
        url.searchParams.set('q', input.value);
    }
    // A slower answer to an earlier search must not replace a newer one
    controller?.abort();
    controller = new AbortController();
    try {
        const response = await fetch(url, { signal: controller.signal });
        const page = new DOMParser().parseFromString(await response.text(), 'text/html');
        document.getElementById('user-results').replaceWith(page.getElementById('user-results'));
        history.replaceState(null, '', url);  // the address shows the search, as after Search
    } catch (error) {
        if (error.name !== 'AbortError') {
            form.submit();  // e.g. the connection dropped: fall back to a normal search
        }
    }
}

input.addEventListener('input', () => {
    clearLink.hidden = !input.value;
    clearTimeout(timer);
    timer = setTimeout(search, 300);  // wait for a short pause in typing
});

clearLink.addEventListener('click', (event) => {
    event.preventDefault();
    input.value = '';
    clearLink.hidden = true;
    input.focus();
    search();
});

// A badge is saved as soon as it is chosen. The listener is on the document because
// the rows are replaced on every search.
document.addEventListener('change', (event) => {
    if (event.target.name === 'badge') {
        event.target.form.requestSubmit();
    }
});
