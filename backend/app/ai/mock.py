import json
import re

TECH = ("aws", "azure", "kubernetes", "terraform", "docker", "python", "prometheus", "grafana", "jenkins", "argo cd", "ansible", "helm", "gcp")


def _between(prompt: str, start: str, end: str) -> str:
    m = re.search(re.escape(start) + r"\n(.*?)\n\n" + re.escape(end), prompt, re.S)
    return m.group(1).strip() if m else ""


def _label(s: str) -> str:
    return s.upper() if len(s) <= 3 else s.title()


class MockProvider:
    """Deterministic stand-in for Ollama so the demo and CI run without a model. It only reuses text from the prompt."""

    name = "mock"

    def health(self) -> dict:
        return {"reachable": True, "version": "mock"}

    def list_models(self) -> list[dict]:
        return [{"name": "mock:demo", "size_gb": 0.0}]

    def generate_json(self, *, model, system, prompt, schema, max_tokens=700, temperature=0.2):
        handler = getattr(self, f"_{schema.get('title', '')}", None)
        data = handler(prompt) if handler else {}
        return json.dumps(data), {"eval_count": 80, "eval_seconds": 1.0, "total_seconds": 1.1, "truncated": False}

    def _ProfileAnalysis(self, prompt: str) -> dict:
        text = _between(prompt, "PROFILE TEXT (about this contact)", "TASK")
        has = bool(text) and text != "(none provided)"
        first = re.split(r"(?<=[.!?])\s+", text)[0][:200] if has else ""
        skills = [_label(t) for t in TECH if t in text.lower()]
        return {"current_role": "", "current_company": "", "seniority": "unknown", "background_summary": first,
                "skills": skills, "evidence": [first[:80]] if first else [], "confidence": "medium" if has else "low",
                "missing_info": ["Current location"]}

    def _ReplyAssist(self, prompt: str) -> dict:
        reply = _between(prompt, "THEIR REPLY (pasted by me)", "TASK").lower()
        table = [
            ("resume", "wants_resume", "Thanks for getting back to me. I will send my resume here now. Tell me if another format works better.", 3),
            ("refer", "referral_offered", "Thank you, I appreciate that. I will send my resume and a short note you can pass along.", 3),
            ("not hiring", "not_interested", "Understood, thanks for letting me know. I will check back in a few months.", 30),
            ("no openings", "not_interested", "Understood, thanks for letting me know. I will check back in a few months.", 30),
            ("later", "not_now", "Thanks for the update. I will follow up later, and please tell me if anything opens sooner.", 30),
            ("?", "question", "Good question. I will answer it briefly here and I am glad to share more detail if that helps.", 3),
        ]
        for key, intent, response, days in table:
            if key in reply:
                return {"intent": intent, "summary": "They replied to your message.", "suggested_response": response, "next_step_days": days}
        return {"intent": "interested", "summary": "They are open to talking.",
                "suggested_response": "Thanks for replying. Would a short call work for you?", "next_step_days": 3}

    def _ScoreRefinement(self, prompt: str) -> dict:
        return {"hiring_influence": "medium", "referral_potential": "medium", "adjustment": 2,
                "reason": "The profile text mentions platform work that matches your targets."}

    def _ResumeProfile(self, prompt: str) -> dict:
        from ..routers.profile import rank_bullets, skill_map
        text = _between(prompt, "RESUME TEXT", "TASK")
        skills = [_label(s["name"]) for c in skill_map(text) for s in c["skills"]][:20]
        years = re.search(r"\b(\d{1,2})\+?\s+years\b", text, re.I)
        return {"headline": "Platform and DevOps engineer", "years_experience": f"{years.group(1)}+ years" if years else "",
                "skills": skills, "proof_points": rank_bullets(text, 6)}

    def _Polished(self, prompt: str) -> dict:
        return {"message": _between(prompt, "MESSAGE", "TASK")}

    def _Ping(self, prompt: str) -> dict:
        return {"answer": "hello"}
