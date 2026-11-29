"""Pydantic request/response models for the JSON API. All rates are decimals (UI multiplies by 100)."""
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

ModelName = Literal["GARCH", "APARCH", "FIAPARCH", "LSTM", "GRU", "GRU-APARCH", "GRU-GARCH", "GRU-FIAPARCH"]
HybridName = Literal["GRU-APARCH", "GRU-GARCH", "GRU-FIAPARCH"]


class ErrorResponse(BaseModel):
    error: str


class HealthResponse(BaseModel):
    ready: bool
    loading: bool
    error: Optional[str] = None
    versions: dict[str, str]


class ForecastVarRequest(BaseModel):
    sigma: float = Field(gt=0, description="Forecast sigma (decimal)")
    mu: float = Field(description="Rolling mean of the last 60 log-returns (decimal)")
    capital: float = Field(ge=0, le=1e15, description="Simulated position in VND")
    confidence: Literal[95, 99] = 99


class ForecastVarResponse(BaseModel):
    threshold: float
    var_vnd: float
    confidence: int


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=5000)


class AssistantRequest(BaseModel):
    question: str = Field(min_length=1, max_length=3000)
    mode: Literal["offline", "llm"] = "offline"
    model: Literal["ALL", "GARCH", "APARCH", "FIAPARCH", "LSTM", "GRU", "GRU-APARCH", "GRU-GARCH", "GRU-FIAPARCH"] = "ALL"
    confidence: Literal[95, 99] = 99
    capital: float = Field(default=100_000_000, ge=0, le=1e15)
    split: Literal["Test", "Validation"] = "Test"
    metric: Literal["MSE", "MAE"] = "MSE"
    cutoff: Optional[str] = Field(default=None, description="YYYY-MM-DD; data known up to this day")
    consent: bool = False
    chat_history: list[ChatTurn] = Field(default_factory=list, max_length=20)


class AssistantResponse(BaseModel):
    answer: str
    sources: list[str]
    evidence: list[Any]
    mode: str
    cutoff: str
    understood: bool
