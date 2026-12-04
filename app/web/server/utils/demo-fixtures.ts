/**
 * Deterministic in-memory fixtures for the review/demo mode.
 *
 * This module is only imported by the demo middleware, which refuses to run
 * unless `runtimeConfig.public.demoMode` is enabled. Nothing here touches the
 * real backend, sessions, or credentials.
 */

export interface DemoResponse {
  status?: number
  body?: unknown
  headers?: Record<string, string>
}

export const DEMO_WORKSPACE_ID = 'ws_demo'
export const DEMO_RUN_ID = 'run_demo'
export const DEMO_USER_ID = 'user_demo'

const CREATED_AT = '2026-11-12T09:00:00Z'
const UPDATED_AT = '2026-12-04T09:00:00Z'
const RUN_STARTED_AT = '2026-12-04T07:30:00Z'
const RUN_COMPLETED_AT = '2026-12-04T07:42:18Z'

export const demoUser = {
  id: DEMO_USER_ID,
  email: 'demo@mensetsu.dev',
  name: 'Avery Chen',
  role: 'admin',
  status: 'active',
  totp_enabled: false,
  created_at: '2026-01-12T09:00:00Z',
  updated_at: UPDATED_AT,
}

const demoWorkspace = {
  id: DEMO_WORKSPACE_ID,
  user_id: DEMO_USER_ID,
  company_name: 'Northwind Systems',
  role_title: 'Senior Platform Engineer',
  seniority: 'senior',
  status: 'ready',
  current_phase: 'ready',
  progress_percent: 100,
  current_objective:
    'Reach staff-level confidence in multi-region Kubernetes operations and service-mesh observability before the on-site loop.',
  user_prompt:
    'Prepare for a senior platform engineering loop: distributed systems ownership, Kubernetes internals, and incident review.',
  workflow_mode: 'hybrid',
  created_at: CREATED_AT,
  updated_at: UPDATED_AT,
}

const demoSource = (id: string, title: string, sourceUrl: string, snippet: string, confidence: number, retrievedAt: string) => ({
  id,
  workspace_id: DEMO_WORKSPACE_ID,
  source_type: 'engineering_blog',
  source_url: sourceUrl,
  domain: new URL(sourceUrl).hostname,
  title,
  snippet,
  confidence,
  retrieved_at: retrievedAt,
})

const demoSources = [
  demoSource(
    'source_demo_1',
    'Inside Northwind\'s multi-region control plane',
    'https://engineering.northwind.example/posts/multi-region-control-plane',
    'Every region owns a writable control plane shard; cross-region reconciliation is asynchronous and idempotent by design.',
    0.94,
    '2026-11-28T10:12:00Z',
  ),
  demoSource(
    'source_demo_2',
    'Operating Envoy at 40k requests per second',
    'https://engineering.northwind.example/posts/envoy-at-scale',
    'We run one Envoy sidecar per pod with a shared xDS control plane; canary rollouts gate every configuration change.',
    0.89,
    '2026-11-29T14:40:00Z',
  ),
  demoSource(
    'source_demo_3',
    'Northwind incident review: cache stampede',
    'https://engineering.northwind.example/posts/incident-cache-stampede',
    'A thundering-herd event on the pricing cache was contained by request coalescing and per-tenant circuit breakers.',
    0.82,
    '2026-11-30T08:05:00Z',
  ),
]

const demoClaims = [
  {
    id: 'claim_demo_1',
    workspace_id: DEMO_WORKSPACE_ID,
    claim_type: 'architecture',
    statement: 'Northwind operates a multi-region Kubernetes control plane with logical per-region shards.',
    confidence: 0.94,
    evidence_snippet: 'Every region owns a writable control plane shard.',
    source_id: 'source_demo_1',
    source_url: 'https://engineering.northwind.example/posts/multi-region-control-plane',
  },
  {
    id: 'claim_demo_2',
    workspace_id: DEMO_WORKSPACE_ID,
    claim_type: 'reliability',
    statement: 'Envoy configuration changes are rolled out through canaries with automated gates.',
    confidence: 0.89,
    evidence_snippet: 'Canary rollouts gate every configuration change.',
    source_id: 'source_demo_2',
    source_url: 'https://engineering.northwind.example/posts/envoy-at-scale',
  },
  {
    id: 'claim_demo_3',
    workspace_id: DEMO_WORKSPACE_ID,
    claim_type: 'interview',
    statement: 'The platform loop includes an incident-review exercise focused on cache stampedes.',
    confidence: 0.77,
    evidence_snippet: 'A thundering-herd event on the pricing cache was contained by request coalescing.',
    source_id: 'source_demo_3',
    source_url: 'https://engineering.northwind.example/posts/incident-cache-stampede',
  },
  {
    id: 'claim_demo_4',
    workspace_id: DEMO_WORKSPACE_ID,
    claim_type: 'technology',
    statement: 'The runtime stack pairs Go services with Envoy and OpenTelemetry.',
    confidence: 0.85,
    evidence_snippet: 'Go services emit OpenTelemetry traces consumed by the regional collectors.',
    source_id: 'source_demo_2',
    source_url: 'https://engineering.northwind.example/posts/envoy-at-scale',
  },
]

const demoKnowledgeNodes = [
  { id: 'skill_k8s', workspace_id: DEMO_WORKSPACE_ID, slug: 'kubernetes', name: 'Kubernetes', category: 'Platform', importance: 'required', candidate_status: 'verified' },
  { id: 'skill_go', workspace_id: DEMO_WORKSPACE_ID, slug: 'go', name: 'Go services', category: 'Languages', importance: 'required', candidate_status: 'verified' },
  { id: 'skill_envoy', workspace_id: DEMO_WORKSPACE_ID, slug: 'envoy', name: 'Envoy & xDS', category: 'Networking', importance: 'required', candidate_status: 'in_progress' },
  { id: 'skill_otel', workspace_id: DEMO_WORKSPACE_ID, slug: 'opentelemetry', name: 'OpenTelemetry', category: 'Observability', importance: 'preferred', candidate_status: 'in_progress' },
  { id: 'skill_chaos', workspace_id: DEMO_WORKSPACE_ID, slug: 'chaos-engineering', name: 'Chaos engineering', category: 'Reliability', importance: 'preferred', candidate_status: 'gap' },
  { id: 'skill_multiregion', workspace_id: DEMO_WORKSPACE_ID, slug: 'multi-region', name: 'Multi-region failover', category: 'Platform', importance: 'required', candidate_status: 'gap' },
]

const demoKnowledge = {
  nodes: demoKnowledgeNodes,
  edges: [
    { source: 'skill_k8s', target: 'skill_envoy', relation: 'enables' },
    { source: 'skill_go', target: 'skill_otel', relation: 'instrumented_by' },
    { source: 'skill_k8s', target: 'skill_multiregion', relation: 'prerequisite' },
    { source: 'skill_envoy', target: 'skill_multiregion', relation: 'prerequisite' },
    { source: 'skill_otel', target: 'skill_chaos', relation: 'supports' },
  ],
  nodes_done: true,
  edges_done: true,
  next_nodes_cursor: null,
  next_edges_cursor: null,
}

