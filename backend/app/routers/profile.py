import re
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai.context import get_career, get_setting
from ..db import get_db
from ..models import OwnEducation, OwnPosition
from ..outreach.templates import default_roles_phrase
from ..scoring.rules import tokens

router = APIRouter(prefix="/api/profile", tags=["profile"])

TAXONOMY = {
    "Cloud platforms": ["aws", "azure", "gcp", "google cloud", "ec2", "s3", "lambda", "eks", "aks", "gke", "openshift"],
    "Containers and orchestration": ["kubernetes", "k8s", "docker", "helm", "argo cd", "argocd", "eks", "aks", "openshift"],
    "Infrastructure as code": ["terraform", "cloudformation", "pulumi", "ansible", "terragrunt", "bicep", "crossplane"],
    "CI/CD and delivery": ["jenkins", "github actions", "gitlab", "argo cd", "argocd", "circleci", "azure devops", "tekton"],
    "Observability": ["prometheus", "grafana", "opentelemetry", "cloudwatch", "datadog", "splunk", "elk", "new relic", "loki"],
    "Security and governance": ["devsecops", "iam", "vault", "policy as code", "opa", "sentinel", "compliance", "governance", "trivy"],
    "Reliability and platform": ["sre", "slo", "sli", "incident", "on-call", "platform engineering", "backstage"],
    "AI/ML infrastructure": ["mlops", "mlflow", "kubeflow", "sagemaker", "gpu", "llm", "ollama", "vertex ai"],
    "Languages and tooling": ["python", "golang", "bash", "typescript", "java", "powershell", "yaml", "git"],
}
TECH = {w for words in TAXONOMY.values() for w in words if " " not in w}
ACTION = re.compile(r"\b(built|led|designed|engineered|reduced|improved|migrated|automated|delivered|launched|implemented|scaled|cut|saved|increased|owned|created|developed|deployed|optimized|architected|established)\b", re.I)


def year_of(s: str | None) -> int | None:
    m = re.search(r"(19|20)\d{2}", s or "")
    return int(m.group()) if m else None


def skill_map(text: str) -> list[dict]:
    low, out = text.lower(), []
    for cat, words in TAXONOMY.items():
        hits = []
        for w in words:
            n = len(re.findall(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", low))
            if n:
                hits.append((w, n))
        if hits:
            hits.sort(key=lambda x: -x[1])
            out.append({"category": cat, "skills": [{"name": w, "mentions": n} for w, n in hits[:6]], "total": sum(n for _, n in hits)})
    return sorted(out, key=lambda c: -c["total"])


def rank_bullets(text: str, n: int = 8) -> list[str]:
    """The resume lines most worth quoting: results, numbers, named technologies. Exact text from the resume."""
    lines = [re.sub(r"^[\s•·▪●\-–*]+", "", l).strip() for l in re.split(r"[\n\r]+", text)]
    merged: list[str] = []
    for l in lines:
        if merged and l and l[0].islower() and not merged[-1].endswith((".", ";")):
            merged[-1] += " " + l
        else:
            merged.append(l)
    scored: list[tuple[int, str]] = []
    for l in merged:
        for s in re.split(r"(?<=[.;])\s+", l):
            s = s.strip()
            if 40 <= len(s) <= 260:
                score = (3 if re.search(r"\d", s) else 0) + (2 if ACTION.search(s) else 0) + (2 if tokens(s) & TECH else 0)
                if score >= 4:
                    scored.append((score, s))
    out: list[str] = []
    for _, s in sorted(scored, key=lambda x: -x[0]):
        if s not in out:
            out.append(s)
    return out[:n]


def suggest_roles(cats: dict[str, int]) -> list[dict]:
    rules = [
        (("Infrastructure as code", "Cloud platforms"), "Senior DevOps Engineer", "Infrastructure as code on cloud platforms"),
        (("Containers and orchestration", "Cloud platforms"), "Senior Platform Engineer", "Containers on cloud platforms"),
        (("Observability", "Reliability and platform"), "SRE", "Observability and reliability work"),
        (("Security and governance",), "DevSecOps Engineer", "Security and governance experience"),
        (("AI/ML infrastructure",), "MLOps / AI Infrastructure Engineer", "AI and ML infrastructure experience"),
    ]
    return [{"role": role, "why": why} for need, role, why in rules if all(cats.get(n) for n in need)]


@router.get("/insights")
def insights(db: Session = Depends(get_db)):
    career = get_career(db)
    text = get_setting(db, "resume.text") or ""
    positions = list(db.scalars(select(OwnPosition)))
    timeline = [{"company": p.company, "title": p.title, "start": p.started_on, "end": p.finished_on or "Present"}
                for p in sorted(positions, key=lambda p: -(year_of(p.started_on) or 0))]
    starts = [y for y in (year_of(p.started_on) for p in positions) if y]
    smap = skill_map(text + "\n" + " ".join(career["key_skills"]))
    return {
        "has_resume": bool(text), "years": date.today().year - min(starts) if starts else None, "timeline": timeline,
        "education": [{"school": e.school, "degree": e.degree} for e in db.scalars(select(OwnEducation))],
        "skill_map": smap, "bullets": rank_bullets(text) if text else [],
        "suggested_roles": suggest_roles({c["category"]: c["total"] for c in smap}),
        "ask_default": default_roles_phrase(career["target_roles"]),
    }
