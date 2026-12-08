import { useState, useEffect, useRef, useCallback } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import {
  Edit2,
  Check,
  X,
  AlertCircle,
  Loader2,
  ChevronDown,
  Archive,
  ArchiveRestore,
  Calendar,
  Flag,
  MessageSquare,
} from 'lucide-react'
import {
  getAvailableVideos,
  getChatSession,
  listChatSessions,
  createChatSession,
  renameChatSession,
  archiveChatSession,
  createShareLink,
  revokeShareLink,
  streamMessage,
  getChatGreeting,
  updateSessionScope,
  type AvailableVideo,
  type VideoScopeMode,
  type ChatMessage,
  type ChatSession,
  type ChatSessionDetail,
  type SSEStatusEvent,
} from '../api/chat'
import { ChatMessageItem } from '../components/chat/ChatMessageItem'
import { ChatInput } from '../components/chat/ChatInput'
import { ShareConversationModal } from '../components/chat/ShareConversationModal'
import { ReportIssueModal } from '../components/feedback/ReportIssueModal'



const RECENT_CHATS_COLLAPSED_KEY = 'rt_recent_chats_collapsed_v1'

const readRecentChatsCollapsed = (): boolean => {
  try {
    return localStorage.getItem(RECENT_CHATS_COLLAPSED_KEY) === 'true'
  } catch {
    return false
  }
}

function formatRelativeTime(iso?: string | null): string {
  if (!iso) return ''
  const date = new Date(iso)
  if (isNaN(date.getTime())) return ''
  const diffSec = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000))
  if (diffSec < 60) return 'just now'
  const diffMin = Math.floor(diffSec / 60)
  if (diffMin < 60) return `${diffMin}m ago`
  const diffHr = Math.floor(diffMin / 60)
  if (diffHr < 24) return `${diffHr}h ago`
  const diffDay = Math.floor(diffHr / 24)
  if (diffDay < 7) return `${diffDay}d ago`
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

function ChatSkeletonLoader() {
  return (
    <div className="flex-1 min-h-0 w-full overflow-y-auto custom-scrollbar animate-fade-in">
      <div className="w-full max-w-5xl mx-auto px-4 py-6 space-y-6">
        <style>{`
          @keyframes chatShimmer {
            0% { background-position: -200% 0; }
            100% { background-position: 200% 0; }
          }
          .chat-shimmer {
            background: linear-gradient(90deg, #161616 25%, #232326 50%, #161616 75%);
            background-size: 200% 100%;
            animation: chatShimmer 1.5s infinite linear;
          }
        `}</style>

        {/* Centered date pill skeleton */}
        <div className="flex justify-center pt-1 pb-2">
          <div className="h-7 w-52 rounded-full border border-[#222222] chat-shimmer" />
        </div>

        {/* User prompt bubble skeleton (right) */}
        <div className="flex justify-end">
          <div className="w-64 sm:w-80 rounded-2xl border border-[#242424] bg-[#121212] p-4 space-y-2">
            <div className="h-3.5 w-full rounded chat-shimmer" />
            <div className="h-3.5 w-2/3 rounded chat-shimmer" />
          </div>
        </div>

        {/* Assistant response card skeleton (left) */}
        <div className="max-w-3xl rounded-2xl border border-[#222222] bg-[#101010] p-6 space-y-3.5">
          <div className="flex items-center gap-2.5 pb-1">
            <div className="h-5 w-5 rounded-md chat-shimmer" />
            <div className="h-3 w-28 rounded chat-shimmer" />
          </div>
          <div className="h-3.5 w-full rounded chat-shimmer" />
          <div className="h-3.5 w-11/12 rounded chat-shimmer" />
          <div className="h-3.5 w-4/5 rounded chat-shimmer" />
          <div className="h-3.5 w-3/5 rounded chat-shimmer" />
        </div>

        {/* Second user prompt bubble skeleton (right) */}
        <div className="flex justify-end">
          <div className="w-52 sm:w-64 rounded-2xl border border-[#242424] bg-[#121212] p-3.5 space-y-2">
            <div className="h-3.5 w-4/5 rounded chat-shimmer" />
          </div>
        </div>

        {/* Second assistant response skeleton */}
        <div className="max-w-2xl rounded-2xl border border-[#222222] bg-[#101010] p-5 space-y-3">
          <div className="h-3.5 w-10/12 rounded chat-shimmer" />
          <div className="h-3.5 w-3/4 rounded chat-shimmer" />
          <div className="h-3.5 w-1/2 rounded chat-shimmer" />
        </div>
      </div>
    </div>
  )
}

