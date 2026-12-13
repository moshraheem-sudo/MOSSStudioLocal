path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i, l in enumerate(lines):
    if 'ct=QLabel(' in l and 'Custom Models' in l:
        lines[i] = '            ct=QLabel("📁 Custom Models & Installed Files")\n'
        print("Fixed line", i+1)

with open(path, 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("SUCCESS: line 2523 indent fixed")

