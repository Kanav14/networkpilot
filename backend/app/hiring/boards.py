import re
from urllib.parse import parse_qs, urlparse

import httpx

from ..importer.parsers import norm_company
from ..scoring.rules import NON_TECH, tokens

VENDORS = ("greenhouse", "lever", "ashby", "smartrecruiters", "workable", "recruitee", "workday")
PROBE_VENDORS = VENDORS[:-1]  # Workday cannot be guessed from a name; it needs a careers URL
SUFFIX = {"technologies", "technology", "software", "systems", "labs", "group", "solutions", "holdings", "global"}
SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,59}$")
WORKDAY_RE = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)*\.myworkdayjobs\.com/[A-Za-z0-9_-]{1,80}$")
LOCALE_RE = re.compile(r"^[a-z]{2}-[A-Z]{2}$")
US_STATES = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY "
                "NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split())
NON_US = re.compile(r"\b(emea|europe|uk|united kingdom|canada|india|apac|latam|germany|france|ireland|australia|singapore)\b", re.I)
SYNONYMS = {"sre": ("reliability",), "devops": ("devsecops", "infra"), "infrastructure": ("infra",),
            "kubernetes": ("k8s",), "mlops": ("ml",)}


def expand_keywords(kw: set[str]) -> set[str]:
    out = set(kw)
    for key, extra in SYNONYMS.items():
        if key in kw:
            out.update(extra)
    return out


def valid_slug(vendor: str, slug: str) -> bool:
    return bool(WORKDAY_RE.match(slug)) if vendor == "workday" else bool(SLUG_RE.match(slug))


def slug_candidates(company: str) -> list[str]:
    """Guess public job-board names from a company name. Only these guesses are ever sent over the network."""
    words = norm_company(re.sub(r"\(.*?\)", " ", company or "")).split()
    out: list[str] = []

    def add(ws: list[str]) -> None:
        for s in ("".join(ws), "-".join(ws)) if ws else ():
            if len(s) >= 2 and SLUG_RE.match(s) and s not in out:
                out.append(s)

    add(words)
    if len(words) > 1 and words[-1] in SUFFIX:
        add(words[:-1])
    return out[:3]


def parse_careers_url(url: str) -> tuple[str, str] | None:
    try:
        u = urlparse((url or "").strip())
    except ValueError:
        return None
    if u.scheme not in ("http", "https"):
        return None
    host, parts = (u.hostname or "").lower(), [p for p in u.path.split("/") if p]
    if host == "greenhouse.io" or host.endswith(".greenhouse.io"):
        if parts and parts[0] == "embed":
            vals = parse_qs(u.query).get("for")
            return ("greenhouse", vals[0]) if vals else None
        return ("greenhouse", parts[0]) if parts else None
    if host == "jobs.lever.co" and parts:
        return "lever", parts[0]
    if host == "jobs.ashbyhq.com" and parts:
        return "ashby", parts[0]
    if host in ("jobs.smartrecruiters.com", "careers.smartrecruiters.com") and parts:
        return "smartrecruiters", parts[0]
    if host == "apply.workable.com" and parts:
        return "workable", parts[0]
    if host.endswith(".recruitee.com"):
        return "recruitee", host.split(".")[0]
    if host.endswith(".myworkdayjobs.com"):
        site = next((p for p in parts if not LOCALE_RE.match(p)), None)
        return ("workday", f"{host}/{site}") if site else None
    return None


def us_ok(location: str | None) -> bool:
    if not location or not location.strip():
        return True
    low = location.lower()
    if re.search(r"\b(united states|usa)\b|\bu\.s\.", low):
        return True
    if re.search(r"\bremote\b", low):
        return not NON_US.search(low)
    if any(s in US_STATES for s in re.findall(r",\s*([A-Z]{2})\b", location)):
        return True
    return bool(re.search(r"\bUS\b", location))


def is_target(title: str, kw: set[str]) -> bool:
    if not title or NON_TECH.search(title):
        return False
    return bool(tokens(title) & kw)


def _get_json(client: httpx.Client, url: str, params: dict | None = None):
    try:
        r = client.get(url, params=params)
        return r.json() if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None


def _post_json(client: httpx.Client, url: str, payload: dict):
    try:
        r = client.post(url, json=payload)
        return r.json() if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None


