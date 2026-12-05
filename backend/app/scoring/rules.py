import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime

from ..importer.parsers import norm_company

STOP = {"and", "the", "for", "with", "senior", "engineer", "engineering", "opportunities", "leadership",
        "professional", "experience", "years", "other", "related", "using", "across", "enterprise", "code", "from"}

RECRUITER = re.compile(r"\b(recruit\w*|talent acquisition|talent partner|sourcer|headhunter|staffing)\b", re.I)
HEAD = re.compile(r"\b(vp|vice president|svp|evp|head of|director|chief|cto|cio|ciso)\b", re.I)
MANAGER = re.compile(r"\b(manager|managing)\b", re.I)
SENIOR_IC = re.compile(r"\b(staff|principal|lead|architect|distinguished|fellow)\b", re.I)
TECH = re.compile(r"\b(engineer\w*|infrastructure|platform|cloud|devops|devsecops|sre|site reliability|security|software|technology|technical|it|data|ml|mlops|ai|systems?|solutions?)\b", re.I)
INFRA = re.compile(r"\b(infrastructure|platform|cloud|devops|devsecops|sre|site reliability|reliability|operations|security)\b", re.I)
CLOUD_ROLE = re.compile(r"\b(devops|devsecops|sre|site reliability|platform engineer\w*|cloud engineer\w*|cloud architect|solutions architect|infrastructure engineer\w*|kubernetes|mlops)\b", re.I)
NON_TECH = re.compile(r"\b(product|marketing|sales|account|finance|legal|hr|human resources|customer success|business development|design\w*|recruit\w*)\b", re.I)
ECOSYSTEM = re.compile(r"\b(aws|amazon web services|azure|microsoft)\b", re.I)

APPROACH_KEY = {
    "Recruiter": "recruiter", "Hiring Manager": "hiring_manager", "Engineering Leader": "engineering_leader",
    "Cloud/DevOps Leader": "engineering_leader", "Former Colleague": "former_colleague",
}
APPROACH_TEXT = {
    "recruiter": "Short note naming your target roles and two proof points. Ask whether they run cloud, platform or SRE searches.",
    "hiring_manager": "Reference their team's domain, show one concrete overlap, and ask for a brief chat about whether the team needs your profile.",
    "engineering_leader": "Peer-level note on a platform or reliability problem in their area. Ask for 15 minutes of perspective, not a job.",
    "former_colleague": "Warm catch-up first, mention the shared employer, then ask what they hear about openings.",
    "referral": "Low-pressure ask for insight on their team. Offer your resume if a role fits.",
}


def tokens(text: str | None) -> set[str]:
    return {t for t in re.findall(r"[a-z][a-z0-9+#-]*", (text or "").lower()) if len(t) >= 3 or t in ("ai", "ml")}


def keywords(items: list[str]) -> set[str]:
    return tokens(" ".join(items)) - STOP


@dataclass
class Ctx:
    keywords: set[str]
    own_companies: dict[str, str]
    signals: dict[str, tuple[str, int, str]]
    schools: list[str] = field(default_factory=list)
    hiring: dict[str, tuple[int, str]] = field(default_factory=dict)


@dataclass
class MsgStats:
    total: int
    out: int
    inn: int
    last: datetime | None


@dataclass
class Result:
    category: str
    score: int
    parts: list[dict]
    summary: str
    approach: str
    strength: str


def strength(m: MsgStats | None, today: date | None = None) -> str:
    if not m or m.total == 0:
        return "none"
    if m.out and m.inn:
        today = today or date.today()
        recent = m.last is not None and (today - m.last.date()).days <= 730
        return "strong" if m.total >= 6 and m.out >= 2 and m.inn >= 2 and recent else "warm"
    return "cold"


def part(label: str, points: int, mx: int, why: str) -> dict:
    return {"label": label, "points": points, "max": mx, "why": why}


def classify(p: str, company: str | None, signal, hiring_here: bool = False) -> tuple[str, int, str]:
    if not p:
        return "Other", 4, "No position on file"
    if RECRUITER.search(p):
        tech = bool(TECH.search(p))
        return "Recruiter", (45 if tech else 40), ("Technical recruiter" if tech else "Recruiter / talent acquisition")
    nontech = bool(NON_TECH.search(p))
    eco = ECOSYSTEM.search(company or "") or re.search(r"\b(aws|azure)\b", p, re.I)
    if eco and (not nontech or re.search(r"technical account|solutions|specialist|partner", p, re.I)):
        return "AWS/Azure Professional", 30, "Works in the AWS / Azure ecosystem"
    if TECH.search(p) and not nontech:
        hiring = hiring_here or (signal is not None and signal[0] in ("applied", "saved"))
        if HEAD.search(p):
            if hiring:
                return "Hiring Manager", 42, "Senior engineering leader at a company with a relevant opening or a job you applied to or saved"
            if INFRA.search(p):
                return "Cloud/DevOps Leader", 42, "Infrastructure, platform or cloud leader"
            return "Engineering Leader", 38, "Engineering director or executive"
        if MANAGER.search(p):
            if hiring:
                return "Hiring Manager", 40, "Engineering manager at a company with a relevant opening or a job you applied to or saved"
            return "Engineering Leader", 36, "Engineering manager"
        if CLOUD_ROLE.search(p):
            if SENIOR_IC.search(p):
                return "Cloud/DevOps Leader", 30, "Senior cloud, DevOps or platform practitioner"
            return ("Referral Potential" if signal else "Other"), 18, "Cloud, DevOps or platform practitioner"
        return ("Referral Potential" if signal else "Other"), 10, "Technical role"
    return "Other", 4, "Role is not obviously relevant"


