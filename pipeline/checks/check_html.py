from pathlib import Path
f = Path('D:/BooksVM/web/index.html')
print(f'Exists: {f.exists()}')
print(f'Size: {f.stat().st_size} bytes')
content = f.read_text(encoding='utf-8')
print(f'Contains </html>: {"</html>" in content}')
print(f'Contains <script>: {"<script>" in content}')
print(f'Contains init(): {"init()" in content}')
print(f'Contains BASE_URL: {"BASE_URL" in content}')
print(f'Contains render(): {"render()" in content}')
print(f'Contains select(): {"select()" in content}')
# Check for unclosed tags
import re
tags = re.findall(r'<(\w+)[^>]*>', content)
open_tags = re.findall(r'<(\w+)[^>]*>(?!</\1>)', content)
print(f'Total opening tags found: {len(tags)}')
print(f'Sample tags: {tags[:10]}')