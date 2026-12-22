content = open('web/index.html', encoding='utf-8').read()
print('Property setter present:', 'Object.defineProperty(state, "sel"' in content)
print('selectSearchRow fix present:', 'state.term = "";' in content and 'renderPanel(state);' in content)
print('__selTime in selectCore:', 'state.__selTime' in content)
# Show selectSearchRow
idx = content.find('function selectSearchRow(row)')
if idx >= 0:
    print('--- selectSearchRow ---')
    print(repr(content[idx:idx+300]))
# Show selectCore
idx = content.find('function selectCore(i)')
if idx >= 0:
    print('--- selectCore ---')
    print(repr(content[idx:idx+200]))