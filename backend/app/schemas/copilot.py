from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class TechnicalDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    doc_code: str
    title: str
    equipment_category: str
    fault_topic: str
    section_title: str
    content: str
    inspection_steps: list[str]
    is_approved: bool
    updated_at: datetime


class CopilotAskRequest(BaseModel):
    equipment_id: Optional[int] = None
    conversation_id: Optional[int] = None
    question: str = Field(..., min_length=2, max_length=2000)


class CopilotFeedbackRequest(BaseModel):
    technician_feedback: Literal["helpful", "incomplete", "inaccurate"]
    technician_observation: Optional[str] = Field(default=None, max_length=2000)


class CopilotStructuredResponse(BaseModel):
    problem_summary: str
    relevant_equipment_information: dict
    supporting_sensor_evidence: list[str]
    relevant_historical_incidents: list[str]
    recommended_inspection_steps: list[str]
    document_references: list[dict]
    confidence_or_limitations: str
    insufficient_evidence: bool = False


class CopilotMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    role: str
    question_text: str
    structured_response: Optional[dict] = None
    technician_feedback: Optional[str] = None
    technician_observation: Optional[str] = None
    created_at: datetime


class CopilotConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: Optional[int] = None
    user_id: int
    title: str
    created_at: datetime
    messages: list[CopilotMessageOut] = Field(default_factory=list)
