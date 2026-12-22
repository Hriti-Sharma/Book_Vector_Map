content = open('web/index.html', encoding='utf-8').read()

# Trace selectCore
old = 'function selectCore(i){\n    state.__selTime = performance.now();\n    state.sel = i;\n    renderPanel(state);'
new = 'function selectCore(i){\n    console.error("R1_MIN: selectCore(" + i + ") sel before=" + state.sel);\n    state.__selTime = performance.now();\n    state.sel = i;\n    console.error("R1_MIN: selectCore(" + i + ") sel after=" + state.sel);\n    renderPanel(state);'

if old in content:
    content = content.replace(old, new)
    open('web/index.html', 'w', encoding='utf-8').write(content)
    print('selectCore trace added')
else:
    print('selectCore pattern not found')
    idx = content.find('function selectCore(i)')
    if idx >= 0:
        print(repr(content[idx:idx+150]))