content = open('D:/BooksVM/web/index.html', encoding='utf-8').read()
lines = content.split('\n')
for i in range(155, 180):
    if i <= len(lines):
        print(f'{i}: {lines[i-1]}')