def fetch_greenhouse(client, slug, terms=None):
    board = _get_json(client, f"https://boards-api.greenhouse.io/v1/boards/{slug}")
    data = _get_json(client, f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs") if isinstance(board, dict) else None
    if not isinstance(data, dict):
        return None
    jobs = [{"id": str(j.get("id", "")), "title": j.get("title") or "", "location": (j.get("location") or {}).get("name"),
             "department": None, "url": j.get("absolute_url")} for j in data.get("jobs", []) if isinstance(j, dict)]
    return board.get("name"), jobs


def fetch_lever(client, slug, terms=None):
    data = _get_json(client, f"https://api.lever.co/v0/postings/{slug}", {"mode": "json"})
    if not isinstance(data, list):
        return None
    jobs = []
    for j in data:
        if isinstance(j, dict):
            cat = j.get("categories") or {}
            jobs.append({"id": str(j.get("id", "")), "title": j.get("text") or "", "location": cat.get("location"),
                         "department": cat.get("team") or cat.get("department"), "url": j.get("hostedUrl")})
    return None, jobs


def fetch_ashby(client, slug, terms=None):
    data = _get_json(client, f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
    raw = data.get("jobs") if isinstance(data, dict) else None
    if not isinstance(raw, list):
        return None
    jobs = [{"id": str(j.get("id", "")), "title": j.get("title") or "", "location": j.get("location"),
             "department": j.get("department") or j.get("team"), "url": j.get("jobUrl") or j.get("applyUrl")}
            for j in raw if isinstance(j, dict) and j.get("isListed", True)]
    return None, jobs


def fetch_smartrecruiters(client, slug, terms=None):
    data = _get_json(client, f"https://api.smartrecruiters.com/v1/companies/{slug}/postings", {"limit": 100})
    items = data.get("content") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:  # unknown companies return an empty list
        return None
    jobs = []
    for j in items:
        if not isinstance(j, dict):
            continue
        loc = j.get("location") or {}
        place = ", ".join(x for x in (loc.get("city"), loc.get("region"), (loc.get("country") or "").upper()) if x)
        if loc.get("remote"):
            place = f"Remote, {place}" if place else "Remote"
        jobs.append({"id": str(j.get("id", "")), "title": j.get("name") or "", "location": place or None,
                     "department": (j.get("department") or {}).get("label"),
                     "url": f"https://jobs.smartrecruiters.com/{slug}/{j.get('id')}"})
    return None, jobs


def fetch_workable(client, slug, terms=None):
    data = _get_json(client, f"https://apply.workable.com/api/v1/widget/accounts/{slug}", {"details": "true"})
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        return None
    jobs = [{"id": str(j.get("shortcode") or j.get("id") or ""), "title": j.get("title") or "",
             "location": ", ".join(x for x in (j.get("city"), j.get("state"), j.get("country")) if x) or None,
             "department": j.get("department"), "url": j.get("url")} for j in data["jobs"] if isinstance(j, dict)]
    return data.get("name"), jobs


def fetch_recruitee(client, slug, terms=None):
    data = _get_json(client, f"https://{slug}.recruitee.com/api/offers/")
    offers = data.get("offers") if isinstance(data, dict) else None
    if not isinstance(offers, list):
        return None
    jobs = [{"id": str(o.get("id", "")), "title": o.get("title") or "", "location": o.get("location"),
             "department": o.get("department"), "url": o.get("careers_url")}
            for o in offers if isinstance(o, dict) and o.get("status", "published") == "published"]
    return None, jobs


def fetch_workday(client, slug, terms=None):
    host, site = slug.split("/", 1)
    tenant = host.split(".")[0]
    jobs, seen, ok = [], set(), False
    for term in (terms or [""])[:4]:
        data = _post_json(client, f"https://{host}/wday/cxs/{tenant}/{site}/jobs",
                          {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": term})
        if not isinstance(data, dict):
            continue
        ok = True
        for j in data.get("jobPostings") or []:
            path = j.get("externalPath") if isinstance(j, dict) else None
            if path and path not in seen:
                seen.add(path)
                jobs.append({"id": path, "title": j.get("title") or "", "location": j.get("locationsText"),
                             "department": None, "url": f"https://{host}/en-US/{site}{path}"})
    return (None, jobs) if ok else None


FETCHERS = {"greenhouse": fetch_greenhouse, "lever": fetch_lever, "ashby": fetch_ashby,
            "smartrecruiters": fetch_smartrecruiters, "workable": fetch_workable, "recruitee": fetch_recruitee,
            "workday": fetch_workday}
