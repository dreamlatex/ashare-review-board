from pathlib import Path
import tempfile
import unittest

import view


class LocalViewerTests(unittest.TestCase):
    def test_mode_separation(self):
        public = (view.PROJECT / "docs" / "mode.js").read_bytes()
        local = view.resource(view.DEFAULT_OUTPUT, "/mode.js")[1]
        self.assertIn(b"window.SAMPLE", public)
        self.assertIn(b"new URLSearchParams(location.search).get('demo')==='1'", public)
        self.assertIn(b"?demo=1", view.resource(view.DEFAULT_OUTPUT, "/")[1])
        self.assertNotIn(b"PRIVATE_LOCAL", public)
        self.assertEqual(local, b"window.PRIVATE_LOCAL = true;")
        self.assertNotIn(b"window.SAMPLE", local)
        self.assertNotIn(b"window.SAMPLE", view.resource(view.DEFAULT_OUTPUT, "/")[1])

    def test_only_data_files(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / "history").mkdir()
            for path in ("latest.json", "index.json", "history/2026-12-18.json"):
                (out / path).write_text("{}", encoding="utf-8")
                self.assertEqual(view.resource(out, "/data/" + path), ("application/json", b"{}"))
            for path in ("/collect.py", "/data/../README.md", "/data/", "/data/history/bad.json",
                         "/history/2026-12-18.json", "/data/history/../latest.json"):
                with self.assertRaises(FileNotFoundError):
                    view.resource(out, path)
