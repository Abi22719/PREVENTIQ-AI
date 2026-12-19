from typing import Any, Optional

import networkx as nx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.bayesian import BayesianDiagnosisSession
from app.models.causal import CausalInvestigation
from app.models.knowledge_graph import (
    KnowledgeGraphEdge,
    KnowledgeGraphNode,
    KnowledgeGraphVersion,
)
from app.schemas.knowledge_graph import (
    CreateEdgeRequest,
    CreateNodeRequest,
    PropagationAnalysisOut,
    PropagationPathItem,
    UpdateEdgeRequest,
)


SAMPLE_AHU_NODES: list[tuple[str, str, str, dict[str, Any]]] = [
    ("asset:ahu_01", "AHU-01 Air Handling Unit", "asset", {"category": "AHU"}),
    ("comp:filter", "Filter Bank (MERV-13)", "component", {"component_type": "filter"}),
    ("comp:damper", "Outside Air Damper", "component", {"component_type": "damper"}),
    ("comp:fan", "Supply Centrifugal Fan", "component", {"component_type": "fan"}),
    ("comp:coil", "Chilled Water Cooling Coil", "component", {"component_type": "coil"}),
    ("comp:valve", "CHW Modulating Valve", "component", {"component_type": "valve"}),
    ("sensor:pressure", "Duct Static Pressure Sensor", "sensor", {"unit": "Pa"}),
    ("sensor:airflow", "Supply Airflow Station", "sensor", {"unit": "CFM"}),
    ("sensor:vibration", "Fan Bearing Vibration Sensor", "sensor", {"unit": "mm/s"}),
    ("sensor:temperature", "Supply Air Temperature Sensor", "sensor", {"unit": "°C"}),
    ("sensor:energy", "Fan Motor Power Meter", "sensor", {"unit": "kW"}),
    ("fault:filter_restriction", "Filter Restriction / Fouling", "fault", {"module11_key": "filter_restriction"}),
    ("fault:fan_degradation", "Fan Bearing / Belt Degradation", "fault", {"module11_key": "fan_degradation"}),
    ("fault:stuck_damper", "Stuck / Misaligned Damper", "fault", {"module11_key": "stuck_damper"}),
    ("fault:valve_malfunction", "CHW Valve Malfunction", "fault", {"module11_key": "valve_malfunction"}),
    ("fault:coil_performance_issue", "Coil Heat-Transfer Degradation", "fault", {"module11_key": "coil_performance_issue"}),
    ("fault:sensor_malfunction", "Sensor Calibration / Drift Fault", "fault", {"module11_key": "sensor_malfunction"}),
    ("maint:replace_filter", "Replace & Inspect Filter Media", "maintenance_action", {"duration_hrs": 1.5}),
    ("maint:inspect_fan", "Inspect Fan Bearings, Belt & Balance", "maintenance_action", {"duration_hrs": 2.5}),
    ("maint:clean_coil", "Wash Cooling Coil & Verify CHW ΔT", "maintenance_action", {"duration_hrs": 3.0}),
    ("maint:calibrate_damper_valve", "Inspect & Calibrate Damper/Valve Actuators", "maintenance_action", {"duration_hrs": 2.0}),
]

