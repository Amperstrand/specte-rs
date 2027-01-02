#!/usr/bin/env python3
"""What the Python of a run needs, and whether `requirements.txt` names it.

  .venv/bin/python rust/board/tools/test_requirements.py

A `.venv` made from `requirements.txt` wrote the board on 2026-12-09 and then stopped in the
first journey on the host: `cryptography` was not in the file, nor was `mnemonic` (#121). The
first two tests read the imports of the places that `.venv` is made for (the harness, the tools
at the top of `tools/`, and the tools of the board) and hold them against the file; they need
no package. `embit` is excepted: the harness takes it from the tree of the legacy, which is not
a package of the file. The last two have the Python that runs them import what the tools of the
board import, `journey` among them from this directory, as `hw_worker.py` does. Nothing is sent
to a bench host and no board is touched.
"""

from __future__ import annotations

import ast
import importlib
import re
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REQUIREMENTS = ROOT / "requirements.txt"
THE_VENV_IS_MADE_FOR = (
    (ROOT / "python" / "specter_harness", "**/*.py"),
    (ROOT / "tools", "*.py"),
    (HERE, "*.py"),
)
THE_TOOLS_OF_THE_BOARD = ((HERE, "*.py"),)
NAME_IN_THE_FILE = {"PIL": "pillow", "serial": "pyserial", "robot": "robotframework", "smartcard": "pyscard",
                    "zxingcpp": "zxing-cpp"}
FROM_THE_LEGACY_TREE = {"embit"}
THE_MAKE = "uv pip install --python .venv/bin/python -r requirements.txt"


def of_the_repository(name: str) -> bool:
    # tools/wallets/oracles holds modules of this repository too: their tests, at the top of `tools/`,
    # import them by name from there (that directory is no package: #673 makes `tools/wallets` one)
    return any(
        (place / f"{name}.py").exists() or (place / name / "__init__.py").exists()
        for place in (ROOT / "python", ROOT / "tools", ROOT / "tools" / "wallets" / "oracles", HERE)
    )


def imported(places) -> dict[str, str]:
    found: dict[str, str] = {}
    for folder, pattern in places:
        for path in sorted(folder.glob(pattern)):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    names = [node.module]
                else:
                    continue
                for name in names:
                    top = name.split(".")[0]
                    if top in sys.stdlib_module_names or top == "__future__" or of_the_repository(top):
                        continue
                    found.setdefault(top, f"{path.relative_to(ROOT)}:{node.lineno}")
    return found


def named_in_the_file() -> set[str]:
    names = set()
    for line in REQUIREMENTS.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            names.add(re.split(r"[\s=<>!~;\[]", line, 1)[0].lower().replace("_", "-"))
    return names


class TheFile(unittest.TestCase):
    def test_every_third_party_import_is_named(self) -> None:
        named = named_in_the_file()
        missing = {
            module: where
            for module, where in imported(THE_VENV_IS_MADE_FOR).items()
            if module not in FROM_THE_LEGACY_TREE
            and NAME_IN_THE_FILE.get(module, module).lower() not in named
        }
        self.assertEqual(
            missing,
            {},
            "requirements.txt does not name: " + ", ".join(f"{m} ({w})" for m, w in missing.items()),
        )

    def test_the_imports_are_read(self) -> None:
        found = set(imported(THE_VENV_IS_MADE_FOR))
        self.assertLessEqual({"cryptography", "mnemonic", "PIL", "serial", "robot"} | FROM_THE_LEGACY_TREE, found)
        self.assertLessEqual({"cryptography", "mnemonic", "PIL", "serial"}, set(imported(THE_TOOLS_OF_THE_BOARD)))


class ThePythonThatRuns(unittest.TestCase):
    def test_it_imports_what_the_tools_of_the_board_import(self) -> None:
        missing = []
        for module in sorted(imported(THE_TOOLS_OF_THE_BOARD)):
            try:
                importlib.import_module(module)
            except ImportError as error:
                missing.append(f"{module} ({error})")
        self.assertEqual(
            missing,
            [],
            f"{sys.executable} cannot import " + ", ".join(missing) + f". The .venv is made by: {THE_MAKE}",
        )

    def test_journey_is_imported_from_this_directory(self) -> None:
        done = subprocess.run([sys.executable, "-c", "import journey"], cwd=HERE, capture_output=True, text=True)
        self.assertEqual(
            done.returncode, 0, f"{sys.executable}: {done.stderr.strip()}. The .venv is made by: {THE_MAKE}"
        )


if __name__ == "__main__":
    unittest.main()
