content = open('web/index.html', encoding='utf-8').read()

# 1. Add debug to input event handler
old1 = 'document.getElementById("q").addEventListener("input", async e => {\n    state.term = e.target.value.trim().toLowerCase();\n    const side = document.getElementById("sideContent");'
new1 = 'document.getElementById("q").addEventListener("input", async e => {\n    console.error("R1_DEBUG: input fired value=" + JSON.stringify(e.target.value) + " termBefore=" + state.term);\n    state.term = e.target.value.trim().toLowerCase();\n    const side = document.getElementById("sideContent");'

count = content.count(old1)
if count == 1:
    content = content.replace(old1, new1)
    print('1. Input handler debug added')
else:
    print('1. Input handler: found', count, 'occurrences (expected 1)')

# 2. Add debug to selectCore
old2 = 'function selectCore(i){\n\n    state.sel = i;\n    renderPanel(state);'
new2 = 'function selectCore(i){\n    console.error("R1_DEBUG: selectCore(" + i + ") term=" + state.term + " selBefore=" + state.sel);\n\n    state.sel = i;\n    console.error("R1_DEBUG: selectCore - after set sel=" + state.sel);\n    renderPanel(state);'

count = content.count(old2)
if count == 1:
    content = content.replace(old2, new2)
    print('2. selectCore debug added')
else:
    print('2. selectCore: found', count, 'occurrences (expected 1)')

open('web/index.html', 'w', encoding='utf-8').write(content)
print('Done')