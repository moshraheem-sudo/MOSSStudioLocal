from pathlib import Path

path = Path("mossstudio/telegram_bot.py")
text = path.read_text(encoding="utf-8")

old_block = """                    photo_sent = False
                    send_err = None
                    with path.open("rb") as image:
                        try:
                            self._api("sendPhoto",chat_id=item[1],photo=("image.png", image, "image/png"),caption=item[3][:1000],reply_markup=json.dumps(markup))
                            photo_sent = True
                        except Exception as exc:
                            photo_sent = False
                            send_err = str(exc)
                    if not photo_sent:
                        try:
                            with path.open("rb") as image_file:
                                self._api("sendDocument",chat_id=item[1],document=("image.png", image_file, "image/png"),caption=item[3][:1000],reply_markup=json.dumps(markup))
                        except Exception as doc_exc:
                            self._api("sendMessage",chat_id=item[1],text=f"⚠️ Failed to deliver photo to chat: {str(doc_exc).replace(self.token,'[redacted]')}")"""

new_block = """                    photo_sent = False
                    send_err = None
                    file_tuple = _prepare_telegram_photo(path)
                    for attempt in range(3):
                        try:
                            self._api("sendPhoto", chat_id=item[1], photo=file_tuple, caption=item[3][:1000], reply_markup=json.dumps(markup))
                            photo_sent = True
                            break
                        except Exception as exc:
                            photo_sent = False
                            send_err = str(exc)
                            time.sleep(1.0)
                    if not photo_sent:
                        for attempt in range(2):
                            try:
                                with path.open("rb") as image_file:
                                    self._api("sendDocument", chat_id=item[1], document=("image.png", image_file, "image/png"), caption=item[3][:1000], reply_markup=json.dumps(markup))
                                photo_sent = True
                                break
                            except Exception as doc_exc:
                                send_err = str(doc_exc)
                                time.sleep(1.0)
                    if not photo_sent:
                        try:
                            self._api("sendMessage", chat_id=item[1], text=f"⚠️ Failed to deliver photo to chat: {str(send_err).replace(self.token, '[redacted]')}")
                        except Exception:
                            pass"""

if old_block in text:
    text = text.replace(old_block, new_block, 1)
    path.write_text(text, encoding="utf-8")
    print("Successfully patched telegram_bot.py photo delivery!")
else:
    print("Old block not found directly, checking partial...")
    idx = text.find('photo=("image.png", image, "image/png")')
    print("Found at index:", idx)

