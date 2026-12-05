import threading
import time

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from .. import metrics
from ..config import settings
from .context import get_setting
from .provider import AIBusy, AIError, get_provider

_lock = threading.Lock()  # one local model call at a time (8 GB RAM)


def get_model(db: Session) -> str:
    return get_setting(db, "ai.model") or settings.ollama_model


def run_structured(db: Session, schema_model: type[BaseModel], system: str, prompt: str,
                   max_tokens: int = 900, temperature: float = 0.2) -> tuple[BaseModel, dict]:
    provider = get_provider()
    model = get_model(db)
    schema = schema_model.model_json_schema()
    task = schema_model.__name__
    if not _lock.acquire(blocking=False):
        metrics.record_ai(task, model, "busy", 0.0, None, 0)
        raise AIBusy("The local model is busy with another request. Try again in a moment.")
    t0, retries, outcome, tps = time.perf_counter(), 0, "error", None
    try:
        feedback, problem = "", "no reply"
        for _ in range(2):
            text, stats = provider.generate_json(model=model, system=system, prompt=prompt + feedback, schema=schema,
                                                 max_tokens=max_tokens, temperature=temperature)
            eval_s = stats.get("eval_seconds") or 0
            if eval_s:
                tps = round(stats.get("eval_count", 0) / eval_s, 1)
            try:
                result = schema_model.model_validate_json(text)
                outcome = "ok"
                return result, {**stats, "model": model}
            except ValidationError as e:
                retries += 1
                if stats.get("truncated"):
                    problem = "the reply was cut off because it was too long"
                    max_tokens = min(max_tokens * 2, 1800)
                    feedback = "\n\nYour previous reply was too long and got cut off. Be much shorter. Return complete JSON only."
                else:
                    problem = "; ".join(f"{'.'.join(map(str, x['loc'])) or 'reply'}: {x['msg']}" for x in e.errors()[:3])
                    feedback = ("\n\nYour previous reply did not match the required JSON schema. "
                                f"Return corrected JSON only. Problems: {problem}")
        outcome = "invalid"
        raise AIError(f"The model did not return valid output ({problem}). Try again, or switch models in Settings.")
    finally:
        _lock.release()
        metrics.record_ai(task, model, outcome, time.perf_counter() - t0, tps, retries)
