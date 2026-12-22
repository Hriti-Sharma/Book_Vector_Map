content = open('web/index.html', encoding='utf-8').read()
idx = content.find('function loadShardForRow')
if idx >= 0:
    depth = 0
    start = idx
    end = idx
    for i in range(idx, len(content)):
        c = content[i]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    print(content[start:end])
else:
    print('loadShardForRow not found as function declaration')
    # Try arrow function or const
    idx2 = content.find('loadShardForRow')
    if idx2 >= 0:
        print('Found at', idx2)
        print(repr(content[idx2:idx2+200]))