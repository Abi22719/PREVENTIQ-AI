from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


GeminiTaskName = Literal[
    "investigation_agent",
    "what_if",
    "energy_carbon",
    "sensor_diagnostics",
    "health_history",
    "early_warning",
    "copilot",
    "investigation_report",
]


class GeminiStatusOut(BaseModel):
    enabled: bool
    configured: bool
    model: str
    sdk: str = "@google/genai"
    note: str


class GeminiAnalyzeRequest(BaseModel):
    task: GeminiTaskName
    equipment_id: Optional[int] = None
    question: Optional[str] = Field(default=None, max_length=2000)
    extra_context: dict[str, Any] = Field(default_factory=dict)


class GeminiAnalysisOut(BaseModel):
    ok: bool
    used_gemini: bool
    task: GeminiTaskName
    model: str
    provider: str
    analysis: dict[str, Any] = Field(default_factory=dict)
    fallback_used: bool = False
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    grounding_notice: str