const demoLearningUnits = [
  {
    id: 'learning_unit_multiregion',
    workspace_id: DEMO_WORKSPACE_ID,
    skill: 'Multi-region failover',
    title: 'Designing multi-region Kubernetes failover',
    summary: 'Plan a two-region control plane with asynchronous reconciliation and bounded blast radius.',
    order_index: 1,
    prerequisites: [],
    estimated_minutes: 45,
    core_concepts: ['Regional sharding', 'Async reconciliation', 'Failover runbooks'],
    content_markdown:
      '## Multi-region control planes\n\nStart with a single writable shard per region and make reconciliation **idempotent**. Define the data that may lag during failover and rehearse a region drain.',
    chapters: [
      {
        id: 'session_multiregion_1',
        title: 'Control plane topology',
        timestamp: '00:00',
        focus_area: 'Topology',
        summary: 'Compare active-active shards with a warm standby.',
        content: 'Sketch both options and list their write-conflict failure modes.',
      },
      {
        id: 'session_multiregion_2',
        title: 'Failover rehearsal',
        timestamp: '12:30',
        focus_area: 'Operations',
        summary: 'Walk through draining a region without losing accepted writes.',
        content: 'Write the ordered steps and the abort condition for each step.',
      },
    ],
    completed: true,
    is_completed: true,
    created_at: '2026-11-20T09:00:00Z',
  },
  {
    id: 'learning_unit_envoy',
    workspace_id: DEMO_WORKSPACE_ID,
    skill: 'Envoy & xDS',
    title: 'Envoy xDS rollouts and canary gates',
    summary: 'Model a safe xDS configuration rollout for a fleet of sidecars.',
    order_index: 2,
    prerequisites: ['learning_unit_multiregion'],
    estimated_minutes: 35,
    core_concepts: ['xDS snapshots', 'Canary analysis', 'Config drift'],
    content_markdown:
      '## xDS rollout mechanics\n\nTreat configuration as a versioned artifact. Canary a single cluster, compare error budgets, then promote the snapshot fleet-wide.',
    chapters: [
      {
        id: 'session_envoy_1',
        title: 'Snapshot promotion',
        timestamp: '00:00',
        focus_area: 'Delivery',
        summary: 'Describe the promotion gates for an xDS snapshot.',
        content: 'Name the metrics that block promotion and their thresholds.',
      },
    ],
    completed: false,
    is_completed: false,
    created_at: '2026-11-21T09:00:00Z',
  },
  {
    id: 'learning_unit_chaos',
    workspace_id: DEMO_WORKSPACE_ID,
    skill: 'Chaos engineering',
    title: 'Budgeted chaos experiments for platform teams',
    summary: 'Design a gated experiment that proves failover without endangering tenants.',
    order_index: 3,
    prerequisites: ['learning_unit_envoy'],
    estimated_minutes: 30,
    core_concepts: ['Experiment budgets', 'Steady state', 'Blast radius'],
    content_markdown:
      '## Experiments with an abort contract\n\nDefine steady-state indicators first, then bound the experiment by duration, scope, and an automatic abort trigger.',
    chapters: [],
    completed: false,
    is_completed: false,
    created_at: '2026-11-22T09:00:00Z',
  },
]

const demoQuestions = [
  {
    id: 'question_demo_1',
    workspace_id: DEMO_WORKSPACE_ID,
    category: 'system_design',
    difficulty: 'hard',
    question: 'Design a multi-region Kubernetes control plane that tolerates the loss of one region.',
    context_or_trigger: 'Northwind runs a writable control plane shard per region.',
    skills_tested: ['Multi-region failover', 'Kubernetes', 'Consistency trade-offs'],
    interviewer_intent: 'Test whether you can bound failure domains and explain reconciliation semantics.',
    answer_outline: [
      'Clarify the write model and consistency requirements.',
      'Describe per-region shards and asynchronous reconciliation.',
      'Explain failover fencing and write-conflict handling.',
      'Close with observability and a rehearsed failover runbook.',
    ],
    strong_answer_rubric: [
      'Names the failure domain explicitly.',
      'Separates control-plane availability from data-plane availability.',
      'Defines an observable abort condition.',
    ],
    common_weaknesses: ['Assuming synchronous cross-region writes are free'],
    follow_up_questions: ['How would you detect split-brain writes?'],
    created_at: '2026-11-24T09:00:00Z',
  },
  {
    id: 'question_demo_2',
    workspace_id: DEMO_WORKSPACE_ID,
    category: 'target_stack',
    difficulty: 'medium',
    question: 'How do you safely roll out an Envoy xDS configuration to 40,000 sidecars?',
    context_or_trigger: 'Northwind canaries every configuration change.',
    skills_tested: ['Envoy & xDS', 'Canary analysis'],
    interviewer_intent: 'Check for staged promotion and measurable gates.',
    answer_outline: [
      'Version the snapshot and pin the canary cohort.',
      'Compare error rate, latency, and config-rejection metrics.',
      'Promote in waves with automated abort.',
    ],
    strong_answer_rubric: ['Defines promotion thresholds', 'Includes a rollback path'],
    common_weaknesses: ['Rolling out without a canary gate'],
    follow_up_questions: ['What metric tells you a sidecar rejected the config?'],
    created_at: '2026-11-25T09:00:00Z',
  },
  {
    id: 'question_demo_3',
    workspace_id: DEMO_WORKSPACE_ID,
    category: 'resume_deep_dive',
    difficulty: 'medium',
    question: 'Walk through the cache stampede you mitigated in your previous role.',
    context_or_trigger: 'Your resume mentions request coalescing at peak traffic.',
    skills_tested: ['Incident response', 'Go services'],
    interviewer_intent: 'Probe ownership and the trade-offs behind the mitigation.',
    answer_outline: [
      'Set the scene with the traffic spike and tenant impact.',
      'Explain coalescing and per-tenant circuit breakers.',
      'State the follow-up work and the residual risk.',
    ],
    strong_answer_rubric: ['Uses concrete numbers', 'Separates mitigation from prevention'],
    common_weaknesses: ['Describing the fix without the diagnostic path'],
    follow_up_questions: ['What would you monitor to catch it earlier?'],
    created_at: '2026-11-26T09:00:00Z',
  },
  {
    id: 'question_demo_4',
    workspace_id: DEMO_WORKSPACE_ID,
    category: 'behavioral',
    difficulty: 'easy',
    question: 'Tell me about a time you pushed back on an unsafe rollout.',
    context_or_trigger: 'Northwind values reliability ownership.',
    skills_tested: ['Communication', 'Risk judgment'],
    interviewer_intent: 'Assess how you balance delivery pressure with safety.',
    answer_outline: ['Describe the pressure', 'Explain the evidence you brought', 'Close with the outcome'],
    strong_answer_rubric: ['Shows evidence-based influence'],
    common_weaknesses: ['Framing the story as a conflict rather than a risk decision'],
    follow_up_questions: ['What would you do differently?'],
    created_at: '2026-11-27T09:00:00Z',
  },
]

const demoAgents = [
  {
    id: 'exec_research',
    run_id: DEMO_RUN_ID,
    task_id: 'task_research',
    parent_execution_id: null,
    child_execution_ids: ['exec_synthesis'],
    agent_id: 'research_agent',
    objective: 'Collect verifiable architecture and reliability evidence about Northwind Systems.',
    status: 'completed',
    delegation_depth: 0,
    retries: 0,
    current_activity: null,
    model_provider: 'openai',
    model_name: 'gpt-5',
    budgets: { model_calls: 8, tool_calls: 12, tokens_in: 32000, tokens_out: 6000, wall_time_ms: 240000, external_requests: 12 },
    budgets_used: { model_calls: 6, tool_calls: 9, tokens_in: 28400, tokens_out: 5120, wall_time_ms: 198000, external_requests: 9 },
    tool_call_count: 9,
    notes: [{ ts: '2026-12-04T07:34:00Z', text: 'Three primary sources cleared the evidence threshold.' }],
    artifact_ids: ['artifact_demo_research'],
    public_summary: 'Indexed three engineering sources and produced a cited company dossier.',
    error: null,
    started_at: '2026-12-04T07:30:12Z',
    completed_at: '2026-12-04T07:34:45Z',
  },
  {
    id: 'exec_synthesis',
    run_id: DEMO_RUN_ID,
    task_id: 'task_synthesis',
    parent_execution_id: 'exec_research',
    child_execution_ids: [],
    agent_id: 'synthesis_agent',
    objective: 'Turn the research dossier into a role-fit analysis with explicit gaps.',
    status: 'completed',
    delegation_depth: 1,
    retries: 0,
    current_activity: null,
    model_provider: 'openai',
    model_name: 'gpt-5',
    budgets: { model_calls: 6, tool_calls: 6, tokens_in: 22000, tokens_out: 7000, wall_time_ms: 180000, external_requests: 0 },
    budgets_used: { model_calls: 4, tool_calls: 3, tokens_in: 18400, tokens_out: 6100, wall_time_ms: 142000, external_requests: 0 },
    tool_call_count: 3,
    notes: [],
    artifact_ids: ['artifact_demo_match'],
    public_summary: 'Produced the role-fit ledger and identified two mandatory competency gaps.',
    error: null,
    started_at: '2026-12-04T07:34:50Z',
    completed_at: '2026-12-04T07:37:12Z',
  },
  {
    id: 'exec_curriculum',
    run_id: DEMO_RUN_ID,
    task_id: 'task_curriculum',
    parent_execution_id: null,
    child_execution_ids: [],
    agent_id: 'curriculum_agent',
    objective: 'Build a study plan and question bank grounded in the identified gaps.',
    status: 'completed',
    delegation_depth: 0,
    retries: 1,
    current_activity: null,
    model_provider: 'openai',
    model_name: 'gpt-5-mini',
    budgets: { model_calls: 8, tool_calls: 4, tokens_in: 26000, tokens_out: 9000, wall_time_ms: 240000, external_requests: 0 },
    budgets_used: { model_calls: 7, tool_calls: 2, tokens_in: 24100, tokens_out: 8400, wall_time_ms: 211000, external_requests: 0 },
    tool_call_count: 2,
    notes: [{ ts: '2026-12-04T07:40:00Z', text: 'Regenerated the chaos-engineering lesson after a rubric mismatch.' }],
    artifact_ids: ['artifact_demo_questions'],
    public_summary: 'Generated three study modules and a four-question interview bank.',
    error: null,
    started_at: '2026-12-04T07:37:20Z',
    completed_at: '2026-12-04T07:41:58Z',
  },
]

