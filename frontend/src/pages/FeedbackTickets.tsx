import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Link, useSearchParams } from 'react-router-dom'
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  ExternalLink,
  FileText,
  Flag,
  Loader2,
  Lock,
  MessageSquare,
  Plus,
  RefreshCw,
  RotateCcw,
  Send,
  Ticket,
  Trash2,
  X,
} from 'lucide-react'
import {
  addFeedbackComment,
  closeMyFeedbackTicket,
  deleteMyFeedbackTicket,
  getMyFeedbackTicket,
  listMyFeedbackTickets,
  reopenMyFeedbackTicket,
  type FeedbackStatus,
  type FeedbackTicketDetail,
  type FeedbackTicketSummary,
} from '../api/feedback'
import { ReportIssueModal } from '../components/feedback/ReportIssueModal'

const STATUS_TABS: { value: FeedbackStatus | 'all'; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'open', label: 'Open' },
  { value: 'in_progress', label: 'In Progress' },
  { value: 'waiting_on_user', label: 'Waiting on You' },
  { value: 'resolved', label: 'Resolved' },
  { value: 'closed', label: 'Closed' },
]

const STATUS_BADGE: Record<FeedbackStatus, string> = {
  open: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
  in_progress: 'border-sky-500/30 bg-sky-500/10 text-sky-300',
  waiting_on_user: 'border-purple-500/30 bg-purple-500/10 text-purple-300',
  resolved: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  closed: 'border-zinc-600/40 bg-zinc-700/20 text-zinc-400',
}

const SEVERITY_BADGE: Record<string, string> = {
  low: 'text-zinc-400 border-zinc-700 bg-zinc-800/50',
  medium: 'text-amber-300 border-amber-500/30 bg-amber-500/10',
  high: 'text-orange-300 border-orange-500/30 bg-orange-500/10',
  critical: 'text-red-300 border-red-500/30 bg-red-500/10',
}

const AREA_LABELS: Record<string, string> = {
  research: 'Research',
  chat: 'Chat',
  sandbox: 'Sandbox',
  auth_profile: 'Account & Profile',
  general: 'General',
}

const CATEGORY_LABELS: Record<string, string> = {
  bug: 'Bug / Crash',
  research_quality: 'Research Quality',
  chat_rag_issue: 'Chat / RAG Issue',
  transcript_error: 'Transcript Error',
  sandbox_error: 'Code Sandbox Error',
  ui_ux: 'UI / UX Issue',
  feature_request: 'Feature Request',
  account_auth: 'Account & Auth',
  other: 'Other',
}

const formatLabel = (value: string, map?: Record<string, string>) => {
  if (map?.[value]) return map[value]
  return value.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}

const SEEN_STORAGE_KEY = 'rt_feedback_seen_v1'

const readSeenVersions = (): Record<string, string> => {
  try {
    const raw = localStorage.getItem(SEEN_STORAGE_KEY)
    return raw ? JSON.parse(raw) : {}
  } catch {
    return {}
  }
}

const formatDate = (iso?: string | null) => {
  if (!iso) return ''
  return new Date(iso).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}

