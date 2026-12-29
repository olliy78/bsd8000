"""The locator finds the external parts or says which one is missing and how to provide it."""
import os
import subprocess
import sys

import pytest

import env
from conftest import ROOT


def fake_emulator(tmp_path, disktool=True, disk=True):
    core = tmp_path / "emu" / "core" / "primitives"
    core.mkdir(parents=True)
    (core / "z8000.cpp").write_text("")
    if disktool:
        (tmp_path / "emu" / "build").mkdir()
        (tmp_path / "emu" / "build" / "k1520disktool").write_text("#!/bin/sh\n")
        os.chmod(tmp_path / "emu" / "build" / "k1520disktool", 0o755)
    if disk:
        d = tmp_path / "emu" / "disks" / "a5120_16_MUTOS"
        d.mkdir(parents=True)
        (d / env.SEED_DISK_NAME).write_text("")
    return tmp_path / "emu"


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.delenv("BSD8000_SEED_DISK", raising=False)


def test_finds_all_parts(tmp_path, monkeypatch):
    emu = fake_emulator(tmp_path)
    monkeypatch.setenv("K1520EMU", str(emu))
    assert env.emulator() == str(emu)
    assert env.disktool() == str(emu / "build" / "k1520disktool")
    assert env.seed_disk() == str(emu / "disks" / "a5120_16_MUTOS" / env.SEED_DISK_NAME)


def test_missing_emulator(tmp_path, monkeypatch):
    monkeypatch.setenv("K1520EMU", str(tmp_path / "nothing"))
    for find in (env.emulator, env.disktool, env.seed_disk):
        with pytest.raises(env.Missing, match="set K1520EMU=") as e:
            find()
        assert str(tmp_path / "nothing") in str(e.value)


def test_missing_disktool(tmp_path, monkeypatch):
    monkeypatch.setenv("K1520EMU", str(fake_emulator(tmp_path, disktool=False)))
    with pytest.raises(env.Missing, match="k1520disktool not found.*build the emulator"):
        env.disktool()
    assert not (tmp_path / "emu" / "build").exists()           # nothing was built


def test_missing_seed_disk(tmp_path, monkeypatch):
    monkeypatch.setenv("K1520EMU", str(fake_emulator(tmp_path, disk=False)))
    monkeypatch.setattr(env, "ROOT", str(tmp_path / "repo"))
    with pytest.raises(env.Missing, match="BSD8000_SEED_DISK"):
        env.seed_disk()
    monkeypatch.setenv("BSD8000_SEED_DISK", str(tmp_path / "no.hfe"))
    with pytest.raises(env.Missing, match="does not exist"):
        env.seed_disk()


def test_seed_disk_of_neighbour_project(tmp_path, monkeypatch):
    monkeypatch.setenv("K1520EMU", str(fake_emulator(tmp_path, disk=False)))
    monkeypatch.setattr(env, "ROOT", str(tmp_path / "repo"))
    d = tmp_path / "mutos8k-x" / "mutos8000" / "disks" / "gebaut"
    d.mkdir(parents=True)
    (d / env.SEED_DISK_NAME).write_text("")
    assert env.seed_disk() == str(d / env.SEED_DISK_NAME)


@pytest.mark.parametrize("script,args", [("env.py", []), ("tc.py", ["c0"])])
def test_command_exits_77_without_emulator(tmp_path, script, args):
    e = dict(os.environ, K1520EMU=str(tmp_path / "nothing"))
    r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", script)] + args, env=e, capture_output=True,
                       text=True)
    assert r.returncode == 77 and "K1520EMU" in r.stdout + r.stderr, (r.returncode, r.stdout, r.stderr)