const demoDelegations = [
  {
    id: 'delegation_demo_1',
    run_id: DEMO_RUN_ID,
    parent_execution_id: 'exec_research',
    child_execution_id: 'exec_synthesis',
    parent_agent_id: 'research_agent',
    child_agent_id: 'synthesis_agent',
    delegation_task_id: 'task_synthesis',
    objective: 'Synthesize the evidence into a role-fit analysis.',
    reason: 'Research agent lacks the synthesis rubric.',
    depth: 1,
    status: 'completed',
    input_artifact_ids: ['artifact_demo_research'],
    output_artifact_ids: ['artifact_demo_match'],
    error: null,
    created_at: '2026-12-04T07:34:48Z',
    completed_at: '2026-12-04T07:37:12Z',
  },
]

const demoArtifacts = [
  {
    id: 'artifact_demo_research',
    run_id: DEMO_RUN_ID,
    task_id: 'task_research',
    agent_execution_id: 'exec_research',
    type: 'research_report',
    title: 'Northwind Systems — Platform Research Dossier',
    version: 1,
    surreal_record_id: 'artifact:demo_research',
    evidence_ids: ['source_demo_1', 'source_demo_2', 'source_demo_3'],
    source_links: [
      { title: 'Inside Northwind\'s multi-region control plane', url: 'https://engineering.northwind.example/posts/multi-region-control-plane' },
      { title: 'Operating Envoy at 40k requests per second', url: 'https://engineering.northwind.example/posts/envoy-at-scale' },
    ],
    evidence: {
      source_url: 'https://engineering.northwind.example/posts/multi-region-control-plane',
      title: 'Inside Northwind\'s multi-region control plane',
      retrieved_at: '2026-11-28T10:12:00Z',
      snippet: 'Every region owns a writable control plane shard; reconciliation is asynchronous.',
      confidence: 0.94,
    },
    content: {
      summary: 'Northwind runs per-region writable shards with asynchronous, idempotent reconciliation.',
      regions: ['us-east-1', 'eu-west-1'],
      runtime: ['Go', 'Envoy', 'OpenTelemetry'],
    },
    review_status: 'approved',
    created_at: '2026-12-04T07:34:40Z',
  },
  {
    id: 'artifact_demo_match',
    run_id: DEMO_RUN_ID,
    task_id: 'task_synthesis',
    agent_execution_id: 'exec_synthesis',
    type: 'validation_result',
    title: 'Role-fit validation ledger',
    version: 1,
    surreal_record_id: 'artifact:demo_match',
    evidence_ids: ['source_demo_1', 'source_demo_2'],
    source_links: [],
    evidence: null,
    content: 'Two mandatory gaps: multi-region failover and chaos-experiment ownership.',
    review_status: 'approved',
    created_at: '2026-12-04T07:37:05Z',
  },
  {
    id: 'artifact_demo_questions',
    run_id: DEMO_RUN_ID,
    task_id: 'task_curriculum',
    agent_execution_id: 'exec_curriculum',
    type: 'question_set',
    title: 'Northwind platform interview question bank',
    version: 1,
    surreal_record_id: 'artifact:demo_questions',
    evidence_ids: ['source_demo_1', 'source_demo_2', 'source_demo_3'],
    source_links: [],
    evidence: null,
    content: { questions: demoQuestions.map((question) => question.id) },
    review_status: 'pending',
    created_at: '2026-12-04T07:41:50Z',
  },
]

const demoTools = [
  {
    id: 'tool_demo_1',
    execution_id: 'exec_research',
    tool_name: 'search_web',
    status: 'completed',
    duration_ms: 1840,
    sanitized_input: { query: 'Northwind Systems multi-region control plane architecture' },
    output_summary: 'Found 6 results; 3 passed the evidence threshold.',
    output_ref: 'tool-output:demo_1',
    error: null,
    started_at: '2026-12-04T07:31:02Z',
    completed_at: '2026-12-04T07:31:04Z',
  },
  {
    id: 'tool_demo_2',
    execution_id: 'exec_research',
    tool_name: 'fetch_page',
    status: 'completed',
    duration_ms: 920,
    sanitized_input: { url: 'https://engineering.northwind.example/posts/envoy-at-scale' },
    output_summary: 'Extracted 14 paragraphs and 3 technology claims.',
    output_ref: 'tool-output:demo_2',
    error: null,
    started_at: '2026-12-04T07:31:10Z',
    completed_at: '2026-12-04T07:31:11Z',
  },
]

const demoLogs = [
  {
    id: 'log_demo_1',
    run_id: DEMO_RUN_ID,
    seq: 1,
    task_id: null,
    execution_id: null,
    tool_invocation_id: null,
    trace_id: 'trace_demo',
    component: 'orchestrator',
    severity: 'info',
    message: 'Workflow run created for workspace ws_demo.',
    duration_ms: 12,
    attributes: { workflow: 'interview_prep' },
    ts: '2026-12-04T07:30:00.120Z',
  },
  {
    id: 'log_demo_2',
    run_id: DEMO_RUN_ID,
    seq: 2,
    task_id: 'task_research',
    execution_id: 'exec_research',
    tool_invocation_id: null,
    trace_id: 'trace_demo',
    component: 'research_agent',
    severity: 'info',
    message: 'Collecting company engineering sources from the public web.',
    duration_ms: null,
    attributes: {},
    ts: '2026-12-04T07:30:12.400Z',
  },
  {
    id: 'log_demo_3',
    run_id: DEMO_RUN_ID,
    seq: 3,
    task_id: 'task_research',
    execution_id: 'exec_research',
    tool_invocation_id: 'tool_demo_1',
    trace_id: 'trace_demo',
    component: 'search_web',
    severity: 'info',
    message: 'Search returned 6 results; retained 3 sources.',
    duration_ms: 1840,
    attributes: { result_count: 6, retained: 3 },
    ts: '2026-12-04T07:31:04.100Z',
  },
  {
    id: 'log_demo_4',
    run_id: DEMO_RUN_ID,
    seq: 4,
    task_id: 'task_synthesis',
    execution_id: 'exec_synthesis',
    tool_invocation_id: null,
    trace_id: 'trace_demo',
    component: 'synthesis_agent',
    severity: 'warn',
    message: 'Evidence coverage for chaos engineering is below the preferred threshold.',
    duration_ms: null,
    attributes: { coverage: 0.41 },
    ts: '2026-12-04T07:35:20.000Z',
  },
  {
    id: 'log_demo_5',
    run_id: DEMO_RUN_ID,
    seq: 5,
    task_id: 'task_curriculum',
    execution_id: 'exec_curriculum',
    tool_invocation_id: null,
    trace_id: 'trace_demo',
    component: 'curriculum_agent',
    severity: 'info',
    message: 'Generated 3 study modules and 4 interview questions.',
    duration_ms: 211000,
    attributes: { modules: 3, questions: 4 },
    ts: '2026-12-04T07:41:58.000Z',
  },
  {
    id: 'log_demo_6',
    run_id: DEMO_RUN_ID,
    seq: 6,
    task_id: null,
    execution_id: null,
    tool_invocation_id: null,
    trace_id: 'trace_demo',
    component: 'orchestrator',
    severity: 'info',
    message: 'Workflow completed successfully in 12m 18s.',
    duration_ms: 738000,
    attributes: {},
    ts: '2026-12-04T07:42:18.000Z',
  },
]

