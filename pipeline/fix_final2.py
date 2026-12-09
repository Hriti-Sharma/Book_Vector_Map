content = open('D:\\BooksVM\\pipeline\\fix_gate2.py').read()
lines = content.split('\n')
new_lines = []
skip_count = 0
for i, line in enumerate(lines):
    if skip_count > 0:
        skip_count -= 1
        continue
    if line.strip() == 'if __name__ == "__main__":':
        new_lines.append(line)
        continue
    if new_lines and new_lines[-1].strip() == 'if __name__ == "__main__":' and line.strip() == 'main()':
        new_lines.append(line)
        skip_count = 4
        continue
    if skip_count > 0:
        skip_count -= 1
        continue
    new_lines.append(line)
content = '\n'.join(new_lines)
open('D:\\BooksVM\\pipeline\\fix_gate2.py', 'w').write(content)
print('Done')