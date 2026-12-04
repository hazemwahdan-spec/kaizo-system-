from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "frontend" / "app.js").read_text()
INDEX = (ROOT / "frontend" / "index.html").read_text()
AUTH = (ROOT / "frontend" / "auth.js").read_text()

def test_four_commercial_roles_are_present():
    for role in ("academy", "coach", "athlete", "parent"):
        assert f'value="{role}"' in APP

def test_product_api_and_governance_surface_are_present():
    assert 'const PRODUCT_API=API+"/product"' in APP
    assert 'execution_authorized' in APP
    assert 'coach_final_authority' in APP

def test_ui_does_not_authorize_execution():
    assert 'execution_authorized:true' not in APP.replace(" ", "").lower()
    assert 'execution_authorized = true' not in APP.replace(" ", "").lower()

def test_product_title():
    assert "KAIZO SYSTEM" in INDEX


def test_product_api_errors_are_visible_and_safe():
    assert 'Core returned a non-JSON response' in APP
    assert 'response_excerpt:raw.slice(0,500)' in APP
    assert 'escapeHtml(message)' in APP
    assert 'HTTP '+ '"+r.status+' in APP

 
def test_product_requests_require_verified_auth0_bearer():
    assert 'window.KAIZO_AUTH_READY' in APP
    assert '"Authorization":"Bearer "+token' in APP
    assert 'function kaizoLogin()' in APP
    assert 'X-KAIZO headers are not credentials' in APP


def test_coach_roster_uses_verified_owned_athlete_endpoints():
    assert 'productCall("/coach/athletes")' in APP
    assert 'productCall("/coach/athletes/"+encodeURIComponent(athleteId))' in APP
    assert 'productCall("/coach/athletes",{method:"POST"' in APP
    assert 'display_name:name' in APP

def test_coach_roster_does_not_send_client_supplied_identity_scope():
    assert '"X-KAIZO-Actor"' not in APP
    assert '"X-KAIZO-Role"' not in APP
    assert '"X-KAIZO-Tenant"' not in APP
    assert 'opts.headers={...(opts.headers||{}),"Authorization":"Bearer "+token};' in APP

def test_coach_roster_does_not_use_legacy_global_athlete_list():
    assert 'productCall("/athletes")' not in APP
    assert 'productCall("/coach/athletes")' in APP

def test_coach_training_groups_use_verified_scoped_api():
    assert 'productCall("/coach/groups")' in APP
    assert 'productCall("/coach/groups",{method:"POST"' in APP
    assert 'productCall("/coach/groups/"+encodeURIComponent(groupId)+"/athletes"' in APP
    assert 'method:"DELETE"' in APP
    assert 'X-KAIZO-Actor' not in APP


def test_coach_athlete_decision_history_uses_scoped_read_only_api():
    assert 'productCall("/coach/athletes/"+encodeURIComponent(athleteId)+"/decision-cycles")' in APP
    assert 'loadCoachAthleteDecisionCycles(athleteId)' in APP
    assert 'No historical records have been generated.' in APP
    assert 'athleteDecisionCycles' in APP


def test_coach_home_dashboard_uses_verified_owned_summary_api():
    assert 'productCall("/coach/dashboard")' in APP
    assert 'loadCoachDashboard()' in APP
    assert 'coachDashboardMetrics' in APP
    assert 'Recent recorded decisions' in APP
    assert 'id="coachPriorityQueue"' in APP
    assert 'no inferred deadlines' in APP


def test_coach_priority_queue_uses_verified_evidence_and_fails_closed():
    assert 'productCall("/coach/priority-queue")' in APP
    assert 'function loadCoachPriorityQueue()' in APP
    assert 'not tracked open tasks' in APP
    assert 'review status not tracked' in APP
    assert 'Coach judgment required' in APP
    assert 'execution_authorized:true' not in APP.replace(" ", "").lower()
    