const demoRun = {
  id: DEMO_RUN_ID,
  workflow_id: 'workflow_interview_prep',
  workflow_name: 'Interview preparation pipeline',
  workspace_id: DEMO_WORKSPACE_ID,
  user_id: DEMO_USER_ID,
  type: 'hybrid',
  status: 'completed',
  current_phase: 'final_validation',
  plan_revision: 2,
  final_revision_target: 2,
  final_revisions_used: 1,
  progress: {
    total_tasks: 5,
    pending: 0,
    queued: 0,
    running: 0,
    completed: 5,
    failed: 0,
    retrying: 0,
    blocked: 0,
    cancelled: 0,
    skipped: 0,
    percentage: 100,
    estimate: 0,
    phase_index: 5,
    phase_count: 5,
  },
  last_seq: 13,
  started_at: RUN_STARTED_AT,
  completed_at: RUN_COMPLETED_AT,
  duration_ms: 738000,
  created_at: RUN_STARTED_AT,
  updated_at: RUN_COMPLETED_AT,
  error_message: null,
  degraded: false,
  degraded_reasons: [],
}

const demoTaskGraph = {
  nodes: [
    {
      id: 'task_research',
      label: 'Research company',
      type: 'task',
      data: { status: 'completed', assigned_agent: 'research_agent', attempt: 1, task_type: 'research', required: true, added_in_revision: 1, execution_ids: ['exec_research'], group: 'discovery' },
    },
    {
      id: 'task_synthesis',
      label: 'Synthesize evidence',
      type: 'task',
      data: { status: 'completed', assigned_agent: 'synthesis_agent', attempt: 1, task_type: 'synthesis', required: true, added_in_revision: 1, execution_ids: ['exec_synthesis'], group: 'discovery' },
    },
    {
      id: 'task_role',
      label: 'Map role requirements',
      type: 'task',
      data: { status: 'completed', assigned_agent: 'synthesis_agent', attempt: 1, task_type: 'analysis', required: true, added_in_revision: 1, execution_ids: [], group: 'discovery' },
    },
    {
      id: 'task_curriculum',
      label: 'Build study plan',
      type: 'task',
      data: { status: 'completed', assigned_agent: 'curriculum_agent', attempt: 2, task_type: 'curriculum', required: true, added_in_revision: 2, execution_ids: ['exec_curriculum'], group: 'delivery' },
    },
    {
      id: 'task_questions',
      label: 'Generate question bank',
      type: 'task',
      data: { status: 'completed', assigned_agent: 'curriculum_agent', attempt: 1, task_type: 'questions', required: true, added_in_revision: 2, execution_ids: [], group: 'delivery' },
    },
  ],
  edges: [
    { id: 'edge_research_synthesis', source: 'task_research', target: 'task_synthesis', kind: 'dependency' },
    { id: 'edge_research_role', source: 'task_research', target: 'task_role', kind: 'dependency' },
    { id: 'edge_synthesis_curriculum', source: 'task_synthesis', target: 'task_curriculum', kind: 'dependency' },
    { id: 'edge_role_questions', source: 'task_role', target: 'task_questions', kind: 'dependency' },
  ],
}

const demoDelegationGraph = {
  nodes: [
    { id: 'exec_research', label: 'research_agent', type: 'agent', data: { status: 'completed', task_id: 'task_research', agent_id: 'research_agent' } },
    { id: 'exec_synthesis', label: 'synthesis_agent', type: 'agent', data: { status: 'completed', task_id: 'task_synthesis', agent_id: 'synthesis_agent' } },
    { id: 'exec_curriculum', label: 'curriculum_agent', type: 'agent', data: { status: 'completed', task_id: 'task_curriculum', agent_id: 'curriculum_agent' } },
  ],
  edges: [
    {
      id: 'delegation_demo_1',
      source: 'exec_research',
      target: 'exec_synthesis',
      kind: 'delegation',
      data: {
        delegation_id: 'delegation_demo_1',
        objective: 'Synthesize the evidence into a role-fit analysis.',
        status: 'completed',
        created_at: '2026-12-04T07:34:48Z',
        parent_agent_id: 'research_agent',
        child_agent_id: 'synthesis_agent',
      },
    },
  ],
}

const demoEvents = [
  { schema_version: '1', event_id: 'evt_demo_1', run_id: DEMO_RUN_ID, seq: 1, ts: '2026-12-04T07:30:00.120Z', task_id: null, execution_id: null, type: 'workflow.created', payload: { workflow_id: 'workflow_interview_prep', workspace_id: DEMO_WORKSPACE_ID, type: 'hybrid' } },
  { schema_version: '1', event_id: 'evt_demo_2', run_id: DEMO_RUN_ID, seq: 2, ts: '2026-12-04T07:30:01.000Z', task_id: null, execution_id: null, type: 'plan.created', payload: { revision: 1, task_count: 5, tasks: ['task_research', 'task_synthesis', 'task_role', 'task_curriculum', 'task_questions'] } },
  { schema_version: '1', event_id: 'evt_demo_3', run_id: DEMO_RUN_ID, seq: 3, ts: '2026-12-04T07:30:02.000Z', task_id: 'task_research', execution_id: null, type: 'task.added', payload: { task_id: 'task_research', name: 'Research company', assigned_agent: 'research_agent', dependencies: [] } },
  { schema_version: '1', event_id: 'evt_demo_4', run_id: DEMO_RUN_ID, seq: 4, ts: '2026-12-04T07:30:12.300Z', task_id: 'task_research', execution_id: 'exec_research', type: 'task.started', payload: { task_id: 'task_research', execution_id: 'exec_research', agent_id: 'research_agent' } },
  { schema_version: '1', event_id: 'evt_demo_5', run_id: DEMO_RUN_ID, seq: 5, ts: '2026-12-04T07:30:13.000Z', task_id: 'task_research', execution_id: 'exec_research', tool_invocation_id: 'tool_demo_1', type: 'tool.started', payload: { tool_invocation_id: 'tool_demo_1', tool_name: 'search_web', execution_id: 'exec_research' } },
  { schema_version: '1', event_id: 'evt_demo_6', run_id: DEMO_RUN_ID, seq: 6, ts: '2026-12-04T07:31:04.100Z', task_id: 'task_research', execution_id: 'exec_research', tool_invocation_id: 'tool_demo_1', type: 'tool.completed', payload: { tool_invocation_id: 'tool_demo_1', tool_name: 'search_web', duration_ms: 1840, status: 'completed' } },
  { schema_version: '1', event_id: 'evt_demo_7', run_id: DEMO_RUN_ID, seq: 7, ts: '2026-12-04T07:34:40.000Z', task_id: 'task_research', execution_id: 'exec_research', type: 'artifact.created', payload: { artifact_id: 'artifact_demo_research', type: 'research_report', title: 'Northwind Systems — Platform Research Dossier', surreal_record_id: 'artifact:demo_research' } },
  { schema_version: '1', event_id: 'evt_demo_8', run_id: DEMO_RUN_ID, seq: 8, ts: '2026-12-04T07:34:45.000Z', task_id: 'task_research', execution_id: 'exec_research', type: 'agent.completed', payload: { execution_id: 'exec_research', summary: 'Indexed three engineering sources.', tool_calls: 9, tokens_used: 33520 } },
  { schema_version: '1', event_id: 'evt_demo_9', run_id: DEMO_RUN_ID, seq: 9, ts: '2026-12-04T07:34:50.000Z', task_id: 'task_synthesis', execution_id: 'exec_synthesis', type: 'agent.started', payload: { execution_id: 'exec_synthesis', agent_id: 'synthesis_agent', objective: 'Synthesize the evidence into a role-fit analysis.', model: 'openai/gpt-5' } },
  { schema_version: '1', event_id: 'evt_demo_10', run_id: DEMO_RUN_ID, seq: 10, ts: '2026-12-04T07:37:05.000Z', task_id: 'task_synthesis', execution_id: 'exec_synthesis', type: 'artifact.created', payload: { artifact_id: 'artifact_demo_match', type: 'validation_result', title: 'Role-fit validation ledger' } },
  { schema_version: '1', event_id: 'evt_demo_11', run_id: DEMO_RUN_ID, seq: 11, ts: '2026-12-04T07:37:20.000Z', task_id: 'task_curriculum', execution_id: 'exec_curriculum', type: 'task.started', payload: { task_id: 'task_curriculum', execution_id: 'exec_curriculum', agent_id: 'curriculum_agent' } },
  { schema_version: '1', event_id: 'evt_demo_12', run_id: DEMO_RUN_ID, seq: 12, ts: '2026-12-04T07:41:50.000Z', task_id: 'task_curriculum', execution_id: 'exec_curriculum', type: 'artifact.created', payload: { artifact_id: 'artifact_demo_questions', type: 'question_set', title: 'Northwind platform interview question bank' } },
  { schema_version: '1', event_id: 'evt_demo_13', run_id: DEMO_RUN_ID, seq: 13, ts: '2026-12-04T07:42:18.000Z', task_id: null, execution_id: null, type: 'workflow.completed', payload: { duration_ms: 738000, status: 'completed' } },
]

