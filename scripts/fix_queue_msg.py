path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
skip = False
for i, l in enumerate(lines):
    if 'if position > 1:' in l:
        new_lines.append('            if position > 1:\n')
        new_lines.append('                queue_msg = (\n')
        new_lines.append('                    f"⏳ Request received and queued (Position: #{position}).\\n"\n')
        new_lines.append('                    f"👥 Active requests are currently processing. Estimated wait time: ~{total_est_minutes:.1f} min.\\n"\n')
        new_lines.append('                    f"⚡ Generation will begin and your image will be delivered here automatically upon completion."\n')
        new_lines.append('                )\n')
        new_lines.append('            else:\n')
        new_lines.append('                queue_msg = (\n')
        new_lines.append('                    f"🚀 Request received. Starting image generation now...\\n"\n')
        new_lines.append('                    f"⏱ Estimated processing time: ~{base_est_minutes:.1f} min."\n')
        new_lines.append('                )\n')
        skip = True
        continue
    if skip:
        if 'self.telegram_worker.send_text(chat_id, queue_msg)' in l:
            skip = False
            new_lines.append(l)
        continue
    new_lines.append(l)

with open(path, 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print("SUCCESS: queue_msg fixed")

