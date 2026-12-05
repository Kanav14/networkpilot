import re

PAST = {"built", "led", "ran", "wrote", "cut", "drove", "grew", "won", "saved", "set", "made", "took", "brought", "taught", "spoke"}

ASK = {
    "recruiter": "Are you working on any {roles} searches right now?",
    "hiring_manager": "Do you have 15 minutes to tell me what the team needs most?",
    "engineering_leader": "Could I ask you a couple of questions about the work there?",
    "former_colleague": "How are things at {company}?",
    "referral": "Could I ask a couple of questions about the team?",
}


def tidy(s: str) -> str:
    return re.sub(r"\s+([.,?])", r"\1", re.sub(r"\s+", " ", s).strip())


def default_roles_phrase(target_roles: list[str]) -> str:
    items: list[str] = []
    for r in target_roles:
        s = re.sub(r"\b(senior|sr\.?|engineer(ing)?|opportunities|leadership|and)\b", " ", r, flags=re.I)
        s = re.sub(r"\s+", " ", s).strip(" /-,")
        if s and s.lower() not in [i.lower() for i in items]:
            items.append(s)
    items = items[:3]
    if not items:
        return "cloud and DevOps"
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def proof_sentence(proof: str) -> str:
    p = proof.strip().rstrip(".")
    if not p:
        return ""
    first = p.split(" ", 1)[0].lower()
    if first.endswith("ed") or first in PAST:
        return f"I {p[0].lower()}{p[1:]}."
    return f"From my background: {p}."


def note_sentence(note: str | None) -> str:
    n = (note or "").strip()
    if not n:
        return ""
    n = n[0].upper() + n[1:]
    return n if n[-1] in ".?" else n + "."


TEMPLATES: dict[str, dict[str, list[str]]] = {
    "recruiter": {
        "open role": [
            "Hi {first}, I saw that {company} is hiring for {sample_title}. {proof1} Is that role still open? I can send my resume if it helps.",
            "Hi {first}, the {sample_title} opening at {company} caught my eye. {proof1} Who is the best person to talk to about it?",
        ],
        "applied": [
            "Hi {first}, I recently applied for a role at {company} and wanted to write to you directly. {proof1} Would it help if I sent my resume?",
            "Hi {first}, I applied to {company} for {roles} work. {proof1} Could you point me to the right person on the team?",
        ],
        "past conversation": ["Hi {first}, it has been a while since we spoke. I'm now looking for {roles} roles. {proof1} Is there anything open at {company} that fits?"],
        "shared employer": ["Hi {first}, I noticed you recruit at {company}, where I also worked. I'm looking for {roles} roles. {proof1} Do you have anything open that fits?"],
        "your note": ["Hi {first}, {note_sentence} {proof1} Are you working on any {roles} searches right now?",
                      "Hi {first}, {note_sentence} I'm looking for {roles} roles. Do you have anything open at {company}?"],
        "general": [
            "Hi {first}, I'm looking for {roles} roles. {proof1} Do you have anything open at {company}, or do you know someone who does? I'm glad to send my resume.",
            "Hi {first}, I'm starting a search for {roles} roles. {proof1} Are you recruiting for anything like that right now?",
            "Hi {first}, I'm looking for {roles} roles and wanted to write to you directly. Do you have anything open at {company}, or do you know someone who does?",
        ],
    },
    "hiring_manager": {
        "open role": [
            "Hi {first}, I noticed your team at {company} is hiring a {sample_title}. {proof1} Do you have 15 minutes to tell me what the team needs most?",
            "Hi {first}, I'm interested in the {sample_title} role at {company}. {proof1} Would you be open to a short chat about the team?",
        ],
        "applied": ["Hi {first}, I applied for a role at {company} and wanted to introduce myself. {proof1} Do you have 15 minutes to tell me what your team needs?"],
        "past conversation": ["Hi {first}, it has been a while. I'm looking at {roles} roles now and thought of your team at {company}. {proof1} Is anything open?"],
        "shared employer": ["Hi {first}, I see you lead a team at {company}, where I also worked. {proof1} I'm looking at {roles} roles. Would you have 15 minutes to talk?"],
        "your note": ["Hi {first}, {note_sentence} {proof1} Do you have 15 minutes to tell me what your team needs most?"],
        "general": [
            "Hi {first}, I'm exploring {roles} roles and your team at {company} looks close to my background. {proof1} Would you be open to a short conversation?",
            "Hi {first}, I'm looking at {roles} roles at {company}. Would you be open to a 15 minute conversation about your team?",
            "Hi {first}, I'm looking for {roles} roles and wanted to write to you directly. Would you be open to a short conversation?",
        ],
    },
    "engineering_leader": {
        "open role": ["Hi {first}, I saw that {company} is hiring for {sample_title}. {proof1} I'd value 15 minutes of your perspective on the team and the work."],
        "applied": ["Hi {first}, I applied for a role at {company}. {proof1} Could I ask you a couple of questions about the work there?"],
        "past conversation": ["Hi {first}, it has been a while. I'm looking at {roles} roles now. {proof1} Could I get your view on what teams at {company} look for?"],
        "shared employer": ["Hi {first}, we both have {company} in our history. I'm looking at {roles} roles now. Could I get your view on the team there?"],
        "your note": ["Hi {first}, {note_sentence} {proof1} Could I ask you a couple of questions about the work there?"],
        "general": [
            "Hi {first}, I'm exploring {roles} roles and would value your view on the work at {company}. {proof1} Could I ask a few questions over a quick call?",
            "Hi {first}, I'm looking for {roles} roles. Could I ask you a couple of questions about the work at {company}?",
            "Hi {first}, I'm exploring {roles} roles and wanted to write to you directly. Could I ask you a couple of questions?",
        ],
    },
    "former_colleague": {
        "shared employer": ["Hi {first}, it has been a while. I saw you're at {company}, where I also worked. I'm looking at {roles} roles now. How are things there, and do you hear of anything open?"],
        "past conversation": ["Hi {first}, it has been a while. I'm looking at {roles} roles now. How are things at {company}? If you hear of anything open, I'd appreciate a pointer."],
        "applied": ["Hi {first}, I applied for a role at {company} and thought of you. {proof1} Any advice on the team or who to talk to?"],
        "open role": ["Hi {first}, I saw {company} is hiring for {sample_title}. {proof1} What is the team like?"],
        "your note": ["Hi {first}, {note_sentence} I'm looking at {roles} roles now. How are things at {company}?"],
        "general": [
            "Hi {first}, it has been a while. I'm looking at {roles} roles now. How are things at {company}? If you hear of anything open, I'd appreciate a pointer.",
            "Hi {first}, it has been a while. I'm looking at {roles} roles now and thought of you. How are things going?",
        ],
    },
    "referral": {
        "open role": ["Hi {first}, I saw {company} is hiring for {sample_title}. {proof1} Would you be open to sharing what it is like to work on that team?"],
        "applied": ["Hi {first}, I applied for a role at {company} recently. {proof1} Could I ask you a couple of questions about the team before I go further?"],
        "past conversation": ["Hi {first}, it has been a while. I'm looking at {roles} roles now. {proof1} Could I ask you a couple of questions about {company}?"],
        "shared employer": ["Hi {first}, we both have {company} in our history. I'm looking at {roles} roles now. Could I ask you a couple of questions about the team there?"],
        "your note": ["Hi {first}, {note_sentence} {proof1} Could I ask a couple of questions about the team?"],
        "general": [
            "Hi {first}, I'm exploring {roles} roles and you work at {company}. {proof1} Could I ask a couple of questions about the team?",
            "Hi {first}, I'm looking for {roles} roles and you work at {company}. Could I ask a couple of questions about the team?",
            "Hi {first}, I'm exploring {roles} roles and wanted to write to you directly. Could I ask a couple of questions?",
        ],
    },
}