const demoResume = {
  upload_id: 'resume_upload_demo',
  filename: 'avery-demo-platform-engineer.pdf',
  size_bytes: 348210,
  created_at: '2026-11-18T16:22:00Z',
}

const demoApplications = [
  {
    id: 'application_demo_1',
    workspace_id: DEMO_WORKSPACE_ID,
    company_name: 'Northwind Systems',
    role_title: 'Senior Platform Engineer',
    site: 'greenhouse',
    status: 'submitted',
    canonical_url: 'https://boards.greenhouse.io/northwindsystems/jobs/4100229',
    source_url: 'https://boards.greenhouse.io/northwindsystems/jobs/4100229',
    job_description: 'Own multi-region Kubernetes platform reliability, Envoy rollout safety, and incident review.',
    resume_upload_id: 'resume_upload_demo',
    resume_filename: 'avery-demo-platform-engineer.pdf',
    revision: 'rev-3',
    prepared_fields: {
      first_name: 'Avery',
      last_name: 'Demo',
      email: 'demo@mensetsu.dev',
      phone: '+1 555 0142',
      location: 'Berlin, Germany',
      linkedin_url: 'https://www.linkedin.com/in/avery-demo',
      github_url: 'https://github.com/avery-demo',
      portfolio_url: 'https://avery-demo.dev',
    },
    application_method: 'web',
    contact_email: 'platform-hiring@northwind.example',
    confirmation_url: 'https://boards.greenhouse.io/northwindsystems/jobs/4100229/confirmation',
    created_at: '2026-11-29T11:00:00Z',
    updated_at: '2026-12-01T08:45:00Z',
  },
  {
    id: 'application_demo_2',
    workspace_id: 'ws_demo_archive',
    company_name: 'Contoso Cloud',
    role_title: 'Infrastructure Engineer',
    site: 'linkedin',
    status: 'needs_review',
    canonical_url: 'https://www.linkedin.com/jobs/view/3890011223',
    source_url: 'https://www.linkedin.com/jobs/view/3890011223',
    job_description: 'Operate a large-scale observability platform with OpenTelemetry and Prometheus.',
    resume_upload_id: 'resume_upload_demo',
    resume_filename: 'avery-demo-platform-engineer.pdf',
    revision: 'rev-1',
    prepared_fields: {
      first_name: 'Avery',
      last_name: 'Demo',
      email: 'demo@mensetsu.dev',
      phone: '+1 555 0142',
      location: 'Berlin, Germany',
      linkedin_url: 'https://www.linkedin.com/in/avery-demo',
      github_url: 'https://github.com/avery-demo',
      portfolio_url: 'https://avery-demo.dev',
    },
    application_method: 'email',
    contact_email: null,
    confirmation_url: null,
    created_at: '2026-11-30T09:30:00Z',
    updated_at: '2026-11-30T09:30:00Z',
  },
]

const demoCandidateProfile = {
  phone: '+1 555 0142',
  location: 'Berlin, Germany',
  linkedin_url: 'https://www.linkedin.com/in/avery-demo',
  github_url: 'https://github.com/avery-demo',
  portfolio_url: 'https://avery-demo.dev',
  target_role: 'Staff Platform Engineer',
  target_locations: ['Berlin', 'Remote (EU)'],
  required_keywords: ['Kubernetes', 'Go', 'Platform Engineering'],
  excluded_keywords: ['on-call night shifts'],
}

const tokenTotals = {
  input_tokens: 284_400,
  output_tokens: 61_200,
  total_tokens: 345_600,
  request_count: 1_284,
}

const platformTokenTotals = {
  input_tokens: 1_842_000,
  output_tokens: 402_800,
  total_tokens: 2_244_800,
  request_count: 7_412,
}

const demoDailyUsage = (() => {
  const items = []
  const start = Date.UTC(2026, 10, 20)
  for (let index = 0; index < 15; index += 1) {
    const date = new Date(start + index * 86_400_000).toISOString().slice(0, 10)
    const input = 12_000 + index * 900
    const output = 2_400 + index * 180
    items.push({
      date,
      input_tokens: input,
      output_tokens: output,
      total_tokens: input + output,
      request_count: 40 + index * 3,
    })
  }
  return items
})()

const tokenUsageRows = [
  {
    id: 'token_demo_1',
    run_id: DEMO_RUN_ID,
    execution_id: 'exec_research',
    agent_id: 'research_agent',
    model_provider: 'openai',
    model_name: 'gpt-5',
    input_tokens: 18_400,
    output_tokens: 3_200,
    total_tokens: 21_600,
    timestamp: '2026-12-04T07:34:40Z',
    user_id: DEMO_USER_ID,
  },
  {
    id: 'token_demo_2',
    run_id: DEMO_RUN_ID,
    execution_id: 'exec_synthesis',
    agent_id: 'synthesis_agent',
    model_provider: 'openai',
    model_name: 'gpt-5',
    input_tokens: 10_800,
    output_tokens: 2_450,
    total_tokens: 13_250,
    timestamp: '2026-12-04T07:37:05Z',
    user_id: DEMO_USER_ID,
  },
  {
    id: 'token_demo_3',
    run_id: DEMO_RUN_ID,
    execution_id: 'exec_curriculum',
    agent_id: 'curriculum_agent',
    model_provider: 'openai',
    model_name: 'gpt-5-mini',
    input_tokens: 9_600,
    output_tokens: 2_900,
    total_tokens: 12_500,
    timestamp: '2026-12-04T07:41:50Z',
    user_id: DEMO_USER_ID,
  },
]

const demoLogsPage = { items: demoLogs, next_cursor: null }

const demoPipelineLogs = demoLogs.map((log) => ({
  id: log.id,
  workspace_id: DEMO_WORKSPACE_ID,
  execution_id: 'exec_pipeline_demo',
  step: log.component ?? 'orchestrator',
  level: log.severity,
  message: log.message,
  details: log.attributes,
  timestamp: log.ts,
}))

const demoAdminPipelines = {
  pipelines: [
    {
      workspace_id: DEMO_WORKSPACE_ID,
      company_name: demoWorkspace.company_name,
      role_title: demoWorkspace.role_title,
      status: 'ready',
      current_phase: 'final_validation',
      progress_percent: 100,
      created_at: CREATED_AT,
      execution: {
        id: 'exec_pipeline_demo',
        workspace_id: DEMO_WORKSPACE_ID,
        status: 'ready',
        current_step: 'final_validation',
        total_steps: 12,
        completed_steps: 12,
        error_message: null,
        started_at: RUN_STARTED_AT,
        completed_at: RUN_COMPLETED_AT,
      },
    },
  ],
  total_count: 1,
  next_cursor: null,
}

const demoAdminPipelineDetail = {
  workspace_id: DEMO_WORKSPACE_ID,
  workspace: {
    id: DEMO_WORKSPACE_ID,
    user_id: DEMO_USER_ID,
    company_name: demoWorkspace.company_name,
    role_title: demoWorkspace.role_title,
    status: 'ready',
    current_phase: 'ready',
    progress_percent: 100,
    created_at: CREATED_AT,
    updated_at: UPDATED_AT,
    error_message: null,
  },
  execution: {
    id: 'exec_pipeline_demo',
    workspace_id: DEMO_WORKSPACE_ID,
    status: 'ready',
    current_step: 'final_validation',
    total_steps: 12,
    completed_steps: 12,
    error_message: null,
    started_at: RUN_STARTED_AT,
    completed_at: RUN_COMPLETED_AT,
  },
}

const demoAdminSettings = {
  MAX_CONCURRENT_AGENTS: 5,
  MAX_CONCURRENT_AGENTS_PER_RUN: 3,
  LLM_MAX_INFLIGHT: 10,
  ACTIVE_SEARCH_PROVIDER: 'searxng',
  SEARXNG_URL: 'https://search.internal.example',
  TAVILY_API_KEY: '',
  BRAVE_API_KEY: '',
}

