"""Safe LinkedIn export inspector: prints file names, headers and row counts only. No personal data."""
import collections
import csv
import io
import os
import sys
import zipfile
from pathlib import Path

RELEVANT = ("connection", "message", "invitation", "position", "profile", "skill", "education",
            "recommend", "endorse", "email", "company", "job", "contact")
MAX_FILE = 200 * 1024 * 1024
csv.field_size_limit(10_000_000)


def find_header(rows):
    lens = [len(r) for r in rows if r]
    if not lens:
        return None
    width = collections.Counter(lens).most_common(1)[0][0]
    return next((r for r in rows if len(r) == width), None)


def inspect(zf, info):
    with zf.open(info) as raw:
        text = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
        reader = csv.reader(text)
        head = []
        count = 0
        header = None
        for row in reader:
            if header is None:
                head.append(row)
                if len(head) >= 12:
                    header = find_header(head)
                    count = sum(1 for r in head[head.index(header) + 1:] if r) if header else 0
            elif row:
                count += 1
        if header is None:
            header = find_header(head)
            if header:
                count = sum(1 for r in head[head.index(header) + 1:] if r)
    return header, count


def main(path):
    p = Path(path).expanduser()
    with zipfile.ZipFile(p) as zf:
        infos = zf.infolist()
        total = sum(i.file_size for i in infos)
        bad = {i.filename for i in infos if i.filename.startswith(("/", "\\")) or ".." in Path(i.filename).parts}
        ratio = total / max(os.path.getsize(p), 1)
        print(f"entries={len(infos)} uncompressed={total / 1e6:.1f}MB ratio={ratio:.1f}x unsafe_paths={len(bad)}")
        csvs = [i for i in infos if i.filename.lower().endswith(".csv") and i.filename not in bad]
        others = []
        print(f"csv files: {len(csvs)}\n")
        for info in sorted(csvs, key=lambda i: i.filename):
            name = info.filename
            if not any(k in name.lower() for k in RELEVANT):
                others.append(name)
                continue
            if info.file_size > MAX_FILE:
                print(f"{name} | SKIPPED too large ({info.file_size / 1e6:.0f}MB)")
                continue
            try:
                header, count = inspect(zf, info)
                print(f"{name} | rows={count} | {' | '.join(header) if header else 'no header found'}")
            except Exception as e:
                print(f"{name} | ERROR {type(e).__name__}")
        print(f"\nother csv files ({len(others)}): " + ", ".join(others))
        non_csv = [i.filename for i in infos if not i.filename.lower().endswith(".csv") and not i.is_dir()]
        print(f"\nnon-csv files ({len(non_csv)}): " + ", ".join(non_csv[:30]))


if __name__ == "__main__":
    main(sys.argv[1])