FOLLOWUPS: dict[str, list[str]] = {
    "recruiter": ["Hi {first}, one more detail in case it helps. {proof2} Happy to send my resume. No worries if the timing is off.",
                  "Hi {first}, following up on my note about {roles} roles at {company}. I can send my resume or a short summary, whichever is easier."],
    "hiring_manager": ["Hi {first}, adding one thing relevant to your team. {proof2} Would a short call work?",
                       "Hi {first}, following up on my note. I'm glad to share my resume or a short summary of my work if that helps."],
    "engineering_leader": ["Hi {first}, one more detail that may be relevant. {proof2} Happy to answer any questions about it.",
                           "Hi {first}, following up on my question about the work at {company}. Even a short reply would help."],
    "former_colleague": ["Hi {first}, a quick follow-up on my note. If you hear of anything open at {company}, I'd really appreciate a pointer.",
                         "Hi {first}, following up. I'm still looking at {roles} roles and would value any pointers."],
    "referral": ["Hi {first}, following up on my note. {proof2} I'm glad to send my resume if a role fits.",
                 "Hi {first}, following up on my questions about the team at {company}. A short reply would help a lot."],
}
FALLBACK = "Hi {first}, I'm looking for {roles} roles and wanted to write to you directly. Do you have anything open, or do you know someone who does?"
FOLLOWUP_FALLBACK = "Hi {first}, following up on my note. I'm glad to send my resume or a short summary if that helps."


def _usable(options: list[str], ctx: dict) -> list[str]:
    return [t for t in options if all(ctx.get(k) for k in re.findall(r"{(\w+)}", t))]


def compose_followup(approach: str, ctx: dict, variant: int = 0) -> str:
    options = _usable(FOLLOWUPS.get(approach, FOLLOWUPS["referral"]), ctx) or [FOLLOWUP_FALLBACK]
    return tidy(options[variant % len(options)].format_map(ctx))


def compose(approach: str, hook: str, ctx: dict, variant: int = 0) -> tuple[str, str]:
    """Variant 0 is the best fit for the situation. Higher variants rotate through the other usable templates."""
    table = TEMPLATES.get(approach, TEMPLATES["referral"])
    specific = _usable(table.get(hook, []), ctx)
    options = specific + [t for t in _usable(table["general"], ctx) if t not in specific] or [FALLBACK]
    return tidy(options[variant % len(options)].format_map(ctx)), compose_followup(approach, ctx, variant)
