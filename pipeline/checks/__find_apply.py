content = open('web/index.html', encoding='utf-8').read()
idx = content.find('function applyShardData')
if idx >= 0:
    # Find the end of this function (next function or end of script)
    # Count braces to find the matching close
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
    print('applyShardData not found')