content = open('D:\\BooksVM\\pipeline\\fix_gate2.py').read()
lines = content.split('\n')
new_lines = []
skip_next = False
for i, line in enumerate(lines):
    if skip_next:
        skip_next = False
        continue
    if line.strip() == 'if __name__ == "__main__":':
        new_lines.append(line)
        continue
    if new_lines and new_lines[-1].strip() == 'if __name__ == "__main__":' and line.strip() == 'main()':
        new_lines.append(line)
        skip_next = True
        continue
    if skip_next:
        skip_next = False
        continue
    new_lines.append(line)
content = '\n'.join(new_lines)
open('D:\\BooksVM\\pipeline\\fix_gate2.py', 'w').write(content)
print('Done')