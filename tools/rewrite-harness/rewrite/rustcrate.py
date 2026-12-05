"""A scratch cargo crate per unit: the candidate as `src/lib.rs`, optionally with the
harness binary that replays recorded calls. Never built in the project's own target dir."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .contracts import sha8


def crate_dir(cfg, suffix: str = "") -> Path:
    return cfg.resolved_state_dir() / "rust" / (sha8(cfg.current_source_path or "candidate")[:12] + suffix)


def cargo_env(cfg) -> dict[str, str]:
    env = dict(os.environ)
    # Never inherit a CARGO_TARGET_DIR: on a shared host it points at another worktree's
    # artifacts, and a stale dependency silently explains every "phantom" compile error.
    env["CARGO_TARGET_DIR"] = str(cfg.resolved_state_dir() / "rust-target")
    env["CARGO_TERM_COLOR"] = "never"
    return env


def cargo(args: list[str], cwd: Path, cfg, timeout: int) -> subprocess.CompletedProcess:
    cmd = ["cargo", *args, *(["--offline"] if cfg.rust_offline else [])]
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=timeout,
                          env=cargo_env(cfg))


def write_crate(d: Path, lib_text: str, cfg, bin_main: str | None = None) -> Path:
    (d / "src" / "bin").mkdir(parents=True, exist_ok=True)
    deps = (['serde_json = "1"'] if bin_main else []) + list(cfg.rust_deps)
    lines = ["[package]", 'name = "rw_candidate"', 'version = "0.0.0"', f'edition = "{cfg.rust_edition}"',
             "", "[lib]", 'path = "src/lib.rs"', ""]
    if deps:
        lines += ["[dependencies]", *deps, ""]
    if bin_main:
        lines += ["[[bin]]", 'name = "rwvec"', 'path = "src/bin/rwvec.rs"', ""]
    (d / "Cargo.toml").write_text("\n".join(lines), encoding="utf-8")
    (d / "src" / "lib.rs").write_text(lib_text.rstrip("\n") + "\n", encoding="utf-8")
    bin_file = d / "src" / "bin" / "rwvec.rs"
    if bin_main:
        bin_file.write_text(bin_main, encoding="utf-8")
    else:
        bin_file.unlink(missing_ok=True)
    return d
