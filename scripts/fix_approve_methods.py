path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

# Fix approve status at line 1568
text = text.replace(
    'self.telegram_status.setText(f"\\u2705 keyword keywordApprove keyword keyword: {user_name} ({chat_id})")',
    'self.telegram_status.setText(f"✅ Approved and activated user: {user_name} ({chat_id})")'
)

# Fix question message at line 1590
text = text.replace(
    'f"keyword keyword keyword keywordApprove keyword keyword keyword keyword ({total} keyword) keyword keyword keyword",',
    'f"Are you sure you want to approve all {total} pending requests?\\n\\nAll of them will be granted instant access.",'
)

# Fix approve all status and indent at lines 1641-1645
old_status_block = '''        self.telegram_status.setText(f"\\u2705 keyword keywordApprove keyword keyword keyword keyword ({total} keyword)")

        self.telegram_status.setStyleSheet("font-weight:700;color:#5fd38d")

            QMessageBox.information(self, "Approved All", f"Approved {approved_count} users successfully and notified them via Telegram.")'''

new_status_block = '''        self.telegram_status.setText(f"✅ Approved and activated all {total} users successfully.")
        self.telegram_status.setStyleSheet("font-weight:700;color:#5fd38d")
        QMessageBox.information(self, "Approved All", f"Approved {total} users successfully and notified them via Telegram.")'''

text = text.replace(old_status_block, new_status_block)

with open(path, 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(text)

print("SUCCESS: approve methods cleaned")

