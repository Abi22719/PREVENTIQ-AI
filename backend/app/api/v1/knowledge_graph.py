from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.auth import User
from app.models.knowledge_graph import KnowledgeGraphVersion
from app.schemas.knowledge_graph import (
    CreateEdgeRequest,
    CreateNodeRequest,
    KnowledgeGraphEdgeOut,
    KnowledgeGraphNodeOut,
    KnowledgeGraphVersionOut,
    PropagationAnalysisOut,
    UpdateEdgeRequest,
)
from app.services import knowledge_graph_service


router = APIRouter(prefix="/knowledge-graph", tags=["Module 12 - Failure Propagation & Knowledge Graph"])


@router.get("", response_model=list[KnowledgeGraphVersionOut])
def list_knowledge_graphs(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    knowledge_graph_service.ensure_sample_ahu_knowledge_graph(db)
    graphs = list(db.scalars(select(KnowledgeGraphVersion).order_by(KnowledgeGraphVersion.created_at.desc())).all())
    return [knowledge_graph_service.get_graph_or_404(db, g.id) for g in graphs]


@router.get("/{graph_id}", response_model=KnowledgeGraphVersionOut)
def get_knowledge_graph(
    graph_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return knowledge_graph_service.get_graph_or_404(db, graph_id)


@router.get("/{graph_id}/propagation", response_model=PropagationAnalysisOut)
def analyze_fault_propagation(
    graph_id: int,
    source_node_key: str = Query(...),
    max_depth: int = Query(default=4, ge=1, le=8),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return knowledge_graph_service.analyze_propagation_paths(
        db, graph_id, source_node_key=source_node_key, max_depth=max_depth
    )


@router.post("/{graph_id}/nodes", response_model=KnowledgeGraphNodeOut, status_code=status.HTTP_201_CREATED)
def add_graph_node(
    graph_id: int,
    payload: CreateNodeRequest,
    _user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return knowledge_graph_service.add_node_to_graph(db, graph_id, payload)


@router.post("/{graph_id}/edges", response_model=KnowledgeGraphEdgeOut, status_code=status.HTTP_201_CREATED)
def add_graph_edge(
    graph_id: int,
    payload: CreateEdgeRequest,
    _user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return knowledge_graph_service.add_edge_to_graph(db, graph_id, payload)


@router.put("/{graph_id}/edges/{edge_id}", response_model=KnowledgeGraphEdgeOut)
def update_graph_edge(
    graph_id: int,
    edge_id: int,
    payload: UpdateEdgeRequest,
    _user: User = Depends(require_roles("Admin", "Facility Manager")),
    db: Session = Depends(get_db),
):
    return knowledge_graph_service.update_edge_in_graph(db, graph_id, edge_id, payload)


@router.get("/{graph_id}/diagnostic-context/{equipment_id}")
def get_diagnostic_context(
    graph_id: int,
    equipment_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return knowledge_graph_service.get_diagnostic_graph_context(db, graph_id, equipment_id)
