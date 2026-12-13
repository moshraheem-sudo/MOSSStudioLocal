path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
skip = False
for i, l in enumerate(lines):
    if 'req_text = (' in l:
        new_lines.append('                req_text = (\n')
        new_lines.append('                    f"🔔 <b>New Join Request:</b>\\n\\n"\n')
        new_lines.append('                    f"👤 Name: <b>{display_name}</b>\\n"\n')
        new_lines.append('                    f"🆔 Chat ID: <code>{chat_id}</code>\\n"\n')
        new_lines.append('                    f"📅 Date: {req_data[\'requested_at\']}\\n\\n"\n')
        new_lines.append('                    f"👇 You can approve or reject using the buttons below:"\n')
        new_lines.append('                )\n')
        skip = True
        continue
    if skip:
        if 'markup = {' in l:
            skip = False
            new_lines.append(l)
        continue
    new_lines.append(l)

with open(path, 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print("SUCCESS: req_text block fixed")

