from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel


class TimelineEventOut(BaseModel):
    timestamp: str
    event_type: str  # installation, abnormal_detection, investigation_report, maintenance_record, component_replacement, verified_outcome
    title: str
    summary: str
    certainty_status: str  # confirmed_fact, verified_outcome, suspected_hypothesis, informational
    details: dict[str, Any] = {}


class RecurringPatternOut(BaseModel):
    pattern_key: str
    occurrence_count: int
    confirmed_count: int
    suspected_count: int
    latest_occurrence: Optional[str] = None
    summary: str


class EquipmentHealthHistoryOut(BaseModel):
    equipment_id: int
    asset_id: str
    equipment_name: str
    current_operating_status: str
    installation_date: str
    total_timeline_events: int
    recurring_patterns: list[RecurringPatternOut]
    timeline: list[TimelineEventOut]
    memory_distinction_note: str
