export type Role = 'admin' | 'manager' | 'employee'
export type Lang = 'ro' | 'en' | 'ru'
export type LeaveType = 'annual' | 'sick' | 'unpaid' | 'family' | 'parental' | 'absence'
export type Executor = 'auto' | 'ai' | 'human'

export interface DepartmentRef {
  id: number
  code: string
  name_ro: string
  name_en: string
  name_ru: string
}

export interface EmployeeBrief {
  id: number
  name: string
  first_name: string
  last_name: string
  position: string
  email: string
  status: 'onboarding' | 'active' | 'offboarding' | 'archived'
  avatar_hue: number
  department_id: number
  department: DepartmentRef
  manager_id: number | null
  manager_name: string | null
  hire_date: string
  end_date: string | null
  work_mode: 'office' | 'hybrid' | 'remote'
  leave_available?: number | null
  can_view?: boolean
}

export interface Balance {
  year: number
  entitlement: number
  carried_over: number
  total: number
  used: number
  pending: number
  available: number
  after?: number
}

export interface ProgressInfo {
  total: number
  done: number
  percent: number
  by_executor: Record<Executor, number>
  overdue: number
}

export interface ProcessSummary {
  id: number
  kind: 'onboarding' | 'offboarding'
  status: 'pending_approval' | 'in_progress' | 'awaiting_confirmation' | 'completed' | 'cancelled'
  key_date: string
  reason: string | null
  employee: EmployeeBrief
  created_at: string
  approved_at: string | null
  completed_at: string | null
  progress: ProgressInfo
  ai_mode: 'live' | 'demo' | null
}

export interface TaskItem {
  id: number
  phase: string
  title_ro: string
  title_en: string
  title_ru: string
  detail: string | null
  executor: Executor
  assignee_type: string
  assignee: { id: number; name: string } | null
  status: 'todo' | 'done'
  due_date: string | null
  completed_at: string | null
  completed_by: string | null
  link_type: string | null
  can_complete: boolean
  overdue: boolean
  process_id?: number
  process_kind?: string
  process_employee?: string
}

export interface DocumentItem {
  signature?: { status: string; external_id: string | null; updated_at: string; job_id: number }
  id: number
  kind: 'required' | 'draft'
  code: string
  title_ro: string
  title_en: string
  title_ru: string
  status: 'pending' | 'received' | 'draft' | 'approved'
  content: string | null
  generated_by: 'template' | 'ai_live' | 'ai_demo' | null
  updated_at: string
}

export interface ProcessFull extends ProcessSummary {
  notes: string | null
  ai_plan: string | null
  welcome_email: string | null
  exit_questions: string[]
  unused_leave_days: number | null
  buddy: EmployeeBrief | null
  handover_to: EmployeeBrief | null
  personal_email: string | null
  can_manage: boolean
  can_edit_documents: boolean
  tasks: TaskItem[]
  documents: DocumentItem[]
}

export interface Check {
  code: string
  level: 'ok' | 'warn' | 'block' | 'info'
  params: Record<string, number | string>
}

export interface Overlap {
  request_id: number
  employee_id: number
  name: string
  position: string
  status: string
  leave_type: string
  start: string
  end: string
  overlap_working_days: number
}

export interface LeaveAnalysis {
  employee: { id: number; name: string; position: string; department_ro: string; department_en: string; department_ru: string }
  leave_type: LeaveType
  start: string
  end: string
  working_days: number
  calendar_days: number
  holidays: { date: string; name_ro: string; name_en: string; name_ru: string }[]
  balance: Balance
  overlaps: Overlap[]
  coverage: {
    team_size: number
    min_coverage: number
    required_present: number
    lowest: { date: string; present: number; size: number; ratio: number } | null
    shortage_days: { date: string; present: number; required: number; absent: string[] }[]
  }
  manager_absent: string | null
  checks: Check[]
  recommendation: 'approve' | 'review' | 'reject'
}

export interface LeaveRequest {
  id: number
  employee: EmployeeBrief
  leave_type: LeaveType
  start_date: string
  end_date: string
  working_days: number
  comment: string | null
  status: 'pending' | 'approved' | 'rejected' | 'cancelled'
  created_at: string
  decided_at: string | null
  decision_comment: string | null
  decided_by: string | null
  analysis?: LeaveAnalysis | null
  ai_explanation?: string | null
  ai_mode?: 'live' | 'demo' | null
  can_decide?: boolean
}

export interface AuditEntry {
  id: number
  created_at: string
  actor_name: string
  actor_role: string
  action: string
  entity_type: string | null
  entity_id: number | null
  details: Record<string, unknown>
}

export interface Insight {
  severity: 'high' | 'medium' | 'low'
  text_ro: string
  text_en: string
  text_ru: string
  link: string | null
  kind: string
}

export interface Meta {
  today: string
  ai: { mode: 'live' | 'demo'; setting: string; model: string | null }
  demo_mode: boolean
  departments: (DepartmentRef & { min_coverage: number })[]
  people: { id: number; name: string; position: string; department_id: number; status: string }[]
}

export interface SessionUser {
  id: number
  email: string
  role: Role
  employee: EmployeeBrief | null
}
