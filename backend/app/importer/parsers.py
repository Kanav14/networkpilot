import csv
import io
import re
from datetime import datetime
from urllib.parse import unquote

csv.field_size_limit(10_000_000)

_SLUG = re.compile(r"linkedin\.com/in/([^/?#\s,]+)", re.I)
_CORP = {"inc", "llc", "ltd", "corp", "corporation", "co", "company", "limited", "gmbh", "plc"}

CONNECTED_FMTS = ("%d-%b-%y", "%d %b %Y", "%b %d, %Y", "%Y-%m-%d")
MESSAGE_FMTS = ("%Y-%m-%d %H:%M:%S UTC",)
INVITE_FMTS = ("%m/%d/%y, %I:%M %p", "%d/%m/%y, %I:%M %p")


def slug_of(url):
    m = _SLUG.search(url or "")
    return unquote(m.group(1)).lower() if m else None


def urls_in(text):
    return [u for u in re.split(r"[,\s]+", text or "") if _SLUG.search(u)]


def norm_company(name):
    words = re.sub(r"[^\w\s]", " ", (name or "").lower()).split()
    while words and words[-1] in _CORP:
        words.pop()
    return " ".join(words)


def parse_dt(value, fmts):
    s = (value or "").strip()
    for f in fmts:
        try:
            return datetime.strptime(s, f)
        except ValueError:
            continue
    return None


def find_member(zf, name):
    low = name.lower()
    return next((n for n in zf.namelist() if n.lower() == low), None)


def find_members(zf, pattern):
    rx = re.compile(pattern, re.I)
    return sorted(n for n in zf.namelist() if rx.fullmatch(n))


def read_table(zf, member, must, bad=None):
    """Yield dict rows. The header row is found by name, so preamble lines are ignored."""
    reader = csv.reader(io.TextIOWrapper(zf.open(member), encoding="utf-8-sig", errors="replace", newline=""))
    header = None
    for row in reader:
        if header is None:
            if all(m.lower() in [c.strip().lower() for c in row] for m in must):
                header = [c.strip() for c in row]
            continue
        if not any(c.strip() for c in row):
            continue
        if len(row) != len(header):
            if bad is not None:
                bad["n"] += 1
            continue
        yield {h: v.strip() for h, v in zip(header, row)}
    if header is None and bad is not None:
        bad["no_header"] = 1
