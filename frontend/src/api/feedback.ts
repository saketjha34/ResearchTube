import client from './client'

export type FeedbackProductArea =
  | 'research'
  | 'chat'
  | 'sandbox'
  | 'auth_profile'
  | 'general'

export type FeedbackCategory =
  | 'bug'
  | 'research_quality'
  | 'chat_rag_issue'
  | 'transcript_error'
  | 'sandbox_error'
  | 'ui_ux'
  | 'feature_request'
  | 'account_auth'
  | 'other'

export type FeedbackSeverity = 'low' | 'medium' | 'high' | 'critical'

export type FeedbackStatus =
  | 'open'
  | 'in_progress'
  | 'waiting_on_user'
  | 'resolved'
  | 'closed'

export interface FeedbackOptionItem {
  value: string
  label: string
  description: string
}

export interface FeedbackOptionsResponse {
  categories: FeedbackOptionItem[]
  severities: FeedbackOptionItem[]
  product_areas: FeedbackOptionItem[]
  statuses: FeedbackOptionItem[]
  max_attachments: number
  max_file_size_mb: number
  allowed_mime_types: string[]
}

export interface FeedbackAttachment {
  id: string
  file_name: string
  content_type: string
  file_size_bytes: number
  file_url: string
  created_at: string
}

export interface FeedbackComment {
  id: string
  ticket_id: string
  author_id?: string | null
  is_staff_reply: boolean
  message: string
  status_changed_to?: FeedbackStatus | null
  created_at: string
}

export interface FeedbackTicketSummary {
  id: string
  ticket_number: string
  product_area: FeedbackProductArea
  category: FeedbackCategory
  severity: FeedbackSeverity
  status: FeedbackStatus
  title: string
  research_run_id?: string | null
  chat_session_id?: string | null
  chat_message_id?: string | null
  resolution_note?: string | null
  resolved_at?: string | null
  created_at: string
  updated_at: string
}

export interface FeedbackTicketDetail extends FeedbackTicketSummary {
  description: string
  steps_to_reproduce?: string | null
  page_url?: string | null
  langsmith_trace_id?: string | null
  github_issue_number?: number | null
  github_issue_url?: string | null
  attachments: FeedbackAttachment[]
  comments: FeedbackComment[]
}

export interface FeedbackTicketListResponse {
  tickets: FeedbackTicketSummary[]
  total: number
  page: number
  page_size: number
}

export async function getFeedbackOptions(): Promise<FeedbackOptionsResponse> {
  const { data } = await client.get<FeedbackOptionsResponse>('/feedback/options')
  return data
}

export async function createFeedbackTicket(
  formData: FormData
): Promise<FeedbackTicketDetail> {
  const { data } = await client.post<FeedbackTicketDetail>(
    '/feedback/tickets',
    formData,
    {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    }
  )
  return data
}

export async function listMyFeedbackTickets(params?: {
  status?: FeedbackStatus
  page?: number
  page_size?: number
}): Promise<FeedbackTicketListResponse> {
  const { data } = await client.get<FeedbackTicketListResponse>('/feedback/tickets', {
    params,
  })
  return data
}

export async function getMyFeedbackTicket(
  ticketId: string
): Promise<FeedbackTicketDetail> {
  const { data } = await client.get<FeedbackTicketDetail>(
    `/feedback/tickets/${ticketId}`
  )
  return data
}

export async function addFeedbackComment(
  ticketId: string,
  message: string
): Promise<FeedbackComment> {
  const { data } = await client.post<FeedbackComment>(
    `/feedback/tickets/${ticketId}/comments`,
    { message }
  )
  return data
}

export async function closeMyFeedbackTicket(
  ticketId: string,
  reason?: string
): Promise<FeedbackTicketDetail> {
  const { data } = await client.patch<FeedbackTicketDetail>(
    `/feedback/tickets/${ticketId}/close`,
    reason ? { reason } : {}
  )
  return data
}

export async function reopenMyFeedbackTicket(
  ticketId: string,
  reason?: string
): Promise<FeedbackTicketDetail> {
  const { data } = await client.patch<FeedbackTicketDetail>(
    `/feedback/tickets/${ticketId}/reopen`,
    reason ? { reason } : {}
  )
  return data
}

export async function deleteMyFeedbackTicket(
  ticketId: string
): Promise<{ status: string; id: string }> {
  const { data } = await client.delete<{ status: string; id: string }>(
    `/feedback/tickets/${ticketId}`
  )
  return data
}
