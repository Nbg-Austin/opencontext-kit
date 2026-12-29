import json
import tempfile
import unittest
from pathlib import Path

from contextforge import build_pack, write_outputs

class ContextForgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "src").mkdir()
        (self.root / "node_modules").mkdir()
        (self.root / "README.md").write_text("# Demo\nUseful project notes.", encoding="utf-8")
        (self.root / "src" / "main.py").write_text(
            'token = "sk-test_123456789012345678901234"\nprint("hello")\n',
            encoding="utf-8",
        )
        (self.root / "node_modules" / "ignored.js").write_text("ignored", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_scan_redacts_and_ignores_dependencies(self):
        pack = build_pack(self.root, budget=2000)
        paths = {item.path for item in pack.files}
        self.assertIn("README.md", paths)
        self.assertIn("src/main.py", paths)
        self.assertNotIn("node_modules/ignored.js", paths)
        self.assertIn("[REDACTED_OPENAI_KEY]", pack.markdown)
        self.assertGreaterEqual(pack.redactions, 1)

    def test_outputs_are_parseable(self):
        pack = build_pack(self.root, budget=2000)
        with tempfile.TemporaryDirectory() as out:
            files = write_outputs(pack, Path(out) / "pack", "both")
            self.assertEqual({p.suffix for p in files}, {".md", ".json"})
            payload = json.loads((Path(out) / "pack.json").read_text(encoding="utf-8"))
            self.assertEqual(payload["version"], "0.1.0")
            self.assertTrue(payload["files"])

if __name__ == "__main__":
    unittest.main()

