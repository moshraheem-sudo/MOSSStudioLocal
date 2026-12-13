path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
skip = False
for i, l in enumerate(lines):
    if 'welcome_msg = (' in l:
        new_lines.append('            welcome_msg = (\n')
        new_lines.append('                "🎉 Congratulations! Your access request has been approved by the administrator.\\n"\n')
        new_lines.append('                "You can now create and edit images! Use the buttons below to get started."\n')
        new_lines.append('            )\n')
        skip = True
        continue
    if skip:
        if 'self.telegram_worker.send_text(target_user' in l or 'self.telegram_worker.send_home_menu' in l:
            skip = False
            new_lines.append(l)
        continue
    new_lines.append(l)

with open(path, 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print("SUCCESS: welcome_msg fixed")

