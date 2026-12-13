path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

lines[1640] = '        self.telegram_status.setText(f"✅ Approved and activated all {total} users successfully.")\n'
lines[1644] = '        QMessageBox.information(self, "Approved All", f"Approved {total} users successfully and notified them via Telegram.")\n'

with open(path, 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("SUCCESS: line 1641 and 1645 fixed")

