from pathlib import Path

from pydantic_settings import BaseSettings

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    data_dir: Path = ROOT / "data"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:1.7b"
    allowed_hosts: str = "localhost,127.0.0.1"
    allowed_origins: str = "http://localhost:3000"
    ai_provider: str = "ollama"  # "ollama" or "mock"
    demo: bool = False
    demo_size: int = 420
    model_config = {"env_prefix": "NETWORKPILOT_"}


settings = Settings()
