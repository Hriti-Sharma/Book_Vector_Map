content = open('web/index.html', encoding='utf-8').read()
import re
for m in re.finditer(r'books\s*[:=]', content):
    start = max(0, m.start()-80)
    end = min(len(content), m.end()+80)
    print(repr(content[start:end]))
    print('---')