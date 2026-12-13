import re, json

with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

results = []
for i, l in enumerate(lines):
    if re.search(r'[\u0600-\u06ff]', l):
        results.append({"line": i + 1, "text": l.strip()})

with open('scripts/app_arabic.json', 'w', encoding='utf-8') as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print(f"Total Arabic lines in app.py: {len(results)}")

