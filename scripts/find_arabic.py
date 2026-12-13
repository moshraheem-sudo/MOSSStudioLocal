import re

for filepath in ['mossstudio/downloads.py', 'app.py']:
    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    arabic_lines = []
    for i, line in enumerate(lines):
        if re.search(r'[\u0600-\u06FF]', line):
            arabic_lines.append((i + 1, line.strip()))
    print(f'=== {filepath}: {len(arabic_lines)} lines with Arabic ===')
    for num, l in arabic_lines:
        print(f'{num}: {l}')

