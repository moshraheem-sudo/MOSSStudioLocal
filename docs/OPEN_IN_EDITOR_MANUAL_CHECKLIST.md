# Open in Text Editor — manual checklist

Status: NOT RUN. Complete against the new Release build before shipping.

- [ ] Original tab: open with the header button and Ctrl+E; verify current cleaned text and Arabic/English direction.
- [ ] Formatted tab: open and verify the formatted text, without changing Original.
- [ ] Structured tab: open single and multi-page results with "Page numbers in copy/export" both on and off.
- [ ] PaddleOCR-VL workspace: open cleaned result; return to the same workspace with its page and overlay intact.
- [ ] Edit without applying, return, reopen: verify Replace / Append / Cancel and preserved unsaved text.
- [ ] Apply to result: verify current tab or Paddle result changes; switch tabs and return; verify edits remain.
- [ ] Arabic and mixed-language text: verify selection, line direction, and exact characters after Apply.
- [ ] Switch dark/light themes while editor is open; verify button, text, and caret remain visible.
- [ ] Verify no OCR engine starts or unloads solely because the editor was opened.
- [ ] Paddle workspace: run Plain OCR, switch Original/Formatted/Structured tabs, search text, Copy Page, Export, Jump to Page, Clear Text, pencil button, resize, theme switch.