def test_railway_coach_ui_routes_api_calls_to_core_service():
    auth_config = (ROOT / "frontend" / "auth-config.js").read_text()
    assert 'window.location.hostname === "kaizo-coach-production.up.railway.app"' in auth_config
    assert '"https://kaizo-core-engine-production.up.railway.app/api/v1"' in auth_config
    assert ': "/api/v1"' in auth_config

def test_coach_ui_fails_closed_for_unscoped_core_decision_and_digital_twin_actions():
    for route in (
        "/rules/evaluate",
        "/decision/adapt",
        "/decision/loop",
        "/digital-twin/sync",
        "/digital-twin/",
        "/audit/logs",
    ):
        assert route not in APP
    assert "Protected Coach workflow boundary" in APP
    assert "Legacy unscoped Core routes remain retired" in APP
    assert "no unscoped request is sent" in APP
    assert 'id="coachWorkspace"' not in APP
    assert "coachGo(" not in APP


def test_coach_audit_review_uses_selected_owned_athlete_and_product_bearer():
    assert '"/coach/athletes/"+encodeURIComponent(athleteId)+"/audit-review?query="+encodeURIComponent(query)' in APP
    assert "function loadCoachAthleteAuditReview()" in APP
    assert "athleteAuditReviewSection" in APP
    assert "productAccessToken()" in APP
    assert 'fetch(API+"/audit/logs"' not in APP


def test_coach_ui_decision_cycle_and_adaptation_use_protected_scoped_api():
    assert 'productCall("/decision",{method:"POST"' in APP
    assert 'productCall("/adaptation",{method:"POST"' in APP
    assert 'decision_cycle_id:currentCoachDecisionCycleId' in APP
    assert '"/coach/athletes/"+encodeURIComponent(athleteId)+"/decision-cycles/"+encodeURIComponent(cycleId)' in APP
    assert 'function createCoachDecisionCycle(event)' in APP
    assert 'function adaptCoachDecisionCycle(event)' in APP
    assert "execution_authorized:true" not in APP.replace(" ", "").lower()


def test_coach_ui_connects_scoped_digital_twin_state_and_history():
    assert 'stateCycleCall("/state-cycle/feat-042/digital-twin-state/"+encodeURIComponent(athleteId))' in APP
    assert 'stateCycleCall("/state-cycle/feat-043/state-history/"+encodeURIComponent(athleteId))' in APP
    assert 'stateCycleCall("/state-cycle/feat-042/digital-twin-state"' in APP
    assert 'function saveCoachDigitalTwinState(event)' in APP
    assert 'loadCoachDigitalTwinState(athleteId)' in APP
    assert 'coachDigitalTwinSection' in APP
    assert 'evidence_refs:evidenceRefs' in APP
    assert 'execution_authorized:true' not in APP.replace(" ", "").lower()


def test_coach_digital_twin_uses_state_cycle_router_not_product_prefix():
    assert "async function stateCycleCall(path, opts={})" in APP
    assert "fetch(API+path,opts)" in APP
    assert "stateCycleCall(\"/state-cycle/feat-042/digital-twin-state/\"" in APP
    assert "stateCycleCall(\"/state-cycle/feat-043/state-history/\"" in APP
    assert "stateCycleCall(\"/state-cycle/feat-042/digital-twin-state\"" in APP
    assert "productCall(\"/state-cycle/" not in APP


def test_coach_assessment_and_kpi_ui_uses_protected_bearer_product_api():
    for function in (
        "loadCoachAssessmentData",
        "createCoachAssessment",
        "createCoachKpiDefinition",
        "createCoachKpiCapture",
        "attachCoachAssessmentEvidence",
        "createCoachStateSnapshot",
    ):
        assert f"function {function}(" in APP
    for route in (
        "/coach/athletes/",
        "/assessments",
        "/coach/kpi-definitions",
        "/kpi-captures",
        "/state-snapshots",
    ):
        assert route in APP
    assert 'productCall("/coach/athletes/"+encodeURIComponent(athleteId)+"/assessments"' in APP
    assert 'productCall("/coach/kpi-definitions"' in APP
    assert 'Authorization":"Bearer "+token' in APP
    assert "recorded_by:" not in APP
    assert "captured_by:" not in APP
    assert "execution_authorized:true" not in APP.replace(" ", "").lower()


