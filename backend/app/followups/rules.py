from datetime import date, datetime, timedelta, timezone

GAPS = [7, 14, 21]
RESET_TYPES = {"Reply received", "Conversation update"}
SEND_TYPES = {"Message sent", "Follow-up sent"}


def normalize_dt(dt: datetime) -> datetime:
    """Normalize naive and aware datetimes to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def local_date(dt: datetime) -> date:
    return normalize_dt(dt).astimezone().date()


def _out(action: str, rule: str, due: date | None = None, stop: bool = False) -> dict:
    return {
        "action": action,
        "rule": rule,
        "due_on": due.isoformat() if due else None,
        "stop": stop
    }


def plan(
    status: str,
    activities: list[tuple[str, datetime | None]],
    today: date | None = None
) -> dict:
    """When and how to follow up next. Pure and deterministic, so every suggestion has a stated reason."""
    today = today or date.today()

    acts = sorted(
        (a for a in activities if a[1] is not None),
        key=lambda x: normalize_dt(x[1])
    )

    last_reply = max(
        (at for t, at in acts if t in RESET_TYPES),
        key=normalize_dt,
        default=None
    )

    sends = [
        at for t, at in acts
        if t in SEND_TYPES
        and (last_reply is None or normalize_dt(at) > normalize_dt(last_reply))
    ]

    last_any = local_date(acts[-1][1]) if acts else None

    def due(base: date | None, days: int) -> date:
        return max((base or today) + timedelta(days=days), today)

    if status in ("Closed", "Not Relevant"):
        return _out("No follow-up needed", f"Status is {status}")

    if status in ("Not Reviewed", "Reviewed"):
        return _out(
            "Review this contact and decide whether to approach",
            "Not in your outreach queue yet"
        )

    if status == "To Approach":
        return _out(
            "Send your first message",
            "Ready to approach: aim to send within 2 days",
            due(today, 2)
        )

    if status == "Drafted":
        return _out(
            "Send the drafted message",
            "A draft is ready: send it within a day",
            due(today, 1)
        )

    if status in ("Message Sent", "Follow-up Due"):
        n = len(sends)

        if n == 0:
            return _out(
                "Follow up",
                "No send is logged yet, so check back in a week",
                due(None, 7)
            )

        if n > len(GAPS):
            return _out(
                "Pause or close this contact",
                f"{n} messages without a reply. More follow-ups risk looking pushy.",
                None,
                True
            )

        return _out(
            "Send a follow-up that adds something new",
            f"No reply after {n} message{'s' if n != 1 else ''}; wait {GAPS[n - 1]} days between sends",
            due(local_date(sends[-1]), GAPS[n - 1])
        )

    if status == "Replied":
        return _out(
            "Reply to them",
            "They answered: respond within 2 days",
            due(local_date(last_reply) if last_reply else last_any, 2)
        )

    if status == "In Discussion":
        return _out(
            "Keep the conversation moving",
            "Active conversation: check in every 5 days",
            due(last_any, 5)
        )

    if status == "Referral Opportunity":
        return _out(
            "Follow up on the referral",
            "A referral is possible: follow up within 3 days",
            due(last_any, 3)
        )

    return _out(
        "Follow up",
        "Default: check back in a week",
        due(last_any, 7)
    )
