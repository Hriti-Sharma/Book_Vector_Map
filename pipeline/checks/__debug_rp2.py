content = open('web/index.html', encoding='utf-8').read()

# Add trace to renderPanel
old = 'function renderPanel(state){\n    const t0 = performance.now();\n\n    const side = document.getElementById("sideContent");'
new = 'function renderPanel(state){\n    const t0 = performance.now();\n    console.error("R1_RP: renderPanel sel=" + state.sel + " term=" + state.term);\n\n    const side = document.getElementById("sideContent");'

count = content.count(old)
if count == 1:
    content = content.replace(old, new)
    open('web/index.html', 'w', encoding='utf-8').write(content)
    print('renderPanel trace added')
else:
    print('renderPanel pattern: found', count, 'occurrences')