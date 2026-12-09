lines = open('D:/BooksVM/pipeline/fix_gate2.py').readlines()
for i, line in enumerate(lines):
    if 'def align_embeddings_to_df' in line:
        print(f"Line {i+1}: {line.strip()}")