const demoAdminProviders = [
  {
    provider_key: 'openai',
    name: 'OpenAI',
    base_url: 'https://api.openai.com/v1',
    is_enabled: true,
    allowed_models: ['gpt-5', 'gpt-5-mini'],
    has_key: true,
    encrypted_api_key: 'demo:redacted',
  },
  {
    provider_key: 'anthropic',
    name: 'Anthropic',
    base_url: 'https://api.anthropic.com',
    is_enabled: false,
    allowed_models: ['claude-sonnet-4'],
    has_key: false,
    encrypted_api_key: null,
  },
]

const demoOAuthProviders = [
  {
    provider_key: 'github',
    name: 'GitHub',
    provider_type: 'github',
    is_enabled: true,
    has_client_secret: true,
    client_id: 'demo-client-id',
    redirect_uri: 'https://app.mensetsu.example/auth/callback',
    scopes: ['read:user', 'user:email'],
    issuer: null,
    authorization_endpoint: null,
    token_endpoint: null,
    userinfo_endpoint: null,
    email_endpoint: null,
    jwks_uri: null,
    subject_claim: null,
    email_claim: null,
    name_claim: null,
    email_verified_claim: null,
    created_at: CREATED_AT,
    updated_at: UPDATED_AT,
  },
]

const demoUserProviders = [
  {
    provider_key: 'openai',
    name: 'OpenAI',
    base_url: 'https://api.openai.com/v1',
    active_key_source: 'system',
    is_user_override: false,
    is_enabled: true,
    allowed_models: ['gpt-5', 'gpt-5-mini'],
  },
  {
    provider_key: 'anthropic',
    name: 'Anthropic',
    base_url: 'https://api.anthropic.com',
    active_key_source: 'none',
    is_user_override: false,
    is_enabled: false,
    allowed_models: ['claude-sonnet-4'],
  },
]

const demoRoutingMatrix = {
  research: {
    primary: { provider_key: 'openai', model: 'gpt-5', temperature: 0.2 },
    fallback: { provider_key: 'anthropic', model: 'claude-sonnet-4', temperature: 0.2 },
  },
  synthesis: {
    primary: { provider_key: 'openai', model: 'gpt-5', temperature: 0.1 },
  },
  curriculum: {
    primary: { provider_key: 'openai', model: 'gpt-5-mini', temperature: 0.4 },
  },
  questions: {
    primary: { provider_key: 'openai', model: 'gpt-5-mini', temperature: 0.3 },
  },
}

const demoCompany = {
  workspace_id: DEMO_WORKSPACE_ID,
  company_name: 'Northwind Systems',
  summary: 'Northwind Systems builds a multi-region logistics platform with strong reliability ownership.',
  overview:
    'Northwind Systems runs a logistics and inventory platform for mid-market retailers across North America and Europe. Platform teams own the Kubernetes control plane, service mesh, and observability stack behind every product surface.',
  business_model:
    'Usage-based SaaS contracts with enterprise reliability commitments. Regional data residency is a commercial requirement, not just a technical one.',
  operational_realities: [
    'Two production regions with independent writable control-plane shards.',
    'Every infrastructure change is canaried by tenant cohort before fleet promotion.',
    'Platform engineers share an on-call rotation with product teams for critical paths.',
  ],
  architecture_notes: [
    'Control-plane shards reconcile asynchronously and are idempotent under replay.',
    'Envoy sidecars receive xDS snapshots from a regional control plane.',
    'Go services emit OpenTelemetry traces into regional collectors.',
  ],
  engineering_culture: [
    'Incidents are reviewed with a blame-free evidence trail.',
    'Design docs require an explicit failure-domain section.',
    'Rollouts are gated on error-budget burn, not release dates.',
  ],
  interview_process_notes: [
    'Loop includes a system-design round on multi-region failover.',
    'There is a 45-minute incident-review exercise using a real anonymized outage.',
    'The hiring manager probes ownership of cross-team reliability decisions.',
  ],
  tech_stack: [
    { category: 'orchestration', name: 'Kubernetes', notes: 'Regional control-plane shards.', verified: true, evidence_ids: ['source_demo_1'] },
    { category: 'service mesh', name: 'Envoy', notes: 'One sidecar per pod with canary-gated xDS.', verified: true, evidence_ids: ['source_demo_2'] },
    { category: 'language', name: 'Go', notes: 'Core platform services and controllers.', verified: true, evidence_ids: ['source_demo_1'] },
    { category: 'observability', name: 'OpenTelemetry', notes: 'Traces and metrics ship to regional collectors.', verified: true, evidence_ids: ['source_demo_2'] },
  ],
  chapters: [
    {
      id: 'chapter_platform',
      title: 'Platform topology',
      summary: 'Regional shards, asynchronous reconciliation, and bounded blast radius.',
      content_markdown:
        '## Platform topology\n\nNorthwind splits the control plane by region. Each shard accepts writes locally and reconciles cross-region state asynchronously. The design intentionally trades read freshness for regional availability.\n\n## Failure domains\n\nA region loss degrades cross-region views but does not stop local scheduling. Fencing tokens prevent split-brain writes during failover.',
      evidence_ids: ['source_demo_1'],
    },
  ],
}

const demoRole = {
  workspace_id: DEMO_WORKSPACE_ID,
  title: 'Senior Platform Engineer',
  seniority: 'senior',
  responsibilities: [
    'Own multi-region Kubernetes control-plane reliability.',
    'Design and review Envoy xDS rollout safety mechanisms.',
    'Lead incident reviews and convert findings into platform work.',
    'Partner with product teams on capacity and failure-domain planning.',
  ],
  requirements: [
    { category: 'Distributed systems', description: 'Design and operate multi-region control planes with explicit failure domains.', is_mandatory: true },
    { category: 'Kubernetes', description: 'Deep knowledge of controllers, reconciliation, and scheduling behavior.', is_mandatory: true },
    { category: 'Service mesh', description: 'Operate Envoy or a comparable data plane at fleet scale.', is_mandatory: true },
    { category: 'Observability', description: 'Instrument services with OpenTelemetry and use error-budget gates.', is_mandatory: false },
    { category: 'Chaos engineering', description: 'Design gated experiments with a bounded blast radius.', is_mandatory: false },
  ],
}

const demoMatch = {
  workspace_id: DEMO_WORKSPACE_ID,
  overall_match_ratio: 0.82,
  strengths: [
    { skill: 'Kubernetes', evidence_quote: 'Owned the upgrade and reconciliation path for 40+ production clusters.', relevance: 'Directly maps to control-plane ownership.' },
    { skill: 'Go services', evidence_quote: 'Built Go controllers that reconciled tenant capacity with idempotent retries.', relevance: 'Matches the platform service language.' },
    { skill: 'Incident response', evidence_quote: 'Led the cache-stampede review and shipped request coalescing in two weeks.', relevance: 'Demonstrates evidence-based incident ownership.' },
  ],
  gaps: [
    { skill: 'Multi-region failover', requirement_quote: 'Design and operate multi-region control planes with explicit failure domains.', importance: 'required', recommended_focus: 'Practice fencing, write-conflict handling, and a rehearsed region-drain runbook.' },
    { skill: 'Chaos engineering', requirement_quote: 'Design gated experiments with a bounded blast radius.', importance: 'preferred', recommended_focus: 'Build one experiment proposal with steady-state indicators and an abort contract.' },
  ],
  risks: [
    'The loop probes asynchronous reconciliation semantics and may expose assumptions about cross-region writes.',
    'Expect a follow-up on how you detect and contain split-brain writes during failover.',
  ],
  wording_improvements: [
    {
      original_text: 'Managed Kubernetes clusters.',
      suggested_revision: 'Owned reconciliation and upgrade safety for 40+ production Kubernetes clusters across two regions.',
      rationale: 'Names scope, scale, and the reliability outcome.',
      original_bullet: 'Managed Kubernetes clusters.',
      improved_bullet: 'Owned reconciliation and upgrade safety for 40+ production Kubernetes clusters across two regions.',
    },
    {
      original_text: 'Worked on service mesh.',
      suggested_revision: 'Operated Envoy xDS rollouts with canary gates and automated abort for 40k sidecars.',
      rationale: 'Converts a vague claim into measurable fleet-scale ownership.',
      original_bullet: 'Worked on service mesh.',
      improved_bullet: 'Operated Envoy xDS rollouts with canary gates and automated abort for 40k sidecars.',
    },
  ],
}