SAMPLE_AHU_EDGES: list[tuple[str, str, str, str, float, str, str]] = [
    # Asset structure
    ("asset:ahu_01", "comp:filter", "contains", "verified_engineering", 1.0, "ASHRAE HVAC Systems & Equipment", "AHU contains intake/pre-filter section"),
    ("asset:ahu_01", "comp:damper", "contains", "verified_engineering", 1.0, "ASHRAE HVAC Systems & Equipment", "AHU contains outside/return air damper"),
    ("asset:ahu_01", "comp:fan", "contains", "verified_engineering", 1.0, "ASHRAE HVAC Systems & Equipment", "AHU contains supply fan assembly"),
    ("asset:ahu_01", "comp:coil", "contains", "verified_engineering", 1.0, "ASHRAE HVAC Systems & Equipment", "AHU contains cooling coil"),
    ("asset:ahu_01", "comp:valve", "contains", "verified_engineering", 1.0, "ASHRAE HVAC Systems & Equipment", "Chilled water valve modulates coil flow"),
    # Sensor monitoring
    ("comp:filter", "sensor:pressure", "monitored_by", "verified_engineering", 0.95, "BMS Point Schedule", "Static pressure reflects filter & duct resistance"),
    ("comp:fan", "sensor:airflow", "monitored_by", "verified_engineering", 0.95, "BMS Point Schedule", "Airflow station measures delivered CFM"),
    ("comp:fan", "sensor:vibration", "monitored_by", "verified_engineering", 0.95, "ISO 10816", "Accelerometer monitors fan bearing vibration"),
    ("comp:fan", "sensor:energy", "monitored_by", "verified_engineering", 0.95, "VFD Telemetry", "VFD meter measures fan electrical load"),
    ("comp:coil", "sensor:temperature", "monitored_by", "verified_engineering", 0.95, "BMS Point Schedule", "Supply air temp reflects cooling coil performance"),
    # Fault propagation paths (verified engineering vs hypothetical)
    ("fault:filter_restriction", "comp:filter", "affects_performance", "verified_engineering", 0.95, "ASHRAE Guideline 36", "Particulate loading increases pressure drop across filter"),
    ("comp:filter", "comp:fan", "propagates_to", "verified_engineering", 0.92, "Fan Affinity Laws", "Higher filter ΔP forces fan against steeper system curve, raising kW and lowering CFM"),
    ("comp:fan", "sensor:energy", "causes", "verified_engineering", 0.90, "Fluid Mechanics", "Increased fan head raises motor kW draw"),
    ("comp:fan", "comp:coil", "propagates_to", "verified_engineering", 0.88, "Heat Exchanger Dynamics", "Reduced airflow alters coil face velocity and leaving air temperature"),
    ("comp:coil", "sensor:temperature", "causes", "verified_engineering", 0.90, "Psychrometrics", "Coil heat transfer degradation elevates supply air temperature"),
    ("fault:fan_degradation", "comp:fan", "affects_performance", "verified_engineering", 0.95, "ISO 10816", "Bearing wear or belt slip degrades fan speed and raises vibration"),
    ("fault:stuck_damper", "comp:damper", "affects_performance", "verified_engineering", 0.92, "ASHRAE RP-1312", "Stuck damper restricts mixed-air intake"),
    ("comp:damper", "comp:fan", "propagates_to", "verified_engineering", 0.88, "Duct Airflow Network", "Damper restriction starves supply fan suction"),
    ("fault:valve_malfunction", "comp:valve", "affects_performance", "verified_engineering", 0.94, "ASHRAE RP-1312", "Stuck/leaking CHW valve prevents proper water modulation"),
    ("comp:valve", "comp:coil", "propagates_to", "verified_engineering", 0.95, "Hydronic Loop", "Abnormal chilled water flow directly impairs cooling coil capacity"),
    ("fault:coil_performance_issue", "comp:coil", "affects_performance", "verified_engineering", 0.93, "ASHRAE Handbook", "Air/water fouling reduces overall U-value"),
    # Hypothetical cross-system couplings (explicitly marked hypothetical!)
    ("fault:filter_restriction", "comp:coil", "propagates_to", "hypothetical", 0.55, "Field Hypothesis", "Severe filter bypass could deposit dust on cooling coil fins over months"),
    ("fault:sensor_malfunction", "comp:valve", "propagates_to", "hypothetical", 0.60, "Control Loop Hypothesis", "Drifted supply temp sensor may induce excessive valve hunting via PID loop"),
    # Maintenance mitigations
    ("fault:filter_restriction", "maint:replace_filter", "mitigated_by", "verified_engineering", 0.98, "Preventive SOP-01", "Replacing loaded filters restores nominal ΔP"),
    ("fault:fan_degradation", "maint:inspect_fan", "mitigated_by", "verified_engineering", 0.95, "Preventive SOP-02", "Belt tensioning and bearing lubrication/replacement restores fan health"),
    ("fault:coil_performance_issue", "maint:clean_coil", "mitigated_by", "verified_engineering", 0.92, "Preventive SOP-03", "Coil chemical wash restores heat-transfer efficiency"),
    ("fault:stuck_damper", "maint:calibrate_damper_valve", "mitigated_by", "verified_engineering", 0.90, "Preventive SOP-04", "Actuator linkage check restores damper travel"),
    ("fault:valve_malfunction", "maint:calibrate_damper_valve", "mitigated_by", "verified_engineering", 0.90, "Preventive SOP-04", "Valve stroke calibration resolves control mismatch"),
]


