/**
 * 双端（教师 / 学生）与 NetQA 本体治理统一 API 客户端
 * 严格遵循 graduation-design/19-FRONTEND-API-CONTRACT.md
 */

import api from './api'
import { withBase } from './base'
import type { UserRole } from '../types/models'

// ── 常量枚举 ───────────────────────────────────────────────────────────────

export const CONCEPT_TYPES = [
  'CONCEPT',
  'ALGORITHM',
  'HARDWARE',
  'DATASTRUCTURE',
  'STATE',
] as const
export type ConceptType = (typeof CONCEPT_TYPES)[number]

export const RELATION_TYPES = [
  'PrerequisiteOf',
  'ContrastsWith',
  'PartOf',
  'ImplementedBy',
  'SolvesProblem',
] as const
export type RelationType = (typeof RELATION_TYPES)[number]

export const ACTION_TYPES = [
  'ReviewRelationAction',
  'CurateConceptAction',
  'ProposeAndApproveTBoxAction',
  'PublishOntologyAction',
  'IngestCorpusAction',
  'AskAndLogQAAction',
  'SubmitQuizAndTrackAction',
] as const
export type ActionType = (typeof ACTION_TYPES)[number]

export const AXIOM_WHITELIST = [
  'SymmetricProperty',
  'AsymmetricProperty',
  'TransitiveProperty',
  'IrreflexiveProperty',
  'ReflexiveProperty',
  'FunctionalProperty',
  'InverseFunctionalProperty',
] as const

export const ONTOLOGY_ENGINES = ['standard', 'netqa_v2_ed8'] as const
export type OntologyEngine = (typeof ONTOLOGY_ENGINES)[number]

export const SOURCE_TYPE_LABELS: Record<string, string> = {
  textbook: '第 8 版教材',
  syllabus: '教学大纲',
  slides: '课程课件',
  exam: '习题与真题',
  online: '在线资源',
}

export const INGEST_SOURCE_TYPES = [
  { value: 'syllabus', label: '教学大纲' },
  { value: 'textbook', label: '教材核心章' },
  { value: 'online', label: '在线资源' },
  { value: 'slides', label: '课件' },
] as const
export type IngestSourceType = (typeof INGEST_SOURCE_TYPES)[number]['value']

export interface IngestMetaResp {
  ok: true
  source_types: IngestSourceType[]
  extensions: string[]
  profiles?: string[]
  note?: string
}

export interface IngestResultResp {
  ok: true
  filename: string
  source_type: string
  corpus_version: string
  documents: number
  units: number
  chunks: number
  document_ids: string[]
  char_count: number
  profile?: string | null
  page_offset?: number
  qa_isolation?: boolean
}

// ── 契约类型定义 ───────────────────────────────────────────────────────────

export interface TeacherStudentRow {
  id: string
  username: string
  email: string
  role: UserRole
  student_no: string | null
  class_name: string | null
  is_active: boolean
  created_at: string | null
  quiz_total: number
  quiz_wrong: number
  qa_count: number
}

export interface StudentProfileResp {
  ok: true
  student: {
    id: string
    username: string
    email: string
    student_no: string | null
    class_name: string | null
    is_active: boolean
  }
  stats: {
    quiz_total: number
    quiz_wrong: number
    accuracy: number
    qa_count: number
  }
  recent_question_concepts: { id: string; name: string; section_path: string | null }[]
  recent_questions: { query: string; mode: string; created_at: string | null }[]
}

export interface QuestionConceptsResp {
  ok: true
  class_name: string | null
  days: number
  total_questions: number
  by_concept: {
    concept_id: string
    name: string
    section_path: string | null
    chapter: string
    count: number
  }[]
  by_chapter: { chapter: string; count: number }[]
}

export interface WrongRankResp {
  ok: true
  class_name: string | null
  days: number
  items: {
    quiz_id: string
    question: string
    question_type: string
    concept_ids: string[]
    wrong_count: number
  }[]
}

export interface WeakAlertsResp {
  ok: true
  class_name: string | null
  days: number
  items: {
    concept_id: string
    name: string
    section_path: string | null
    chapter: string
    error_rate: number
    wrong_count: number
    total_count: number
    ask_count: number
    alert_score: number
  }[]
}

export interface TboxExt {
  id: string
  kind: 'class' | 'relation'
  code_name: string
  display_name: string
  parent_class: string | null
  domain_class: string | null
  range_class: string | null
  axioms: { axioms?: string[] }
  reason: string | null
  status: 'pending' | 'approved' | 'rejected'
  proposed_by: string | null
  reviewed_by: string | null
  reviewed_at: string | null
  created_at: string | null
}