def test_coach_assessment_ui_is_scoped_to_selected_roster_athlete():
    assert "athleteAssessmentSection" in APP
    assert "selectedCoachAthleteId" in APP
    assert "currentCoachAssessmentId" in APP
    assert "assessment_id:currentCoachAssessmentId" in APP
    assert "kpi_capture_ids:captureIds" in APP
    assert "loadCoachAssessmentData(athleteId)" in APP
    assert "selectCoachAssessment(this.value)" in APP


def test_coach_problem_analysis_ui_uses_protected_bearer_workflows():
    for function in (
        "loadCoachProblemAnalysis",
        "createCoachProblemStatement",
        "createCoachCauseContext",
        "createCoachDiagnosis",
    ):
        assert f"function {function}(" in APP or f"async function {function}(" in APP
    assert "athleteProblemAnalysisSection" in APP
    assert 'productCall("/coach/athletes/"+encodeURIComponent(athleteId)+"/problem-statements"' in APP
    assert '"/cause-context"' in APP
    assert '"/diagnoses"' in APP
    assert "evidence_ids:evidenceIds" in APP
    assert "currentCoachAssessmentId" in APP
    assert "X-KAIZO-Actor" not in APP
    assert "X-KAIZO-Tenant" not in APP
    assert "execution_authorized:true" not in APP.replace(" ", "").lower()


def test_coach_decision_workflow_ui_uses_protected_candidate_review_and_decision_routes():
    for function in (
        "loadCoachDecisionWorkflow",
        "generateCoachDecisionCandidates",
        "recordCoachDecisionRationale",
        "compareCoachDecisionCandidates",
        "reviewCoachDecisionCandidate",
        "recordCoachDecision",
    ):
        assert f"function {function}(" in APP or f"async function {function}(" in APP
    for route in (
        "/decision-candidates",
        "/rationales",
        "/decision-comparisons",
        "/coach-review",
        "/decision-record",
    ):
        assert route in APP
    assert "currentCoachDiagnosisId" in APP
    assert "currentCoachCandidateId" in APP
    assert "execution_authorized:true" not in APP.replace(" ", "").lower()
    assert "No training execution was authorized." in APP
    assert "X-KAIZO-Actor" not in APP
    assert "X-KAIZO-Tenant" not in APP


def test_coach_training_plan_session_and_dosage_ui_uses_protected_draft_routes():
    for function in (
        "loadCoachTrainingWorkflow",
        "createCoachTrainingPlan",
        "createCoachTrainingSession",
        "createCoachTrainingDosage",
        "selectCoachTrainingPlan",
        "selectCoachTrainingSession",
    ):
        assert f"function {function}(" in APP or f"async function {function}(" in APP
    for route in (
        "/training-plans",
        "/training-sessions/",
        "/dosage",
    ):
        assert route in APP
    assert "currentCoachDecisionId" in APP
    assert "currentCoachPlanId" in APP
    assert "currentCoachSessionId" in APP
    assert "No training execution was authorized." in APP
    assert "No execution was triggered." in APP
    assert "execution_authorized:true" not in APP.replace(" ", "").lower()
    assert "X-KAIZO-Actor" not in APP
    assert "X-KAIZO-Tenant" not in APP


def test_coach_problem_library_ui_uses_provenance_gated_scoped_selection():
    for function in (
        "loadCoachProblemLibrary",
        "selectCoachProblemLibraryItem",
        "createCoachProblemLibrarySelection",
        "loadCoachProblemLibrarySelections",
    ):
        assert f"function {function}(" in APP or f"async function {function}(" in APP
    assert "/coach/problem-library" in APP
    assert "/problem-library-selections" in APP
    assert "currentCoachAssessmentId" in APP
    assert "provenance-bearing APPROVED and VERIFIED" in APP
    assert "execution_authorized:true" not in APP.replace(" ", "").lower()
    assert "X-KAIZO-Actor" not in APP
    assert "X-KAIZO-Tenant" not in APP


