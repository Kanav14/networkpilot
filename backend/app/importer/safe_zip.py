import zipfile
from pathlib import Path, PurePosixPath

MAX_ENTRIES = 5_000
MAX_FILE = 300_000_000
MAX_TOTAL = 1_500_000_000
MAX_RATIO = 100


class ZipRejected(ValueError):
    pass


def open_validated(path: Path) -> zipfile.ZipFile:
    """Validate a ZIP. Members are only ever streamed in memory, never extracted to disk."""
    if not zipfile.is_zipfile(path):
        raise ZipRejected("This is not a valid ZIP file")
    zf = zipfile.ZipFile(path)
    infos = zf.infolist()
    if len(infos) > MAX_ENTRIES:
        raise ZipRejected("ZIP has too many entries")
    total = 0
    for info in infos:
        p = PurePosixPath(info.filename.replace("\\", "/"))
        if p.is_absolute() or ".." in p.parts:
            raise ZipRejected("ZIP contains an unsafe path")
        if info.file_size > MAX_FILE:
            raise ZipRejected("ZIP contains a file that is too large")
        total += info.file_size
    if total > MAX_TOTAL or total > max(path.stat().st_size, 1) * MAX_RATIO:
        raise ZipRejected("ZIP expands too much (possible zip bomb)")
    return zf
