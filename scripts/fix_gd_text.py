path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

# Fix gd_text block
start_marker = 'gd_text = ('
end_marker = 'gd=QLabel(gd_text)'

idx1 = text.find(start_marker)
idx2 = text.find(end_marker)

assert idx1 != -1 and idx2 != -1, f"Markers not found: {idx1}, {idx2}"

clean_gd = '''gd_text = (
            "• To generate images, you do NOT need to download all models (totaling over 50GB+)!\n"
            "• The models below are organized into independent standalone families separated by clear dividers. You only need to pick ONE family suitable for your hardware.\n"
            "• For maximum speed: choose the Qwen-Image-2.1-Turbo family (8 steps ultra-fast).\n"
            "• For simplicity with zero companion files: choose any SDXL checkpoint (Single All-in-One file)."
        )

        '''

new_text = text[:idx1] + clean_gd + text[idx2:]

with open(path, 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(new_text)

print("SUCCESS: gd_text cleaned")