const demoWorkspaceStats = { total: 1, by_status: { ready: 1 } }

const demoPage = (items: unknown[], totalCount = items.length) => ({
  items,
  next_cursor: null,
  total_count: totalCount,
})

export function resolveDemoAuthRequest(method: string, rawPath: string): DemoResponse | null {
  const path = rawPath.replace(/^\/+/, '')

  if (path === 'auth/me' && method === 'GET') {
    return { body: { user: demoUser } }
  }

  if (path === 'auth/oauth/providers' && method === 'GET') {
    return {
      body: [
        { provider_key: 'github', provider_type: 'github', name: 'GitHub' },
        { provider_key: 'google', provider_type: 'google', name: 'Google' },
      ],
    }
  }

  if (path.startsWith('auth/oauth/link/') && method === 'POST') {
    return { body: { authorization_url: 'https://demo.invalid/oauth/authorize' } }
  }

  if (path === 'auth/logout' && method === 'POST') {
    return { body: { success: true } }
  }

  if ((path === 'auth/login' || path === 'auth/register' || path === 'auth/login-2fa') && method === 'POST') {
    return {
      body: {
        user: demoUser,
        access_token: 'demo-access-token',
        refresh_token: 'demo-refresh-token',
        requires_2fa: false,
      },
    }
  }

  if (path === 'auth/2fa/setup' && method === 'POST') {
    return {
      body: {
        secret: 'JBSWY3DPEHPK3PXP',
        otpauth_url: 'otpauth://totp/Mensetsu:demo@mensetsu.dev?secret=JBSWY3DPEHPK3PXP&issuer=Mensetsu',
        qr_code_data_url: 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAFgwJ/lK3Q6wAAAABJRU5ErkJggg==',
      },
    }
  }

  if ((path === 'auth/2fa/verify' || path === 'auth/2fa/disable') && method === 'POST') {
    return { body: { success: true } }
  }

  return null
}