export interface TboxListResp {
  ok: true
  count: number
  items: TboxExt[]
  core_classes: string[]
  core_relations: string[]
  top_class: string
}

export interface TboxProposeReq {
  kind: 'class' | 'relation'
  code_name: string
  display_name: string
  reason?: string
  parent_class?: string
  domain_class?: string
  range_class?: string
  axioms?: string[]
  auto_approve?: boolean
}

export interface ConceptCurateReq {
  concept_type?: ConceptType
  aliases?: string[]
  status?: 'active' | 'pending' | 'rejected'
}

export interface ActionLogRow {
  id: string
  actor_id: string | null
  actor_role: UserRole | null
  action_type: string
  target_type: string | null
  target_id: string | null
  payload: Record<string, unknown>
  validation_passed: boolean
  error_msg: string | null
  created_at: string | null
}

export interface QuizStatsResp {
  ok: true
  class_name: string | null
  total_quizzes: number
  items: {
    quiz_id: string
    assigned_class: string | null
    submissions: number
    correct: number
    accuracy: number
  }[]
}

export interface CourseOntologyEngineResp {
  ok: true
  course_id: string
  name: string
  owner_id: string
  ontology_engine: OntologyEngine
  is_public_course: boolean
}

export interface StudentAssignmentItem {
  quiz_id: string
  question: string
  question_type: string
  options: string | null
  concept_ids: string[]
  done: boolean
  created_at: string | null
}

export interface AssignmentResp {
  ok: true
  class_name: string | null
  items: StudentAssignmentItem[]
  note?: string
}

export interface StudentQuizSubmitResp {
  quiz_id: string
  user_answer: string
  correct_answer: string
  is_correct: boolean
  explanation: string | null
}

export interface QaArchiveResp {
  ok: true
  total: number
  by_chapter: {
    chapter: string
    count: number
    questions: { query: string; created_at: string | null }[]
  }[]
}

export interface PublicCourseItem {
  id: string
  name: string
  description: string | null
  color: string | null
  ontology_engine: OntologyEngine
  is_public_course: true
  owner_id: string
}

export interface NetQASourceCard {
  id: string
  title: string
  content: string
  unit_type?: string | null
  unit_ordinal?: number | null
  section_path?: string | null
  locator?: Record<string, unknown> | null
  token_count?: number
  concept_id?: string | null
}

export interface NetQAAskRequest {
  query: string
  mode?: 'dense' | 'hybrid' | 'graph' | 'contrast' | 'scaffold' | 'full'
  top_k?: number
  max_context_tokens?: number
  source_type?: 'slides' | 'exam' | 'textbook' | 'syllabus' | 'online' | null
  corpus_version?: string | null
  concept_index_source?: 'file' | 'db'
  include_weak_scaffold?: boolean
  llm_only?: boolean
  stream?: boolean
  course_space_id?: string | null
}

export interface NetQAAskMeta {
  query: string
  mode: string
  query_concepts: string[]
  scaffold_concepts: string[]
  graph_concepts: string[]
  concept_names: Record<string, string>
  contrast_pairs: unknown[]
  has_scaffold: boolean
  has_contrast: boolean
  tokens: number
  sources: NetQASourceCard[]
  llm_config_source?: 'user' | 'teacher' | 'system' | 'none'
}

export interface NetQAPendingRelation {
  id: string
  source_id: string
  source_name?: string
  target_id: string
  target_name?: string
  relation_type: string
  strength: string
  status: string
  confidence: number
  signal: string
  llm_verdict?: string | null
  llm_reason?: string | null
  evidence_quote?: string | null
  evidence_chunk_ids?: string[]
  evidence_previews?: { id: string; content: string; section_path?: string | null }[]
}

export interface NetQADocumentItem {
  id: string
  filename: string
  source_type: string
  corpus_version: string
  page_count?: number
  char_count?: number
  chunk_count?: number
  status?: string
  created_at?: string | null
  is_v1_baseline?: boolean
}

// ── 教师端 API ─────────────────────────────────────────────────────────────

export async function listTeacherStudents(params?: {
  class_name?: string
  search?: string
  limit?: number
  offset?: number
}): Promise<{ ok: true; count: number; items: TeacherStudentRow[] }> {
  const { data } = await api.get('/teacher/students', { params })
  return data
}

export async function updateTeacherStudent(
  studentId: string,
  payload: { is_active?: boolean; class_name?: string }
): Promise<{ ok: true; id: string; is_active: boolean; class_name: string | null }> {
  const { data } = await api.patch(`/teacher/students/${studentId}`, payload)
  return data
}

