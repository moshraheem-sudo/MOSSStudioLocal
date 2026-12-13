path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

# Fix indent at line 1364
text = text.replace(
'''        if not item:

        QMessageBox.information(self, "Select User", "Please select a user from the access requests list first.")

            return''',
'''        if not item:
            QMessageBox.information(self, "Select User", "Please select a user from the access requests list first.")
            return'''
)

with open(path, 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(text)

print("SUCCESS: line 1364 indent fixed")

