const API_BASE = (import.meta.env.VITE_API_BASE || '').replace(/\/$/, '')
const TOKEN_KEY = 'dgagent.access_token'

function getAuthToken(): string {
  return localStorage.getItem(TOKEN_KEY) || ''
}

function setAuthToken(token: string) {
  localStorage.setItem(TOKEN_KEY, token)
}

function clearAuthToken() {
  localStorage.removeItem(TOKEN_KEY)
}

function authHeaders(): Record<string, string> {
  const token = getAuthToken()
  return token ? { Authorization: `Bearer ${token}` } : {}
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', ...authHeaders(), ...(init?.headers || {}) },
  })
  if (!response.ok) {
    const body = await response.text()
    if (response.status === 401) clearAuthToken()
    throw new Error(body || `HTTP ${response.status}`)
  }
  return response.json() as Promise<T>
}

export const api = {
  getAuthToken,
  clearAuthToken,
  async logout() {
    try {
      await fetch(`${API_BASE}/api/v1/auth/logout`, { method: 'POST', credentials: 'include' })
    } finally {
      clearAuthToken()
    }
  },
  async login(username: string, password: string) {
    const result = await request<{ access_token: string; expires_in: number; username: string }>('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    })
    setAuthToken(result.access_token)
    return result
  },
  me() {
    return request<{ username: string }>('/api/v1/auth/me')
  },
  analyze(question: string, targetUser: string) {
    return request<{ run_id: string; status: string; stream_url: string; result_url: string }>('/api/v1/questions/analyze', {
      method: 'POST',
      body: JSON.stringify({ question, target_user: targetUser, mode: 'service_discovery' }),
    })
  },
  consultOrganization(question: string) {
    return request<OrganizationConsultationResult>('/api/v1/consultations/organization', {
      method: 'POST',
      body: JSON.stringify({ question }),
    })
  },
  consultProcess(question: string) {
    return request<ProcessConsultationResult>('/api/v1/consultations/process', {
      method: 'POST',
      body: JSON.stringify({ question }),
    })
  },
  searchSwimlanes(query: string, limit = 6) {
    return request<SwimlaneSearchResult>(`/api/v1/swimlanes?query=${encodeURIComponent(query)}&limit=${limit}`)
  },
  getSwimlane(diagramId: string) {
    return request<SwimlaneDetail>(`/api/v1/swimlanes/${encodeURIComponent(diagramId)}`)
  },
  getRun(runId: string) {
    return request<{ run_id: string; status: string; scenario_type: string; result: AgentResult; error_message: string }>(`/api/v1/runs/${runId}`)
  },
  reviewMapping(mappingId: string, decision: 'approved' | 'rejected', comment = '') {
    return request(`/api/v1/mappings/${mappingId}/review`, {
      method: 'POST',
      headers: { 'X-User-Role': 'reviewer' },
      body: JSON.stringify({ decision, comment, reviewer: '演示审核人员' }),
    })
  },
  createImport(file?: File, execute = false) {
    const body = file ? new FormData() : undefined
    if (file) body?.append('file', file)
    return fetch(`${API_BASE}/api/v1/imports?execute=${execute}`, {
      method: 'POST',
      credentials: 'include',
      headers: { ...authHeaders(), 'X-User-Role': 'admin' },
      body,
    }).then(async (response) => {
      if (response.status === 401) clearAuthToken()
      if (!response.ok) throw new Error(await response.text())
      return response.json()
    })
  },
  getImport(jobId: string) {
    return request(`/api/v1/imports/${jobId}`)
  },
  exportUrl(cardId: string, format: 'markdown' | 'json') {
    return `${API_BASE}/api/v1/service-cards/${cardId}/export?format=${format}`
  },
  eventUrl(runId: string) {
    return `${API_BASE}/api/v1/runs/${runId}/events`
  },
}

export interface AgentStep {
  sequence: number
  step: string
  status: string
  message: string
  payload: Record<string, unknown>
}

export interface GraphNode {
  id: string
  type: string
  label: string
  evidence_id?: string
  properties?: Record<string, unknown>
}

export interface GraphEdge {
  id: string
  source: string
  target: string
  relation: string
  confidence_level: 'A' | 'B' | 'C'
  basis: string
  evidence_ids: string[]
  human_confirmation_status: string
  line_style: 'solid' | 'dashed'
}

export interface AgentResult {
  question_interpretation?: Record<string, unknown>
  scenario?: Record<string, string>
  matched_concepts?: Array<Record<string, string>>
  matched_matters?: Array<Record<string, unknown>>
  service_card?: Record<string, any> | null
  evidence_chain?: { nodes: GraphNode[]; edges: GraphEdge[] }
  resources?: Array<Record<string, any>>
  join_anchors?: Array<Record<string, any>>
  business_confirmations?: string[]
  source_evidence?: Array<Record<string, any>>
  capability_boundary?: string[]
  data_provenance?: Record<string, any>
  model_mode?: string
  validation?: { passed: boolean; errors: string[] }
}

export interface OrganizationConsultationResult {
  mode: 'organization_consultation'
  question: string
  answer: string
  organizations: Array<{
    org_id: string
    org_name: string
    parent_org: string
    responsibility_clauses: string[]
    matter_total: number
    matched_matter_count: number
    evidence_id: string
  }>
  matched_matters: Array<{
    matter_id: string
    matter_name: string
    function_type: string
    digitalized: string
    related_system_names: string
    review_status: string
    review_issue: string
    evidence_id: string
  }>
  collaboration_note: string
  source_evidence: Array<{
    evidence_id: string
    chunk_text: string
    page_or_sheet: string
    row_number: number | string
    source_name: string
    source_path: string
  }>
  limitations: string[]
  data_version: { uses_latest_workbook: boolean; source?: { source_name?: string; source_path?: string } }
}

export interface ProcessConsultationResult {
  mode: 'process_consultation'
  question: string
  answer: string
  processes: Array<{
    process_id: string
    process_name: string
    matter_name: string
    owner_org: string
    parent_org: string
    digitalized: string
    review_status: string
    review_issue: string
    summary: string
    materials: string[]
    rules: string[]
    nodes: Array<{
      node_id: string
      node_order: number | string
      node_name: string
      actor_role: string
      actor_org: string
      input_materials: string
      output_result: string
      rule_or_basis: string
      evidence_id: string
    }>
    evidence_id: string
  }>
  source_evidence: OrganizationConsultationResult['source_evidence']
  limitations: string[]
  data_version: OrganizationConsultationResult['data_version']
}

export interface SwimlaneSummary {
  diagram_id: string
  title: string
  page_name: string
  source_file: string
  owner_org: string
  owner_parent_org: string
  matter_id: string
  matter_name: string
  mapping_confidence: 'exact' | 'candidate' | 'unmapped'
  lane_count: number
  node_count: number
  edge_count: number
  canvas_width: number
  canvas_height: number
  evidence_id: string
  score: number
  retrieval_confidence: '高' | '较高' | '候选'
  retrieval_reason: string
}

export interface SwimlaneSearchResult {
  query: string
  total: number
  catalog_total: number
  items: SwimlaneSummary[]
  data_version: { source_mode: string; uses_latest_workbook: boolean; diagram_files: number; aggregate_file_excluded: boolean }
  message: string
}

export interface SwimlaneDetail {
  diagram: SwimlaneSummary
  lanes: Array<{ lane_id: string; lane_name: string; x: number; y: number; width: number; height: number; body_y?: number; body_height?: number }>
  nodes: Array<{ node_id: string; node_type: 'activity' | 'gateway' | 'event' | 'document'; label: string; lane_id: string; x: number; y: number; width: number; height: number; style: string }>
  edges: Array<{ edge_id: string; source_node_id: string; target_node_id: string; label: string; style: string }>
  source_evidence: OrganizationConsultationResult['source_evidence']
  data_version: SwimlaneSearchResult['data_version']
}
