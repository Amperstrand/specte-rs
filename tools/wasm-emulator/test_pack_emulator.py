#!/usr/bin/env python3
"""The source marker of the page. A visitor could not tell which commit a page was packed
from: `pack_emulator.py` bakes it into the page — `built from <repository>@<commit> on
<time>`, the commit and the run of the workflow as links, read from the environment of the
run (`GITHUB_SHA`, `GITHUB_REPOSITORY`, `GITHUB_SERVER_URL`, `GITHUB_RUN_ID`), or `built from
an unknown commit` where none is named (a build on a workstation) — in the fine print of the
warning and in the Help tab.

  python3 tools/wasm-emulator/test_pack_emulator.py -v

The tree and the interpreter: nothing else. The directory's test as a whole is
`rust/board/tools/test_wasm_emulator.py`.
"""
from __future__ import annotations

import contextlib
import datetime
import io
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import pack_emulator  # noqa: E402 — the packer is a script beside this file

SHA = '53fa0f2f26c4e3804441e7698cb2d6a0451a1ac7'
WHEN = datetime.datetime(2027, 1, 1, 19, 7, tzinfo=datetime.timezone.utc)
THE_RUN = {'GITHUB_SHA': SHA, 'GITHUB_REPOSITORY': 'Amperstrand/specte-rs',
           'GITHUB_SERVER_URL': 'https://github.com', 'GITHUB_RUN_ID': '1234567890'}
LINK = '<a href="{}" target="_blank" rel="noopener">{}</a>'
THE_COMMIT = LINK.format(f'https://github.com/Amperstrand/specte-rs/commit/{SHA}', 'Amperstrand/specte-rs@53fa0f2')
THE_RUN_LINK = LINK.format('https://github.com/Amperstrand/specte-rs/actions/runs/1234567890', 'run 1234567890')


class TheSourceLine(unittest.TestCase):
    """The line the packer makes of the environment it is given."""

    def test_the_run_of_the_workflow_names_the_commit_the_time_and_the_run(self) -> None:
        self.assertEqual(pack_emulator.source_line(THE_RUN, WHEN),
                         f'built from {THE_COMMIT} on 2027-01-01 19:07 UTC ({THE_RUN_LINK})')

    def test_the_time_is_utc_to_the_minute(self) -> None:
        east = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
        self.assertEqual(pack_emulator.source_line({}, WHEN.astimezone(east)),
                         'built from an unknown commit on 2027-01-01 19:07 UTC')

    def test_where_no_commit_is_named_the_line_says_so(self) -> None:
        """A workstation, where none of the workflow's variables is set; or a sha that is not one."""
        for env in ({}, {'GITHUB_REPOSITORY': 'Amperstrand/specte-rs', 'GITHUB_SERVER_URL': 'https://github.com'},
                    dict(THE_RUN, GITHUB_SHA='HEAD'), dict(THE_RUN, GITHUB_SHA='"><script>x</script>')):
            self.assertEqual(pack_emulator.source_line(env, WHEN),
                             'built from an unknown commit on 2027-01-01 19:07 UTC', env)

    def test_the_commit_is_a_link_only_where_the_run_names_its_home(self) -> None:
        self.assertEqual(pack_emulator.source_line(dict(THE_RUN, GITHUB_SERVER_URL=''), WHEN),
                         'built from Amperstrand/specte-rs@53fa0f2 on 2027-01-01 19:07 UTC')
        self.assertEqual(pack_emulator.source_line(dict(THE_RUN, GITHUB_REPOSITORY=''), WHEN),
                         'built from 53fa0f2 on 2027-01-01 19:07 UTC')
        self.assertEqual(pack_emulator.source_line(dict(THE_RUN, GITHUB_RUN_ID='not-a-number'), WHEN),
                         f'built from {THE_COMMIT} on 2027-01-01 19:07 UTC')

    def test_what_the_environment_says_is_not_markup(self) -> None:
        odd = dict(THE_RUN, GITHUB_REPOSITORY='a/b"><script>x</script>')
        self.assertEqual(pack_emulator.source_line(dict(odd, GITHUB_SERVER_URL='javascript:alert(1)'), WHEN),
                         'built from a/b&quot;&gt;&lt;script&gt;x&lt;/script&gt;@53fa0f2 on 2027-01-01 19:07 UTC',
                         'a server that is not http(s) makes no link')
        line = pack_emulator.source_line(dict(odd, GITHUB_SERVER_URL='https://github.com/"><script>y</script>',
                                              GITHUB_RUN_ID='1" onclick="x'), WHEN)
        self.assertNotIn('<script>', line)
        self.assertEqual(line.count('<a '), 1, 'a run id that is not a number is no link')
        for href in re.findall(r'href="([^"]*)"', line):
            self.assertTrue(href.startswith('https://github.com/'), href)
            self.assertNotIn('"', href, href)


class ThePackedPage(unittest.TestCase):
    """The page the packer writes, from stand-ins for what the build makes."""

    def pack(self, glue: Path, out: Path, env: dict) -> str:
        """`pack_emulator.py --glue GLUE --out OUT` under ENV alone: the page it wrote."""
        argv = ['pack_emulator.py', '--glue', str(glue), '--out', str(out)]
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(sys, 'argv', argv), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pack_emulator.main(), 0)
        return out.read_text(encoding='utf-8')

    def test_the_page_says_where_it_is_from_in_both_places(self) -> None:
        template = (HERE / 'web' / 'template.html').read_text(encoding='utf-8')
        for marker in pack_emulator.SOURCE_MARKERS:
            self.assertEqual(template.count(marker), 1, marker)
        with tempfile.TemporaryDirectory() as tmp:
            glue = Path(tmp) / 'web'
            glue.mkdir()
            (glue / 'specte_wasm_bg.wasm').write_bytes(b'\0asm' + bytes(60))
            (glue / 'specte_wasm.js').write_text('function wasm_bindgen() { return "specte_wasm_bg.wasm"; }\n')
            (glue / 'app.bundle.js').write_text('/* the page, bundled: a stand-in */\n')
            the_page = self.pack(glue, Path(tmp) / 'run.html', THE_RUN)
            a_page = self.pack(glue, Path(tmp) / 'workstation.html', {})
        # the run: the commit (its link carries the whole sha) and the run — the fine print of the warning, the Help tab
        self.assertEqual(the_page.count(f'This page was built from {THE_COMMIT} on '), 2)
        self.assertEqual(the_page.count(f' UTC ({THE_RUN_LINK}).'), 2)
        # the workstation: an unknown commit, and still the time, in UTC
        self.assertEqual(a_page.count('This page was built from an unknown commit on '), 2)
        self.assertRegex(a_page, r'This page was built from an unknown commit on \d{4}-\d\d-\d\d \d\d:\d\d UTC\.')
        for marker in pack_emulator.SOURCE_MARKERS:
            self.assertNotIn(marker, the_page, marker)
            self.assertNotIn(marker, a_page, marker)
        # the warning is the warning still: the line is under its button, in its fine print
        self.assertLess(the_page.index('id="warn-accept"'), the_page.index('id="page-source"'))


if __name__ == '__main__':
    unittest.main()
