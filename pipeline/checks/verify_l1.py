"""Verify L1 fix."""
content = open('D:/BooksVM/web/index.html', encoding='utf-8', errors='replace').read()
idx = content.find('<input type="search" id="q"')
if idx >= 0:
    print("FIXED MARKUP:")
    print(repr(content[idx:idx+220]))
else:
    print("NOT FOUND")

# Check body text for leaked markup
import re
# Count how many times aria-label appears outside of tags
body_text_start = content.find('</script>')
# Just check the raw HTML for the leaked pattern
leaked = ' title, author or theme…" aria-label="Search books">'
if leaked in content:
    print(f"LEAKED MARKUP STILL PRESENT: {leaked[:50]}...")
else:
    print("No leaked markup in HTML")
    
# Check autocomplete
if 'autocomplete="off"' in content:
    print("autocomplete=off present")
else:
    print("autocomplete=off MISSING")