def ensure_sample_ahu_knowledge_graph(db: Session) -> KnowledgeGraphVersion:
    existing = db.scalar(
        select(KnowledgeGraphVersion)
        .options(joinedload(KnowledgeGraphVersion.nodes), joinedload(KnowledgeGraphVersion.edges))
        .where(KnowledgeGraphVersion.version_tag == "AHU-KG-v1.0")
    )
    if existing:
        return existing

    kg = KnowledgeGraphVersion(
        equipment_id=None,
        version_tag="AHU-KG-v1.0",
        name="Sample AHU Failure Propagation Knowledge Graph",
        source_info="ASHRAE Guideline 36 / RP-1312 + PREVENTIQ AI Engineering Baseline",
        description="Directed multi-entity graph linking AHU assets, components, sensors, faults, and maintenance mitigations.",
        is_active=True,
    )
    db.add(kg)
    db.flush()

    for key, label, ntype, props in SAMPLE_AHU_NODES:
        db.add(
            KnowledgeGraphNode(
                graph_version_id=kg.id,
                node_key=key,
                label=label,
                node_type=ntype,
                properties=props,
            )
        )
    for src, tgt, rel, ver_status, weight, ref, desc in SAMPLE_AHU_EDGES:
        db.add(
            KnowledgeGraphEdge(
                graph_version_id=kg.id,
                source_node_key=src,
                target_node_key=tgt,
                relationship_type=rel,
                verification_status=ver_status,
                confidence_weight=weight,
                source_reference=ref,
                description=desc,
            )
        )
    db.commit()
    return get_graph_or_404(db, kg.id)


def get_graph_or_404(db: Session, graph_id: int) -> KnowledgeGraphVersion:
    kg = db.scalar(
        select(KnowledgeGraphVersion)
        .options(joinedload(KnowledgeGraphVersion.nodes), joinedload(KnowledgeGraphVersion.edges))
        .where(KnowledgeGraphVersion.id == graph_id)
    )
    if not kg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge graph version not found.")
    return kg


def _build_nx_graph(kg: KnowledgeGraphVersion) -> nx.DiGraph:
    G = nx.DiGraph()
    for n in kg.nodes:
        G.add_node(n.node_key, label=n.label, node_type=n.node_type, properties=n.properties)
    for e in kg.edges:
        G.add_edge(
            e.source_node_key,
            e.target_node_key,
            relationship_type=e.relationship_type,
            verification_status=e.verification_status,
            confidence_weight=e.confidence_weight,
            source_reference=e.source_reference,
            description=e.description,
        )
    return G


def analyze_propagation_paths(
    db: Session,
    graph_id: int,
    source_node_key: str,
    max_depth: int = 4,
) -> PropagationAnalysisOut:
    kg = get_graph_or_404(db, graph_id)
    G = _build_nx_graph(kg)

    if source_node_key not in G:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Node '{source_node_key}' does not exist in graph '{kg.version_tag}'.",
        )

    reachable = nx.descendants(G, source_node_key)
    paths_out: list[PropagationPathItem] = []

    for target in sorted(reachable):
        for path in nx.all_simple_paths(G, source=source_node_key, target=target, cutoff=max_depth):
            if len(path) < 2:
                continue
            edge_details = []
            conf = 1.0
            has_hyp = False
            for i in range(len(path) - 1):
                edata = G.get_edge_data(path[i], path[i + 1])
                conf *= float(edata.get("confidence_weight", 0.7))
                if edata.get("verification_status") == "hypothetical":
                    has_hyp = True
                edge_details.append(
                    {
                        "source": path[i],
                        "target": path[i + 1],
                        "relationship_type": edata.get("relationship_type"),
                        "verification_status": edata.get("verification_status"),
                        "source_reference": edata.get("source_reference"),
                    }
                )
            target_type = G.nodes[target].get("node_type", "")
            impacts = [
                f"{G.nodes[target].get('label', target)} ({target_type})"
            ]
            paths_out.append(
                PropagationPathItem(
                    path_nodes=path,
                    path_labels=[str(G.nodes[n].get("label", n)) for n in path],
                    edges=edge_details,
                    contains_hypothetical_edge=has_hyp,
                    path_confidence=round(conf, 4),
                    downstream_impacts=impacts,
                )
            )

    paths_out.sort(key=lambda p: (p.contains_hypothetical_edge, -p.path_confidence, len(p.path_nodes)))
    return PropagationAnalysisOut(
        graph_id=kg.id,
        source_node_key=source_node_key,
        reachable_nodes_count=len(reachable),
        paths=paths_out[:25],
        physics_validity_note=(
            "Paths containing 'hypothetical' edges represent unverified engineering conjectures and "
            "must NOT be assumed physically valid without field verification."
        ),
    )