def score_contact(ctx: Ctx, position: str | None, company: str | None, research_text: str | None,
                  msg: MsgStats | None, today: date | None = None) -> Result:
    p = (position or "").strip()
    comp = norm_company(company)
    signal = ctx.signals.get(comp) if comp else None
    shared = ctx.own_companies.get(comp) if comp else None
    category, role_pts, role_why = classify(p, company, signal, bool(comp) and comp in ctx.hiring)
    parts = [part("Role fit", role_pts, 45, role_why)]

    hits = sorted(ctx.keywords & tokens(f"{p} {research_text or ''}"))
    parts.append(part("Domain match", min(15, 4 * len(hits)), 15,
                      ("Mentions " + ", ".join(hits[:4])) if hits else "No overlap with your focus areas found"))

    if signal:
        kind, n, name = signal
        pts, why = {
            "applied": (15, f"You applied to {n} role{'s' if n != 1 else ''} at {name}"),
            "saved": (10, f"You saved {n} job{'s' if n != 1 else ''} at {name}"),
            "followed": (6, f"You follow {name}"),
        }[kind]
    else:
        pts, why = 0, "No applications, saved jobs or follows at this company"
    parts.append(part("Employer signal", pts, 15, why))
    hire = ctx.hiring.get(comp) if comp else None
    if hire:
        n_open, sample = hire
        hpts = 10 if n_open >= 3 else 6
        hwhy = f"{n_open} open role{'s' if n_open != 1 else ''} match your targets here, such as {sample}"
    else:
        hpts, hwhy = 0, "No matching open roles found on public job boards"
    parts.append(part("Hiring signal", hpts, 10, hwhy))

    st = strength(msg, today)
    rel = {"strong": (15, f"Active two-way history ({msg.total if msg else 0} messages)"),
           "warm": (8, "You have exchanged messages both ways"),
           "cold": (3, "Only one-way messages so far"),
           "none": (0, "No LinkedIn message history")}[st]
    parts.append(part("Relationship", rel[0], 15, rel[1]))

    if shared:
        parts.append(part("Shared employer", 10, 10, f"Works at {shared}, where you also worked (overlap period not verified)"))
    text = re.sub(r"\s+", " ", (research_text or "").lower())
    alumni = next((s for s in ctx.schools if s and re.sub(r"\s+", " ", s.lower()) in text), None)
    if alumni:
        parts.append(part("Alumni", 5, 5, f"Their profile text mentions {alumni}"))

    if category in ("Other", "Referral Potential"):
        if shared:
            category = "Former Colleague"
        elif alumni:
            category = "Alumni"

    total = min(100, sum(x["points"] for x in parts))
    summary = "; ".join(x["why"] for x in parts if x["points"] > 0) or "No strong signals in the export data"
    return Result(category, total, parts, summary, APPROACH_KEY.get(category, "referral"), st)


def dump_score(summary: str, rule_score: int, parts: list[dict], ai: dict | None) -> str:
    return json.dumps({"summary": summary, "rule_score": rule_score, "parts": parts, "ai": ai})


def parse_score(raw: str | None) -> dict:
    empty = {"summary": None, "parts": [], "rule_score": None, "ai": None}
    if not raw:
        return empty
    try:
        d = json.loads(raw)
    except ValueError:
        return {**empty, "summary": raw}
    if not isinstance(d, dict):
        return empty
    ai = d.get("ai")
    parts = list(d.get("parts", []))
    summary = d.get("summary") or ""
    if ai:
        parts.append(part("AI adjustment", ai["points"], 10,
                          f"{ai['reason']} (hiring influence {ai['hiring_influence']}, referral potential {ai['referral_potential']})"))
        summary = f"{summary}. AI: {ai['reason']}"
    return {"summary": summary, "parts": parts, "rule_score": d.get("rule_score"), "ai": ai}


def derived_priority(score: int | None) -> str | None:
    if score is None:
        return None
    return "High" if score >= 70 else "Medium" if score >= 45 else "Low"
