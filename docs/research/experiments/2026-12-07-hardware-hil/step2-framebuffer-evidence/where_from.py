"""Does the app come from the binary's frozen bytecode or from the source tree on disk?"""
import sys

root = sys.argv[1] if len(sys.argv) > 1 else ""
for p in (root + "/src", root + "/f469-disco/libs/common/embit/src", root + "/f469-disco/libs/common",
          root + "/f469-disco/libs/unix", root + "/f469-disco/usermods/udisplay_f469/display_unixport"):
    if p not in sys.path:
        sys.path.append(p)
print("sys.path:", sys.path, file=sys.stderr)
import specter  # noqa: E402
print("specter   :", specter.__file__, file=sys.stderr)
import apps.xpubs.xpubs as x  # noqa: E402
print("xpubs     :", x.__file__, file=sys.stderr)
print("taproot method present:", hasattr(x.XpubApp, "_supports_taproot"), file=sys.stderr)
