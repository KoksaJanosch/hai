from __future__ import annotations

import os
import stat
import sys
import threading

import pytest

from hai import safe_fs
from hai.errors import HaiError
from hai.export import run_export
from hai.publish import exclusive_lock
from hai.safe_fs import SourceReader

posix = pytest.mark.skipif(sys.platform == "win32", reason="requires POSIX links and file types")


def rejected(home, code):
    with pytest.raises(HaiError, match=code):
        run_export(home.config, home.out, home.state)
    assert not home.archive.exists()


@posix
@pytest.mark.parametrize("name", ["automations.yaml", ".storage/core.area_registry", ".HA_VERSION"])
def test_linked_source_is_refused(home, name, opened):
    home.write()
    path = home.config / name
    path.unlink()
    path.symlink_to(home.config / "secrets.yaml")
    opened.clear()
    rejected(home, "source_is_link")
    assert not any("secrets" in p for p in opened)


@posix
def test_linked_folder_and_output_are_refused(home, tmp_path):
    home.write()
    storage = home.config / ".storage"
    storage.rename(tmp_path / "elsewhere")
    storage.symlink_to(tmp_path / "elsewhere")
    rejected(home, "source_is_link")
    storage.unlink()
    (tmp_path / "elsewhere").rename(storage)
    home.out.mkdir()
    victim = tmp_path / "victim"
    victim.write_text("beze změny")
    home.archive.symlink_to(victim)
    with pytest.raises(HaiError, match="output_is_link"):
        run_export(home.config, home.out, home.state)
    assert victim.read_text() == "beze změny"


@posix
def test_fifo_is_refused_without_blocking(home):
    home.write()
    (home.config / "automations.yaml").unlink()
    os.mkfifo(home.config / "automations.yaml")
    rejected(home, "source_not_regular_file")


@posix
def test_archive_is_private(home):
    home.run()
    assert stat.S_IMODE(home.archive.stat().st_mode) == 0o600


def test_size_limit(home, monkeypatch):
    home.write()
    monkeypatch.setitem(safe_fs.SOURCES, "automations.yaml", 10)
    rejected(home, "source_too_large")


def test_change_during_run_is_detected(home):
    home.write()
    reader = SourceReader(home.config)
    reader.read("automations.yaml")
    reader.verify_unchanged()
    (home.config / "automations.yaml").write_text("[]")
    with pytest.raises(HaiError, match="source_changed"):
        reader.verify_unchanged()


def test_second_run_is_refused(home):
    home.write()
    with exclusive_lock(home.state):
        rejected(home, "already_running")
    home.run()


def test_failed_write_keeps_previous_archive(home, monkeypatch):
    home.run()
    before = home.archive.read_bytes()

    def full(fd):
        raise OSError(28, "HAI_CANARY_1")
    monkeypatch.setattr("hai.publish.os.fsync", full)
    with pytest.raises(HaiError, match="output_write_failed"):
        home.run()
    assert home.archive.read_bytes() == before
    assert os.listdir(home.out) == ["hai-context.zip"]


def test_parallel_runs_leave_valid_archive(home):
    home.write()
    codes = []

    def work():
        try:
            run_export(home.config, home.out, home.state)
            codes.append("ok")
        except HaiError as err:
            codes.append(err.code)
    threads = [threading.Thread(target=work) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert "ok" in codes and set(codes) <= {"ok", "already_running"}
    assert "context.md" in home.files()


def test_inputs_are_untouched(home):
    home.write()
    before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in home.config.rglob("*") if p.is_file()}
    run_export(home.config, home.out, home.state)
    assert before == {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in home.config.rglob("*") if p.is_file()}
