content = open('web/index.html', encoding='utf-8').read()

# Add debug to selectSearchRow
old = 'function selectSearchRow(row){\n    \n\n    state.hov = -1;\n    state.term = "";\n    const q = document.getElementById("q");\n    if (q) { q.value = ""; }\n    window.__searchEntries = null;\n    window.__idToRow = {};\n    window.__searchMarkers = [];\n    state.connHoverRow = -1;\n    const cnt = document.getElementById("searchCount");\n    if (cnt) cnt.textContent = "";\n    select(row);\n}'

new = 'function selectSearchRow(row){\n    console.error("R1_DEBUG: selectSearchRow(" + row + ") called, term before=" + state.term);\n\n    state.hov = -1;\n    state.term = "";\n    const q = document.getElementById("q");\n    if (q) { q.value = ""; }\n    console.error("R1_DEBUG: selectSearchRow - term after clear=" + state.term + " q.value=" + q.value);\n    window.__searchEntries = null;\n    window.__idToRow = {};\n    window.__searchMarkers = [];\n    state.connHoverRow = -1;\n    const cnt = document.getElementById("searchCount");\n    if (cnt) cnt.textContent = "";\n    console.error("R1_DEBUG: selectSearchRow - calling select(" + row + ")");\n    select(row);\n    console.error("R1_DEBUG: selectSearchRow - after select, term=" + state.term + " sel=" + state.sel);\n}'

if old in content:
    content = content.replace(old, new)
    open('web/index.html', 'w', encoding='utf-8').write(content)
    print('Replaced selectSearchRow')
else:
    print('Could not find selectSearchRow')