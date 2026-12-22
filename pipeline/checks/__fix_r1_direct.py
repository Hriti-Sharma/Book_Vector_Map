content = open('web/index.html', encoding='utf-8').read()

old = 'function selectSearchRow(row){\n    \n\n    state.hov = -1;\n    state.term = "";\n    const q = document.getElementById("q");\n    if (q) { q.value = ""; }\n    window.__searchEntries = null;\n    window.__idToRow = {};\n    window.__searchMarkers = [];\n    state.connHoverRow = -1;\n    const cnt = document.getElementById("searchCount");\n    if (cnt) cnt.textContent = "";\n    select(row);\n    state.term = "";\n    renderPanel(state);\n}'
new = 'function selectSearchRow(row){\n    \n\n    state.hov = -1;\n    state.term = "";\n    state.sel = row;\n    const q = document.getElementById("q");\n    if (q) { q.value = ""; }\n    window.__searchEntries = null;\n    window.__idToRow = {};\n    window.__searchMarkers = [];\n    state.connHoverRow = -1;\n    const cnt = document.getElementById("searchCount");\n    if (cnt) cnt.textContent = "";\n    select(row);\n    state.sel = row;\n    state.term = "";\n    renderPanel(state);\n}'

count = content.count(old)
if count == 1:
    content = content.replace(old, new)
    open('web/index.html', 'w', encoding='utf-8').write(content)
    print('selectSearchRow fixed with explicit state.sel = row')
else:
    print('Pattern found', count, 'occurrences')
    idx = content.find('function selectSearchRow(row)')
    if idx >= 0:
        print(repr(content[idx:idx+250]))