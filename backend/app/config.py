"""Runtime configuration. Everything is optional: with no keys BlindSpot runs offline."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    # Model IDs live here, not in code, because hosted models get retired.
    groq_model_fast: str = "openai/gpt-oss-20b"      # target agents + dialect rewrites
    groq_model_deep: str = "openai/gpt-oss-120b"     # attribution + prompt patching

    groq_rpm: int = 10                               # requests per minute; 0 turns pacing off

    adaption_api_key: str = ""

    database_path: str = str(Path(__file__).resolve().parents[1] / "blindspot.db")
    audit_signing_key: str = ""                      # HMAC key for exported dossiers
    cors_origins: str = "http://localhost:3000"
    enable_custom_targets: bool = True

    max_concurrent: int = 5
    max_running_audits: int = 4
    # Delay per simulated probe so the live matrix is legible. Never counted as latency.
    sim_pacing_ms: int = 110

    @property
    def groq_enabled(self) -> bool:
        return bool(self.groq_api_key)


settings = Settings()