function formatChatCreationDate(dateString?: string | null): string {
  if (!dateString) return ''
  const date = new Date(dateString)
  if (isNaN(date.getTime())) return ''
  const dateFormatted = date.toLocaleDateString(undefined, {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
  const timeFormatted = date.toLocaleTimeString(undefined, {
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
  })
  return `${dateFormatted} at ${timeFormatted}`
}

export default function Chat() {
  const { sessionId } = useParams<{ sessionId?: string }>()
  // Reset state on global 'chat:new' event
  useEffect(() => {
    const handleNew = () => {
      setSession(null)
      setMessages([])
      setInput('')
      setError(null)
      setScopeMode('none')
      setSelectedVideo(null)
      setExecutionStatus(null)
    }
    window.addEventListener('chat:new', handleNew)
    return () => window.removeEventListener('chat:new', handleNew)
  }, [])

  const navigate = useNavigate()
  const { user } = useAuth()

  const [greeting, setGreeting] = useState<string>('')

  const [availableVideos, setAvailableVideos] = useState<AvailableVideo[]>([])
  const [scopeMode, setScopeMode] = useState<VideoScopeMode>('none')
  const [selectedVideo, setSelectedVideo] = useState<AvailableVideo | null>(null)
  const [session, setSession] = useState<ChatSessionDetail | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [webSearchActive, setWebSearchActive] = useState(false)
  const [searchStatus, setSearchStatus] = useState<string | null>(null)
  const [executionStatus, setExecutionStatus] = useState<SSEStatusEvent | null>(null)
  const [loadingSession, setLoadingSession] = useState(false)
  const [isStreaming, setIsStreaming] = useState(false)
  const [streamingText, setStreamingText] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [reportModalOpen, setReportModalOpen] = useState(false)
  const [reportMessageId, setReportMessageId] = useState<string | null>(null)
  const [recentChats, setRecentChats] = useState<ChatSession[]>([])
  const [recentChatsCollapsed, setRecentChatsCollapsed] = useState<boolean>(() =>
    readRecentChatsCollapsed()
  )

  useEffect(() => {
    if (sessionId) return
    let active = true
    listChatSessions(false, false)
      .then((res) => {
        if (active) setRecentChats(res.sessions || [])
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [sessionId])

  const toggleRecentChatsCollapsed = () => {
    setRecentChatsCollapsed((prev) => {
      const next = !prev
      try {
        localStorage.setItem(RECENT_CHATS_COLLAPSED_KEY, String(next))
      } catch {
        // Ignore storage quota errors
      }
      return next
    })
  }

  const visibleRecentChats = recentChats.slice(0, 3)

  // Claude/ChatGPT-style personalized greeting from backend API
  const fetchGreeting = useCallback(async () => {
    try {
      const userFirst = user?.full_name?.split(' ')[0] || user?.username || undefined
      const data = await getChatGreeting(userFirst)
      if (data?.greeting) {
        setGreeting(data.greeting)
      }
    } catch (err) {
      console.debug('Failed to fetch chat greeting:', err)
    }
  }, [user])

  useEffect(() => {
    if (messages.length === 0 && !isStreaming) {
      void fetchGreeting()
    }
  }, [sessionId, messages.length, isStreaming, fetchGreeting])

  // Title editing state
  const [editingTitle, setEditingTitle] = useState(false)
  const [shareModalOpen, setShareModalOpen] = useState(false)
  const [shareLoading, setShareLoading] = useState(false)
  const [shareUrl, setShareUrl] = useState<string | null>(null)
  const [shareCopied, setShareCopied] = useState(false)
  const [titleInput, setTitleInput] = useState('')

  const messagesEndRef = useRef<HTMLDivElement>(null)
  // Set to the new session ID when we create a session ourselves to prevent
  // the load-session effect from clearing our optimistic messages mid-stream.
  const justCreatedSessionRef = useRef<string | null>(null)

  // User scroll position tracking (isAtBottom)
  const isAtBottomRef = useRef(true)
  const isStreamingRef = useRef(false)
  isStreamingRef.current = isStreaming
  const [showScrollBottomBtn, setShowScrollBottomBtn] = useState(false)

  // Token streaming animation buffer refs
  const rawStreamBufferRef = useRef('')
  const animatedTextRef = useRef('')
  const streamRafIdRef = useRef<number | null>(null)
  const isStreamActiveRef = useRef(false)
  const streamingStartTimeRef = useRef<string | null>(null)
  const abortControllerRef = useRef<AbortController | null>(null)

  const messagesContainerRef = useRef<HTMLDivElement>(null)

  // Track message container scroll position
  const handleContainerScroll = useCallback(() => {
    const el = messagesContainerRef.current
    if (!el) return
    const isNearBottom = el.scrollHeight - el.scrollTop - el.clientHeight <= 140
    isAtBottomRef.current = isNearBottom
    setShowScrollBottomBtn(!isNearBottom && (messages.length > 0 || isStreamingRef.current))
  }, [messages.length])

  // Scroll to bottom of message container
  const scrollToBottom = useCallback((smooth = true) => {
    const el = messagesContainerRef.current
    if (!el) return
    isAtBottomRef.current = true
    setShowScrollBottomBtn(false)
    el.scrollTo({
      top: el.scrollHeight,
      behavior: smooth ? 'smooth' : 'instant',
    })
  }, [])

  // Auto-scroll when messages change or session finishes loading
  useEffect(() => {
    if (!isStreaming && !loadingSession) {
      const timer = setTimeout(() => {
        scrollToBottom(false)
      }, 50)
      return () => clearTimeout(timer)
    }
  }, [sessionId, messages.length, loadingSession, isStreaming, scrollToBottom])

  // Cleanup animation frame on unmount
  useEffect(() => {
    return () => {
      if (streamRafIdRef.current) {
        cancelAnimationFrame(streamRafIdRef.current)
      }
    }
  }, [])

  // Load available researched videos
  useEffect(() => {
    const fetchVideos = async () => {
      try {
        const res = await getAvailableVideos()
        setAvailableVideos(res.videos)
      } catch (err) {
        console.error('Failed to load available videos:', err)
      }
    }
    void fetchVideos()
  }, [])

  const sessionCacheRef = useRef<Record<string, ChatSessionDetail>>({})
  const activeSessionReqRef = useRef<string | null>(null)

  const applyLoadedSession = useCallback(
    (data: ChatSessionDetail) => {
      setSession(data)
      setMessages(data.messages || [])
      setTitleInput(data.title || 'Chat Session')
      if (data.scope_mode === 'all') {
        setScopeMode('all')
        setSelectedVideo(null)
      } else if (data.scope_mode === 'video' || data.video_id) {
        setScopeMode('video')
        if (data.video_id && availableVideos.length > 0) {
          const match = availableVideos.find((v) => v.db_id === data.video_id)
          if (match) setSelectedVideo(match)
        }
      } else {
        setScopeMode('none')
        setSelectedVideo(null)
      }
    },
    [availableVideos]
  )

  // Keep selectedVideo in sync if availableVideos finishes loading after session
  useEffect(() => {
    if (session?.video_id && availableVideos.length > 0 && !selectedVideo) {
      const match = availableVideos.find((v) => v.db_id === session.video_id)
      if (match) setSelectedVideo(match)
    }
  }, [session?.video_id, availableVideos, selectedVideo])

  // Load session when sessionId changes (cached for instant switches, shimmer skeleton otherwise)
  useEffect(() => {
    if (!sessionId) {
      activeSessionReqRef.current = null
      setSession(null)
      setMessages([])
      return
    }

    if (justCreatedSessionRef.current === sessionId) {
      return
    }

    activeSessionReqRef.current = sessionId
    const cached = sessionCacheRef.current[sessionId]
    if (cached) {
      applyLoadedSession(cached)
      setLoadingSession(false)
      setError(null)
      return
    }

    const load = async () => {
      setLoadingSession(true)
      setError(null)
      try {
        const data = await getChatSession(sessionId)
        sessionCacheRef.current[sessionId] = data
        if (activeSessionReqRef.current === sessionId) {
          applyLoadedSession(data)
        }
      } catch (err) {
        console.error('Failed to fetch session:', err)
        if (activeSessionReqRef.current === sessionId) {
          setError('Failed to load this chat session. It may have been deleted.')
        }
      } finally {
        if (activeSessionReqRef.current === sessionId) {
          setLoadingSession(false)
        }
      }
    }

    void load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId])

  // Keep cached session messages fresh after streaming/sending
  useEffect(() => {
    if (session?.id && !isStreaming) {
      sessionCacheRef.current[session.id] = { ...session, messages }
    }
  }, [session, messages, isStreaming])



  // Toggle archive status
  const handleToggleArchive = async () => {
    if (!session) return
    try {
      const updated = await archiveChatSession(session.id)
      setSession((prev) => (prev ? { ...prev, is_archived: updated.is_archived } : null))
      window.dispatchEvent(new Event('chat:updated'))
    } catch {
      alert('Failed to update archive status.')
    }
  }

  // Open share modal & generate public link
  const handleOpenShare = useCallback(async () => {
    if (!session) return
    setShareModalOpen(true)
    setShareLoading(true)
    try {
      const res = await createShareLink(session.id)
      const fullUrl = `${window.location.origin}${res.share_url}`
      setShareUrl(fullUrl)
      setSession((prev) => (prev ? { ...prev, is_shared: true, share_token: res.share_token } : null))
      window.dispatchEvent(new Event('chat:updated'))
    } catch {
      alert('Failed to generate share link.')
    } finally {
      setShareLoading(false)
    }
  }, [session])

  useEffect(() => {
    const onOpenShare = () => {
      void handleOpenShare()
    }
    window.addEventListener('chat:open-share', onOpenShare)
    return () => window.removeEventListener('chat:open-share', onOpenShare)
  }, [handleOpenShare])

  // Copy share URL
  const handleCopyShareUrl = () => {
    if (!shareUrl) return
    void navigator.clipboard.writeText(shareUrl).then(() => {
      setShareCopied(true)
      setTimeout(() => setShareCopied(false), 2000)
    })
  }

  // Revoke share link
  const handleRevokeShare = async () => {
    if (!session) return
    try {
      await revokeShareLink(session.id)
      setSession((prev) => (prev ? { ...prev, is_shared: false } : null))
      setShareUrl(null)
      setShareModalOpen(false)
      window.dispatchEvent(new Event('chat:updated'))
    } catch {
      alert('Failed to revoke share link.')
    }
  }

  // Rename current chat
  const handleRename = async () => {
    if (!session || !titleInput.trim()) return
    try {
      const updated = await renameChatSession(session.id, titleInput.trim())
      setSession((prev) => (prev ? { ...prev, title: updated.title } : null))
      setEditingTitle(false)
      window.dispatchEvent(new Event('chat:updated'))
    } catch {
      alert('Failed to rename session.')
    }
  }

  // Update video scope: immediately persist to backend if session is active
  const handleSelectScope = async (mode: VideoScopeMode, video: AvailableVideo | null) => {
    setScopeMode(mode)
    setSelectedVideo(video)
    const activeSessionId = sessionId || session?.id
    if (activeSessionId) {
      try {
        const updated = await updateSessionScope(activeSessionId, mode, video ? video.db_id : null)
        setSession((prev) => prev ? { ...prev, scope_mode: updated.scope_mode, video_id: updated.video_id } : null)
        window.dispatchEvent(new Event('chat:updated'))
      } catch (err) {
        console.error('Failed to update session scope:', err)
      }
    }
  }

  // Submit message and stream response
  const handleSubmit = async (customPrompt?: string) => {
    const textToSend = (customPrompt || input).trim()
    if (!textToSend || isStreaming) return

    setInput('')
    setError(null)

    if (session?.is_archived) {
      setSession((prev) => (prev ? { ...prev, is_archived: false } : null))
      window.dispatchEvent(new Event('chat:updated'))
    }

    let currentSessionId = sessionId || session?.id



    // Build the optimistic user message upfront so we can display it

    // immediately, even before navigate() triggers a re-render.

    const tempUserMsg: ChatMessage = {

      id: `temp-${Date.now()}`,

      session_id: currentSessionId ?? 'pending',

      role: 'user',

      content: textToSend,

      sources: null,

      created_at: streamingStartTimeRef.current || new Date().toISOString(),

    }



    // If no session exists yet, create one

    if (!currentSessionId) {

      try {

        const titleGen = textToSend.length > 45 ? `${textToSend.slice(0, 45)}...` : textToSend

        const newSession = await createChatSession({
          title: titleGen,
          scope_mode: scopeMode,
          video_id: scopeMode === 'video' ? (selectedVideo?.db_id || null) : null,
        })

        currentSessionId = newSession.id

        tempUserMsg.session_id = newSession.id



        // Mark as freshly-created so the session-load useEffect does NOT

        // clear our optimistic messages or interrupt the ongoing stream.

        justCreatedSessionRef.current = newSession.id

        setSession({ ...newSession, messages: [] })



        // Set streaming state + optimistic message BEFORE navigate() so that

        // when React re-renders due to the URL change, isStreaming=true and

        // messages is non-empty - shows the message thread instead of the

        // empty welcome screen.

        setMessages([tempUserMsg])

        setIsStreaming(true)

        setStreamingText('')



        // Update the browser URL without unmounting the component or interrupting streaming
        window.history.replaceState(null, '', `/chat/${newSession.id}`)
        window.dispatchEvent(new Event('chat:updated'))

      } catch {

        setError('Failed to initialize chat session. Please try again.')

        return

      }

    } else {

      // Existing session - append message and start streaming

      setMessages((prev) => [...prev, tempUserMsg])

      setIsStreaming(true)

      setStreamingText('')

    }



    // Initialize token stream buffer
    rawStreamBufferRef.current = ''
    animatedTextRef.current = ''
    isStreamActiveRef.current = true
    streamingStartTimeRef.current = new Date().toISOString()
    setIsStreaming(true)
    setStreamingText('')
    // Smooth scroll down to optimistic message
    setTimeout(() => scrollToBottom(true), 60)

    const controller = new AbortController()
    abortControllerRef.current = controller

    await streamMessage(
      currentSessionId,
      textToSend,
      {
        onStatus: (status) => {
          setExecutionStatus(status)
          setSearchStatus(status.message)
        },
        onUser: (userEvent) => {
        // Replace temp ID with actual DB ID
        setMessages((prev) =>
          prev.map((m) => (m.id === tempUserMsg.id ? { ...m, id: userEvent.id } : m))
        )
      },
      onDelta: (token) => {
        setSearchStatus(null)
        setExecutionStatus((prev) => {
          if (prev?.status === 'searching' || prev?.status === 'scraping') {
            return null
          }
          return prev
        })
        rawStreamBufferRef.current += token

        // Start RAF smooth token reveal loop if not active
        if (!streamRafIdRef.current) {
          const tick = () => {
            const target = rawStreamBufferRef.current
            const current = animatedTextRef.current

            if (current.length < target.length) {
              const remaining = target.length - current.length

              // Dynamic fluid pacing:
              // For small buffers, reveal 1-2 characters per frame for a gorgeous 60fps typewriter feel.
              // For bursts, scale up smoothly to prevent any lag.
              let step = 1
              if (remaining > 100) {
                step = Math.ceil(remaining / 3)
              } else if (remaining > 50) {
                step = Math.ceil(remaining / 5)
              } else if (remaining > 20) {
                step = 3
              } else if (remaining > 6) {
                step = 2
              } else {
                step = 1
              }

              const nextText = target.slice(0, current.length + step)
              animatedTextRef.current = nextText
              setStreamingText(nextText)

              // Pin to bottom with instant behavior — zero screen vibration or oscillation!
              if (isAtBottomRef.current && messagesContainerRef.current) {
              messagesContainerRef.current.scrollTop = messagesContainerRef.current.scrollHeight
            }
            }

            if (isStreamActiveRef.current || animatedTextRef.current.length < rawStreamBufferRef.current.length) {
              streamRafIdRef.current = requestAnimationFrame(tick)
            } else {
              streamRafIdRef.current = null
            }
          }

          streamRafIdRef.current = requestAnimationFrame(tick)
        }
      },
      onDone: (doneEvent) => {
        setSearchStatus(null)
        isStreamActiveRef.current = false

        // Drain any remaining buffered tokens smoothly, then commit the message
        const finalize = () => {
          if (animatedTextRef.current.length < rawStreamBufferRef.current.length) {
            const step = Math.max(15, Math.ceil((rawStreamBufferRef.current.length - animatedTextRef.current.length) / 2))
            const nextText = rawStreamBufferRef.current.slice(0, animatedTextRef.current.length + step)
            animatedTextRef.current = nextText
            setStreamingText(nextText)
            if (isAtBottomRef.current && messagesContainerRef.current) {
              messagesContainerRef.current.scrollTop = messagesContainerRef.current.scrollHeight
            }
            requestAnimationFrame(finalize)
            return
          }

          if (streamRafIdRef.current) {
            cancelAnimationFrame(streamRafIdRef.current)
            streamRafIdRef.current = null
          }

          setExecutionStatus(null)
          const assistantMsg: ChatMessage = {
            id: doneEvent.id,
            session_id: currentSessionId!,
            role: 'assistant',
            content: rawStreamBufferRef.current,
            sources: doneEvent.sources,
            created_at: doneEvent.created_at,
            sandbox_executed: doneEvent.sandbox_executed,
            artifacts_count: doneEvent.artifacts_count,
            images_count: doneEvent.images_count,
            webhook_delivered: doneEvent.webhook_delivered,
          }
          setMessages((prev) => [...prev, assistantMsg])
          setIsStreaming(false)
          setStreamingText('')
          rawStreamBufferRef.current = ''
          animatedTextRef.current = ''
          streamingStartTimeRef.current = null
          justCreatedSessionRef.current = currentSessionId
          abortControllerRef.current = null
          window.dispatchEvent(new Event('chat:updated'))
          navigate(`/chat/${currentSessionId}`, { replace: true })
        }

        requestAnimationFrame(finalize)
      },
      onError: (errMsg) => {
        setSearchStatus(null)
        setExecutionStatus(null)
        abortControllerRef.current = null
        isStreamActiveRef.current = false
        if (streamRafIdRef.current) {
          cancelAnimationFrame(streamRafIdRef.current)
          streamRafIdRef.current = null
        }
        console.error('Streaming error:', errMsg)
        setError(`Error: ${errMsg}`)
        setIsStreaming(false)
        setStreamingText('')
        rawStreamBufferRef.current = ''
        animatedTextRef.current = ''
        streamingStartTimeRef.current = null
        justCreatedSessionRef.current = null
      },
    }, scopeMode === 'video' ? (selectedVideo ? selectedVideo.db_id : null) : null, controller.signal, webSearchActive, scopeMode)
  }

  const handleStop = useCallback(() => {
    if (!isStreamingRef.current && !isStreaming) return

    // 1. Abort network request immediately
    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
      abortControllerRef.current = null
    }
    setSearchStatus(null)
    setExecutionStatus(null)

    // 2. Stop RAF reveal loop
    isStreamActiveRef.current = false
    if (streamRafIdRef.current) {
      cancelAnimationFrame(streamRafIdRef.current)
      streamRafIdRef.current = null
    }

    // 3. Keep whatever partial text has been streamed so far
    const stoppedText = rawStreamBufferRef.current || animatedTextRef.current
    const activeSessionId = sessionId || session?.id || justCreatedSessionRef.current

    if (stoppedText.trim() && activeSessionId) {
      const stoppedMsg: ChatMessage = {
        id: `stopped-${Date.now()}`,
        session_id: activeSessionId,
        role: 'assistant',
        content: stoppedText,
        sources: null,
        created_at: streamingStartTimeRef.current || new Date().toISOString(),
      }
      setMessages((prev) => [...prev, stoppedMsg])
    }

    // 4. Reset streaming state cleanly
    setIsStreaming(false)
    setStreamingText('')
    rawStreamBufferRef.current = ''
    animatedTextRef.current = ''
    streamingStartTimeRef.current = null

    if (activeSessionId) {
      window.dispatchEvent(new Event('chat:updated'))
    }
  }, [isStreaming, sessionId, session?.id])
  return (
    <div className="flex flex-col h-full min-h-0 w-full overflow-hidden max-w-full">
      {/* Header Bar */}
      {Boolean(session?.title && session?.title !== 'Interactive AI Research Chat') && (
        <header className="flex-shrink-0 w-full border-b border-[#1c1c1c] pt-14 sm:pt-4 pb-3">
          <div className="w-full max-w-5xl mx-auto px-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              {editingTitle ? (
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    value={titleInput}
                    onChange={(e) => setTitleInput(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && void handleRename()}
                    className="rounded bg-[#1a1a1a] border border-[#333333] px-2 py-1 text-sm font-semibold text-white focus:border-[#555555] focus:outline-none"
                    autoFocus
                  />
                  <button
                    onClick={() => void handleRename()}
                    className="p-1 text-emerald-400 hover:text-emerald-300"
                  >
                    <Check size={14} />
                  </button>
                  <button
                    onClick={() => setEditingTitle(false)}
                    className="p-1 text-[#888888] hover:text-white"
                  >
                    <X size={14} />
                  </button>
                </div>
              ) : (
                <div className="flex items-center gap-2">
                  <h1 className="text-base sm:text-lg font-bold tracking-tight text-white line-clamp-1">
                    {session?.title}
                  </h1>
                  <button
                    onClick={() => {
                      setTitleInput(session?.title || '')
                      setEditingTitle(true)
                    }}
                    className="text-[#666666] hover:text-white transition-colors"
                    title="Rename session"
                  >
                    <Edit2 size={12} />
                  </button>
                </div>
              )}
            </div>
            <button
              type="button"
              onClick={() => {
                setReportMessageId(null)
                setReportModalOpen(true)
              }}
              className="inline-flex items-center gap-2 rounded-xl border border-[#282828] bg-[#141414] px-3 py-1.5 text-xs font-semibold text-[#cccccc] hover:border-[#4a4a4a] hover:bg-[#1e1e1e] hover:text-white transition-all cursor-pointer flex-shrink-0"
              title="Report a bug with this chat"
            >
              <Flag size={13} className="text-[#999999]" />
              <span>Report a Bug</span>
            </button>
          </div>
        </header>
      )}

      {/* Error alert */}
      {error && (
        <div className="w-full max-w-5xl mx-auto px-4 flex-shrink-0 pt-2">
          <div className="mb-3 flex items-center justify-between rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-2.5 text-xs text-red-300">
            <div className="flex items-center gap-2">
              <AlertCircle size={15} className="flex-shrink-0 text-red-400" />
              <span>{error}</span>
            </div>
            <button onClick={() => setError(null)} className="p-1 hover:text-white">
              <X size={13} />
            </button>
          </div>
        </div>
      )}

      {/* Archived Notice Banner */}
      {session?.is_archived && (
        <div className="w-full max-w-5xl mx-auto px-4 flex-shrink-0 pt-2">
          <div className="mb-3 flex items-center justify-between rounded-xl border border-amber-500/20 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-300 backdrop-blur-xs">
            <div className="flex items-center gap-2">
              <Archive size={14} className="flex-shrink-0 text-amber-400" />
              <span>This conversation is archived. Sending a new message will automatically unarchive it.</span>
            </div>
            <button
              onClick={handleToggleArchive}
              className="flex items-center gap-1 font-semibold text-amber-200 hover:text-white transition-colors underline underline-offset-2 ml-3 flex-shrink-0 cursor-pointer"
            >
              <ArchiveRestore size={13} />
              <span>Unarchive</span>
            </button>
          </div>
        </div>
      )}

      {/* Main Conversation Container */}
      <div className="flex-1 min-h-0 w-full flex flex-col justify-between">
        {loadingSession ? (
          <ChatSkeletonLoader />
        ) : messages.length === 0 && !isStreaming ? (
          /* Empty / New Chat State: Chat box centered in viewport */
          <div className="flex flex-1 flex-col items-center justify-center min-h-0 h-full w-full max-w-3xl mx-auto px-4 animate-fade-in overflow-y-auto">
            {/* Claude & ChatGPT-style greeting headline */}
            <div className="mb-6 w-full max-w-2xl text-center px-4 select-none animate-fade-in flex justify-center">
              <h1 className="text-lg sm:text-xl md:text-2xl font-medium tracking-tight text-white/90 whitespace-nowrap overflow-hidden text-ellipsis leading-normal">
                {greeting || `Hey ${user?.full_name?.split(' ')[0] || user?.username || 'there'}, what are we researching today?`}
              </h1>
            </div>

            <div className="w-full chat-bottom-bar">
              <ChatInput
                input={input}
                setInput={setInput}
                onSubmit={() => void handleSubmit()}
                isStreaming={isStreaming}
                onStop={handleStop}
                disabled={loadingSession}
                videos={availableVideos}
                scopeMode={scopeMode}
                selectedVideo={selectedVideo}
                onSelectScope={handleSelectScope}
                webSearchActive={webSearchActive}
                onToggleWebSearch={setWebSearchActive}
              />
            </div>

            {visibleRecentChats.length > 0 && (
              <div className="mt-6 w-full max-w-3xl animate-fade-in">
                <div className="mb-2.5 flex items-center justify-between px-0.5">
                  <button
                    type="button"
                    onClick={toggleRecentChatsCollapsed}
                    className="inline-flex items-center gap-1.5 text-xs font-medium text-[#8a8a8a] hover:text-white transition-colors cursor-pointer"
                  >
                    <span>Recent chats</span>
                    <ChevronDown
                      size={14}
                      className={`transition-transform duration-200 ${
                        recentChatsCollapsed ? '-rotate-90' : 'rotate-0'
                      }`}
                    />
                  </button>
                </div>
                {!recentChatsCollapsed && (
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 animate-fade-in">
                    {visibleRecentChats.map((c) => (
                      <button
                        key={c.id}
                        type="button"
                        onClick={() => navigate(`/chat/${c.id}`)}
                        className="group relative flex flex-col justify-between rounded-2xl border border-white/12 bg-gradient-to-b from-white/[0.06] to-[#111111] p-4 min-h-[88px] text-left transition-all duration-200 hover:border-white/30 hover:from-white/[0.1] hover:to-[#151515] cursor-pointer"
                      >
                        <div className="flex items-center gap-1.5 text-[#999999] min-w-0">
                          <MessageSquare size={13} className="flex-shrink-0 text-white/70" />
                          <span className="text-[11px] font-mono truncate">
                            {formatRelativeTime(c.updated_at || c.created_at) || 'Recent'}
                          </span>
                        </div>
                        <p className="mt-2.5 text-sm font-medium text-[#e4e4e7] group-hover:text-white line-clamp-2 leading-snug">
                          {c.title || 'Untitled Chat'}
                        </p>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        ) : (
          /* Active Message Thread + Sticky Bottom Chat Box */
          <>
            <div
              key={session?.id || 'thread'}
              ref={messagesContainerRef}
              onScroll={handleContainerScroll}
              className="flex-1 min-h-0 w-full overflow-y-auto custom-scrollbar animate-fade-in"
            >
              <div className="w-full max-w-5xl mx-auto px-4 py-4 space-y-6">
                {/* Chat Creation Date & Time Header */}
                {(session?.created_at || (messages.length > 0 && messages[0]?.created_at)) && (
                  <div className="flex items-center justify-center pt-2 pb-1 select-none animate-fade-in">
                    <div className="inline-flex items-center gap-2 rounded-full border border-[#262626] bg-[#121212]/90 backdrop-blur-md px-4 py-1.5 text-xs text-[#8e8e8e] shadow-md hover:border-[#383838] transition-colors">
                      <Calendar size={13} className="text-[#888888]" />
                      <span className="font-medium tracking-wide">
                        Created {formatChatCreationDate(session?.created_at || messages[0]?.created_at)}
                      </span>
                    </div>
                  </div>
                )}

                {messages.map((msg) => (
                  <ChatMessageItem
                    key={msg.id}
                    message={msg}
                    onShare={handleOpenShare}
                    onReport={
                      msg.role === 'assistant'
                        ? () => {
                            setReportMessageId(msg.id)
                            setReportModalOpen(true)
                          }
                        : undefined
                    }
                  />
                ))}

                {/* Streaming Status (Clean Minimal Monochrome) */}
                {isStreaming && (searchStatus || executionStatus) && (
                  <div className="my-2.5">
                    <div className="inline-flex items-center gap-2 rounded-lg border border-[#27272a] bg-[#121214] px-3 py-1.5 text-xs text-zinc-300 shadow-sm font-mono">
                      <Loader2 size={12} className="text-zinc-400 animate-spin flex-shrink-0" />
                      <span>
                        {executionStatus?.status === 'executing_code'
                          ? 'Running Python code...'
                          : executionStatus?.status === 'code_executed'
                          ? `Execution completed (${executionStatus.duration_ms ? Math.round(executionStatus.duration_ms) : 0}ms)`
                          : executionStatus?.status === 'generating'
                          ? 'Generating response...'
                          : searchStatus || 'Processing...'}
                      </span>
                    </div>
                  </div>
                )}

                {/* In-flight streaming message */}
                {isStreaming && (
                  <ChatMessageItem
                    key="streaming"
                    message={{
                      id: 'streaming',
                      session_id: session?.id || '',
                      role: 'assistant',
                      content: streamingText,
                      sources: null,
                      created_at: streamingStartTimeRef.current || new Date().toISOString(),
                    }}
                    isStreaming={true}
                    onShare={handleOpenShare}
                  />
                )}

                <div ref={messagesEndRef} />
              </div>
            </div>

            {/* Jump to latest button when user scrolled up */}
            {showScrollBottomBtn && (
              <div className="chat-scroll-bottom-btn relative flex justify-center z-10 -mt-10 mb-2 pointer-events-none">
                <button
                  type="button"
                  onClick={() => scrollToBottom(true)}
                  className="pointer-events-auto flex items-center gap-1.5 rounded-full border border-[#2a2a2a] bg-[#141414]/95 backdrop-blur-md px-3.5 py-1.5 text-xs font-medium text-white shadow-2xl hover:border-[#444444] hover:bg-[#202020] transition-all duration-200 group cursor-pointer"
                  title="Scroll to latest messages"
                >
                  <span>Jump to latest</span>
                  <ChevronDown size={14} className="text-[#888888] group-hover:text-white transition-colors" />
                </button>
              </div>
            )}

            {/* Input Bar pinned at the bottom */}
            <div className="chat-bottom-bar flex-shrink-0 w-full pt-2 pb-3 sm:pb-4 bg-gradient-to-t from-black via-black/95 to-transparent z-20 relative">
              <div className="w-full max-w-5xl mx-auto px-4">
                <ChatInput
                  input={input}
                  setInput={setInput}
                  onSubmit={() => void handleSubmit()}
                  isStreaming={isStreaming}
                  onStop={handleStop}
                  disabled={loadingSession}
                  videos={availableVideos}
                  scopeMode={scopeMode}
                  selectedVideo={selectedVideo}
                  onSelectScope={handleSelectScope}
                  webSearchActive={webSearchActive}
                  onToggleWebSearch={setWebSearchActive}
                />
              </div>
            </div>
          </>
        )}
      </div>

      {/* Share Conversation Modal */}
      <ShareConversationModal
        isOpen={shareModalOpen}
        onClose={() => setShareModalOpen(false)}
        shareUrl={shareUrl}
        loading={shareLoading}
        copied={shareCopied}
        onCopy={handleCopyShareUrl}
        onRevoke={handleRevokeShare}
      />

      {/* Report Issue Modal */}
      <ReportIssueModal
        isOpen={reportModalOpen}
        onClose={() => setReportModalOpen(false)}
        defaultProductArea="chat"
        defaultCategory="chat_rag_issue"
        chatSessionId={sessionId || session?.id || null}
        chatMessageId={reportMessageId}
        contextLabel={session?.title ? `Chat: ${session.title}` : 'Chat Response'}
      />
    </div>
  )
}
