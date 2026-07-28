from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class FailureSimulation(StrEnum):
    none = "none"
    payment_timeout = "payment_timeout"
    inventory_failure = "inventory_failure"
    slow_request = "slow_request"
    validation_error = "validation_error"


class OrderRequest(BaseModel):
    product_id: str = Field(min_length=1, max_length=64)
    quantity: int = Field(ge=1, le=10)
    simulate_failure: FailureSimulation = FailureSimulation.none


class OrderResult(BaseModel):
    order_id: str
    request_id: str
    status: Literal["accepted"] = "accepted"
    simulation: FailureSimulation
    processing_time_ms: float
    message: str


class ProblemDetail(BaseModel):
    type: str
    title: str
    status: int
    detail: str
    instance: str
    request_id: str


class IncidentPayload(BaseModel):
    period_start: datetime
    period_end: datetime
    service: str = Field(min_length=1, max_length=100)
    total_requests: int = Field(ge=0)
    failed_requests: int = Field(ge=0)
    p95_latency_ms: float = Field(ge=0, le=3_600_000)
    dominant_failure: str = Field(default="unknown", max_length=100)
    affected_operation: str = Field(min_length=1, max_length=150)
    evidence: list[str] = Field(min_length=1, max_length=10)
    cause_confirmed: bool = False

    @model_validator(mode="after")
    def consistent(self) -> "IncidentPayload":
        if self.failed_requests > self.total_requests:
            raise ValueError("failed_requests cannot exceed total_requests")
        if self.period_end <= self.period_start:
            raise ValueError("period_end must be after period_start")
        if any(not item.strip() or len(item) > 300 for item in self.evidence):
            raise ValueError("evidence items must contain 1 to 300 characters")
        return self


class IncidentSummary(BaseModel):
    summary: str = Field(max_length=1000)
    probable_cause: str = Field(max_length=500)
    recommended_actions: list[str] = Field(min_length=1, max_length=4)
    confidence: Literal["low", "medium", "high"]
    generated_by: Literal["local", "azure_openai"]
    limitations: list[str] = Field(min_length=2, max_length=4)
