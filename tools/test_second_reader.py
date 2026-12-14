#!/usr/bin/env python3
"""Offline unit tests for tools/second_reader.py using temporary git repos."""
from __future__ import annotations

import contextlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import second_reader  # noqa: E402


def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(cwd), "-c", "user.name=tester", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", *args],
        capture_output=True,
        text=True,
    )
    if done.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {done.stderr}")
    return done.stdout.strip()


class SecondReaderTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        self.write_file("README.md", "specte-rs test fixture\n")
        self.write_file(
            "rust/crypto/Cargo.toml",
            '[package]\nname = "specte-crypto"\nversion = "0.1.0"\n\n[dependencies]\nzeroize = "=1.9.2"\n',
        )
        self.write_file(
            "rust/crypto/src/lib.rs",
            "pub fn ok(x: u32) -> u32 {\n    x + 1\n}\n",
        )
        self.write_file(
            "rust/Cargo.lock",
            'version = 3\n\n[[package]]\nname = "zeroize"\nversion = "1.9.2"\n',
        )
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        self.base = git(self.repo, "rev-parse", "HEAD")

    def write_file(self, rel: str, content: str) -> Path:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def commit(self, msg: str) -> str:
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", msg)
        return git(self.repo, "rev-parse", "HEAD")

    def run_cli(self, *args: str, env_extra: dict[str, str] | None = None) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        saved = {}
        if env_extra:
            for k, v in env_extra.items():
                saved[k] = os.environ.get(k)
                os.environ[k] = v
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = second_reader.main(list(args))
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        return code, out.getvalue(), err.getvalue()

    def test_clean_sensitive_change_with_tests_has_no_triggers(self):
        self.write_file(
            "rust/crypto/src/lib.rs",
            "pub fn ok(x: u32) -> Option<u32> {\n    // comment mentioning unsafe unwrap() panic!()\n    x.checked_add(1)\n}\n",
        )
        self.write_file(
            "rust/crypto/tests/ok_test.rs",
            "#[test]\nfn checks_ok() {\n    assert_eq!(Some(2), Some(2));\n    let _ = Some(1).unwrap();\n}\n",
        )
        head = self.commit("clean change with test")
        code, md, err = self.run_cli("--base", self.base, "--head", head, "--cwd", str(self.repo))
        self.assertEqual(code, 0, err)
        self.assertIn("**Second-reader required:** YES", md)
        self.assertIn("_None — all static checks clean._", md)
        self.assertIn("Tests alongside sensitive production changes — present (`rust/crypto/tests/ok_test.rs`)", md)
        self.assertIn("(1 in test code ignored)", md)

    def test_all_rust_triggers_detected_with_file_and_line(self):
        self.write_file(
            "rust/wallet/src/key.rs",
            "\n".join([
                "pub fn danger(v: Option<u32>) -> u32 {",
                "    let _p = unsafe { core::mem::zeroed::<u32>() };",
                "    let a = v.unwrap();",
                "    let b = v.expect(\"missing\");",
                "    if a == 0 { panic!(\"zero\"); }",
                "    if b == 1 { todo!(\"later\"); }",
                "    if b == 2 { unimplemented!(\"no\"); }",
                "    #[cfg(feature = \"low-memory\")]",
                "    let c = a + b;",
                "    c",
                "}",
            ]) + "\n",
        )
        head = self.commit("triggers in wallet")
        code, raw, err = self.run_cli("--base", self.base, "--head", head, "--cwd", str(self.repo), "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(raw)
        self.assertTrue(data["second_reader_required"])
        self.assertTrue(data["missing_tests"])
        expected_lines = {
            "unsafe": 2,
            "unwrap": 3,
            "expect": 4,
            "panic": 5,
            "todo": 6,
            "unimplemented": 7,
            "cfg_feature": 8,
        }
        for key, lineno in expected_lines.items():
            hits = data["triggers"][key]
            self.assertEqual(len(hits), 1, key)
            self.assertEqual((hits[0]["file"], hits[0]["line"]), ("rust/wallet/src/key.rs", lineno))

        code, md, err = self.run_cli("--base", self.base, "--head", head, "--cwd", str(self.repo))
        self.assertEqual(code, 0, err)
        for lineno in expected_lines.values():
            self.assertIn(f"`rust/wallet/src/key.rs:{lineno}`", md)
        self.assertIn("Tests alongside sensitive production changes** — missing", md)

    def test_inline_cfg_test_ignores_unwrap_but_flags_unsafe_and_satisfies_tests(self):
        self.write_file(
            "rust/board/firmware/src/main.rs",
            "\n".join([
                "pub fn safe_add(a: u32, b: u32) -> Option<u32> {",
                "    a.checked_add(b)",
                "}",
                "",
                "#[cfg(test)]",
                "mod tests {",
                "    #[test]",
                "    fn works() {",
                "        let v = super::safe_add(1, 2).unwrap();",
                "        let _u = unsafe { v + 0 };",
                "    }",
                "}",
            ]) + "\n",
        )
        head = self.commit("firmware with inline cfg test")
        code, raw, err = self.run_cli("--base", self.base, "--head", head, "--cwd", str(self.repo), "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(raw)
        self.assertFalse(data["missing_tests"])
        self.assertEqual(data["inline_tests_added"], 1)
        self.assertEqual(data["triggers"]["unwrap"], [])
        self.assertEqual(data["skipped_test_hits"].get("unwrap"), 1)
        self.assertEqual(len(data["triggers"]["unsafe"]), 1)
        self.assertTrue(data["triggers"]["unsafe"][0]["in_test"])
        self.assertEqual(data["triggers"]["unsafe"][0]["line"], 10)

    def test_device_crate_is_sensitive_and_its_unwrap_is_named(self):
        self.write_file(
            "rust/board/device/src/wallet.rs",
            "pub fn pick() -> u32 {\n    Some(7).unwrap()\n}\n",
        )
        self.write_file("rust/board/device/tests/pick.rs", "#[test]\nfn picks() {}\n")
        head = self.commit("device")
        code, raw, err = self.run_cli("--base", self.base, "--head", head, "--cwd", str(self.repo), "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(raw)
        self.assertTrue(data["second_reader_required"])
        self.assertEqual(data["classified"]["rust/board/device/"], ["rust/board/device/src/wallet.rs", "rust/board/device/tests/pick.rs"])
        self.assertEqual(len(data["triggers"]["unwrap"]), 1)
        self.assertEqual((data["triggers"]["unwrap"][0]["file"], data["triggers"]["unwrap"][0]["line"]), ("rust/board/device/src/wallet.rs", 2))
        self.assertFalse(data["missing_tests"])

    def test_qr_encode_crate_is_sensitive_and_its_unwrap_is_named(self):
        self.write_file(
            "rust/qr-encode/src/decoder.rs",
            "pub fn pick() -> u32 {\n    Some(7).unwrap()\n}\n",
        )
        self.write_file("rust/qr-encode/tests/pick.rs", "#[test]\nfn picks() {}\n")
        head = self.commit("qr-encode")
        code, raw, err = self.run_cli("--base", self.base, "--head", head, "--cwd", str(self.repo), "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(raw)
        self.assertTrue(data["second_reader_required"])
        self.assertEqual(data["classified"]["rust/qr-encode/"], ["rust/qr-encode/src/decoder.rs", "rust/qr-encode/tests/pick.rs"])
        self.assertEqual(len(data["triggers"]["unwrap"]), 1)
        self.assertEqual((data["triggers"]["unwrap"][0]["file"], data["triggers"]["unwrap"][0]["line"]), ("rust/qr-encode/src/decoder.rs", 2))
        self.assertFalse(data["missing_tests"])

    def test_cargo_toml_new_deps_and_cargo_lock_and_d1_classification(self):
        self.write_file(
            "rust/crypto/Cargo.toml",
            "\n".join([
                "[package]",
                'name = "specte-crypto"',
                'version = "0.1.0"',
                "",
                "[dependencies]",
                'zeroize = "=1.9.3"',
                'subtle = "=2.6.1"',
                "",
                "[dev-dependencies]",
                'hex = "0.4"',
            ]) + "\n",
        )
        self.write_file(
            "rust/Cargo.lock",
            'version = 3\n\n[[package]]\nname = "zeroize"\nversion = "1.9.3"\n\n[[package]]\nname = "subtle"\nversion = "2.6.1"\n',
        )
        self.write_file("tools/gate.sh", "#!/bin/bash\n")
        self.write_file("python/specter_harness/spec.py", "# touched\n")
        head = self.commit("deps lock and d1")
        code, raw, err = self.run_cli("--base", self.base, "--head", head, "--cwd", str(self.repo), "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(raw)
        deps = {(d["crate"], d["section"], d["line"]) for d in data["new_dependencies"]}
        self.assertEqual(deps, {("subtle", "dependencies", 7), ("hex", "dev-dependencies", 10)})
        self.assertEqual(len(data["cargo_lock_changes"]), 1)
        self.assertIn("subtle", data["cargo_lock_changes"][0]["added_packages"])
        self.assertEqual(sorted(data["d1_files"]), ["python/specter_harness/spec.py", "tools/gate.sh"])

        code, md, _ = self.run_cli("--base", self.base, "--head", head, "--cwd", str(self.repo))
        self.assertEqual(code, 0)
        self.assertIn("`rust/crypto/Cargo.toml:7`: `subtle` in `[dependencies]`", md)
        self.assertIn("`rust/Cargo.lock`", md)
        self.assertIn("D1 files touched", md)

    def test_non_sensitive_rust_not_flagged_for_second_reader(self):
        self.write_file("rust/model/src/lib.rs", "fn main() { Some(1).unwrap(); }\n")
        head = self.commit("sim only")
        code, raw, err = self.run_cli("--base", self.base, "--head", head, "--cwd", str(self.repo), "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(raw)
        self.assertFalse(data["second_reader_required"])
        self.assertEqual(data["triggers"]["unwrap"], [])
        self.assertFalse(data["missing_tests"])

    def test_pr_mode_with_fake_gh_offline(self):
        self.write_file(
            "rust/crypto/Cargo.toml",
            '[package]\nname = "specte-crypto"\nversion = "0.1.0"\n\n[dependencies]\nzeroize = "=1.9.3"\nrand_core = "0.6"\n',
        )
        self.write_file(
            "rust/crypto/src/lib.rs",
            "pub fn ok(x: Option<u32>) -> u32 {\n    x.unwrap()\n}\n",
        )
        head = self.commit("pr changes")
        diff_text = git(self.repo, "diff", f"{self.base}..{head}")

        fake_gh = self.root / "fake-gh"
        diff_file = self.root / "pr.diff"
        diff_file.write_text(diff_text, encoding="utf-8")
        fake_gh.write_text(
            "#!/bin/bash\n"
            "if [ \"$1\" = pr ] && [ \"$2\" = view ]; then\n"
            f"  echo '{{\"number\":999,\"title\":\"test\",\"baseRefName\":\"main\",\"headRefName\":\"feat\",\"headRefOid\":\"{head}\"}}'\n"
            "  exit 0\n"
            "fi\n"
            "if [ \"$1\" = pr ] && [ \"$2\" = diff ]; then\n"
            f"  cat '{diff_file}'\n"
            "  exit 0\n"
            "fi\n"
            "exit 1\n",
            encoding="utf-8",
        )
        fake_gh.chmod(fake_gh.stat().st_mode | stat.S_IXUSR)

        out_md = self.root / "checklist.md"
        code, stdout, err = self.run_cli(
            "--pr", "999", "--repo", "test/repo", "--out", str(out_md),
            env_extra={"GH_BIN": str(fake_gh)},
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(stdout, "")
        md = out_md.read_text(encoding="utf-8")
        self.assertIn(f"PR #999 `{head[:12]}`", md)
        self.assertIn("`rust/crypto/src/lib.rs:2`", md)
        self.assertIn("`rand_core` in `[dependencies]`", md)
        self.assertNotIn("`zeroize` in `[dependencies]`", md)

    def test_invalid_git_rev_returns_exit_2(self):
        code, stdout, err = self.run_cli("--base", "deadbeef", "--head", "HEAD", "--cwd", str(self.repo))
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("second_reader:", err)


if __name__ == "__main__":
    unittest.main()