export async function getTeacherStudentProfile(studentId: string): Promise<StudentProfileResp> {
  const { data } = await api.get(`/teacher/students/${studentId}/profile`)
  return data
}

export async function getTeacherQuestionConcepts(params?: {
  class_name?: string
  days?: number
}): Promise<QuestionConceptsResp> {
  const { data } = await api.get('/teacher/analytics/question-concepts', { params })
  return data
}

export async function getTeacherWrongQuestions(params?: {
  class_name?: string
  days?: number
}): Promise<WrongRankResp> {
  const { data } = await api.get('/teacher/analytics/wrong-questions', { params })
  return data
}

export async function getTeacherWeakAlerts(params?: {
  class_name?: string
  days?: number
}): Promise<WeakAlertsResp> {
  const { data } = await api.get('/teacher/analytics/weak-alerts', { params })
  return data
}

export async function listTboxExtensions(params?: {
  status?: string
  kind?: string
}): Promise<TboxListResp> {
  const { data } = await api.get('/teacher/tbox-extensions', { params })
  return data
}

export async function proposeTboxExtension(
  payload: TboxProposeReq
): Promise<{ ok: true; id: string; status: 'pending' | 'approved' }> {
  const { data } = await api.post('/teacher/tbox-extensions', payload)
  return data
}

export async function reviewTboxExtension(
  extId: string,
  action: 'approve' | 'reject' | 'defer'
): Promise<{ ok: true; id: string; status: string }> {
  const { data } = await api.patch(`/teacher/tbox-extensions/${extId}/review`, { action })
  return data
}

export async function curateConcept(
  conceptId: string,
  payload: ConceptCurateReq
): Promise<{ ok: true; id: string; curated: Record<string, unknown> }> {
  const { data } = await api.patch(`/teacher/concepts/${conceptId}`, payload)
  return data
}

export async function listTeacherActions(params?: {
  action_type?: string
  limit?: number
  offset?: number
}): Promise<{ ok: true; count: number; items: ActionLogRow[] }> {
  const { data } = await api.get('/teacher/actions', { params })
  return data
}

export async function publishOntology(): Promise<{
  ok: true
  export: Record<string, unknown>
  neo4j: Record<string, unknown>
  report: Record<string, unknown>
}> {
  const { data } = await api.post('/teacher/ontology/publish')
  return data
}

export async function assignTeacherQuizzes(payload: {
  quiz_ids: string[]
  assigned_class: string
}): Promise<{ ok: true; assigned_class: string; assigned: string[]; missing: string[] }> {
  const { data } = await api.post('/teacher/quizzes/assign', payload)
  return data
}

export async function getTeacherQuizStats(params?: {
  class_name?: string
}): Promise<QuizStatsResp> {
  const { data } = await api.get('/teacher/quizzes/stats', { params })
  return data
}

export async function getCourseOntologyEngine(
  courseId: string
): Promise<CourseOntologyEngineResp> {
  const { data } = await api.get(`/teacher/courses/${courseId}/ontology-engine`)
  return data
}

export async function getIngestMeta(): Promise<IngestMetaResp> {
  const { data } = await api.get('/teacher/ingest/meta')
  return data
}

export interface IngestOptions {
  source_type: IngestSourceType | string
  corpus_version?: string
  /** 'ed8'：第 8 版教材档案（跳过前置页/附录A答案/附录B/尾页，自动升级语料版本） */
  profile?: 'ed8' | null
  /** 书页 = PDF 物理页 - page_offset（profile=ed8 用） */
  page_offset?: number
  /** 释疑/习题：题干入检索、解答隔离 */
  qa_isolation?: boolean
}

export async function ingestNetqaDocument(
  file: File,
  opts: IngestOptions
): Promise<IngestResultResp> {
  const formData = new FormData()
  formData.append('file', file)
  const params: Record<string, string | number | boolean> = {
    source_type: opts.source_type,
    corpus_version: opts.corpus_version || 'netqa_v2_ed8',
  }
  if (opts.profile) {
    params.profile = opts.profile
    if (typeof opts.page_offset === 'number') params.page_offset = opts.page_offset
    if (opts.qa_isolation) params.qa_isolation = true
  }
  const { data } = await api.post<IngestResultResp>('/teacher/ingest', formData, {
    params,
    silentError: true,
  })
  return data
}

// ── 学生端 API ─────────────────────────────────────────────────────────────

export async function getStudentAssignments(): Promise<AssignmentResp> {
  const { data } = await api.get('/student/assignments')
  return data
}

export async function submitStudentQuiz(payload: {
  quiz_id: string
  user_answer: string
}): Promise<StudentQuizSubmitResp> {
  const { data } = await api.post('/student/quizzes/submit', payload)
  return data
}

