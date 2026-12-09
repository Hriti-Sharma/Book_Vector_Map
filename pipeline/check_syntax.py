import py_compile
try:
    py_compile.compile("D:\\\\BooksVM\\\\pipeline\\\\fix_gate2.py", doraise=True)
    print("Syntax OK")
except Exception as e:
    print(f"Syntax error: {e}")