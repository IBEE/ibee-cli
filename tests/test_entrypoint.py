"""Exercise the installed script and the module outside Typer's in-process runner."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import sysconfig

import pytest

from ibee_cli import __version__

IBEE = shutil.which("ibee", path=sysconfig.get_path("scripts")) or "ibee"
VERSION = f"ibee-cli {__version__}\n"


@pytest.mark.parametrize("command", [[IBEE], [sys.executable, "-m", "ibee_cli.main"]], ids=["script", "module"])
def test_standalone_version_skips_sdk(command, tmp_path, monkeypatch):
    # Fail deterministically on an eager import, independent of the machine's speed.
    (tmp_path / "ibee.py").write_text("raise AssertionError('version loaded the SDK')\n")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path), prepend=os.pathsep)
    result = subprocess.run([*command, "--version"], capture_output=True, text=True)
    assert (result.returncode, result.stdout, result.stderr) == (0, VERSION, "")


def test_completion_takes_precedence_over_version(monkeypatch):
    monkeypatch.setenv("_IBEE_COMPLETE", "complete_bash")
    monkeypatch.setenv("COMP_WORDS", "ibee vm")
    monkeypatch.setenv("COMP_CWORD", "1")
    result = subprocess.run([IBEE, "--version"], capture_output=True, text=True)
    assert result.returncode == 0 and "vms" in result.stdout


def test_mixed_version_arguments_still_use_typer():
    help_first = subprocess.run([IBEE, "--help", "--version"], capture_output=True, text=True)
    assert help_first.returncode == 0 and "vms" in help_first.stdout
    version_first = subprocess.run([IBEE, "--version", "--help"], capture_output=True, text=True)
    assert version_first.returncode == 0 and version_first.stdout == VERSION


@pytest.mark.parametrize("args", [
    [IBEE, "--version", "--unknown"],
    [IBEE, "load-balancers", "update", "lb-1", "--version", "invalid"],
    [sys.executable, "-m", "ibee_cli.main", "--version=no"],
])
def test_version_does_not_mask_usage_errors(args):
    result = subprocess.run(args, capture_output=True, text=True)
    assert result.returncode == 2 and VERSION not in result.stdout


@pytest.mark.skipif(os.name != "posix", reason="POSIX broken pipe semantics")
def test_version_closed_pipe():
    reader, writer = os.pipe()
    os.close(reader)
    with os.fdopen(writer, "wb") as pipe:
        result = subprocess.run([IBEE, "--version"], stdout=pipe, stderr=subprocess.PIPE)
    assert (result.returncode, result.stderr) == (1, b"")
