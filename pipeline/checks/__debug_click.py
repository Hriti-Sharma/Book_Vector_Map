content = open('web/index.html', encoding='utf-8').read()

old = "wrap.addEventListener('click', function(e){\n            const btn = e.target.closest('.list-row');\n            if (!btn) return;\n            const row = parseInt(btn.getAttribute('data-click-row'), 10);\n            if (!isNaN(row)) selectSearchRow(row);\n        });"
new = "wrap.addEventListener('click', function(e){\n            const btn = e.target.closest('.list-row');\n            if (!btn) { console.error('R1_CLICK: no btn, target=' + e.target.tagName + ' class=' + e.target.className); return; }\n            const row = parseInt(btn.getAttribute('data-click-row'), 10);\n            console.error('R1_CLICK: handler row=' + row + ' target=' + e.target.tagName + ' class=' + e.target.className);\n            if (!isNaN(row)) selectSearchRow(row);\n        });"

count = content.count(old)
if count == 1:
    content = content.replace(old, new)
    open('web/index.html', 'w', encoding='utf-8').write(content)
    print('click handler trace added')
else:
    print('click handler pattern: found', count, 'occurrences')
    idx = content.find("wrap.addEventListener('click'")
    if idx >= 0:
        print(repr(content[idx:idx+200]))