export function resolveDemoBackendRequest(
  method: string,
  rawPath: string,
  query: Record<string, unknown> = {},
  body: unknown = undefined,
): DemoResponse | null {
  const path = rawPath.replace(/^\/+/, '').replace(/^api\/v1\//, '')

  // Event streams must terminate quickly in demo mode so EventSource does not hang.
  if (path === `workflows/runs/${DEMO_RUN_ID}/events` && method === 'GET') {
    return {
      status: 200,
      headers: {
        'content-type': 'text/event-stream; charset=utf-8',
        'cache-control': 'no-cache, no-transform',
        connection: 'keep-alive',
      },
      body: [
        'id: 14',
        'event: workflow.completed',
        `data: ${JSON.stringify({
          schema_version: '1',
          event_id: 'evt_demo_14',
          run_id: DEMO_RUN_ID,
          seq: 14,
          ts: '2026-12-04T07:42:19.000Z',
          task_id: null,
          execution_id: null,
          type: 'workflow.completed',
          payload: { duration_ms: 739000, status: 'completed' },
        })}`,
        '',
        '',
      ].join('\n'),
    }
  }

  if (path === `workspaces/${DEMO_WORKSPACE_ID}/events` && method === 'GET') {
    return {
      status: 200,
      headers: {
        'content-type': 'text/event-stream; charset=utf-8',
        'cache-control': 'no-cache, no-transform',
        connection: 'keep-alive',
      },
      body: [
        'event: progress',
        `data: ${JSON.stringify({
          workspace_id: DEMO_WORKSPACE_ID,
          phase: 'ready',
          progress_percent: 100,
          message: 'Demo workspace ready',
          timestamp: UPDATED_AT,
        })}`,
        '',
        '',
      ].join('\n'),
    }
  }

  if (path === 'setup/status' && method === 'GET') {
    return { body: { is_initialized: true, has_admin: true } }
  }

  if (path === 'setup/initialize' && method === 'POST') {
    return { body: { success: true } }
  }

  if (path === 'metrics/summary' && method === 'GET') {
    return {
      body: {
        token_totals: tokenTotals,
        platform_token_totals: platformTokenTotals,
        service_metrics: { requests_per_second: 3.4, success_rate_percent: 99.2 },
      },
    }
  }

  if (path === 'analytics/tokens/daily' && method === 'GET') {
    return { body: { items: demoDailyUsage, totals: tokenTotals } }
  }

  if (path === 'admin/analytics/tokens/daily' && method === 'GET') {
    return { body: { items: demoDailyUsage, totals: platformTokenTotals } }
  }

  if (path === 'usage/tokens' && method === 'GET') {
    return { body: { items: tokenUsageRows, next_cursor: null, totals: tokenTotals } }
  }

  if (path === 'admin/usage/tokens' && method === 'GET') {
    return { body: { items: tokenUsageRows, next_cursor: null, totals: platformTokenTotals } }
  }

  if (path === 'auth/oauth/accounts' && method === 'GET') {
    return {
      body: [
        {
          id: 'oauth_identity_demo',
          provider_key: 'github',
          subject: 'demo-github-subject',
          display_name: 'Avery Chen',
          email: 'demo@mensetsu.dev',
          email_verified: true,
          linked_at: '2026-02-03T10:15:00Z',
          last_login_at: '2026-12-03T18:40:00Z',
        },
      ],
    }
  }

  if (path.startsWith('auth/oauth/accounts/') && method === 'DELETE') {
    return { status: 204, body: null }
  }

  if (path === 'settings/profile' && method === 'GET') {
    return {
      body: {
        id: DEMO_USER_ID,
        email: demoUser.email,
        name: demoUser.name,
        role: demoUser.role,
      },
    }
  }

  if (path === 'candidate-profile' && method === 'GET') {
    return { body: demoCandidateProfile }
  }

  if (path === 'candidate-profile' && (method === 'PUT' || method === 'PATCH' || method === 'POST')) {
    const patch = body && typeof body === 'object' ? body as Record<string, unknown> : {}
    return { body: { ...demoCandidateProfile, ...patch } }
  }

  if (path === 'settings/llm/providers' && method === 'GET') {
    return { body: demoUserProviders }
  }

  if (path.startsWith('settings/llm/providers/') && method === 'PUT') {
    return { body: {} }
  }

  if (path.startsWith('settings/llm/providers/') && method === 'DELETE') {
    return { status: 204, body: null }
  }

  if (path === 'settings/llm/routing' && method === 'GET') {
    return { body: demoRoutingMatrix }
  }

  if (path === 'settings/llm/routing' && method === 'PUT') {
    return { body: demoRoutingMatrix }
  }

  if (path === 'admin/settings' && method === 'GET') {
    return { body: demoAdminSettings }
  }

  if (path === 'admin/settings' && (method === 'PUT' || method === 'PATCH')) {
    const patch = body && typeof body === 'object' ? body as Record<string, unknown> : {}
    return { body: { ...demoAdminSettings, ...patch } }
  }

  if (path === 'admin/providers' && method === 'GET') {
    return { body: demoAdminProviders }
  }

  if (path === 'admin/providers' && method === 'POST') {
    return { body: demoAdminProviders[0] }
  }

  if (path.startsWith('admin/providers/')) {
    if (method === 'DELETE') return { status: 204, body: null }
    return { body: demoAdminProviders[0] }
  }

  if (path === 'admin/oauth/providers' && method === 'GET') {
    return { body: demoOAuthProviders }
  }

  if (path.startsWith('admin/oauth/providers/')) {
    if (method === 'DELETE') return { status: 204, body: null }
    return { body: demoOAuthProviders[0] }
  }

  if (path === 'admin/pipelines' && method === 'GET') {
    return { body: demoAdminPipelines }
  }

  if (path.startsWith('admin/pipelines/')) {
    const pipelineMatch = path.match(/^admin\/pipelines\/([^/]+)(?:\/(.*))?$/)
    if (!pipelineMatch || decodeURIComponent(pipelineMatch[1] ?? '').replace(/^workspace:/, '').replace(/`/g, '') !== DEMO_WORKSPACE_ID) return null
    const subPath = pipelineMatch[2] ?? ''
    if (subPath === 'logs') {
      return { body: { workspace_id: DEMO_WORKSPACE_ID, logs: demoPipelineLogs, total_count: demoPipelineLogs.length, next_cursor: null } }
    }
    if (!subPath) return { body: demoAdminPipelineDetail }
    return null
  }

  if (path === 'resume-uploads' && method === 'GET') {
    return { body: demoPage([demoResume], 1) }
  }

  if (path === 'resume-uploads' && method === 'POST') {
    return {
      body: {
        upload_id: 'resume_upload_demo',
        upload_url: 'https://demo.invalid/uploads/resume_upload_demo.pdf',
        expires_at: '2026-12-04T10:00:00Z',
      },
    }
  }

  if (path.match(/^resume-uploads\/[^/]+$/) && method === 'DELETE') {
    return { status: 204, body: null }
  }

  if (path.match(/^resume-uploads\/[^/]+\/complete$/) && method === 'POST') {
    return { body: { upload_id: 'resume_upload_demo', status: 'completed' } }
  }

  if (path === 'applications' && method === 'GET') {
    return { body: demoPage(demoApplications, demoApplications.length) }
  }

  if (path.match(/^applications\/[^/]+$/) && method === 'GET') {
    const id = decodeURIComponent(path.split('/')[1] ?? '')
    const application = demoApplications.find((item) => item.id === id)
    return application ? { body: application } : null
  }

  if (path.match(/^applications\/[^/]+\/reconcile$/) && method === 'POST') {
    const id = decodeURIComponent(path.split('/')[1] ?? '')
    const application = demoApplications.find((item) => item.id === id)
    if (!application) return null
    return { body: { ...application, status: 'submitted', updated_at: UPDATED_AT } }
  }

  if (path === 'workspaces/stats' && method === 'GET') {
    return { body: demoWorkspaceStats }
  }

  if (path === 'workspaces' && method === 'GET') {
    return { body: demoPage([demoWorkspace], 1) }
  }

  if (path === 'workspaces' && method === 'POST') {
    return { body: demoWorkspace, status: 201 }
  }

  const workspaceMatch = path.match(/^workspaces\/([^/]+)(?:\/(.*))?$/)
  if (workspaceMatch) {
    if (decodeURIComponent(workspaceMatch[1] ?? '').replace(/^workspace:/, '').replace(/`/g, '') !== DEMO_WORKSPACE_ID) return null
    const subPath = workspaceMatch[2] ?? ''

    if (!subPath && method === 'GET') return { body: demoWorkspace }

    if (subPath === 'objective' && (method === 'PATCH' || method === 'PUT')) {
      return { body: { workspace_id: DEMO_WORKSPACE_ID, current_objective: demoWorkspace.current_objective, status: demoWorkspace.status } }
    }

    if (subPath === 'role' && method === 'GET') return { body: demoRole }
    if (subPath === 'match' && method === 'GET') return { body: demoMatch }
    if (subPath === 'company' && method === 'GET') return { body: demoCompany }

    if (subPath === 'sources' && method === 'GET') return { body: demoPage(demoSources, demoSources.length) }

    if (subPath.match(/^sources\/[^/]+$/) && method === 'GET') {
      const sourceId = decodeURIComponent(subPath.split('/')[1] ?? '')
      const source = demoSources.find((item) => item.id === sourceId)
      return source ? { body: source } : null
    }

    if (subPath === 'claims' && method === 'GET') return { body: demoPage(demoClaims, demoClaims.length) }

    if (subPath === 'knowledge' && method === 'GET') return { body: demoKnowledge }

    if (subPath === 'learning' && method === 'GET') return { body: demoPage(demoLearningUnits, demoLearningUnits.length) }
    if (subPath === 'learning/stats' && method === 'GET') return { body: { completed: 1, total: demoLearningUnits.length } }

    if (subPath.match(/^learning\/[^/]+$/) && method === 'GET') {
      const lessonId = decodeURIComponent(subPath.split('/')[1] ?? '').replace(/^learning_unit:/, '')
      const unit = demoLearningUnits.find((item) => item.id === lessonId)
      return unit ? { body: unit } : null
    }

    if (subPath.match(/^learning\/[^/]+\/toggle$/) && (method === 'PUT' || method === 'POST')) {
      const lessonId = decodeURIComponent(subPath.split('/')[1] ?? '').replace(/^learning_unit:/, '')
      const unit = demoLearningUnits.find((item) => item.id === lessonId)
      if (!unit) return null
      return { body: { lesson_id: unit.id, is_completed: !(unit.completed || unit.is_completed) } }
    }

    if (subPath === 'questions' && method === 'GET') return { body: demoPage(demoQuestions, demoQuestions.length) }
    if (subPath === 'questions/stats' && method === 'GET') {
      return {
        body: {
          total: demoQuestions.length,
          by_category: { system_design: 1, target_stack: 1, resume_deep_dive: 1, behavioral: 1 },
          by_difficulty: { easy: 1, medium: 2, hard: 1 },
        },
      }
    }

    if (subPath.match(/^questions\/[^/]+$/) && method === 'GET') {
      const questionId = decodeURIComponent(subPath.split('/')[1] ?? '')
      const question = demoQuestions.find((item) => item.id === questionId)
      return question ? { body: question } : null
    }

    if (subPath === 'qa' && method === 'POST') {
      const question = body && typeof body === 'object' && typeof (body as Record<string, unknown>).query === 'string'
        ? String((body as Record<string, unknown>).query)
        : 'What is the control-plane topology?'
      return {
        body: {
          query: question,
          answer:
            'Northwind runs one writable control-plane shard per region. Cross-region state reconciles asynchronously, and fencing tokens prevent split-brain writes during failover.',
          cited_sources: [demoSources[0], demoSources[1]],
          cited_claims: demoClaims.slice(0, 2),
          has_sufficient_evidence: true,
        },
      }
    }

    if (subPath === 'import-jd' && method === 'POST') {
      return { body: { status: 'processing' } }
    }

    return null
  }

  if (path === 'workflows/runs' && method === 'GET') {
    const workspaceFilter = typeof query.workspace_id === 'string' ? query.workspace_id : ''
    const items = workspaceFilter && workspaceFilter !== DEMO_WORKSPACE_ID ? [] : [demoRun]
    return { body: { items, next_cursor: null } }
  }

  if (path === 'workflows/runs' && method === 'POST') {
    return { body: demoRun, status: 201 }
  }

  const runMatch = path.match(/^workflows\/runs\/([^/]+)(?:\/(.*))?$/)
  if (runMatch) {
    if (decodeURIComponent(runMatch[1] ?? '').replace(/`/g, '') !== DEMO_RUN_ID) return null
    const subPath = runMatch[2] ?? ''

    if (!subPath && method === 'GET') return { body: demoRun }
    if (subPath === 'graph' && method === 'GET') return { body: demoTaskGraph }
    if (subPath === 'delegations/graph' && method === 'GET') return { body: demoDelegationGraph }
    if (subPath === 'logs' && method === 'GET') return { body: demoLogsPage }
    if (subPath === 'events/history' && method === 'GET') {
      return { body: { events: demoEvents, next_after_seq: null, last_seq: 13 } }
    }
    if (subPath === 'agents' && method === 'GET') return { body: { items: demoAgents, next_cursor: null } }
    if (subPath === 'delegations' && method === 'GET') return { body: { items: demoDelegations, next_cursor: null } }
    if (subPath === 'artifacts' && method === 'GET') return { body: { items: demoArtifacts, next_cursor: null } }
    if (subPath === 'cancel' && method === 'POST') {
      return { body: { ...demoRun, status: 'cancelled', completed_at: UPDATED_AT } }
    }

    const agentMatch = subPath.match(/^agents\/([^/]+)(?:\/(.*))?$/)
    if (agentMatch) {
      const executionId = decodeURIComponent(agentMatch[1] ?? '')
      const toolPath = agentMatch[2] ?? ''
      if (toolPath === 'tools' && method === 'GET') {
        return {
          body: {
            items: demoTools.filter((tool) => tool.execution_id === executionId),
            next_cursor: null,
          },
        }
      }
      if (!toolPath && method === 'GET') {
        const agent = demoAgents.find((item) => item.id === executionId)
        return agent ? { body: agent } : null
      }
      return null
    }

    const toolOutputMatch = subPath.match(/^tools\/([^/]+)\/output$/)
    if (toolOutputMatch && method === 'GET') {
      const toolInvocationId = decodeURIComponent(toolOutputMatch[1] ?? '')
      const tool = demoTools.find((item) => item.id === toolInvocationId)
      if (!tool) return null
      return {
        body: {
          tool_invocation_id: toolInvocationId,
          offset: 0,
          limit: 2000,
          total_bytes: tool.output_summary.length,
          has_more: false,
          content: tool.output_summary,
        },
      }
    }

    return null
  }

  return null
}
