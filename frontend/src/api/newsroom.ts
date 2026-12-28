import { api } from './client'
import type { ArticleVersion, ArticleVersionSummary, DeliveryPackage, ExecutionLogEntry, FactCheckReport, HealthInfo, KnowledgeDocument, KnowledgeDocumentDetail, KnowledgeSearchResult, Page, SpecialCheckReport, TaskCreateRequest, TaskDetail, TaskSummary } from '../types'

export const newsroomApi = {
  health: () => api.get<HealthInfo>('/health'),
  createTask: (payload: TaskCreateRequest) => api.post<{ task_id: string; status: string; created_at: string }>('/tasks', payload),
  listTasks: (params: { status?: string; keyword?: string; page?: number; page_size?: number } = {}) => {
    const query = new URLSearchParams()
    Object.entries(params).forEach(([key, value]) => value && query.set(key, String(value)))
    return api.get<Page<TaskSummary>>(`/tasks${query.size ? `?${query}` : ''}`)
  },
  getTask: (taskId: string) => api.get<TaskDetail>(`/tasks/${taskId}`),
  execute: (taskId: string) => api.post<TaskDetail>(`/tasks/${taskId}/execute`),
  retry: (taskId: string) => api.post<TaskDetail>(`/tasks/${taskId}/retry`),
  pause: (taskId: string) => api.post<TaskDetail>(`/tasks/${taskId}/pause`),
  resume: (taskId: string) => api.post<TaskDetail>(`/tasks/${taskId}/resume`),
  cancel: (taskId: string) => api.post<TaskSummary>(`/tasks/${taskId}/cancel`),
  humanReview: (taskId: string, payload: { decision: string; comments?: string; revision_reason?: string; revision_requirements?: string[] }) => api.post<TaskDetail>(`/tasks/${taskId}/human-review`, payload),
  events: (taskId: string) => api.get<ExecutionLogEntry[]>(`/tasks/${taskId}/events`),
  currentArticle: (taskId: string) => api.get<ArticleVersion>(`/tasks/${taskId}/article`),
  versions: (taskId: string) => api.get<{ items: ArticleVersionSummary[] }>(`/tasks/${taskId}/article/versions`),
  articleVersion: (taskId: string, version: number) => api.get<ArticleVersion>(`/tasks/${taskId}/article/versions/${version}`),
  saveArticle: (taskId: string, payload: { base_version: number; title: string; content: string; change_summary: string }) => api.put<TaskDetail>(`/tasks/${taskId}/article`, payload),
  delivery: (taskId: string) => api.get<DeliveryPackage>(`/tasks/${taskId}/delivery`),
  confirmDelivery: (taskId: string, confirmed: boolean) => api.post<TaskDetail>(`/tasks/${taskId}/delivery/confirm`, { confirmed }),
  exportArticle: (taskId: string, format: 'txt' | 'md' | 'docx' | 'zip') => api.get<Blob>(`/tasks/${taskId}/article/export?format=${format}`),
  exportDelivery: (taskId: string) => api.get<Blob>(`/tasks/${taskId}/delivery/export`),
  downloadDelivery: (taskId: string) => api.download(`/tasks/${taskId}/delivery/export`),
  factCheckReports: (taskId: string, version?: number) => api.get<FactCheckReport[]>(`/tasks/${taskId}/reports/fact-check${version ? `?version=${version}` : ''}`),
  specialCheckReports: (taskId: string, version?: number) => api.get<SpecialCheckReport[]>(`/tasks/${taskId}/reports/special-check${version ? `?version=${version}` : ''}`),
  listDocuments: () => api.get<KnowledgeDocument[]>('/knowledge/documents'),
  getDocument: (documentId: string) => api.get<KnowledgeDocumentDetail>(`/knowledge/documents/${documentId}`),
  uploadDocument: (file: File) => api.upload<KnowledgeDocument>('/knowledge/documents', file),
  deleteDocument: (documentId: string) => api.delete<{ document_id: string; deleted: boolean }>(`/knowledge/documents/${documentId}`),
  searchDocuments: (query: string, topK = 5) => api.get<{ query: string; total: number; items: KnowledgeSearchResult[] }>(`/knowledge/search?q=${encodeURIComponent(query)}&top_k=${topK}`),
}