def test_coach_progression_constraints_drill_and_problem_link_ui_is_protected():
    for function in (
        "createCoachProgressionRule",
        "approveCoachProgressionRule",
        "evaluateCoachProgressionRule",
        "createCoachSessionConstraint",
        "loadCoachSessionConstraints",
        "createCoachDrill",
        "loadCoachDrillLibrary",
        "approveCoachDrill",
        "createCoachProblemDrillLink",
        "loadCoachProblemDrillLinks",
    ):
        assert f"function {function}(" in APP or f"async function {function}(" in APP
    for route in (
        "/progression-rules",
        "/coach-approval",
        "/evaluations",
        "/constraints-notes",
        "/drill-library",
        "/drill-links",
    ):
        assert route in APP
    assert "currentCoachRuleId" in APP
    assert "currentCoachDrillId" in APP
    assert "currentCoachSessionId" in APP
    assert "Coach approval is required before evaluation." in APP
    assert "No execution was triggered." in APP
    assert "execution_authorized:true" not in APP.replace(" ", "").lower()
    assert "X-KAIZO-Actor" not in APP
    assert "X-KAIZO-Tenant" not in APP


def test_coach_training_evidence_chain_ui_uses_authenticated_owned_workflow_api():
    for feature in ("033","034","035","036","037","038","039","040"):
        assert f'"{feature}":' in APP
    assert '"/feat-"+feature+"/"+COACH_WORKFLOW_STEPS[feature]' in APP
    assert 'async function trainingWorkflowCall(path,opts={})' in APP
    assert 'fetch(API+"/training-workflow"+path,opts)' in APP
    assert '"Authorization":"Bearer "+token' in APP
    assert 'function loadCoachTrainingLineage()' in APP
    assert 'function submitCoachTrainingLineage()' in APP
    assert 'payload.athlete_id=athleteId' in APP
    assert 'payload.coach_final_authority=true' not in APP
    assert 'loadCoachTrainingLineage();' in APP
    assert 'coachTrainingLineageData=data' in APP
    assert 'coachDecisionWorkspaceData=data' in APP
    assert 'baseline_reference:baselineSnapshot?.snapshot_id||""' in APP
    assert 'baseline:baselineForResponse' in APP
    assert 'payload.coach_final_authority=true' not in APP
    assert 'r33?.decision_id' in APP
    assert 'r34?.record_id' in APP
    assert 'r35?.record_id' in APP
    assert 'r36?.record_id' in APP
    assert 'r37?.record_id' in APP
    assert 'r38?.record_id' in APP
    assert 'r39?.record_id' in APP
    assert 'FEAT_034_RECORD_ID' not in APP
    assert 'FEAT_035_RECORD_ID' not in APP
    assert 'FEAT_036_RECORD_ID' not in APP
    assert 'execution_authorized:true' not in APP.replace(" ", "").lower()
    assert '"X-KAIZO-Actor"' not in APP
    assert '"X-KAIZO-Tenant"' not in APP


def test_auth0_requests_product_permission_for_login_and_silent_tokens():
    assert 'scope: "product academy:read"' in AUTH
    assert 'authorizationParams: authorizationParams()' in AUTH
    assert 'getAccessTokenSilently: () => client.getTokenSilently({ authorizationParams: authorizationParams() })' in AUTH
    assert 'loginWithRedirect: () => client.loginWithRedirect({ authorizationParams: authorizationParams() })' in AUTH


def test_coach_ui_links_recorded_decision_to_owned_digital_twin_state():
    assert 'currentCoachTwinStateVersion' in APP
    assert 'currentCoachDecisionId' in APP
    assert 'stateCycleCall("/state-cycle/feat-044/decision-state-link"' in APP
    assert 'stateCycleCall("/state-cycle/feat-044/decision-state-link/"+encodeURIComponent(decisionId)+"?athlete_id="+encodeURIComponent(athleteId))' in APP
    assert 'stateCycleCall("/state-cycle/feat-045/next-state"' in APP
    assert 'state_ref:stateRef' in APP
    assert 'decision_id:decisionId' in APP
    assert 'function linkCoachDecisionToDigitalTwinState()' in APP
    assert 'function loadCoachNextState()' in APP
    assert 'execution_authorized:true' not in APP.replace(" ", "").lower()