export async function getStudentQaArchive(): Promise<QaArchiveResp> {
  const { data } = await api.get('/student/qa-archive')
  return data
}

export async function listPublicCourses(): Promise<{ ok: true; items: PublicCourseItem[] }> {
  const { data } = await api.get('/student/public-courses')
  return data
}

// ── NetQA 桥接接口（供 CourseKgView / CourseDetail / ChatView 使用）─────────

export async function getNetqaDocuments(params?: {
  source_type?: string
  corpus_version?: string
}): Promise<{
  ok?: boolean
  count?: number
  items: NetQADocumentItem[]
  by_source?: Record<string, number>
}> {
  const { data } = await api.get('/experimental/netqa/documents', { params })
  return data
}

export async function deleteNetqaDocument(docId: string): Promise<void> {
  await api.delete(`/experimental/netqa/documents/${docId}`)
}

export async function getNetqaPendingRelations(params?: {
  limit?: number
  offset?: number
  signal?: string
  relation_type?: string
}): Promise<{
  ok?: boolean
  count?: number
  total?: number
  items: NetQAPendingRelation[]
}> {
  const { data } = await api.get('/experimental/netqa/relations/pending', { params })
  return data
}

export async function getNetqaReviewStats(): Promise<Record<string, unknown>> {
  const { data } = await api.get('/experimental/netqa/relations/review-stats')
  return data
}

export async function reviewNetqaRelation(
  relationId: string,
  payload: { action: 'approve' | 'reject' | 'defer'; strength?: string; note?: string }
): Promise<Record<string, unknown>> {
  const { data } = await api.patch(`/experimental/netqa/relations/${relationId}/review`, payload)
  return data
}

export async function getNetqaOntologyReport(): Promise<Record<string, unknown>> {
  const { data } = await api.get('/experimental/netqa/ontology/report')
  return data
}

export async function getNetqaNeo4jStats(): Promise<Record<string, unknown>> {
  const { data } = await api.get('/experimental/netqa/neo4j/stats')
  return data
}

export async function syncNetqaNeo4j(): Promise<Record<string, unknown>> {
  const { data } = await api.post('/experimental/netqa/ontology/sync-neo4j')
  return data
}

export async function exportNetqaOntology(fmt: 'owl' | 'ttl' = 'owl'): Promise<Blob | Record<string, unknown>> {
  const { data } = await api.get('/experimental/netqa/ontology/export', {
    params: { fmt },
    responseType: 'blob',
  })
  return data
}

export async function getNetqaStatus(): Promise<Record<string, unknown>> {
  const { data } = await api.get('/experimental/netqa/status')
  return data
}

/**
 * 流式调用 POST /api/experimental/netqa/ask（SSE）
 */
export async function streamNetqaAsk(
  payload: NetQAAskRequest,
  handlers: {
    onMeta?: (meta: NetQAAskMeta) => void
    onToken?: (token: string) => void
    onError?: (err: string) => void
    onDone?: () => void
  },
  signal?: AbortSignal
): Promise<void> {
  const token = localStorage.getItem('token')
  const resp = await fetch(withBase('/api/experimental/netqa/ask'), {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ ...payload, stream: true }),
    signal,
  })

  if (!resp.ok) {
    let detail = `请求失败 (${resp.status})`
    try {
      const errJson = await resp.json()
      if (errJson?.detail) detail = String(errJson.detail)
    } catch {
      /* ignore */
    }
    handlers.onError?.(detail)
    return
  }

  const reader = resp.body?.getReader()
  if (!reader) {
    handlers.onError?.('响应流不可读')
    return
  }

  const decoder = new TextDecoder('utf-8')
  let buf = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    const parts = buf.split('\n\n')
    buf = parts.pop() || ''
    for (const part of parts) {
      for (const line of part.split('\n')) {
        const trimmed = line.trim()
        if (!trimmed.startsWith('data:')) continue
        const raw = trimmed.slice(5).trim()
        if (!raw) continue
        if (raw === '[DONE]') {
          handlers.onDone?.()
          return
        }
        try {
          const parsed = JSON.parse(raw)
          if (parsed.type === 'meta') {
            handlers.onMeta?.(parsed as NetQAAskMeta)
          } else if (parsed.type === 'token' && typeof parsed.content === 'string') {
            handlers.onToken?.(parsed.content)
          } else if (parsed.type === 'error') {
            handlers.onError?.(String(parsed.error || '生成失败'))
          }
        } catch {
          /* skip malformed SSE chunk */
        }
      }
    }
  }
  handlers.onDone?.()
}
