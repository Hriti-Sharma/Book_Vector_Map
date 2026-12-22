content = open('web/index.html', encoding='utf-8').read()

# Add trace to selectCore
old1 = 'function selectCore(i){\n    state.__selTime = performance.now();\n    state.sel = i;\n    renderPanel(state);'
new1 = 'function selectCore(i){\n    state.__selTime = performance.now();\n    state.sel = i;\n    console.error("R1_TRACE: selectCore(" + i + ") sel=" + state.sel + " term=" + state.term);\n    renderPanel(state);'

count = content.count(old1)
if count == 1:
    content = content.replace(old1, new1)
    print('1. selectCore trace added')
else:
    print('1. selectCore: found', count, 'occurrences (expected 1)')

# Add trace to selectSearchRow
old2 = 'function selectSearchRow(row){\n    state.hov = -1;\n    state.term = "";\n    const q = document.getElementById("q");\n    if (q) { q.value = ""; }\n    window.__searchEntries = null;\n    window.__idToRow = {};\n    window.__searchMarkers = [];\n    state.connHoverRow = -1;\n    const cnt = document.getElementById("searchCount");\n    if (cnt) cnt.textContent = "";\n    select(row);\n}'
new2 = 'function selectSearchRow(row){\n    state.hov = -1;\n    state.term = "";\n    const q = document.getElementById("q");\n    if (q) { q.value = ""; }\n    console.error("R1_TRACE: selectSearchRow(" + row + ") term cleared, calling select");\n    window.__searchEntries = null;\n    window.__idToRow = {};\n    window.__searchMarkers = [];\n    state.connHoverRow = -1;\n    const cnt = document.getElementById("searchCount");\n    if (cnt) cnt.textContent = "";\n    select(row);\n    console.error("R1_TRACE: selectSearchRow(" + row + ") after select, sel=" + state.sel + " term=" + state.term);\n}'

count = content.count(old2)
if count == 1:
    content = content.replace(old2, new2)
    print('2. selectSearchRow trace added')
else:
    print('2. selectSearchRow: found', count, 'occurrences (expected 1)')

open('web/index.html', 'w', encoding='utf-8').write(content)
print('Done')