def test_coach_academy_roster_uses_verified_membership_and_assignment_apis():
    assert 'productCall("/coach/academies")' in APP
    assert 'productCall("/coach/academies/"+encodeURIComponent(academyId)+"/athletes")' in APP
    assert "coachAcademySelect" in APP
    assert "coachAcademyRosterList" in APP
    assert "longitudinal_access_granted!==false" in APP
    assert "Longitudinal access is not granted by this roster." in APP


def test_academy_assigned_roster_does_not_link_into_primary_owner_longitudinal_workspace():
    assert "loadCoachAcademyAssignedRoster" in APP
    assert 'viewCoachAthlete(a.athlete_id)' not in APP
    assert 'productCall("/coach/academies/"+encodeURIComponent(academyId)+"/athletes")' in APP


def test_auth0_requests_product_and_academy_read_for_each_token_flow():
    auth = (ROOT / "frontend" / "auth.js").read_text()
    assert 'scope: "product academy:read"' in auth
    assert 'getTokenSilently({ authorizationParams: authorizationParams() })' in auth
    assert 'loginWithRedirect({ authorizationParams: authorizationParams() })' in auth


def test_coach_scoped_evidence_and_governance_ui_uses_product_bearer_api():
    for function in (
        "coachScopedEvidenceRequest", "createCoachEvidenceProvenance",
        "changeCoachKnowledgeLifecycle", "searchCoachKnowledge",
        "linkCoachKnowledgeToSession", "createCoachActorTrace",
        "saveCoachGovernance", "loadCoachScopedEvidenceRecords", "loadCoachGovernanceRecord",
    ):
        assert f"function {function}(" in APP or f"async function {function}(" in APP
    for route in (
        "/knowledge", "/lifecycle", "/knowledge-links", "/actor-traces", "/governance",
    ):
        assert route in APP
    assert '"Authorization":"Bearer "+token' in APP
    assert 'data-athlete-section="coachEvidenceGovernanceSection"' in APP
    assert '"coachEvidenceGovernanceSection"' in APP
    assert 'X-KAIZO-Actor' not in APP
    assert 'X-KAIZO-Tenant' not in APP
    assert "execution_authorized:true" not in APP.replace(" ", "").lower()

def test_coach_product_action_traceability_ui_uses_verified_history_and_protected_product_bearer():
    assert 'id="coachProductActionTraceForm"' in APP
    assert "async function createCoachProductActionTrace(event)" in APP
    assert "async function loadCoachProductActionTraces(" in APP
    assert "item.actor_attribution_verified&&item.source_record_id" in APP.replace(" ", "")
    assert "Verified source record ID: " in APP
    assert "loadCoachProductActionTraces(athleteId)" in APP
    assert "product-action-traces" in APP
    assert '"Authorization":"Bearer "+token' in APP
    start = APP.index("async function createCoachProductActionTrace(event)")
    end = APP.index("\nasync function loadCoachAthleteDecisionCycles", start)
    trace_flow = APP[start:end]
    assert "product_action:action" in trace_flow.replace(" ", "")
    assert "source_record_ids:sourceIds" in trace_flow.replace(" ", "")
    assert "trace_reason:reason" in trace_flow.replace(" ", "")
    assert "tenant_id" not in trace_flow
    assert "coach_actor_id" not in trace_flow
    assert "actor_id" not in trace_flow
    assert "execution_authorized:true" not in APP.replace(" ", "").lower()


def test_coach_product_action_trace_success_clears_the_actual_source_input():
    start = APP.index("async function createCoachProductActionTrace(event)")
    end = APP.index("\\nasync function loadCoachAthleteDecisionCycles", start)
    trace_flow = APP[start:end]
    assert 'getElementById("coachProductActionSourceIds").value=""' in trace_flow
    assert 'getElementById("coachProductActionTraceSourceIds")' not in trace_flow
