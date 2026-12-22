content = open('web/index.html', encoding='utf-8').read()

# Add trace to select() shard loading
old = '        } catch(e) {\n            console.error("select: failed to load shard for row " + i + ": " + e);\n            return;\n        }\n    }\n\n    const needShard = !b.work_key;'
new = '        } catch(e) {\n            console.error("select: failed to load shard for row " + i + ": " + e);\n            return;\n        }\n    }\n    console.error("R1_SELECT: after shard load, b=" + (!!b) + " sel=" + (b ? b.title : 'null'));\n\n    const needShard = !b.work_key;'

count = content.count(old)
if count == 1:
    content = content.replace(old, new)
    open('web/index.html', 'w', encoding='utf-8').write(content)
    print('select shard load trace added')
else:
    print('Pattern found', count, 'occurrences')