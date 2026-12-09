import json
m = json.load(open('D:/BooksVM/data/web/cluster_labels.json', encoding='utf-8'))
untitled_coarse = [c for c,v in m['coarse_labels'].items() if v == ['untitled']]
untitled_fine = [c for c,v in m['fine_labels'].items() if v == ['untitled']]
print(f'Untitled coarse clusters: {untitled_coarse}')
print(f'Untitled fine clusters: {untitled_fine}')
print(f'Total coarse clusters: {len(m["coarse_labels"])}')
print(f'Total fine clusters: {len(m["fine_labels"])}')