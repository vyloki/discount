import shutil
import socket
import subprocess
import tempfile
import time

import pytest


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def local_mongod_uri():
    """Start an isolated temporary mongod instance for MongoDB backend tests."""
    mongod_bin = shutil.which("mongod")
    if not mongod_bin:
        pytest.skip("mongod binary not installed locally")

    port = _find_free_port()
    tmp_dir = tempfile.mkdtemp(prefix="dh_mongod_")
    proc = subprocess.Popen(
        [
            mongod_bin,
            "--dbpath",
            tmp_dir,
            "--port",
            str(port),
            "--bind_ip",
            "127.0.0.1",
            "--quiet",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    mp = pytest.MonkeyPatch()
    mp.setenv("ALLOW_LOCAL_MONGODB", "1")
    try:
        ready = False
        for _ in range(50):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    ready = True
                    break
            except OSError:
                time.sleep(0.1)
        if not ready:
            pytest.skip("local mongod failed to start in time")
        yield f"mongodb://127.0.0.1:{port}"
    finally:
        mp.undo()
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(tmp_dir, ignore_errors=True)
