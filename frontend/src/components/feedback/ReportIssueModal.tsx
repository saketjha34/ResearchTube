import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate } from 'react-router-dom'
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  FileText,
  Flag,
  ImagePlus,
  ListOrdered,
  Loader2,
  Paperclip,
  Ticket,
  Trash2,
  X,
} from 'lucide-react'
import {
  createFeedbackTicket,
  getFeedbackOptions,
  type FeedbackCategory,
  type FeedbackOptionItem,
  type FeedbackOptionsResponse,
  type FeedbackProductArea,
  type FeedbackSeverity,
  type FeedbackTicketDetail,
} from '../../api/feedback'

interface ReportIssueModalProps {
  isOpen: boolean
  onClose: () => void
  defaultProductArea?: FeedbackProductArea
  defaultCategory?: FeedbackCategory
  researchRunId?: string | null
  chatSessionId?: string | null
  chatMessageId?: string | null
  contextLabel?: string
  onCreated?: (ticket: FeedbackTicketDetail) => void
}

const FALLBACK_OPTIONS: FeedbackOptionsResponse = {
  categories: [
    { value: 'bug', label: 'Bug / Crash', description: 'Broken button, HTTP 500 error, or unexpected crash' },
    { value: 'research_quality', label: 'Research Quality', description: 'Irrelevant videos, inaccurate ranking, or weak report' },
    { value: 'chat_rag_issue', label: 'Chat / RAG Issue', description: 'Hallucinated answer, missing citations, or wrong video scope' },
    { value: 'transcript_error', label: 'Transcript Error', description: 'Missing transcript, wrong language, or failed extraction' },
    { value: 'sandbox_error', label: 'Code Sandbox Error', description: 'Python/C++ execution timeout, compile error, or missing output' },
    { value: 'ui_ux', label: 'UI / UX Issue', description: 'Layout overlap, responsiveness, or navigation issue' },
    { value: 'feature_request', label: 'Feature Request', description: 'Suggestion for a new feature or workflow improvement' },
    { value: 'account_auth', label: 'Account & Auth', description: 'Login, Google OAuth, password reset, or session issue' },
    { value: 'other', label: 'Other', description: 'General feedback or anything else' },
  ],
  severities: [
    { value: 'low', label: 'Low', description: 'Minor cosmetic issue or suggestion' },
    { value: 'medium', label: 'Medium', description: 'Partial issue with a workaround' },
    { value: 'high', label: 'High', description: 'Major feature broken' },
    { value: 'critical', label: 'Critical', description: 'App unusable or data loss' },
  ],
  product_areas: [
    { value: 'research', label: 'Research', description: 'YouTube Research pipeline & reports' },
    { value: 'chat', label: 'Chat', description: 'Conversational RAG chat' },
    { value: 'sandbox', label: 'Sandbox', description: 'Python & C++ code interpreter' },
    { value: 'auth_profile', label: 'Account & Profile', description: 'Authentication & profile settings' },
    { value: 'general', label: 'General', description: 'General application feedback' },
  ],
  statuses: [],
  max_attachments: 3,
  max_file_size_mb: 5,
  allowed_mime_types: ['image/png', 'image/jpeg', 'image/webp', 'text/plain', 'application/json'],
}

