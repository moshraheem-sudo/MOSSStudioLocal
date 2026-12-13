path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

# Fix closeEvent and add main entry point at the end of app.py
close_event_clean = '''    def closeEvent(self, event):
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
        event.accept()

if __name__ == "__main__":
    qapp = QApplication.instance() or QApplication(sys.argv)
    qapp.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
    window = MainWindow()
    window.show()
    sys.exit(qapp.exec())
'''

# Find def closeEvent in text
idx = text.find('def closeEvent(self,event):')
if idx == -1:
    idx = text.find('def closeEvent(self, event):')

assert idx != -1, "closeEvent not found"

new_text = text[:idx] + close_event_clean

with open(path, 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(new_text)

print("SUCCESS: closeEvent and main entry point fixed at end of app.py")

