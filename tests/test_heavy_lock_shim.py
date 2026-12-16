"""scripts/with-heavy-lock.mjs must hand arguments over unchanged when fleet-ops is absent."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SHIM = Path(__file__).resolve().parent.parent / "scripts" / "with-heavy-lock.mjs"
ARGS = ["a b", "$x", "back`tick", "back\\tick", 'q"uote', "%PATH%", "a&b|c>d^e", "!x!", "end slash\\", 'x\\"y', ""]
DUMP = "import json, os, sys; print(json.dumps([os.environ['FLEET_HEAVY_LOCK_HELD'], sys.argv[1:]]))"

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def run_shim(tmp_path, *command):
    env = {**os.environ, "FLEET_OPS": str(tmp_path / "missing")}
    env.pop("FLEET_HEAVY_LOCK_HELD", None)
    return subprocess.run(["node", str(SHIM), *command], env=env, capture_output=True, text=True, timeout=60)


def test_executable_gets_args_verbatim(tmp_path):
    result = run_shim(tmp_path, sys.executable, "-c", DUMP, *ARGS)
    assert json.loads(result.stdout) == ["1", ARGS], result.stderr


@pytest.mark.skipif(sys.platform != "win32", reason="batch files are Windows only")
def test_batch_shim_gets_args_verbatim(tmp_path):
    folder = tmp_path / "with space & (amp)"
    folder.mkdir()
    (folder / "dump.py").write_text(DUMP)
    (folder / "dump.cmd").write_text(f'@"{sys.executable}" "%~dp0dump.py" %*\n')
    result = run_shim(tmp_path, str(folder / "dump"), *ARGS)
    assert json.loads(result.stdout) == ["1", ARGS], result.stderr


def test_exit_codes(tmp_path):
    assert run_shim(tmp_path, sys.executable, "-c", "raise SystemExit(7)").returncode == 7
    missing = run_shim(tmp_path, "no-such-command-xyz")
    assert missing.returncode == 1
    assert "ENOENT" in missing.stderr


def test_no_command_is_a_usage_error(tmp_path):
    result = run_shim(tmp_path)
    assert result.returncode == 2
    assert result.stderr.startswith("usage:")