export default function FeedbackTickets() {
  const [searchParams, setSearchParams] = useSearchParams()
  const selectedIdParam = searchParams.get('ticket')

  const [statusFilter, setStatusFilter] = useState<FeedbackStatus | 'all'>('all')
  const [allTickets, setAllTickets] = useState<FeedbackTicketSummary[]>([])
  const [loadingList, setLoadingList] = useState(true)

  const tickets = useMemo(
    () =>
      statusFilter === 'all'
        ? allTickets
        : allTickets.filter((t) => t.status === statusFilter),
    [allTickets, statusFilter]
  )

  const statusCounts = useMemo(() => {
    const counts: Record<FeedbackStatus | 'all', number> = {
      all: allTickets.length,
      open: 0,
      in_progress: 0,
      waiting_on_user: 0,
      resolved: 0,
      closed: 0,
    }
    for (const t of allTickets) {
      if (t.status in counts) {
        counts[t.status] += 1
      }
    }
    return counts
  }, [allTickets])

  const total = allTickets.length

  const [selectedTicket, setSelectedTicket] = useState<FeedbackTicketDetail | null>(null)
  const [loadingDetail, setLoadingDetail] = useState(false)

  const [replyText, setReplyText] = useState('')
  const [sendingReply, setSendingReply] = useState(false)
  const [replyError, setReplyError] = useState<string | null>(null)

  const [isModalOpen, setIsModalOpen] = useState(false)
  const [lightboxUrl, setLightboxUrl] = useState<string | null>(null)
  const [closingTicket, setClosingTicket] = useState(false)
  const [reopeningTicket, setReopeningTicket] = useState(false)
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [reopenReason, setReopenReason] = useState('')
  const [confirmAction, setConfirmAction] = useState<{
    type: 'close' | 'delete' | 'reopen'
    ticketId: string
    ticketNumber: string
  } | null>(null)
  const [seenVersions, setSeenVersions] = useState<Record<string, string>>(() => readSeenVersions())

  useEffect(() => {
    if (!confirmAction && !lightboxUrl) return
    const prevOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = prevOverflow
    }
  }, [confirmAction, lightboxUrl])

  const detailCacheRef = useRef<Record<string, FeedbackTicketDetail>>({})
  const activeDetailIdRef = useRef<string | null>(null)
  const selectedIdRef = useRef<string | null>(selectedIdParam)
  selectedIdRef.current = selectedIdParam

  const markTicketSeen = useCallback((id: string, updatedAt: string) => {
    setSeenVersions((prev) => {
      if (prev[id] === updatedAt) return prev
      const next = { ...prev, [id]: updatedAt }
      try {
        localStorage.setItem(SEEN_STORAGE_KEY, JSON.stringify(next))
      } catch {
        // Ignore storage quota errors
      }
      return next
    })
  }, [])

  const loadTickets = useCallback(async () => {
    setLoadingList(true)
    try {
      const res = await listMyFeedbackTickets({
        page: 1,
        page_size: 50,
      })
      setAllTickets(res.tickets)
      return res.tickets
    } finally {
      setLoadingList(false)
    }
  }, [])

  const loadDetail = useCallback(
    async (ticketId: string, forceRefresh = false) => {
      activeDetailIdRef.current = ticketId
      setReplyError(null)

      const cached = !forceRefresh ? detailCacheRef.current[ticketId] : undefined
      if (cached) {
        setSelectedTicket(cached)
        markTicketSeen(cached.id, cached.updated_at)
        setLoadingDetail(false)
        return
      }

      setLoadingDetail(true)
      try {
        const detail = await getMyFeedbackTicket(ticketId)
        detailCacheRef.current[ticketId] = detail
        if (activeDetailIdRef.current === ticketId) {
          setSelectedTicket(detail)
          markTicketSeen(detail.id, detail.updated_at)
        }
      } catch {
        if (activeDetailIdRef.current === ticketId) {
          setSelectedTicket(null)
        }
      } finally {
        if (activeDetailIdRef.current === ticketId) {
          setLoadingDetail(false)
        }
      }
    },
    [markTicketSeen]
  )

  // Only reload the ticket list when statusFilter changes (never when clicking a ticket)
  useEffect(() => {
    let cancelled = false
    loadTickets().then((rows) => {
      if (cancelled) return
      const targetId = selectedIdRef.current
      if (targetId && rows.some((r) => r.id === targetId)) {
        loadDetail(targetId)
      } else if (rows.length > 0) {
        loadDetail(rows[0].id)
      } else {
        activeDetailIdRef.current = null
        setSelectedTicket(null)
      }
    })
    return () => {
      cancelled = true
    }
  }, [loadTickets, loadDetail])

  const handleSelectTicket = (id: string) => {
    if (selectedTicket?.id === id && !loadingDetail) return
    setSearchParams({ ticket: id }, { replace: true })
    loadDetail(id)
  }

  const handleSelectTab = (tabValue: FeedbackStatus | 'all') => {
    if (tabValue === statusFilter) return
    setStatusFilter(tabValue)
    const nextRows =
      tabValue === 'all' ? allTickets : allTickets.filter((t) => t.status === tabValue)
    const stillVisible = selectedTicket && nextRows.some((t) => t.id === selectedTicket.id)
    if (!stillVisible) {
      if (nextRows.length > 0) {
        setSearchParams({ ticket: nextRows[0].id }, { replace: true })
        loadDetail(nextRows[0].id)
      } else {
        activeDetailIdRef.current = null
        setSelectedTicket(null)
        setSearchParams({}, { replace: true })
      }
    }
  }

  const handleCloseOwnTicket = async () => {
    if (!selectedTicket || closingTicket) return
    setClosingTicket(true)
    setReplyError(null)
    try {
      const updated = await closeMyFeedbackTicket(selectedTicket.id, 'Closed by user.')
      detailCacheRef.current[updated.id] = updated
      setSelectedTicket(updated)
      await loadTickets()
    } catch (err: any) {
      setReplyError(err?.response?.data?.detail || 'Failed to close ticket.')
    } finally {
      setClosingTicket(false)
    }
  }

  const handleReopenOwnTicket = async (reason?: string) => {
    if (!selectedTicket || reopeningTicket) return
    setReopeningTicket(true)
    setReplyError(null)
    try {
      const updated = await reopenMyFeedbackTicket(selectedTicket.id, reason?.trim() || undefined)
      detailCacheRef.current[updated.id] = updated
      setSelectedTicket(updated)
      markTicketSeen(updated.id, updated.updated_at)
      await loadTickets()
    } catch (err: any) {
      setReplyError(err?.response?.data?.detail || 'Failed to reopen ticket.')
    } finally {
      setReopeningTicket(false)
      setReopenReason('')
    }
  }

  const handleDeleteTicket = async (ticketId: string) => {
    if (deletingId) return
    setDeletingId(ticketId)
    setReplyError(null)
    try {
      await deleteMyFeedbackTicket(ticketId)
      delete detailCacheRef.current[ticketId]
      const remaining = allTickets.filter((t) => t.id !== ticketId)
      setAllTickets(remaining)

      if (selectedTicket?.id === ticketId) {
        const nextVisible =
          statusFilter === 'all'
            ? remaining
            : remaining.filter((t) => t.status === statusFilter)
        if (nextVisible.length > 0) {
          setSearchParams({ ticket: nextVisible[0].id }, { replace: true })
          loadDetail(nextVisible[0].id)
        } else {
          activeDetailIdRef.current = null
          setSelectedTicket(null)
          setSearchParams({}, { replace: true })
        }
      }
    } catch (err: any) {
      setReplyError(err?.response?.data?.detail || 'Failed to delete ticket.')
    } finally {
      setDeletingId(null)
    }
  }

  const handleSendReply = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!selectedTicket || !replyText.trim()) return
    setSendingReply(true)
    setReplyError(null)
    try {
      const comment = await addFeedbackComment(selectedTicket.id, replyText.trim())
      setSelectedTicket((prev) => {
        if (!prev) return prev
        const next = { ...prev, comments: [...prev.comments, comment] }
        detailCacheRef.current[next.id] = next
        return next
      })
      setReplyText('')
    } catch (err: any) {
      setReplyError(err?.response?.data?.detail || 'Failed to send comment.')
    } finally {
      setSendingReply(false)
    }
  }

  return (
    <div className="min-h-screen bg-[#0a0a0a] text-white px-4 sm:px-8 py-8">
      <div className="mx-auto max-w-6xl space-y-6">
        {/* Top Header */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-[#1e1e1e] pb-6">
          <div>
            <div className="flex items-center gap-2.5 text-xs uppercase tracking-[0.25em] text-[#888888]">
              <Ticket size={14} />
              <span>Support & Feedback</span>
            </div>
            <h1
              className="mt-1 text-2xl font-bold tracking-tight text-white"
              style={{ fontFamily: "'Space Grotesk', sans-serif" }}
            >
              My Tickets ({total})
            </h1>
            <p className="mt-1 text-xs text-[#888888]">
              Track reported bugs, research quality issues, and team responses in real time.
            </p>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => {
                detailCacheRef.current = {}
                loadTickets()
                if (selectedTicket) loadDetail(selectedTicket.id, true)
              }}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#2a2a2a] bg-[#141414] px-3.5 py-2 text-xs font-medium text-[#cccccc] hover:bg-[#1e1e1e] hover:text-white transition-colors cursor-pointer"
            >
              <RefreshCw size={13} />
              <span>Refresh</span>
            </button>
            <button
              type="button"
              onClick={() => setIsModalOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-white px-4 py-2 text-xs font-semibold text-black hover:bg-zinc-200 transition-colors cursor-pointer"
            >
              <Plus size={14} />
              <span>Report Issue</span>
            </button>
          </div>
        </div>

        {/* Status Filter Pills */}
        <div className="flex flex-wrap items-center gap-2">
          {STATUS_TABS.map((tab) => {
            const active = statusFilter === tab.value
            const count = statusCounts[tab.value]
            return (
              <button
                key={tab.value}
                type="button"
                onClick={() => handleSelectTab(tab.value)}
                className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium border transition-all duration-200 cursor-pointer ${
                  active
                    ? 'border-white bg-white text-black shadow-sm scale-[1.02]'
                    : 'border-[#252525] bg-[#121212] text-[#999999] hover:border-[#3a3a3a] hover:bg-[#171717] hover:text-white'
                }`}
              >
                <span>{tab.label}</span>
                {count > 0 && (
                  <span
                    className={`rounded-full px-1.5 py-0.2 text-[10px] font-mono ${
                      active ? 'bg-black/10 text-black' : 'bg-[#1f1f1f] text-[#888888]'
                    }`}
                  >
                    {count}
                  </span>
                )}
              </button>
            )
          })}
        </div>

        <style>{`
          @keyframes ticketFadeSlide {
            from { opacity: 0; transform: translateY(4px); }
            to { opacity: 1; transform: translateY(0); }
          }
          .animate-ticket-fade {
            animation: ticketFadeSlide 180ms ease-out;
          }
        `}</style>

        {/* Main Split Layout */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Ticket List */}
          <div key={statusFilter} className="lg:col-span-5 space-y-2.5 animate-ticket-fade">
            {loadingList ? (
              <div className="flex items-center justify-center rounded-2xl border border-[#1f1f1f] bg-[#111111] py-16 text-xs text-[#888888]">
                <Loader2 size={16} className="animate-spin mr-2" />
                Loading tickets...
              </div>
            ) : tickets.length === 0 ? (
              <div className="rounded-2xl border border-[#1f1f1f] bg-[#111111] p-8 text-center space-y-3">
                <Flag size={24} className="mx-auto text-[#555555]" />
                <p className="text-sm font-medium text-[#cccccc]">No tickets found</p>
                <p className="text-xs text-[#777777]">
                  Submit a bug report or feature suggestion and track its status here.
                </p>
              </div>
            ) : (
              tickets.map((t) => {
                const isSelected = selectedTicket?.id === t.id
                const seenAt = seenVersions[t.id]
                const hasUnread =
                  !isSelected &&
                  (seenAt
                    ? new Date(t.updated_at).getTime() > new Date(seenAt).getTime()
                    : t.status === 'waiting_on_user')
                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => handleSelectTicket(t.id)}
                    className={`w-full text-left rounded-2xl border p-4 transition-all cursor-pointer ${
                      isSelected
                        ? 'border-[#444444] bg-[#181818]'
                        : hasUnread
                          ? 'border-sky-500/35 bg-[#12161c] hover:border-sky-500/55'
                          : 'border-[#1f1f1f] bg-[#111111] hover:border-[#2e2e2e] hover:bg-[#141414]'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1.5">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-[11px] font-semibold text-[#aaaaaa]">
                          {t.ticket_number}
                        </span>
                        {hasUnread && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-sky-500/15 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wider text-sky-300 border border-sky-500/30">
                            <span className="h-1.5 w-1.5 rounded-full bg-sky-400 animate-pulse" />
                            New reply
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-1.5">
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
                            STATUS_BADGE[t.status]
                          }`}
                        >
                          {t.status.replace(/_/g, ' ')}
                        </span>
                        {(t.status === 'resolved' || t.status === 'closed') && (
                          <span
                            role="button"
                            tabIndex={0}
                            title="Delete ticket"
                            onClick={(e) => {
                              e.stopPropagation()
                              setConfirmAction({
                                type: 'delete',
                                ticketId: t.id,
                                ticketNumber: t.ticket_number,
                              })
                            }}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter' || e.key === ' ') {
                                e.stopPropagation()
                                setConfirmAction({
                                  type: 'delete',
                                  ticketId: t.id,
                                  ticketNumber: t.ticket_number,
                                })
                              }
                            }}
                            className="rounded-md p-1 text-[#777777] hover:bg-red-500/15 hover:text-red-400 transition-colors"
                          >
                            {deletingId === t.id ? (
                              <Loader2 size={12} className="animate-spin" />
                            ) : (
                              <Trash2 size={12} />
                            )}
                          </span>
                        )}
                      </div>
                    </div>
                    <p className="text-sm font-semibold text-white line-clamp-1">{t.title}</p>
                    <div className="mt-2.5 flex items-center justify-between text-[11px] text-[#777777]">
                      <div className="flex items-center gap-1.5">
                        <span className="rounded border border-[#2a2a2a] bg-[#1a1a1a] px-1.5 py-0.5 text-[10px] text-[#bbbbbb]">
                          {formatLabel(t.product_area, AREA_LABELS)}
                        </span>
                        <span
                          className={`rounded border px-1.5 py-0.5 text-[10px] uppercase ${
                            SEVERITY_BADGE[t.severity] || SEVERITY_BADGE.medium
                          }`}
                        >
                          {t.severity}
                        </span>
                      </div>
                      <span className="flex items-center gap-1 font-mono text-[10px]">
                        <Clock size={10} />
                        {formatDate(t.created_at)}
                      </span>
                    </div>
                  </button>
                )
              })
            )}
          </div>

          {/* Ticket Detail */}
          <div className="lg:col-span-7">
            {loadingDetail ? (
              <div className="flex items-center justify-center rounded-2xl border border-[#1f1f1f] bg-[#111111] py-20 text-xs text-[#888888]">
                <Loader2 size={16} className="animate-spin mr-2" />
                Loading ticket details...
              </div>
            ) : !selectedTicket ? (
              <div className="rounded-2xl border border-[#1f1f1f] bg-[#111111] p-12 text-center text-xs text-[#777777]">
                Select a ticket on the left to inspect its details, screenshots, and replies.
              </div>
            ) : (
              <div
                key={selectedTicket.id}
                className="rounded-2xl border border-[#222222] bg-[#111111] p-6 space-y-6 animate-ticket-fade"
              >
                {/* Detail Header */}
                <div className="border-b border-[#1f1f1f] pb-4 space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-[#aaaaaa]">
                        {selectedTicket.ticket_number}
                      </span>
                      <span
                        className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
                          STATUS_BADGE[selectedTicket.status]
                        }`}
                      >
                        {selectedTicket.status.replace(/_/g, ' ')}
                      </span>
                      <span
                        className={`rounded border px-2 py-0.5 text-[10px] uppercase ${
                          SEVERITY_BADGE[selectedTicket.severity] || SEVERITY_BADGE.medium
                        }`}
                      >
                        {selectedTicket.severity}
                      </span>
                    </div>
                    <div className="flex items-center gap-2.5">
                      <span className="text-[11px] font-mono text-[#888888]">
                        {formatDate(selectedTicket.created_at)}
                      </span>
                      {selectedTicket.status !== 'closed' && selectedTicket.status !== 'resolved' ? (
                        <button
                          type="button"
                          onClick={() =>
                            setConfirmAction({
                              type: 'close',
                              ticketId: selectedTicket.id,
                              ticketNumber: selectedTicket.ticket_number,
                            })
                          }
                          disabled={closingTicket}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-[#333333] bg-[#181818] px-2.5 py-1 text-[11px] font-medium text-[#cccccc] hover:border-red-500/40 hover:bg-red-500/10 hover:text-red-300 transition-all disabled:opacity-50 cursor-pointer"
                        >
                          {closingTicket && <Loader2 size={11} className="animate-spin" />}
                          <span>Close Ticket</span>
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() => {
                            setReopenReason('')
                            setConfirmAction({
                              type: 'reopen',
                              ticketId: selectedTicket.id,
                              ticketNumber: selectedTicket.ticket_number,
                            })
                          }}
                          disabled={reopeningTicket}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-[#333333] bg-[#181818] px-2.5 py-1 text-[11px] font-medium text-[#cccccc] hover:border-sky-500/40 hover:bg-sky-500/10 hover:text-sky-300 transition-all disabled:opacity-50 cursor-pointer"
                        >
                          {reopeningTicket ? (
                            <Loader2 size={11} className="animate-spin" />
                          ) : (
                            <RotateCcw size={11} />
                          )}
                          <span>Reopen</span>
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() =>
                          setConfirmAction({
                            type: 'delete',
                            ticketId: selectedTicket.id,
                            ticketNumber: selectedTicket.ticket_number,
                          })
                        }
                        disabled={deletingId === selectedTicket.id}
                        title="Delete ticket from dashboard"
                        className="inline-flex items-center gap-1 rounded-lg border border-[#2a2a2a] bg-[#161616] px-2 py-1 text-[11px] font-medium text-[#888888] hover:border-red-500/40 hover:bg-red-500/10 hover:text-red-300 transition-all disabled:opacity-50 cursor-pointer"
                      >
                        {deletingId === selectedTicket.id ? (
                          <Loader2 size={12} className="animate-spin" />
                        ) : (
                          <Trash2 size={12} />
                        )}
                        <span>Delete</span>
                      </button>
                    </div>
                  </div>

                  <h2 className="text-lg font-bold text-white">{selectedTicket.title}</h2>

                  <div className="flex flex-wrap items-center gap-2 text-[11px] text-[#888888]">
                    <span>
                      Area:{' '}
                      <strong className="text-[#cccccc]">
                        {formatLabel(selectedTicket.product_area, AREA_LABELS)}
                      </strong>
                    </span>
                    <span>·</span>
                    <span>
                      Category:{' '}
                      <strong className="text-[#cccccc]">
                        {formatLabel(selectedTicket.category, CATEGORY_LABELS)}
                      </strong>
                    </span>
                    {selectedTicket.research_run_id && (
                      <>
                        <span>·</span>
                        <Link
                          to={`/research?run=${selectedTicket.research_run_id}`}
                          className="inline-flex items-center gap-1 text-sky-400 hover:underline"
                        >
                          <span>Open Research Run</span>
                          <ExternalLink size={11} />
                        </Link>
                      </>
                    )}
                    {selectedTicket.chat_session_id && (
                      <>
                        <span>·</span>
                        <Link
                          to={`/chat/${selectedTicket.chat_session_id}`}
                          className="inline-flex items-center gap-1 text-sky-400 hover:underline"
                        >
                          <span>Open Chat</span>
                          <ExternalLink size={11} />
                        </Link>
                      </>
                    )}
                  </div>
                </div>

                {/* Resolution Banner */}
                {(selectedTicket.status === 'resolved' || selectedTicket.status === 'closed') && (
                  <div className="flex items-start gap-3 rounded-xl border border-emerald-500/25 bg-emerald-500/10 p-4">
                    <CheckCircle2 size={18} className="text-emerald-400 flex-shrink-0 mt-0.5" />
                    <div className="space-y-1">
                      <p className="text-xs font-semibold uppercase tracking-wider text-emerald-300">
                        Ticket {selectedTicket.status}
                        {selectedTicket.resolved_at ? ` · ${formatDate(selectedTicket.resolved_at)}` : ''}
                      </p>
                      {selectedTicket.resolution_note && (
                        <p className="text-xs text-[#dddddd] whitespace-pre-wrap">
                          {selectedTicket.resolution_note}
                        </p>
                      )}
                    </div>
                  </div>
                )}

                {/* Description & Steps */}
                <div className="space-y-4">
                  <div>
                    <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#888888] mb-1.5">
                      Description
                    </h3>
                    <p className="text-sm text-[#d4d4d8] whitespace-pre-wrap leading-relaxed">
                      {selectedTicket.description}
                    </p>
                  </div>

                  {selectedTicket.steps_to_reproduce && (
                    <div>
                      <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#888888] mb-1.5">
                        Steps to Reproduce
                      </h3>
                      <pre className="rounded-xl border border-[#222222] bg-[#0d0d0d] p-3 text-xs text-[#cccccc] whitespace-pre-wrap font-mono">
                        {selectedTicket.steps_to_reproduce}
                      </pre>
                    </div>
                  )}
                </div>

                {/* Attachments */}
                {selectedTicket.attachments.length > 0 && (
                  <div>
                    <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#888888] mb-2">
                      Attachments ({selectedTicket.attachments.length})
                    </h3>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                      {selectedTicket.attachments.map((att) =>
                        att.content_type.startsWith('image/') ? (
                          <button
                            key={att.id}
                            type="button"
                            onClick={() => setLightboxUrl(att.file_url)}
                            className="group overflow-hidden rounded-xl border border-[#262626] bg-[#161616] text-left cursor-pointer"
                          >
                            <img
                              src={att.file_url}
                              alt={att.file_name}
                              className="h-28 w-full object-cover group-hover:opacity-90 transition-opacity"
                            />
                            <p className="truncate px-2.5 py-1.5 text-[11px] text-[#bbbbbb]">
                              {att.file_name}
                            </p>
                          </button>
                        ) : (
                          <a
                            key={att.id}
                            href={att.file_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="flex items-center gap-2 rounded-xl border border-[#262626] bg-[#161616] p-3 text-xs text-[#cccccc] hover:border-[#444444] hover:text-white"
                          >
                            <FileText size={16} className="flex-shrink-0 text-[#888888]" />
                            <span className="truncate">{att.file_name}</span>
                          </a>
                        )
                      )}
                    </div>
                  </div>
                )}

                {/* Timeline / Comments */}
                <div className="border-t border-[#1f1f1f] pt-5 space-y-3">
                  <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#888888]">
                    <MessageSquare size={13} />
                    <span>Activity & Replies ({selectedTicket.comments.length})</span>
                  </div>

                  {selectedTicket.comments.length === 0 ? (
                    <p className="text-xs text-[#666666]">
                      No replies yet. Add a follow-up comment below if you have extra details.
                    </p>
                  ) : (
                    <div className="space-y-2.5">
                      {selectedTicket.comments.map((c) => (
                        <div
                          key={c.id}
                          className={`rounded-xl border p-3.5 text-xs space-y-1 ${
                            c.is_staff_reply
                              ? 'border-sky-500/25 bg-sky-500/5'
                              : 'border-[#232323] bg-[#161616]'
                          }`}
                        >
                          <div className="flex items-center justify-between text-[11px]">
                            <span className={c.is_staff_reply ? 'font-semibold text-sky-300' : 'font-semibold text-[#cccccc]'}>
                              {c.is_staff_reply ? 'ResearchTube Support' : 'You'}
                            </span>
                            <span className="font-mono text-[10px] text-[#777777]">
                              {formatDate(c.created_at)}
                            </span>
                          </div>
                          <p className="text-[#e4e4e7] whitespace-pre-wrap leading-relaxed">
                            {c.message}
                          </p>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Add Follow-up Form (locked once resolved or closed) */}
                  {selectedTicket.status === 'resolved' || selectedTicket.status === 'closed' ? (
                    <div className="mt-2 flex items-center gap-2 rounded-xl border border-[#242424] bg-[#151515] px-3.5 py-2.5 text-xs text-[#888888]">
                      <Lock size={13} className="text-[#666666] flex-shrink-0" />
                      <span>
                        This ticket is <strong className="text-[#bbbbbb]">{selectedTicket.status}</strong>. Replies are disabled.
                      </span>
                    </div>
                  ) : (
                    <form onSubmit={handleSendReply} className="pt-2 flex gap-2">
                      <input
                        type="text"
                        value={replyText}
                        onChange={(e) => setReplyText(e.target.value)}
                        placeholder="Add a follow-up comment..."
                        className="flex-1 rounded-xl border border-[#2a2a2a] bg-[#171717] px-3.5 py-2 text-xs text-white placeholder-[#555555] focus:border-[#555555] focus:outline-none"
                      />
                      <button
                        type="submit"
                        disabled={sendingReply || !replyText.trim()}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-white px-4 py-2 text-xs font-semibold text-black hover:bg-zinc-200 disabled:opacity-50 transition-colors cursor-pointer"
                      >
                        {sendingReply ? <Loader2 size={13} className="animate-spin" /> : <Send size={13} />}
                        <span>Send</span>
                      </button>
                    </form>
                  )}
                  {replyError && (
                    <p className="flex items-center gap-1.5 text-xs text-red-400">
                      <AlertCircle size={13} />
                      <span>{replyError}</span>
                    </p>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Create Ticket Modal */}
      <ReportIssueModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        defaultProductArea="general"
        defaultCategory="bug"
        onCreated={(ticket) => {
          detailCacheRef.current[ticket.id] = ticket
          setSelectedTicket(ticket)
          setSearchParams({ ticket: ticket.id }, { replace: true })
          loadTickets()
        }}
      />

      {/* Confirm Close / Reopen / Delete Modal */}
      {confirmAction &&
        createPortal(
          <div
            className="fixed inset-0 z-[100] flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm overflow-hidden"
            onClick={() =>
              !closingTicket && !reopeningTicket && !deletingId && setConfirmAction(null)
            }
          >
            <div
              className="w-full max-w-sm rounded-2xl border border-[#2a2a2a] bg-[#141414] p-6 text-white shadow-2xl space-y-4"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="space-y-1.5">
                <h3 className="text-sm font-bold text-white">
                  {confirmAction.type === 'close'
                    ? `Close ${confirmAction.ticketNumber}?`
                    : confirmAction.type === 'reopen'
                      ? `Reopen ${confirmAction.ticketNumber}?`
                      : `Delete ${confirmAction.ticketNumber}?`}
                </h3>
                <p className="text-xs leading-relaxed text-[#999999]">
                  {confirmAction.type === 'close'
                    ? 'Are you sure you want to close this ticket? You will no longer be able to send replies on it.'
                    : confirmAction.type === 'reopen'
                      ? 'Reopen this ticket if the issue returned. It will move back to Open and sync to GitHub.'
                      : 'Are you sure you want to permanently delete this ticket and its attachments? This action cannot be undone.'}
                </p>
              </div>

              {confirmAction.type === 'reopen' && (
                <input
                  type="text"
                  value={reopenReason}
                  onChange={(e) => setReopenReason(e.target.value)}
                  placeholder="Optional reason for reopening..."
                  className="w-full rounded-xl border border-[#2a2a2a] bg-[#191919] px-3 py-2 text-xs text-white placeholder-[#666666] focus:border-[#555555] focus:outline-none"
                />
              )}

              <div className="flex items-center justify-end gap-2.5 pt-1">
                <button
                  type="button"
                  disabled={closingTicket || reopeningTicket || Boolean(deletingId)}
                  onClick={() => setConfirmAction(null)}
                  className="rounded-xl border border-[#2e2e2e] bg-[#1b1b1b] px-4 py-2 text-xs font-medium text-[#cccccc] hover:bg-[#242424] hover:text-white transition-colors disabled:opacity-50 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={closingTicket || reopeningTicket || Boolean(deletingId)}
                  onClick={async () => {
                    const action = confirmAction
                    const reason = reopenReason
                    setConfirmAction(null)
                    if (action.type === 'close') {
                      await handleCloseOwnTicket()
                    } else if (action.type === 'reopen') {
                      await handleReopenOwnTicket(reason)
                    } else {
                      await handleDeleteTicket(action.ticketId)
                    }
                  }}
                  className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold text-white transition-colors disabled:opacity-50 cursor-pointer ${
                    confirmAction.type === 'reopen'
                      ? 'bg-sky-600 hover:bg-sky-500'
                      : 'bg-red-600 hover:bg-red-500'
                  }`}
                >
                  {confirmAction.type === 'close'
                    ? 'Close Ticket'
                    : confirmAction.type === 'reopen'
                      ? 'Reopen Ticket'
                      : 'Delete Ticket'}
                </button>
              </div>
            </div>
          </div>,
          document.body
        )}

      {/* Image Lightbox */}
      {lightboxUrl &&
        createPortal(
          <div
            className="fixed inset-0 z-[100] flex items-center justify-center bg-black/85 p-4 overflow-hidden"
            onClick={() => setLightboxUrl(null)}
          >
            <button
              type="button"
              onClick={() => setLightboxUrl(null)}
              className="absolute top-4 right-4 rounded-full bg-[#1a1a1a] p-2 text-white hover:bg-[#2a2a2a] cursor-pointer"
            >
              <X size={20} />
            </button>
            <img
              src={lightboxUrl}
              alt="Attachment preview"
              className="max-h-[85vh] max-w-[92vw] rounded-xl border border-[#2a2a2a] object-contain"
            />
          </div>,
          document.body
        )}
    </div>
  )
}
