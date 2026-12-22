content = open('web/index.html', encoding='utf-8').read()

old = 'function selectSearchRow(row){\n    \n\n    state.hov = -1;\n    state.term = "";\n    const q = document.getElementById("q");\n    if (q) { q.value = ""; }\n    window.__searchEntries = null;\n    window.__idToRow = {};\n    window.__searchMarkers = [];\n    state.connHoverRow = -1;\n    const cnt = document.getElementById("searchCount");\n    if (cnt) cnt.textContent = "";\n    select(row);\n}'
new = 'function selectSearchRow(row){\n    \n\n    state.hov = -1;\n    state.term = "";\n    const q = document.getElementById("q");\n    if (q) { q.value = ""; }\n    window.__searchEntries = null;\n    window.__idToRow = {};\n    window.__searchMarkers = [];\n    state.connHoverRow = -1;\n    const cnt = document.getElementById("searchCount");\n    if (cnt) cnt.textContent = "";\n    // Ensure book entry exists so renderPanel works on unloaded shards\n    if (!state.books || !state.books[row]) {\n        if (!state.books) state.books = [];\n        state.books[row] = { work_key: '', title: '', author: '', id: '' };\n    }\n    state.sel = row;\n    renderPanel(state);\n    select(row);\n}'

count = content.count(old)
if count == 1:
    content = content.replace(old, new)
    open('web/index.html', 'w', encoding='utf-8').write(content)
    print('selectSearchRow fixed')
else:
    print('Pattern found', count, 'occurrences')