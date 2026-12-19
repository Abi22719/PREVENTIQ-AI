from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


NodeType = Literal["asset", "component", "sensor", "fault", "maintenance_action"]
VerificationStatus = Literal["verified_engineering", "hypothetical"]


class KnowledgeGraphNodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    node_key: str
    label: str
    node_type: str
    properties: dict[str, Any]


class KnowledgeGraphEdgeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_node_key: str
    target_node_key: str
    relationship_type: str
    verification_status: str
    confidence_weight: float
    source_reference: str
    description: str


class KnowledgeGraphVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: Optional[int] = None
    version_tag: str
    name: str
    source_info: str
    description: str
    is_active: bool
    created_at: datetime
    nodes: list[KnowledgeGraphNodeOut] = []
    edges: list[KnowledgeGraphEdgeOut] = []


class CreateEdgeRequest(BaseModel):
    source_node_key: str = Field(..., min_length=2, max_length=120)
    target_node_key: str = Field(..., min_length=2, max_length=120)
    relationship_type: str = Field(..., min_length=2, max_length=60)
    verification_status: VerificationStatus = "hypothetical"
    confidence_weight: float = Field(default=0.7, ge=0.05, le=1.0)
    source_reference: str = Field(..., min_length=3, max_length=250)
    description: str = ""


class UpdateEdgeRequest(BaseModel):
    relationship_type: Optional[str] = None
    verification_status: Optional[VerificationStatus] = None
    confidence_weight: Optional[float] = Field(default=None, ge=0.05, le=1.0)
    source_reference: Optional[str] = None
    description: Optional[str] = None


class CreateNodeRequest(BaseModel):
    node_key: str = Field(..., min_length=2, max_length=120)
    label: str = Field(..., min_length=2, max_length=180)
    node_type: NodeType
    properties: dict[str, Any] = Field(default_factory=dict)


class PropagationPathItem(BaseModel):
    path_nodes: list[str]
    path_labels: list[str]
    edges: list[dict[str, Any]]
    contains_hypothetical_edge: bool
    path_confidence: float
    downstream_impacts: list[str]


class PropagationAnalysisOut(BaseModel):
    graph_id: int
    source_node_key: str
    reachable_nodes_count: int
    paths: list[PropagationPathItem]
    physics_validity_note: str
