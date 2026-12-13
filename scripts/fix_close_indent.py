path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

bad = '''        def closeEvent(self, event):
        if not self._allow_exit:
            event.ignore()
            self.hide()
            self.tray.show()
            bot_state = "Active" if (self.telegram_worker and self.telegram_worker.isRunning()) else "Ready"
            self.tray.setToolTip(f"MOSS Studio Local \\u2014 Running in system tray (Bot: {bot_state})")
            if not getattr(self, "_tray_tip_shown", False):
                self._tray_tip_shown = True
                self.tray.showMessage(
                    "MOSS Studio Local",
                    "MOSS Studio Local is still running in the system tray.\\nClick the icon to restore the window, or right-click to exit.",
                    QSystemTrayIcon.MessageIcon.Information, 4000
                )
            return
        event.accept()'''

good = '''    def closeEvent(self, event):
        if not self._allow_exit:
            event.ignore()
            self.hide()
            self.tray.show()
            bot_state = "Active" if (self.telegram_worker and self.telegram_worker.isRunning()) else "Ready"
            self.tray.setToolTip(f"MOSS Studio Local — Running in system tray (Bot: {bot_state})")
            if not getattr(self, "_tray_tip_shown", False):
                self._tray_tip_shown = True
                self.tray.showMessage(
                    "MOSS Studio Local",
                    "MOSS Studio Local is still running in the system tray.\\nClick the icon to restore the window, or right-click to exit.",
                    QSystemTrayIcon.MessageIcon.Information, 4000
                )
            return
        event.accept()'''

# Handle escaped unicode if present
if bad not in text:
    bad = bad.replace('\\u2014', '—')
if bad not in text:
    bad = bad.replace('—', '\\u2014')

idx = text.find('closeEvent(self, event):')
assert idx != -1, "closeEvent not found"

start_pos = text.rfind('\n', 0, idx) + 1
end_pos = text.find('event.accept()', idx) + len('event.accept()')

text = text[:start_pos] + good + text[end_pos:]

with open(path, 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(text)

print("SUCCESS: closeEvent indent fixed")

