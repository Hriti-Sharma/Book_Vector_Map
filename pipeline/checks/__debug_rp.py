content = open('web/index.html', encoding='utf-8').read()

# Add trace to renderPanel
old = 'function renderPanel(state){\n    console.error("R1_DEBUG: renderPanel called term=" + state.term + " sel=" + state.sel);\n\n    const t0 = performance.now();'
new = 'function renderPanel(state){\n    const t0 = performance.now();\n    console.error("R1_RP: renderPanel called sel=" + state.sel + " term=" + state.term + " __selTime=" + state.__selTime + " dt=" + (t0 - (state.__selTime||0)));'

count = content.count(old)
if count == 1:
    content = content.replace(old, new)
    print('renderPanel trace added')
else:
    print('renderPanel pattern: found', count, 'occurrences')
    idx = content.find('function renderPanel(state)')
    if idx >= 0:
        print(repr(content[idx:idx+200]))

open('web/index.html', 'w', encoding='utf-8').write(content)
print('Done')