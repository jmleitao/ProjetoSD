"""Parser: HTML (Meta 1) e text/plain (ficheiros do raw.githubusercontent.com)."""
import unittest
from unittest import mock

from googol import parser


class FakeResponse:
    def __init__(self, text, content_type, url="http://x/f.py"):
        self.text, self.headers, self.url = text, {"Content-Type": content_type}, url

    def raise_for_status(self):
        pass


class ParseTextTest(unittest.TestCase):
    def test_parse_text(self):
        page = parser.parse_text("def Soma(a, b):\n    return a + b   # Soma\n", "https://raw.githubusercontent.com/o/r/abc/src/calc.py")
        self.assertEqual(page["title"], "calc.py")
        self.assertEqual(page["links"], [])
        self.assertEqual(page["citation"], "def Soma(a, b): return a + b # Soma")
        self.assertIn("soma", page["words"])
        self.assertEqual(len(page["words"]), len(set(page["words"])))      # sem repetidas

    def test_long_text_is_capped(self):
        page = parser.parse_text("palavra " * 500_000, "http://x/f.txt")
        self.assertLessEqual(len(page["citation"]), parser.QUOTE_LEN)
        self.assertEqual(page["words"], ["palavra"])

    def test_title_falls_back_to_url(self):
        self.assertEqual(parser.parse_text("a", "http://x/")["title"], "http://x/")
        self.assertEqual(parser.parse_text("a", "http://")["title"], "http://")


class FetchTest(unittest.TestCase):
    def fetch(self, text, ctype):
        with mock.patch.object(parser.requests, "get", return_value=FakeResponse(text, ctype)):
            return parser.fetch_and_parse("http://x/f.py")

    def test_plain_text_is_accepted(self):
        self.assertEqual(self.fetch("hello world", "text/plain; charset=utf-8")["title"], "f.py")

    def test_html_still_works(self):
        page = self.fetch("<title>T</title><a href='/b'>x</a>", "text/html")
        self.assertEqual((page["title"], page["links"]), ("T", ["http://x/b"]))

    def test_other_types_rejected(self):
        with self.assertRaises(ValueError):
            self.fetch("%PDF", "application/pdf")


if __name__ == "__main__":
    unittest.main()
