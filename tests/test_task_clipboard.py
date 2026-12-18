import unittest

from gtasks.presentation import task_clipboard_text


class TaskClipboardTest(unittest.TestCase):
    def test_copies_title_and_multiline_notes_verbatim(self):
        title = "Tarefa: https://example.org/topic"
        notes = "Referência\nhttps://example.org/docs?a=1&b=2\n"
        self.assertEqual(task_clipboard_text(title, notes), f"{title}\n\n{notes}")

    def test_copies_title_only_without_notes(self):
        for notes in ("", " \n"):
            self.assertEqual(task_clipboard_text("https://example.org", notes), "https://example.org")
