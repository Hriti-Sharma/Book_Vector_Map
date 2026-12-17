"""Test mobile filter in isolation."""
import sys
sys.path.insert(0, 'D:/BooksVM/pipeline/checks')
from filter_test import run_filter_test

result = run_filter_test('http://localhost:8001/web/index.html', 'light', '390x844', 390, 844)
print(f'Mobile light: {"PASS" if result else "FAIL"}')

result = run_filter_test('http://localhost:8001/web/index.html', 'dark', '390x844', 390, 844)
print(f'Mobile dark: {"PASS" if result else "FAIL"}')