path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
skip = False
for i, line in enumerate(lines):
    if 'gd_text = (' in line:
        new_lines.append('        gd_text = """• To generate images, you do NOT need to download all models (totaling over 50GB+)!\n')
        new_lines.append('• The models below are organized into independent standalone families separated by clear dividers. You only need to pick ONE family suitable for your hardware.\n')
        new_lines.append('• For maximum speed: choose the Qwen-Image-2.1-Turbo family (8 steps ultra-fast).\n')
        new_lines.append('• For simplicity with zero companion files: choose any SDXL checkpoint (Single All-in-One file)."""\n')
        skip = True
        continue
    if skip:
        if 'gd=QLabel(gd_text)' in line:
            skip = False
            new_lines.append(line)
        continue
    new_lines.append(line)

with open(path, 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print("SUCCESS: replaced with triple quotes")

