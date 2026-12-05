from sqlalchemy.orm import Session

from ..models import AppSetting, Profile

# Starter values, written to the database once on first use and editable in Settings.
STARTER = {
    "headline": "Cloud Consultant / DevOps / Platform Engineering professional",
    "experience": "7+ years",
    "market": "United States",
    "target_roles": [
        "Senior DevOps Engineer", "Senior Platform Engineer", "Cloud Infrastructure Engineer", "SRE",
        "DevSecOps Engineer", "MLOps / AI Infrastructure Engineer", "Cloud Consultant / Solutions Architect",
        "Engineering and Infrastructure leadership opportunities",
    ],
    "focus_areas": [
        "AWS and Microsoft Azure", "Kubernetes, EKS, AKS, OpenShift", "Terraform and Infrastructure as Code",
        "HCP Terraform / Terraform Enterprise", "CI/CD, GitHub Actions, Jenkins, Argo CD",
        "Platform Engineering and SRE", "Observability: OpenTelemetry, Prometheus, Grafana, CloudWatch",
        "DevSecOps, cloud governance and infrastructure automation", "AI/ML infrastructure and MLOps",
    ],
}


def get_setting(db: Session, key: str, default=None):
    row = db.get(AppSetting, key)
    return row.value if row is not None and row.value is not None else default


def set_setting(db: Session, key: str, value) -> None:
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=value))
    else:
        row.value = value


def lines(text) -> list[str]:
    return [x.strip() for x in (text or "").splitlines() if x.strip()]


def ensure_starter(db: Session) -> Profile:
    p = db.get(Profile, 1)
    if p is None:
        p = Profile(id=1)
        db.add(p)
    if get_setting(db, "career.seeded") is None:
        if not (p.headline or "").strip():
            p.headline = STARTER["headline"]
        if not (p.target_roles or "").strip():
            p.target_roles = "\n".join(STARTER["target_roles"])
        set_setting(db, "career.focus_areas", "\n".join(STARTER["focus_areas"]))
        set_setting(db, "career.market", STARTER["market"])
        set_setting(db, "career.experience", STARTER["experience"])
        set_setting(db, "career.seeded", "1")
    db.commit()
    return p


def get_career(db: Session) -> dict:
    p = ensure_starter(db)
    name = get_setting(db, "resume.filename")
    return {
        "headline": p.headline or "", "summary": p.summary or "",
        "experience": get_setting(db, "career.experience", ""), "market": get_setting(db, "career.market", ""),
        "target_roles": lines(p.target_roles),
        "key_skills": [s.strip() for s in (p.key_skills or "").split(",") if s.strip()],
        "focus_areas": lines(get_setting(db, "career.focus_areas", "")),
        "proof_points": lines(get_setting(db, "career.proof_points", "")),
        "first_name": get_setting(db, "career.first_name", "") or "",
        "voice_samples": get_setting(db, "career.voice_samples", "") or "",
        "ask_phrase": get_setting(db, "career.ask_phrase", "") or "",
        "resume": {"filename": name, "chars": len(get_setting(db, "resume.text", "")),
                   "uploaded_at": get_setting(db, "resume.uploaded_at")} if name else None,
    }


def career_context(db: Session) -> str:
    c = get_career(db)
    parts = [f"Headline: {c['headline']}", f"Experience: {c['experience']}", f"Market: {c['market']}",
             "Focus areas: " + "; ".join(c["focus_areas"]), "Target roles: " + "; ".join(c["target_roles"]),
             "Key skills: " + ", ".join(c["key_skills"][:25])]
    if c["summary"]:
        parts.append("Summary: " + c["summary"][:600])
    resume = get_setting(db, "resume.text")
    if resume:
        parts.append("Resume excerpt: " + resume[:1200])
    return "\n".join(parts)


def career_brief(db: Session) -> str:
    """Job targets only. No resume or summary, so a model cannot mistake the user's history for a contact's."""
    c = get_career(db)
    return "\n".join([f"Headline: {c['headline']}", f"Experience: {c['experience']}", f"Market: {c['market']}",
                      "Focus areas: " + "; ".join(c["focus_areas"]), "Target roles: " + "; ".join(c["target_roles"])])
