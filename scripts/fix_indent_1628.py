path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

bad = '''            if self.telegram_worker and self.telegram_worker.isRunning():

                language = self.telegram_user_languages.get(chat_id, "ar")

            msg = "Your access request has been approved! You can now use the bot to generate images."

                self.telegram_worker.send_home_menu(chat_id)'''

good = '''            if self.telegram_worker and self.telegram_worker.isRunning():
                language = self.telegram_user_languages.get(chat_id, "ar")
                msg = "Your access request has been approved! You can now use the bot to generate images."
                self.telegram_worker.send_home_menu(chat_id)'''

text = text.replace(bad, good)

with open(path, 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(text)

print("SUCCESS: line 1628 indent fixed")

