export type RoleName = "Admin" | "Facility Manager" | "Technician";
export type AccountStatus = "active" | "inactive" | "suspended" | "pending";

export interface Role {
  id: number;
  name: RoleName;
  description: string;
}

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  account_status: AccountStatus;
  department?: string | null;
  phone?: string | null;
  is_email_verified: boolean;
  created_at: string;
  updated_at: string;
  last_login_at?: string | null;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export type EquipmentCategory = "AHU" | "chiller" | "cooling tower" | "pump" | "fan" | "motor";
export type OperatingStatus = "operational" | "standby" | "maintenance" | "fault" | "archived";
export type ComponentType = "filter" | "coil" | "damper" | "fan" | "valve" | "sensor";
export type ComponentStatus = "healthy" | "warning" | "critical" | "replaced";

export interface EquipmentComponent {
  id: number;
  equipment_id: number;
  name: string;
  component_type: ComponentType;
  manufacturer?: string | null;
  model?: string | null;
  status: ComponentStatus;
  installed_at?: string | null;
  last_inspected_at?: string | null;
  notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface MaintenanceRecord {
  id: number;
  equipment_id: number;
  component_id?: number | null;
  performed_by?: number | null;
  maintenance_type: "preventive" | "corrective" | "inspection" | "calibration";
  title: string;
  description?: string | null;
  performed_at: string;
  next_due_at?: string | null;
  status: "completed" | "scheduled" | "in_progress";
  created_at: string;
}

export interface EquipmentSummary {
  id: number;
  asset_id: string;
  name: string;
  category: EquipmentCategory;
  manufacturer: string;
  model: string;
  serial_number?: string | null;
  location: string;
  installation_date: string;
  operating_status: OperatingStatus;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
  component_count: number;
  upload_count: number;
  latest_quality_score?: number | null;
}

export type Equipment = EquipmentSummary;

export interface EquipmentDetail extends EquipmentSummary {
  specifications?: Record<string, unknown> | null;
  notes?: string | null;
  created_by?: number | null;
  components: EquipmentComponent[];
  maintenance_records: MaintenanceRecord[];
  sensor_uploads: SensorUpload[];
  latest_trust_grade?: string | null;
  feature_summary?: {
    run_id: number;
    feature_count: number;
    sample_count: number;
    time_range_start?: string | null;
    time_range_end?: string | null;
    top_features: Array<Record<string, unknown>>;
    updated_at: string;
  } | null;
  lifecycle_summary?: {
    latest_detection_condition?: string | null;
    latest_anomaly_count: number;
    pending_investigation_cases: number;
    unknown_pattern_cases: number;
    latest_forecast_risk?: string | null;
    latest_causal_investigation_id?: number | null;
    latest_bayesian_session_id?: number | null;
    digital_twin_sync_status: string;
    saved_simulations_count: number;
    latest_optimization_status?: string | null;
    latest_optimization_option?: string | null;
    active_work_orders: number;
    verified_outcomes_count: number;
  };
}

export interface PlatformNotification {
  id: number;
  category: string;
  severity: "info" | "warning" | "critical";
  title: string;
  message: string;
  link_path?: string | null;
  is_read: boolean;
  created_at: string;
}

export interface SystemAuditLogItem {
  id: number;
  actor_email?: string | null;
  actor_role?: string | null;
  module: string;
  action: string;
  entity_type: string;
  entity_id?: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface EquipmentListResponse {
  items: EquipmentSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface DetectedColumn {
  column_name: string;
  role: "timestamp" | "sensor" | "metadata";
  sensor_type?: string | null;
  detected_unit?: string | null;
  confidence: number;
  sample_values: unknown[];
  valid_count: number;
  invalid_count: number;
}

export interface ValidationIssueItem {
  row_index: number;
  column?: string | null;
  issue_type: string;
  message: string;
  raw_value?: string | null;
}

export interface IngestionPreview {
  preview_upload_id: number;
  equipment_id: number;
  equipment_name: string;
  original_filename: string;
  file_format: string;
  file_size_bytes: number;
  detected_timestamp_column?: string | null;
  detected_columns: DetectedColumn[];
  row_count_raw: number;
  reading_count_total: number;
  reading_count_valid: number;
  reading_count_invalid: number;
  reading_count_duplicates: number;
  missing_timestamps_count: number;
  errors: string[];
  warnings: string[];
  issue_samples: ValidationIssueItem[];
  sample_rows: Array<Record<string, unknown>>;
  can_import: boolean;
}

export interface SensorUpload {
  id: number;
  equipment_id: number;
  uploaded_by: number;
  original_filename: string;
  stored_filepath: string;
  file_format: string;
  file_size_bytes: number;
  file_hash_sha256: string;
  status: string;
  row_count_raw: number;
  row_count_valid: number;
  row_count_invalid: number;
  row_count_duplicates: number;
  missing_timestamps_count: number;
  detected_timestamp_column?: string | null;
  detected_schema: Record<string, unknown>;
  validation_report: Record<string, unknown>;
  created_at: string;
  imported_at?: string | null;
}

export interface SensorReading {
  id: number;
  upload_id: number;
  equipment_id: number;
  row_index: number;
  timestamp?: string | null;
  raw_timestamp?: string | null;
  sensor_name: string;
  sensor_type: string;
  unit: string;
  raw_value?: string | null;
  numeric_value?: number | null;
  is_valid: boolean;
  is_duplicate: boolean;
  validation_issue?: string | null;
}

export interface SensorQualityScore {
  id: number;
  sensor_name: string;
  sensor_type: string;
  unit: string;
  quality_score: number;
  missing_rate: number;
  outlier_rate: number;
  stuck_segments: number;
  shift_events: number;
  drift_detected: boolean;
  unit_consistent: boolean;
  range_violations: number;
  stats: Record<string, number>;
}

export interface QualityWarning {
  id: number;
  sensor_name: string;
  warning_type: string;
  severity: "info" | "warning" | "critical";
  start_time?: string | null;
  end_time?: string | null;
  affected_count: number;
  reason: string;
  is_potential_fault: boolean;
  diagnostic_note: string;
  details: Record<string, unknown>;
}

export interface QualityReport {
  id: number;
  upload_id: number;
  equipment_id: number;
  overall_score: number;
  trust_grade: string;
  completeness_score: number;
  consistency_score: number;
  validity_score: number;
  timeliness_score: number;
  stability_score: number;
  total_warnings: number;
  summary: Record<string, unknown>;
  score_breakdown: Record<string, unknown>;
  analyzed_at: string;
  sensor_scores: SensorQualityScore[];
  warnings: QualityWarning[];
}

export interface CleanedReading {
  id: number;
  timestamp: string;
  sensor_name: string;
  sensor_type: string;
  unit: string;
  original_value?: number | null;
  cleaned_value?: number | null;
  cleaning_action: string;
  quality_flag: string;
}

export interface QualityThreshold {
  id: number;
  equipment_id?: number | null;
  sensor_type: string;
  expected_unit: string;
  min_valid: number;
  max_valid: number;
  zscore_threshold: number;
  iqr_multiplier: number;
  stuck_window_min_points: number;
  stuck_tolerance: number;
  sudden_shift_sigma: number;
  drift_slope_threshold: number;
  max_gap_seconds: number;
  updated_at: string;
}

export interface PreprocessingPipeline {
  id: number;
  name: string;
  equipment_id?: number | null;
  description?: string | null;
  config: {
    use_cleaned_data: boolean;
    min_quality_score: number;
    missing_value_strategy: "ffill" | "median" | "mean" | "zero" | "drop";
    resample_rule?: string | null;
    aggregation_method: "mean" | "median" | "max" | "min";
    rolling_windows: number[];
    include_rate_of_change: boolean;
    include_time_features: boolean;
    scaling_method: "standard" | "minmax" | "robust" | "none";
  };
  fitted_params?: Record<string, unknown> | null;
  feature_names: string[];
  created_at: string;
  updated_at: string;
}

export interface PreprocessingRun {
  id: number;
  pipeline_id: number;
  upload_id: number;
  equipment_id: number;
  quality_report_id?: number | null;
  mode: "train" | "inference";
  status: string;
  input_rows: number;
  output_rows: number;
  feature_count: number;
  quality_score_at_run?: number | null;
  feature_metadata: Array<{
    name: string;
    source_sensor: string;
    category: string;
    null_count: number;
    raw_mean: number;
    raw_std: number;
    scaled_mean: number;
    scaled_std: number;
    scaled_min: number;
    scaled_max: number;
  }>;
  leakage_check_passed: boolean;
  leakage_check_details: Record<string, unknown>;
  output_filepath?: string | null;
  created_at: string;
}

export interface EquipmentFeatureSummary {
  id: number;
  equipment_id: number;
  run_id: number;
  feature_count: number;
  sample_count: number;
  time_range_start?: string | null;
  time_range_end?: string | null;
  top_features: Array<Record<string, unknown>>;
  summary_stats: Record<string, unknown>;
  updated_at: string;
}

export interface FeaturePreview {
  run_id: number;
  columns: string[];
  rows: Array<Record<string, unknown>>;
  total_rows: number;
}

export interface MLModelRegistryItem {
  id: number;
  name: string;
  version: string;
  model_type: string;
  equipment_category: string;
  task_type: string;
  feature_names: string[];
  class_labels: string[];
  training_metadata: Record<string, unknown>;
  evaluation_metrics: Record<string, unknown>;
  is_baseline: boolean;
  is_active: boolean;
  trained_at: string;
}

export interface AnomalyDetectionRecord {
  id: number;
  detection_run_id: number;
  equipment_id: number;
  timestamp: string;
  anomaly_score: number;
  raw_decision_score: number;
  is_anomaly: boolean;
  operating_condition: string;
  classifier_prediction?: string | null;
  classifier_confidence?: number | null;
  distinction_note: string;
  supporting_readings: Record<string, number>;
  missing_features_imputed: string[];
}

export interface FaultDetectionRun {
  id: number;
  equipment_id: number;
  upload_id: number;
  anomaly_model_id: number;
  classifier_model_id?: number | null;
  overall_condition: string;
  total_samples: number;
  anomaly_count: number;
  fault_prediction_count: number;
  quality_score_at_run?: number | null;
  summary: Record<string, unknown>;
  created_at: string;
  anomalies: AnomalyDetectionRecord[];
}

export interface FaultInvestigationCase {
  id: number;
  detection_run_id?: number | null;
  anomaly_record_id?: number | null;
  equipment_id: number;
  model_id?: number | null;
  timestamp: string;
  predicted_fault_category: string;
  is_open_set_unknown: boolean;
  open_set_reason?: string | null;
  confidence_score: number;
  distance_to_known_centroid?: number | null;
  class_probabilities: Record<string, number>;
  supporting_evidence: Array<Record<string, unknown>>;
  model_limitations: string[];
  sensor_snapshot: Record<string, number>;
  investigation_status: string;
  technician_confirmed_fault?: string | null;
  technician_notes?: string | null;
  confirmed_by?: number | null;
  confirmed_at?: string | null;
  created_at: string;
}

export interface SensorForecastRun {
  id: number;
  equipment_id: number;
  upload_id?: number | null;
  quality_report_id?: number | null;
  forecast_version: string;
  target_sensor: string;
  horizon_steps: number;
  step_minutes: number;
  baseline_mean: number;
  baseline_std: number;
  current_value: number;
  degradation_slope_per_hour: number;
  risk_trend: string;
  rul_supported: boolean;
  rul_estimate_hours?: number | null;
  rul_confidence_interval?: Record<string, unknown> | null;
  rul_limitation_note: string;
  data_quality_score?: number | null;
  insufficient_history: boolean;
  limitations: string[];
  forecast_points: Array<{
    step: number;
    timestamp: string;
    predicted_value: number;
    lower_bound: number;
    upper_bound: number;
    baseline_mean: number;
    risk_flag: boolean;
  }>;
  evaluation_metrics: Record<string, unknown>;
  created_at: string;
}

export interface ExplainabilityReport {
  id: number;
  detection_run_id?: number | null;
  investigation_case_id?: number | null;
  equipment_id: number;
  model_id: number;
  model_version: string;
  dataset_description: string;
  training_date: string;
  global_feature_importance: Array<{
    feature: string;
    mean_abs_shap: number;
    relative_share: number;
  }>;
  local_explanations: Array<{
    timestamp: string;
    predicted_label: string;
    model_confidence: number;
    top_contributions: Array<{
      feature: string;
      feature_value: number;
      shap_value: number;
      impact: string;
    }>;
  }>;
  evaluation_metrics: Record<string, unknown>;
  feedback_tracking: Record<string, number>;
  model_disagreement_detected: boolean;
  disagreement_details: {
    disagreements: Array<Record<string, string>>;
    count: number;
  };
  reliability_panel: {
    model_confidence_avg: number;
    data_quality_score?: number | null;
    data_trust_grade: string;
    measured_performance: Record<string, unknown>;
    feature_coverage_ratio: number;
    missing_features_imputed: string[];
    limitations: string[];
  };
  non_causal_disclaimer: string;
  created_at: string;
}

export interface CausalHypothesis {
  id: number;
  causal_investigation_id: number;
  rule_code: string;
  component_type: string;
  hypothesis_title: string;
  plausibility_score: number;
  rank: number;
  causal_pathway: string[];
  supporting_evidence: string[];
  contradicting_evidence: string[];
  distinguishing_measurements: string[];
  assumptions: string[];
  technician_status: "proposed" | "confirmed" | "rejected";
  technician_comment?: string | null;
  reviewed_by?: number | null;
  reviewed_at?: string | null;
}

export interface CausalInvestigation {
  id: number;
  equipment_id: number;
  detection_run_id?: number | null;
  investigation_case_id?: number | null;
  trigger_summary: string;
  rules_evaluated_count: number;
  assumptions_applied: string[];
  non_causal_notice: string;
  created_at: string;
  hypotheses: CausalHypothesis[];
}

export interface CausalRule {
  id: number;
  rule_code: string;
  name: string;
  target_component_type: string;
  fault_hypothesis_title: string;
  description: string;
  is_active: boolean;
  updated_at: string;
}

export interface BayesianNetworkConfig {
  id: number;
  name: string;
  version: string;
  description: string;
  fault_categories: string[];
  priors: Record<string, number>;
  prior_source_note: string;
}

export interface BayesianEvidenceUpdate {
  id: number;
  session_id: number;
  step_number: number;
  evidence_source: string;
  evidence_items: Record<string, string>;
  prior_snapshot: Record<string, number>;
  posterior_snapshot: Record<string, number>;
  hypothesis_explanations: Array<{
    hypothesis: string;
    prior: number;
    posterior: number;
    delta: number;
    trend: string;
    reasons: string[];
  }>;
  created_at: string;
}

export interface BayesianDiagnosisSession {
  id: number;
  equipment_id: number;
  network_id: number;
  title: string;
  current_posteriors: Record<string, number>;
  evidence_summary: Record<string, string>;
  conflicting_evidence_notes: string[];
  missing_evidence_notes: string[];
  calibration_disclaimer: string;
  created_at: string;
  updated_at: string;
  updates: BayesianEvidenceUpdate[];
}

export interface KnowledgeGraphNode {
  id: number;
  node_key: string;
  label: string;
  node_type: string;
  properties: Record<string, unknown>;
}

export interface KnowledgeGraphEdge {
  id: number;
  source_node_key: string;
  target_node_key: string;
  relationship_type: string;
  verification_status: "verified_engineering" | "hypothetical";
  confidence_weight: number;
  source_reference: string;
  description: string;
}

export interface KnowledgeGraphVersion {
  id: number;
  version_tag: string;
  name: string;
  source_info: string;
  description: string;
  nodes: KnowledgeGraphNode[];
  edges: KnowledgeGraphEdge[];
}

export interface PropagationAnalysis {
  graph_id: number;
  source_node_key: string;
  reachable_nodes_count: number;
  paths: Array<{
    path_nodes: string[];
    path_labels: string[];
    contains_hypothetical_edge: boolean;
    path_confidence: number;
    downstream_impacts: string[];
  }>;
  physics_validity_note: string;
}

export interface EquipmentDigitalTwin {
  id: number;
  equipment_id: number;
  template_name: string;
  twin_version: string;
  operating_parameters: Record<string, unknown>;
  component_states: Array<{
    component_id: number;
    name: string;
    component_type: string;
    status: string;
    manufacturer?: string | null;
    model?: string | null;
  }>;
  component_relationships: Array<{
    from: string;
    to: string;
    relation: string;
  }>;
  measured_values: Record<string, { value: number; unit: string; sensor_type: string; timestamp: string }>;
  estimated_values: Record<string, number | null>;
  simulated_values: Record<string, number | null>;
  sync_status: string;
  sync_warnings: string[];
  last_synced_at?: string | null;
  software_twin_disclaimer: string;
}

export interface CounterfactualScenarioRun {
  id: number;
  equipment_id: number;
  scenario_name: string;
  scenario_type: string;
  baseline_parameters: Record<string, unknown>;
  input_parameters: Record<string, unknown>;
  documented_assumptions: string[];
  engineering_constraints: Record<string, unknown>;
  monte_carlo_iterations: number;
  estimated_outcomes: {
    is_simulated: boolean;
    baseline_energy_kwh: number;
    baseline_energy_cost_usd: number;
    simulated_energy_kwh: { p10: number; p50_median: number; p90: number };
    simulated_total_cost_usd: { p10: number; p50_median: number; p90: number };
    net_cost_delta_usd: { p10: number; p50_median: number; p90: number };
    downtime_hours_range: { p10: number; p50_median: number; p90: number };
    relative_risk_indicator: { p10: number; p50_median: number; p90: number };
  };
  sensitivity_analysis: Array<{
    parameter: string;
    low_case_cost_usd: number;
    base_case_cost_usd: number;
    high_case_cost_usd: number;
  }>;
  is_simulated: boolean;
  simulation_disclaimer: string;
  created_at: string;
}

export interface CalibrationParameterVersion {
  id: number;
  equipment_id: number;
  version_tag: string;
  target_sensor: string;
  calibration_upload_id?: number | null;
  calibration_time_start?: string | null;
  calibration_time_end?: string | null;
  parameters: Record<string, unknown>;
  calibration_error_metrics: Record<string, unknown>;
  notes: string;
  created_at: string;
}

export interface SimulationValidationReport {
  id: number;
  equipment_id: number;
  calibration_version_id?: number | null;
  validation_upload_id: number;
  validation_time_start?: string | null;
  validation_time_end?: string | null;
  target_sensor: string;
  mae: number;
  rmse: number;
  mape_pct?: number | null;
  sample_count: number;
  validation_status: string;
  independent_split_verified: boolean;
  comparison_series: Array<{
    timestamp: string;
    measured: number;
    simulated: number;
    abs_error: number;
  }>;
  uncertainty_and_limitations: string[];
  validation_disclaimer: string;
  created_at: string;
}

export interface MaintenanceOptimizationOption {
  id: number;
  option_code: string;
  title: string;
  estimated_cost_usd: number;
  estimated_downtime_hours: number;
  estimated_energy_kwh: number;
  estimated_residual_risk: number;
  required_technician_hours: number;
  feasible_under_constraints: boolean;
  constraint_violations: string[];
  weighted_objective_score: number;
  rank: number;
  is_solver_optimal: boolean;
  ranking_explanation: string;
}

export interface MaintenanceOptimizationRun {
  id: number;
  equipment_id: number;
  equipment_criticality: string;
  maintenance_deadline?: string | null;
  budget_limit_usd: number;
  max_technician_hours: number;
  objective_weights: Record<string, number>;
  solver_used: string;
  recommended_option_code: string;
  approval_status: "pending_human_approval" | "approved" | "rejected";
  approved_option_code?: string | null;
  approved_by?: number | null;
  approved_at?: string | null;
  assumptions_and_estimates: string[];
  safety_notice: string;
  created_at: string;
  options: MaintenanceOptimizationOption[];
}

export interface TechnicianAvailability {
  id: number;
  user_id: number;
  is_available: boolean;
  available_hours_per_week: number;
  skills: string[];
  current_shift: string;
  user_name?: string | null;
  user_email?: string | null;
}

export interface SparePart {
  id: number;
  part_number: string;
  name: string;
  component_type: string;
  quantity_on_hand: number;
  reorder_level: number;
  unit_cost_usd: number;
  location: string;
}

export interface WorkOrderAuditLog {
  id: number;
  action: string;
  note: string;
  created_at: string;
  new_state: Record<string, unknown>;
}

export interface WorkOrder {
  id: number;
  work_order_code: string;
  equipment_id: number;
  optimization_run_id?: number | null;
  assigned_technician_id?: number | null;
  suspected_issue: string;
  recommended_action: string;
  priority: string;
  status: string;
  manager_approval_status: string;
  due_date: string;
  scheduled_start?: string | null;
  scheduled_end?: string | null;
  technician_notes?: string | null;
  findings?: string | null;
  parts_allocated: Array<{ part_number: string; name: string; quantity: number }>;
  maintenance_record_id?: number | null;
  created_at: string;
  audit_logs: WorkOrderAuditLog[];
}

export interface MaintenanceOutcomeFeedback {
  id: number;
  equipment_id: number;
  work_order_id?: number | null;
  recommendation_decision: string;
  original_predicted_fault?: string | null;
  technician_confirmed_fault?: string | null;
  is_ground_truth_verified: boolean;
  maintenance_action_taken: string;
  replaced_components: string[];
  before_readings: Record<string, number>;
  after_readings: Record<string, number>;
  outcome_status: string;
  notes: string;
  created_at: string;
}

export interface ModelRetrainingRun {
  id: number;
  base_model_id?: number | null;
  candidate_model_id?: number | null;
  previous_active_model_id?: number | null;
  trigger_reason: string;
  verified_feedback_count_used: number;
  evaluation_metrics: Record<string, unknown>;
  evaluation_passed: boolean;
  deployment_status: "awaiting_admin_approval" | "deployed" | "rejected" | "rolled_back";
  admin_notes?: string | null;
  created_at: string;
}

export interface ContinuousLearningDashboard {
  total_feedback_records: number;
  verified_ground_truth_count: number;
  unverified_feedback_count: number;
  sufficient_labels_for_rates: boolean;
  false_alarm_rate?: number | null;
  missed_detection_rate?: number | null;
  confirmed_diagnosis_rate?: number | null;
  outcome_breakdown: Record<string, number>;
  decision_breakdown: Record<string, number>;
  active_classifier_version?: string | null;
  ground_truth_policy_note: string;
}

// ============================================================
// Advanced Industrial Intelligence Upgrade (8 Modules)
// ============================================================

export interface FailureInvestigationCause {
  cause_name: string;
  likelihood_score: number;
  status: string; // suspected, unconfirmed, etc.
  supporting_evidence: string[];
  contradicting_evidence?: string[];
}

export interface FailureInvestigationReport {
  id: number;
  equipment_id: number;
  equipment_name?: string | null;
  asset_id?: string | null;
  detection_run_id?: number | null;
  status: string;
  detected_abnormality: string;
  abnormal_readings: Record<string, unknown>;
  historical_operating_conditions: Record<string, unknown>;
  possible_causes: FailureInvestigationCause[];
  missing_evidence: string[];
  historical_incidents_used: Array<Record<string, unknown>>;
  investigation_confidence_label: string;
  investigation_confidence_score: number;
  recommended_inspections: string[];
  suggested_next_actions: string[];
  hypothesis_disclaimer: string;
  created_at: string;
}

export interface WhatIfScenarioSummary {
  scenario_id: number;
  scenario_name: string;
  question_answered: string;
  maintenance_action: string;
  estimated_cost_usd: number;
  cost_uncertainty_range_usd: number[];
  estimated_downtime_hours: number;
  estimated_energy_kwh: number;
  expected_operational_impact: string;
  risk_level: string;
  risk_score: number;
  assumptions: string[];
  uncertainty_level: string;
  is_simulated: boolean;
}

export interface WhatIfComparison {
  equipment_id: number;
  asset_id: string;
  equipment_name: string;
  current_operating_condition: Record<string, unknown>;
  lowest_cost_scenario: string;
  lowest_downtime_scenario: string;
  lowest_risk_scenario: string;
  scenarios: WhatIfScenarioSummary[];
  simulation_notice: string;
}

export interface CarbonConfig {
  id: number;
  region_name: string;
  emission_factor_kg_co2e_per_kwh: number;
  source_reference: string;
  electricity_tariff_per_kwh: number;
  is_default: boolean;
  updated_at: string;
}

export interface EnergyCarbonRecord {
  id: number;
  equipment_id: number;
  upload_id?: number | null;
  period_granularity: string;
  total_energy_kwh: number;
  baseline_expected_kwh: number;
  estimated_wastage_kwh: number;
  estimated_carbon_kg_co2e: number;
  efficiency_score_pct: number;
  before_maintenance_kwh?: number | null;
  after_maintenance_kwh?: number | null;
  potential_savings_kwh: number;
  trend_series: Array<{ label: string; energy_kwh: number; baseline_kwh: number; carbon_kg_co2e: number }>;
  assumptions: string[];
  emission_factor_used: number;
  emission_factor_source: string;
  is_estimated: boolean;
  created_at: string;
}

export interface EquipmentEnergyComparisonItem {
  equipment_id: number;
  asset_id: string;
  equipment_name: string;
  total_energy_kwh: number;
  estimated_wastage_kwh: number;
  estimated_carbon_kg_co2e: number;
  efficiency_score_pct: number;
}

export interface SensorDiagnosticAssessment {
  id: number;
  equipment_id: number;
  upload_id?: number | null;
  sensor_name: string;
  sensor_type: string;
  sensor_status: string;
  equipment_status: string;
  failure_classification: string;
  detected_issue: string;
  supporting_evidence: string[];
  diagnostic_confidence: number;
  recommended_verification_steps: string[];
  sensor_fault_disclaimer: string;
  created_at: string;
}

export interface TimelineEvent {
  timestamp: string;
  event_type: string;
  title: string;
  summary: string;
  certainty_status: string;
  details: Record<string, unknown>;
}

export interface RecurringPattern {
  pattern_key: string;
  occurrence_count: number;
  confirmed_count: number;
  suspected_count: number;
  latest_occurrence?: string | null;
  summary: string;
}

export interface EquipmentHealthHistory {
  equipment_id: number;
  asset_id: string;
  equipment_name: string;
  current_operating_status: string;
  installation_date: string;
  total_timeline_events: number;
  recurring_patterns: RecurringPattern[];
  timeline: TimelineEvent[];
  memory_distinction_note: string;
}

export interface EarlyWarningConfig {
  id: number;
  equipment_id?: number | null;
  criticality: string;
  attention_anomaly_rate: number;
  warning_anomaly_rate: number;
  critical_anomaly_rate: number;
  trend_slope_threshold: number;
  repeated_anomaly_window_count: number;
  updated_at: string;
}

export interface EarlyWarningAlert {
  id: number;
  equipment_id: number;
  equipment_name?: string | null;
  warning_level: "NORMAL" | "ATTENTION" | "WARNING" | "CRITICAL" | string;
  detected_abnormality: string;
  supporting_evidence: string[];
  recommended_action: string;
  alert_status: string;
  escalation_level: number;
  acknowledged_by?: number | null;
  acknowledged_at?: string | null;
  detected_at: string;
  created_at: string;
}

export interface TechnicalDocument {
  id: number;
  doc_code: string;
  title: string;
  equipment_category: string;
  fault_topic: string;
  section_title: string;
  content: string;
  inspection_steps: string[];
  is_approved: boolean;
  updated_at: string;
}

export interface CopilotStructuredResponse {
  problem_summary: string;
  relevant_equipment_information: Record<string, unknown>;
  supporting_sensor_evidence: string[];
  relevant_historical_incidents: string[];
  recommended_inspection_steps: string[];
  document_references: Array<{
    doc_code: string;
    title: string;
    section_title: string;
    fault_topic: string;
  }>;
  confidence_or_limitations: string;
  insufficient_evidence: boolean;
  ai_engine?: string;
}

export interface CopilotMessage {
  id: number;
  conversation_id: number;
  role: "user" | "assistant" | string;
  question_text: string;
  structured_response?: CopilotStructuredResponse | null;
  technician_feedback?: string | null;
  technician_observation?: string | null;
  created_at: string;
}

export interface CopilotConversation {
  id: number;
  equipment_id?: number | null;
  user_id: number;
  title: string;
  created_at: string;
  messages: CopilotMessage[];
}

export interface EdgeGateway {
  id: number;
  gateway_code: string;
  name: string;
  equipment_id?: number | null;
  connectivity_status: "online" | "offline" | "degraded" | string;
  internet_connected: boolean;
  last_heartbeat_at?: string | null;
  last_successful_sync_at?: string | null;
  local_equipment_status: string;
  sync_error_message?: string | null;
  buffered_count: number;
  pending_sync_count: number;
  local_alerts_count: number;
  created_at: string;
}

export interface OfflineSensorBuffer {
  id: number;
  gateway_id: number;
  equipment_id: number;
  client_record_uuid: string;
  timestamp: string;
  sensor_name: string;
  sensor_type: string;
  unit: string;
  numeric_value: number;
  local_anomaly_flag: boolean;
  local_alert_message?: string | null;
  sync_status: string;
  conflict_note?: string | null;
  created_at: string;
  synced_at?: string | null;
}

export interface EdgeSyncLog {
  id: number;
  gateway_id: number;
  records_attempted: number;
  records_synced: number;
  duplicates_skipped: number;
  conflicts_detected: number;
  status: string;
  error_detail?: string | null;
  synced_at: string;
}

export type GeminiTaskName =
  | "investigation_agent"
  | "what_if"
  | "energy_carbon"
  | "sensor_diagnostics"
  | "health_history"
  | "early_warning"
  | "copilot"
  | "investigation_report";

export interface GeminiStatus {
  enabled: boolean;
  configured: boolean;
  model: string;
  sdk: string;
  note: string;
}

export interface GeminiAnalysisResult {
  ok: boolean;
  used_gemini: boolean;
  task: GeminiTaskName;
  model: string;
  provider: string;
  analysis: Record<string, unknown>;
  fallback_used: boolean;
  error_code?: string | null;
  error_message?: string | null;
  grounding_notice: string;
}
