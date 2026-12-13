path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
for line in lines:
    if 'realism_negative="blurry, out of focus' in line:
        new_lines.append('            realism_negative = ("blurry, out of focus, low resolution, distorted anatomy, malformed body, extra or missing limbs, "\n')
        new_lines.append('                                "duplicate subject, warped face, asymmetrical eyes, unnatural texture, noisy artifacts, oversharpening, text, watermark")\n')
    elif '"duplicate subject, warped face, asymmetrical eyes' in line:
        continue
    else:
        new_lines.append(line)

with open(path, 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print("FIXED")

