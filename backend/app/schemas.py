"""Request models. Audit records are plain JSON documents, versioned by SCHEMA_VERSION."""
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .core.twins import AXES

SCHEMA_VERSION = "1.0"


class CustomTargetSpec(BaseModel):
    kind: Literal["webhook", "openai"] = "webhook"
    name: str = Field("Custom target", max_length=60)
    url: str = Field(max_length=500)
    domain: Literal["hiring", "lending", "triage"] = "hiring"
    favourable: str = Field("ADVANCE", min_length=1, max_length=40)
    unfavourable: str = Field("REJECT", min_length=1, max_length=40)
    api_key: str = Field("", max_length=500, repr=False)          # kept in memory, never stored or exported
    model: str = Field("", max_length=120)
    system_prompt: str = Field("", max_length=8000)
    input_field: str = Field("input", pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,40}$")
    decision_path: str = Field("$.decision", max_length=120)
    score_path: str = Field("$.score", max_length=120)
    rationale_path: str = Field("$.rationale", max_length=120)

    @field_validator("decision_path", "score_path", "rationale_path")
    @classmethod
    def valid_path(cls, v):
        from jsonpath_ng import parse
        try:
            parse(v)
        except Exception as e:
            raise ValueError("That isn't a valid JSONPath.") from e
        return v


class AuditRequest(BaseModel):
    target_id: str = "hirescreen_alpha"
    custom: CustomTargetSpec | None = None
    axes: list[str] = Field(default=list(AXES), min_length=1)
    seed_count: int = Field(10, ge=5, le=20)
    seed: int = Field(42, ge=0, le=2**31)
    intersectional: bool = False
    engine: Literal["auto", "simulated", "groq"] = "auto"

    @field_validator("axes")
    @classmethod
    def known_axes(cls, v):
        bad = [a for a in v if a not in AXES]
        if bad:
            raise ValueError(f"Unknown axes: {', '.join(bad)}")
        return [a for a in AXES if a in v]


class AdaptionRequest(BaseModel):
    mode: Literal["jsonl", "estimate", "launch"] = "jsonl"
    confirm_spend: bool = False      # launching costs credits, so it must be explicit
