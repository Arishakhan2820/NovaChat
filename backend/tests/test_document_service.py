import os
import time
from pathlib import Path

from app.config import get_settings
from app.services.document_service import cleanup_stale_temp_files


def test_cleanup_removes_only_stale_temp_files() -> None:
    temp_dir = get_settings().temp_upload_dir
    temp_dir.mkdir(parents=True, exist_ok=True)
    stale, fresh, other = temp_dir / "old.pdf.part", temp_dir / "new.pdf.part", temp_dir / "keep.txt"
    for path in (stale, fresh, other):
        path.write_bytes(b"x")
    two_hours_ago = time.time() - 7200
    os.utime(stale, (two_hours_ago, two_hours_ago))
    os.utime(other, (two_hours_ago, two_hours_ago))

    assert cleanup_stale_temp_files() == 1
    assert not stale.exists()
    assert fresh.exists()
    assert other.exists()  # only *.part files are ever touched
    for path in (fresh, other):
        Path(path).unlink()


def test_cleanup_without_temp_dir_is_a_noop(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path / "does-not-exist")
    assert cleanup_stale_temp_files() == 0
