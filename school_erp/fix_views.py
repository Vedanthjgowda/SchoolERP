import re

# Fix Python 3.11 compatibility issue - curly brace syntax changed
with open(r"C:\Users\vedanth j gowda\Desktop\projects\school_erp\core\views.py", "r") as f:
    content = f.read()

# Convert from Python 3.6 style {%% %} to Python 3.7+ style {{%}}
content = re.sub(r"\{%", r"{{", content)
content = re.sub(r"%\}", r"}}", content)

# Clean up stray imports
content = re.sub(r"^import sys.*$", "", content, flags=re.MULTILINE)

with open(r"C:\Users\vedanth j gowda\Desktop\projects\school_erp\core\views.py", "w") as f:
    f.write(content)
print("Fixed views.py")
