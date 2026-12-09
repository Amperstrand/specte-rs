"""Their run_tests.py with Bitcoin Core on regtest: the two lines they left out.

usage: run_with_core.py <scratch home>      (run from a copy of test/integration)

Core runs with a datadir under the scratch home and no password of its own: it writes a cookie,
which their util/rpc.py reads from <home>/.bitcoin/regtest/.cookie, and listens on the RPC port
their RPC_PORTS has for regtest. The run waits for that RPC. Nothing of the caller's home is read.
"""

import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

SCRATCH = Path(sys.argv[1]).resolve()
os.environ["HOME"] = str(SCRATCH)
sys.path.insert(1, str((Path(__file__).resolve().parent / "../../f469-disco/libs/common/embit/src").resolve()))
from util.controller import sim
from util.rpc import autodetect_rpc_confs
import unittest

datadir = SCRATCH / ".bitcoin"


def start_core():
    shutil.rmtree(datadir, ignore_errors=True)
    datadir.mkdir(parents=True)
    proc = subprocess.Popen(f"bitcoind -datadir={datadir} -regtest -fallbackfee=0.0002 -deprecatedrpc=create_bdb",
                            shell=True, preexec_fn=os.setsid)
    deadline = time.time() + 60
    while not autodetect_rpc_confs():
        if proc.poll() is not None or time.time() > deadline:
            raise RuntimeError("Bitcoin Core did not answer on regtest")
        time.sleep(1)
    print("Bitcoin Core answers on regtest, by its cookie")
    return proc


def stop_core(proc):
    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    proc.wait(timeout=30)
    time.sleep(1)
    shutil.rmtree(datadir, ignore_errors=True)


def main():
    core = start_core()
    try:
        sim.start()
        try:
            sim.load()
            unittest.main('tests', argv=[sys.argv[0], "-v"])
        finally:
            sim.shutdown()
    finally:
        stop_core(core)


if __name__ == '__main__':
    main()
