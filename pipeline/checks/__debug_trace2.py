content = open('web/index.html', encoding='utf-8').read()

# Add trace to click handler
old = 'wrap.addEventListener(\'click\', function(e){\n            const btn = e.target.closest(\'.list-row\");\n            if (!btn) { console.error("R1_DEBUG: click handler - no btn found"); return; }\n            const row = parseInt(btn.getAttribute(\'data-click-row\'), 10);\n            console.error("R1_DEBUG: click handler calling selectSearchRow(" + row + ")");\n            if (!isNaN(row)) selectSearchRow(row);\n        });'

# Try different quote styles
old2 = '''wrap.addEventListener('click', function(e){
            const btn = e.target.closest('.list-row');
            if (!btn) return;
            const row = parseInt(btn.getAttribute('data-click-row'), 10);
            if (!isNaN(row)) selectSearchRow(row);
        });'''

new2 = '''wrap.addEventListener('click', function(e){
            const btn = e.target.closest('.list-row');
            if (!btn) { console.error("R1_TRACE: click - no btn"); return; }
            const row = parseInt(btn.getAttribute('data-click-row'), 10);
            console.error("R1_TRACE: click handler row=" + row);
            if (!isNaN(row)) selectSearchRow(row);
        });'''

if old2 in content:
    content = content.replace(old2, new2)
    open('web/index.html', 'w', encoding='utf-8').write(content)
    print('Click handler trace added')
else:
    print('Click handler pattern not found')
    idx = content.find("wrap.addEventListener('click'")
    if idx >= 0:
        print(repr(content[idx:idx+300]))