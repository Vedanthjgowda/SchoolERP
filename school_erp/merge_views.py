# Read both files and merge
with open(r"C:\Users\vedanth j gowda\Desktop\projects\school_erp\core\views.py", "r") as f:
    content = f.read()

with open(r"C:\Users\vedanth j gowda\Desktop\projects\school_erp\add_views.py", "r") as f:
    additional = f.read().strip()

# Remove the extra function from add_views.py and append it
content = content.rstrip() + additional

with open(r"C:\Users\vedanth j gowda\Desktop\projects\school_erp\core\views.py", "w") as f:
    f.write(content)

print("Merged views successfully")
