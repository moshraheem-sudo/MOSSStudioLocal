import json

with open('scripts/app_arabic.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

groups = []
curr = []
for item in data:
    if not curr or item['line'] - curr[-1]['line'] <= 5:
        curr.append(item)
    else:
        groups.append(curr)
        curr = [item]
if curr:
    groups.append(curr)

for g in groups:
    r_start = g[0]['line']
    r_end = g[-1]['line']
    print(f"Range {r_start}..{r_end} ({len(g)} lines):")
    for x in g[:4]:
        s = x['text'].encode('ascii', 'backslashreplace').decode('ascii')
        print(f"   {x['line']}: {s[:110]}")

