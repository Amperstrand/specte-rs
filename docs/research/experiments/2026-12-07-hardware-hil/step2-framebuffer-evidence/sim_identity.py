"""Identity of a simulator: its binary, the bytecode embedded in it, and the source tree it compiles at run time.

usage: sim_identity.py <root> [<root> ...]        (JSON on stdout; simulators.json in the evidence is its output)

For every root: the binary of bin/micropython_unix and whether it is the one of the build directory,
the modules its header of user modules registers, the bytecode frozen into the build (git_info read by
the binary itself, through an empty sys.path entry), and the state of the source tree of the root,
which is what the trace launcher makes the simulator compile when it runs.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time

ENV = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
MODULE = re.compile(r"#define MODULE_DEF_MP_QSTR_\w+ \{ MP_ROM_QSTR\(MP_QSTR_(\w+)\), MP_ROM_PTR\(&(\w+)\)")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def git(root, *args):
    return subprocess.run(["git", "-C", root, *args], capture_output=True, text=True).stdout.strip()


def frozen(root, binary):
    """What the binary says about its embedded bytecode when an empty sys.path entry is in front."""
    code = ("import sys; sys.path.insert(0, ''); import git_info; "
            "print(git_info.REPOSITORY, git_info.BRANCH, git_info.COMMIT)")
    with tempfile.TemporaryDirectory() as empty:
        p = subprocess.run([binary, "-c", code], capture_output=True, text=True, env=ENV, cwd=empty, timeout=60)
    if p.returncode != 0:
        return {"error": p.stderr.strip().splitlines()[-1] if p.stderr.strip() else "no output"}
    repository, branch, commit = p.stdout.split()
    return {"repository": repository, "branch": branch, "commit": commit}


def identity(root):
    unix = os.path.join(root, "f469-disco", "micropython", "ports", "unix")
    binary = os.path.join(root, "bin", "micropython_unix")
    built = os.path.join(unix, "micropython")
    frozen_dir = os.path.join(unix, "build", "frozen_mpy")
    modules = sorted({m for m in (os.path.splitext(os.path.relpath(os.path.join(d, f), frozen_dir))[0]
                                  for d, _, fs in os.walk(frozen_dir) for f in fs if f.endswith(".mpy"))})
    header = open(os.path.join(unix, "build", "genhdr", "moduledefs.h")).read()
    with open(binary, "rb") as f:
        data = f.read()
    xpubs = open(os.path.join(root, "src", "apps", "xpubs", "xpubs.py")).read()
    app = os.path.join(frozen_dir, "app.mpy")
    return {
        "root": root,
        "binary": {"path": binary, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                   "built": time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(binary))),
                   "same_as_build_directory": sha256(binary) == sha256(built)},
        "user_modules_registered": [m.group(1) for m in MODULE.finditer(header)],
        "frozen": {"modules": len(modules), "feature_byte_of_app.mpy": "0x%02x" % open(app, "rb").read()[2],
                   "git_info": frozen(root, binary)},
        "binary_mentions__supports_taproot": data.count(b"_supports_taproot"),
        "source_tree": {"head": git(root, "rev-parse", "HEAD"), "branch": git(root, "rev-parse", "--abbrev-ref", "HEAD"),
                        "dirty_entries": len([l for l in git(root, "status", "--short").splitlines() if l.strip()]),
                        "git_info.COMMIT": re.search(r"COMMIT = '([^']*)'", open(os.path.join(root, "src", "git_info.py")).read()).group(1),
                        "xpubs_has__supports_taproot": "_supports_taproot" in xpubs},
    }


print(json.dumps([identity(r.rstrip("/")) for r in sys.argv[1:]], indent=1))
