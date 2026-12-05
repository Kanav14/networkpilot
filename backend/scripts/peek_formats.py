"""Prints structure only: header row, fill rates, URL quality, date formats, category values."""
import collections
import csv
import io
import re
import sys
import zipfile

csv.field_size_limit(10_000_000)


def peek(zf, name, must, cats=(), dates=()):
    reader = csv.reader(io.TextIOWrapper(zf.open(name), encoding="utf-8-sig", errors="replace", newline=""))
    header = None
    for r in reader:
        low = [c.strip().lower() for c in r]
        if all(m.lower() in low for m in must):
            header = [c.strip() for c in r]
            break
    print(f"== {name}")
    if not header:
        print("   header row not found")
        return
    pick = lambda names: [h for h in header if h.lower() in {n.lower() for n in names}]
    cats, dates = pick(cats), pick(dates)
    urls = [c for c in header if "url" in c.lower()]
    total = bad = 0
    filled = collections.Counter()
    values = {c: collections.Counter() for c in cats}
    masks = {c: collections.Counter() for c in dates}
    url_ok = collections.Counter()
    for r in reader:
        if not any(r):
            continue
        if len(r) != len(header):
            bad += 1
            continue
        total += 1
        row = dict(zip(header, r))
        for c, v in row.items():
            if v.strip():
                filled[c] += 1
        for c in cats:
            values[c][row[c].strip()] += 1
        for c in dates:
            masks[c][re.sub(r"\d", "9", row[c].strip())] += 1
        for c in urls:
            if "linkedin.com/in/" in row[c].lower():
                url_ok[c] += 1
    pct = lambda n: 100 * n // max(total, 1)
    print(f"   header: {' | '.join(header)}")
    print(f"   rows={total} malformed={bad}")
    print("   filled%: " + ", ".join(f"{c}={pct(filled[c])}" for c in header))
    for c in urls:
        print(f"   {c}: {pct(url_ok[c])}% are /in/ profile URLs")
    for c in cats:
        print(f"   {c} values: {dict(values[c].most_common(8))}")
    for c in dates:
        print(f"   {c} formats: {dict(masks[c].most_common(3))}")


with zipfile.ZipFile(sys.argv[1]) as zf:
    peek(zf, "Connections.csv", ["First Name", "Last Name"], dates=["Connected On"])
    peek(zf, "messages.csv", ["CONVERSATION ID", "DATE"], cats=["FOLDER"], dates=["DATE"])
    peek(zf, "Invitations.csv", ["From", "To"], cats=["Direction"], dates=["Sent At"])