const formatBytes = (bytes: number) => {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

interface DropdownSelectProps {
  label: string
  value: string
  items: FeedbackOptionItem[]
  onChange: (val: string) => void
}

function DropdownSelect({ label, value, items, onChange }: DropdownSelectProps) {
  const [open, setOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    if (open) document.addEventListener('mousedown', onDocClick)
    return () => document.removeEventListener('mousedown', onDocClick)
  }, [open])

  const selected = items.find((i) => i.value === value) || items[0]

  return (
    <div ref={containerRef} className="relative">
      <label className="block text-[11px] font-semibold uppercase tracking-wider text-[#999999] mb-1.5">
        {label}
      </label>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-center justify-between gap-2 rounded-xl border border-[#2c2c2c] bg-[#161616] px-3 py-2.5 text-left text-xs font-medium text-white hover:border-[#4a4a4a] hover:bg-[#1d1d1d] transition-all cursor-pointer"
      >
        <span className="truncate">{selected?.label || value}</span>
        <ChevronDown
          size={14}
          className={`text-[#888888] flex-shrink-0 transition-transform ${open ? 'rotate-180' : ''}`}
        />
      </button>

      {open && (
        <div className="absolute left-0 right-0 z-30 mt-1.5 max-h-60 overflow-y-auto rounded-xl border border-[#303030] bg-[#171717] p-1 shadow-2xl">
          {items.map((item) => {
            const active = item.value === value
            return (
              <button
                key={item.value}
                type="button"
                onClick={() => {
                  onChange(item.value)
                  setOpen(false)
                }}
                className={`w-full flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left transition-colors cursor-pointer ${
                  active
                    ? 'bg-[#2a2a2a] text-white font-semibold'
                    : 'text-[#cccccc] hover:bg-[#222222] hover:text-white'
                }`}
              >
                <span className="truncate text-xs leading-tight">{item.label}</span>
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}

const DRAFT_STORAGE_KEY = 'rt_feedback_draft_v1'

interface FeedbackFormDraft {
  productArea: FeedbackProductArea
  category: FeedbackCategory
  severity: FeedbackSeverity
  title: string
  description: string
  stepsToReproduce: string
  showSteps: boolean
}

const readDraft = (): Partial<FeedbackFormDraft> | null => {
  try {
    const raw = localStorage.getItem(DRAFT_STORAGE_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

const writeDraft = (draft: FeedbackFormDraft) => {
  try {
    localStorage.setItem(DRAFT_STORAGE_KEY, JSON.stringify(draft))
  } catch {
    // Ignore storage quota errors
  }
}

const clearDraft = () => {
  try {
    localStorage.removeItem(DRAFT_STORAGE_KEY)
  } catch {
    // Ignore storage errors
  }
}

export function ReportIssueModal({
  isOpen,
  onClose,
  defaultProductArea = 'general',
  defaultCategory = 'bug',
  researchRunId = null,
  chatSessionId = null,
  chatMessageId = null,
  contextLabel,
  onCreated,
}: ReportIssueModalProps) {
  const navigate = useNavigate()
  const fileInputRef = useRef<HTMLInputElement>(null)

  const [options, setOptions] = useState<FeedbackOptionsResponse>(FALLBACK_OPTIONS)
  const [productArea, setProductArea] = useState<FeedbackProductArea>(defaultProductArea)
  const [category, setCategory] = useState<FeedbackCategory>(defaultCategory)
  const [severity, setSeverity] = useState<FeedbackSeverity>('medium')
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [stepsToReproduce, setStepsToReproduce] = useState('')
  const [showSteps, setShowSteps] = useState(false)
  const [files, setFiles] = useState<File[]>([])
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [createdTicket, setCreatedTicket] = useState<FeedbackTicketDetail | null>(null)

  const wasSubmittedRef = useRef(false)

  useEffect(() => {
    if (!isOpen) return
    setError(null)
    if (wasSubmittedRef.current) {
      wasSubmittedRef.current = false
      setProductArea(defaultProductArea)
      setCategory(defaultCategory)
      setSeverity('medium')
      setTitle('')
      setDescription('')
      setStepsToReproduce('')
      setShowSteps(false)
      setFiles([])
      setCreatedTicket(null)
      return
    }

    const draft = readDraft()
    if (draft) {
      setProductArea(draft.productArea ?? defaultProductArea)
      setCategory(draft.category ?? defaultCategory)
      setSeverity(draft.severity ?? 'medium')
      setTitle(draft.title ?? '')
      setDescription(draft.description ?? '')
      setStepsToReproduce(draft.stepsToReproduce ?? '')
      setShowSteps(Boolean(draft.showSteps || draft.stepsToReproduce))
    } else {
      setProductArea(defaultProductArea)
      setCategory(defaultCategory)
      setSeverity('medium')
      setTitle('')
      setDescription('')
      setStepsToReproduce('')
      setShowSteps(false)
    }
    setCreatedTicket(null)
  }, [isOpen, defaultProductArea, defaultCategory, researchRunId, chatSessionId, chatMessageId])

  useEffect(() => {
    if (!isOpen || createdTicket) return
    const hasContent = Boolean(
      title.trim() ||
        description.trim() ||
        stepsToReproduce.trim() ||
        productArea !== defaultProductArea ||
        category !== defaultCategory ||
        severity !== 'medium'
    )
    if (hasContent) {
      writeDraft({
        productArea,
        category,
        severity,
        title,
        description,
        stepsToReproduce,
        showSteps,
      })
    } else {
      clearDraft()
    }
  }, [
    isOpen,
    createdTicket,
    productArea,
    category,
    severity,
    title,
    description,
    stepsToReproduce,
    showSteps,
    defaultProductArea,
    defaultCategory,
  ])

  useEffect(() => {
    if (!isOpen) return
    let active = true
    getFeedbackOptions()
      .then((res) => {
        if (active) setOptions(res)
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [isOpen])

  useEffect(() => {
    if (!isOpen) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !submitting) onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [isOpen, submitting, onClose])

  const previews = useMemo(() => {
    return files.map((file) => ({
      file,
      url: file.type.startsWith('image/') ? URL.createObjectURL(file) : null,
    }))
  }, [files])

  useEffect(() => {
    return () => {
      previews.forEach((p) => {
        if (p.url) URL.revokeObjectURL(p.url)
      })
    }
  }, [previews])

  if (!isOpen) return null

  const maxAttachments = options.max_attachments || 3
  const maxBytes = (options.max_file_size_mb || 5) * 1024 * 1024

  const handleFilesSelected = (incoming: FileList | null) => {
    if (!incoming) return
    setError(null)
    const next = [...files]
    for (const f of Array.from(incoming)) {
      if (next.length >= maxAttachments) {
        setError(`You can attach at most ${maxAttachments} files per ticket.`)
        break
      }
      if (!options.allowed_mime_types.includes(f.type)) {
        setError(`Unsupported file type "${f.type || f.name}". Allowed: PNG, JPEG, WebP, TXT, JSON.`)
        continue
      }
      if (f.size === 0) {
        setError(`File "${f.name}" is empty.`)
        continue
      }
      if (f.size > maxBytes) {
        setError(`"${f.name}" exceeds the ${options.max_file_size_mb} MB size limit.`)
        continue
      }
      next.push(f)
    }
    setFiles(next)
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  const removeFile = (index: number) => {
    setFiles((prev) => prev.filter((_, idx) => idx !== index))
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)

    if (title.trim().length < 3) {
      setError('Please enter a short summary title (at least 3 characters).')
      return
    }
    if (description.trim().length < 5) {
      setError('Please describe the issue or feedback (at least 5 characters).')
      return
    }

    const formData = new FormData()
    formData.append('title', title.trim())
    formData.append('description', description.trim())
    formData.append('category', category)
    formData.append('severity', severity)
    formData.append('product_area', productArea)
    formData.append('page_url', window.location.pathname + window.location.search)

    if (stepsToReproduce.trim()) {
      formData.append('steps_to_reproduce', stepsToReproduce.trim())
    }
    if (researchRunId) formData.append('research_run_id', researchRunId)
    if (chatSessionId) formData.append('chat_session_id', chatSessionId)
    if (chatMessageId) formData.append('chat_message_id', chatMessageId)

    formData.append(
      'client_metadata',
      JSON.stringify({
        userAgent: navigator.userAgent,
        viewport: `${window.innerWidth}x${window.innerHeight}`,
      })
    )

    files.forEach((f) => formData.append('files', f))

    setSubmitting(true)
    try {
      const ticket = await createFeedbackTicket(formData)
      clearDraft()
      wasSubmittedRef.current = true
      setFiles([])
      setCreatedTicket(ticket)
      onCreated?.(ticket)
    } catch (err: any) {
      const msg =
        err?.response?.data?.detail ||
        err?.message ||
        'Failed to submit feedback ticket. Please try again.'
      setError(typeof msg === 'string' ? msg : JSON.stringify(msg))
    } finally {
      setSubmitting(false)
    }
  }

  return createPortal(
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center bg-black/75 backdrop-blur-sm p-4"
      onClick={() => !submitting && onClose()}
    >
      <div
        className="w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-2xl border border-[#2a2a2a] bg-[#111111] text-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="sticky top-0 z-20 flex items-center justify-between border-b border-[#222222] bg-[#111111]/95 backdrop-blur px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-[#2e2e2e] bg-[#1a1a1a] text-zinc-200">
              <Flag size={16} />
            </div>
            <div>
              <h2
                className="text-sm font-bold tracking-[0.14em] uppercase text-white"
                style={{ fontFamily: "'Space Grotesk', sans-serif" }}
              >
                Report Issue / Feedback
              </h2>
              <p className="text-xs text-[#8e8e93]">
                Creates a tracked support ticket synced with our team
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => !submitting && onClose()}
            className="rounded-lg p-1.5 text-[#888888] hover:bg-[#1f1f1f] hover:text-white transition-colors cursor-pointer"
            aria-label="Close modal"
          >
            <X size={18} />
          </button>
        </div>

        {/* Success View */}
        {createdTicket ? (
          <div className="p-6 sm:p-8 space-y-5">
            <div className="flex items-start gap-4 rounded-xl border border-emerald-500/25 bg-emerald-500/10 p-4">
              <CheckCircle2 size={22} className="text-emerald-400 flex-shrink-0 mt-0.5" />
              <div className="space-y-1">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-sm font-semibold text-white">
                    Ticket {createdTicket.ticket_number} submitted
                  </span>
                  <span className="rounded-full border border-emerald-500/30 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-300">
                    {createdTicket.status.replace('_', ' ')}
                  </span>
                </div>
                <p className="text-xs text-[#d4d4d8] leading-relaxed">
                  Your report <span className="text-white font-medium">"{createdTicket.title}"</span> has been saved
                  with {createdTicket.attachments.length} attachment(s). You can track progress and replies anytime in{' '}
                  <span className="text-white font-medium">My Tickets & Feedback</span>.
                </p>
              </div>
            </div>

            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-xl border border-[#2e2e2e] bg-[#1a1a1a] px-4 py-2 text-xs font-semibold text-[#cccccc] hover:border-[#4a4a4a] hover:bg-[#242424] hover:text-white transition-all cursor-pointer"
              >
                Close
              </button>
              <button
                type="button"
                onClick={() => {
                  onClose()
                  navigate(`/feedback?ticket=${createdTicket.id}`)
                }}
                className="inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2 text-xs font-semibold text-black hover:bg-zinc-200 transition-all cursor-pointer"
              >
                <Ticket size={14} />
                <span>View Ticket {createdTicket.ticket_number}</span>
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="p-6 space-y-5">
            {/* Context Chip */}
            {(contextLabel || researchRunId || chatSessionId) && (
              <div className="flex items-center gap-2 rounded-xl border border-[#282828] bg-[#161616] px-3.5 py-2.5 text-xs text-[#b4b4bc]">
                <Paperclip size={13} className="text-zinc-400 flex-shrink-0" />
                <span className="truncate">
                  {contextLabel ||
                    (researchRunId
                      ? `Linked to Research Run (${researchRunId.slice(0, 8)}...)`
                      : chatMessageId
                        ? `Linked to Chat Message (${chatMessageId.slice(0, 8)}...)`
                        : `Linked to Chat Session (${chatSessionId?.slice(0, 8)}...)`)}
                </span>
              </div>
            )}

            {/* Custom Sleek Dropdowns */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
              <DropdownSelect
                label="Product Area"
                value={productArea}
                items={options.product_areas}
                onChange={(val) => setProductArea(val as FeedbackProductArea)}
              />
              <DropdownSelect
                label="Issue Type"
                value={category}
                items={options.categories}
                onChange={(val) => setCategory(val as FeedbackCategory)}
              />
              <DropdownSelect
                label="Severity"
                value={severity}
                items={options.severities}
                onChange={(val) => setSeverity(val as FeedbackSeverity)}
              />
            </div>

            {/* Title */}
            <div>
              <label className="block text-[11px] font-semibold uppercase tracking-wider text-[#999999] mb-1.5">
                Summary Title <span className="text-red-400">*</span>
              </label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                maxLength={200}
                placeholder="Short summary of the bug or feedback..."
                className="w-full rounded-xl border border-[#2c2c2c] bg-[#161616] px-3.5 py-2.5 text-sm text-white placeholder-[#666666] hover:border-[#3e3e3e] focus:border-[#5a5a5a] focus:outline-none transition-colors"
                required
              />
            </div>

            {/* Description */}
            <div>
              <label className="block text-[11px] font-semibold uppercase tracking-wider text-[#999999] mb-1.5">
                Description <span className="text-red-400">*</span>
              </label>
              <textarea
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                rows={4}
                maxLength={8000}
                placeholder="What happened? What did you expect instead?"
                className="w-full rounded-xl border border-[#2c2c2c] bg-[#161616] px-3.5 py-2.5 text-sm text-white placeholder-[#666666] hover:border-[#3e3e3e] focus:border-[#5a5a5a] focus:outline-none resize-y transition-colors"
                required
              />
            </div>

            {/* Interactive Steps to Reproduce */}
            <div className="rounded-xl border border-[#242424] bg-[#141414] p-3">
              <button
                type="button"
                onClick={() => setShowSteps((v) => !v)}
                className="w-full flex items-center justify-between text-left text-xs font-medium text-[#b4b4bc] hover:text-white transition-colors cursor-pointer"
              >
                <span className="inline-flex items-center gap-2">
                  <ListOrdered size={14} className="text-[#888888]" />
                  <span>Steps to Reproduce (Optional)</span>
                </span>
                <span className="text-[11px] text-[#777777]">
                  {showSteps ? 'Hide' : 'Add steps'}
                </span>
              </button>
              {showSteps && (
                <div className="mt-2.5 space-y-2">
                  <div className="flex items-center justify-between text-[11px] text-[#777777]">
                    <span>List the exact steps so we can reproduce the issue quickly.</span>
                    {!stepsToReproduce && (
                      <button
                        type="button"
                        onClick={() =>
                          setStepsToReproduce('1. Opened \n2. Clicked \n3. Expected vs Actual: ')
                        }
                        className="text-sky-400 hover:text-sky-300 underline underline-offset-2 cursor-pointer"
                      >
                        Insert template
                      </button>
                    )}
                  </div>
                  <textarea
                    value={stepsToReproduce}
                    onChange={(e) => setStepsToReproduce(e.target.value)}
                    rows={3}
                    placeholder={'1. Opened Research / Chat\n2. Submitted query...\n3. Observed unexpected output'}
                    className="w-full rounded-xl border border-[#2c2c2c] bg-[#101010] px-3.5 py-2.5 text-xs text-white placeholder-[#555555] focus:border-[#5a5a5a] focus:outline-none resize-y"
                  />
                </div>
              )}
            </div>

            {/* Screenshots / Attachments */}
            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="text-[11px] font-semibold uppercase tracking-wider text-[#999999]">
                  Screenshots / Logs (Optional)
                </label>
                <span className="text-[11px] text-[#777777]">
                  {files.length}/{maxAttachments} files · Max {options.max_file_size_mb} MB each
                </span>
              </div>

              <input
                ref={fileInputRef}
                type="file"
                multiple
                accept="image/png,image/jpeg,image/webp,text/plain,application/json"
                onChange={(e) => handleFilesSelected(e.target.files)}
                className="hidden"
              />

              {files.length < maxAttachments && (
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="w-full flex items-center justify-center gap-2 rounded-xl border border-dashed border-[#333333] bg-[#151515] px-4 py-3 text-xs text-[#b4b4bc] hover:border-[#555555] hover:bg-[#1a1a1a] hover:text-white transition-all cursor-pointer"
                >
                  <ImagePlus size={15} />
                  <span>Attach screenshots (PNG, JPEG, WebP) or log files (.txt, .json)</span>
                </button>
              )}

              {previews.length > 0 && (
                <div className="mt-3 grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                  {previews.map((item, idx) => (
                    <div
                      key={`${item.file.name}-${idx}`}
                      className="relative flex items-center gap-2.5 rounded-xl border border-[#282828] bg-[#161616] p-2"
                    >
                      {item.url ? (
                        <img
                          src={item.url}
                          alt={item.file.name}
                          className="h-10 w-10 rounded-lg object-cover border border-[#2c2c2c] flex-shrink-0"
                        />
                      ) : (
                        <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-[#2c2c2c] bg-[#1f1f1f] text-zinc-400 flex-shrink-0">
                          <FileText size={16} />
                        </div>
                      )}
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-[11px] font-medium text-white">
                          {item.file.name}
                        </p>
                        <p className="text-[10px] text-[#777777]">
                          {formatBytes(item.file.size)}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => removeFile(idx)}
                        className="rounded-md p-1 text-[#777777] hover:bg-[#262626] hover:text-red-400 transition-colors cursor-pointer"
                        title="Remove attachment"
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {error && (
              <div className="flex items-start gap-2 rounded-xl border border-red-500/30 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-300">
                <AlertCircle size={15} className="flex-shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            {/* Footer */}
            <div className="flex items-center justify-end gap-3 border-t border-[#222222] pt-4">
              <button
                type="button"
                onClick={onClose}
                disabled={submitting}
                className="rounded-xl border border-[#2e2e2e] bg-[#181818] px-4 py-2 text-xs font-semibold text-[#cccccc] hover:border-[#4a4a4a] hover:bg-[#242424] hover:text-white transition-all disabled:opacity-50 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="inline-flex items-center gap-2 rounded-xl bg-white px-5 py-2 text-xs font-semibold text-black hover:bg-zinc-200 hover:shadow-lg transition-all disabled:opacity-60 cursor-pointer"
              >
                {submitting && <Loader2 size={14} className="animate-spin" />}
                <span>{submitting ? 'Submitting...' : 'Submit Ticket'}</span>
              </button>
            </div>
          </form>
        )}
      </div>
    </div>,
    document.body
  )
}
