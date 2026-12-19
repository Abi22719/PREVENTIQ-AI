from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field


class BayesianNetworkConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    version: str
    description: str
    fault_categories: list[str]
    priors: dict[str, float]
    likelihood_tables: dict[str, Any]
    prior_source_note: str
    is_active: bool
    updated_at: datetime


class UpdateBayesianPriorsRequest(BaseModel):
    priors: dict[str, float]
    prior_source_note: str = Field(..., min_length=5, max_length=500)


class StartBayesianSessionRequest(BaseModel):
    equipment_id: int
    network_id: Optional[int] = None
    detection_run_id: Optional[int] = None
    causal_investigation_id: Optional[int] = None
    title: Optional[str] = None
    sensor_evidence: Optional[dict[str, str]] = None
    technician_findings: Optional[dict[str, str]] = None


class AddBayesianEvidenceRequest(BaseModel):
    evidence_source: str = Field(default="technician_finding", max_length=60)
    evidence_items: dict[str, str]


class BayesianEvidenceUpdateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    step_number: int
    evidence_source: str
    evidence_items: dict[str, Any]
    prior_snapshot: dict[str, float]
    posterior_snapshot: dict[str, float]
    hypothesis_explanations: list[dict[str, Any]]
    created_at: datetime


class BayesianDiagnosisSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    network_id: int
    detection_run_id: Optional[int] = None
    causal_investigation_id: Optional[int] = None
    title: str
    current_posteriors: dict[str, float]
    evidence_summary: dict[str, Any]
    conflicting_evidence_notes: list[str]
    missing_evidence_notes: list[str]
    calibration_disclaimer: str
    created_at: datetime
    updated_at: datetime
    updates: list[BayesianEvidenceUpdateOut] = []
