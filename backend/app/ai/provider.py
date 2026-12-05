import httpx

from ..config import settings


class AIError(RuntimeError):
    """Model call failed or returned unusable output."""


class AIUnavailable(AIError):
    """Ollama is not reachable."""


class AIBusy(AIError):
    """Another AI request is already running."""


class OllamaProvider:
    """Local Ollama runtime. To add another provider, implement these three methods."""

    name = "ollama"

    def __init__(self, base_url: str, timeout: float = 180.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = httpx.Timeout(timeout, connect=3.0)

    def _get(self, path: str):
        try:
            r = httpx.get(self.base_url + path, timeout=httpx.Timeout(5.0, connect=2.0))
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            raise AIUnavailable("Ollama is not reachable. Is it running?") from e

    def health(self) -> dict:
        try:
            return {"reachable": True, "version": self._get("/api/version").get("version")}
        except AIError:
            return {"reachable": False, "version": None}

    def list_models(self) -> list[dict]:
        data = self._get("/api/tags")
        return [{"name": m["name"], "size_gb": round(m.get("size", 0) / 1e9, 2)} for m in data.get("models", [])]

    def generate_json(self, *, model: str, system: str, prompt: str, schema: dict,
                      max_tokens: int = 700, temperature: float = 0.2) -> tuple[str, dict]:
        payload = {
            "model": model, "stream": False, "think": False, "format": schema, "keep_alive": "5m",
            "options": {"temperature": temperature, "num_ctx": 6144, "num_predict": max_tokens},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        }
        try:
            r = httpx.post(self.base_url + "/api/chat", json=payload, timeout=self.timeout)
        except httpx.HTTPError as e:
            raise AIUnavailable("Could not reach Ollama, or the request timed out.") from e
        if r.status_code == 404:
            raise AIError(f"Model '{model}' is not installed. Run: ollama pull {model}")
        if r.status_code >= 400:
            raise AIError(f"Ollama returned an error ({r.status_code})")
        j = r.json()
        stats = {"eval_count": j.get("eval_count", 0) or 0,
                 "eval_seconds": (j.get("eval_duration", 0) or 0) / 1e9,
                 "total_seconds": (j.get("total_duration", 0) or 0) / 1e9,
                 "truncated": j.get("done_reason") == "length"}
        return j.get("message", {}).get("content", ""), stats


def get_provider():
    if settings.ai_provider == "mock":
        from .mock import MockProvider
        return MockProvider()
    return OllamaProvider(settings.ollama_url)
