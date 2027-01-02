"""The tests of the planted defects (tools/differential/plants.py): what an apply does to a
disposable tree and what a revert brings back. No build and no driver: the plants are applied
to a file made here from their own old text.

    .venv/bin/python tools/differential/test_plants.py -v
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plants  # noqa: E402


class Plants(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="plants-test-")
        self.root = Path(self.tmp.name)
        self.file = self.root / plants.TOUCH
        self.file.parent.mkdir(parents=True)
        self.text = "".join(plant["old"] for plant in plants.PLANTS if plant["file"] == plants.TOUCH)
        self.file.write_text(self.text, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_two_plants_in_one_file_are_reverted_from_one_backup(self):
        # review #651 F10: the second entry raised on the backup the first had unlinked, and the
        # registry stayed behind
        said = [plants.apply(self.root, name) for name in ("digit-routed-as-key", "stale-release-is-a-tap")]
        self.assertEqual([item["applied"] for item in said], [True, True])
        registry = self.root / plants.REGISTRY
        held = json.loads(registry.read_text())
        self.assertEqual((len(held), len({entry["backup"] for entry in held})), (2, 1))
        self.assertEqual(plants.revert(self.root), [plants.TOUCH])
        self.assertEqual(self.file.read_text(encoding="utf-8"), self.text)
        self.assertFalse((self.root / (plants.TOUCH + plants.BACKUP)).exists())
        self.assertFalse(registry.exists())

    def test_revert_with_nothing_applied_touches_nothing(self):
        self.assertEqual(plants.revert(self.root), [])
        self.assertEqual(self.file.read_text(encoding="utf-8"), self.text)
        self.assertEqual(sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*") if p.is_file()), [plants.TOUCH])


if __name__ == "__main__":
    unittest.main()