def add_node_to_graph(db: Session, graph_id: int, payload: CreateNodeRequest) -> KnowledgeGraphNode:
    kg = get_graph_or_404(db, graph_id)
    if any(n.node_key == payload.node_key for n in kg.nodes):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Node key '{payload.node_key}' already exists in graph.",
        )
    node = KnowledgeGraphNode(
        graph_version_id=kg.id,
        node_key=payload.node_key,
        label=payload.label,
        node_type=payload.node_type,
        properties=payload.properties,
    )
    db.add(node)
    db.commit()
    db.refresh(node)
    return node


def add_edge_to_graph(db: Session, graph_id: int, payload: CreateEdgeRequest) -> KnowledgeGraphEdge:
    kg = get_graph_or_404(db, graph_id)
    if payload.source_node_key == payload.target_node_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Self-loop relationships are not physically valid.",
        )
    node_keys = {n.node_key for n in kg.nodes}
    if payload.source_node_key not in node_keys or payload.target_node_key not in node_keys:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Both source_node_key and target_node_key must exist in this knowledge graph version.",
        )
    edge = KnowledgeGraphEdge(
        graph_version_id=kg.id,
        source_node_key=payload.source_node_key,
        target_node_key=payload.target_node_key,
        relationship_type=payload.relationship_type,
        verification_status=payload.verification_status,
        confidence_weight=payload.confidence_weight,
        source_reference=payload.source_reference,
        description=payload.description,
    )
    db.add(edge)
    db.commit()
    db.refresh(edge)
    return edge


def update_edge_in_graph(
    db: Session, graph_id: int, edge_id: int, payload: UpdateEdgeRequest
) -> KnowledgeGraphEdge:
    edge = db.scalar(
        select(KnowledgeGraphEdge).where(
            KnowledgeGraphEdge.id == edge_id,
            KnowledgeGraphEdge.graph_version_id == graph_id,
        )
    )
    if not edge:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Graph edge not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(edge, k, v)
    db.commit()
    db.refresh(edge)
    return edge


def get_diagnostic_graph_context(
    db: Session,
    graph_id: int,
    equipment_id: int,
) -> dict[str, Any]:
    """Bridge Knowledge Graph propagation with Module 10 (Causal) and Module 11 (Bayesian)."""
    kg = get_graph_or_404(db, graph_id)

    latest_bayesian = db.scalar(
        select(BayesianDiagnosisSession)
        .where(BayesianDiagnosisSession.equipment_id == equipment_id)
        .order_by(BayesianDiagnosisSession.updated_at.desc())
        .limit(1)
    )
    latest_causal = db.scalar(
        select(CausalInvestigation)
        .options(joinedload(CausalInvestigation.hypotheses))
        .where(CausalInvestigation.equipment_id == equipment_id)
        .order_by(CausalInvestigation.created_at.desc())
        .limit(1)
    )

    top_fault_key = None
    if latest_bayesian and latest_bayesian.current_posteriors:
        top_fault = max(latest_bayesian.current_posteriors.items(), key=lambda kv: kv[1])[0]
        if top_fault != "normal_operation":
            top_fault_key = f"fault:{top_fault}"

    propagation = None
    if top_fault_key and any(n.node_key == top_fault_key for n in kg.nodes):
        propagation = analyze_propagation_paths(db, kg.id, top_fault_key).model_dump()

    return {
        "graph_version": kg.version_tag,
        "equipment_id": equipment_id,
        "bayesian_top_hypothesis": top_fault_key,
        "causal_investigation_id": latest_causal.id if latest_causal else None,
        "causal_top_component": latest_causal.hypotheses[0].component_type if (latest_causal and latest_causal.hypotheses) else None,
        "propagation_from_top_fault": propagation,
    }
