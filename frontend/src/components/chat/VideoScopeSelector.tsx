import { useState, useRef, useEffect, useCallback, useLayoutEffect } from 'react'
import { createPortal } from 'react-dom'
import { Video, VideoOff, Search, Check, Layers, ChevronUp, X, MoreVertical } from 'lucide-react'
import type { AvailableVideo, VideoScopeMode } from '../../api/chat'
import { VideoScopePreviewCard } from './VideoScopePreviewCard'

interface VideoScopeSelectorProps {
  videos: AvailableVideo[]
  scopeMode?: VideoScopeMode
  selectedVideo: AvailableVideo | null
  onSelectScope?: (mode: VideoScopeMode, video: AvailableVideo | null) => void
  onSelect?: (video: AvailableVideo | null) => void
  disabled?: boolean
  isOpen?: boolean
  onToggleOpen?: (open: boolean) => void
  onClose?: () => void
}

export function VideoScopeSelector({
  videos,
  scopeMode = 'none',
  selectedVideo,
  onSelectScope,
  onSelect,
  disabled = false,
  isOpen: controlledOpen,
  onToggleOpen,
  onClose,
}: VideoScopeSelectorProps) {
  const [internalOpen, setInternalOpen] = useState(false)
  const isControlled = controlledOpen !== undefined
  const open = isControlled ? controlledOpen : internalOpen

  const [filter, setFilter] = useState('')
  const [hoveredVideo, setHoveredVideo] = useState<AvailableVideo | null>(null)
  const [showSelectedPreview, setShowSelectedPreview] = useState(false)
  const [inspectedVideo, setInspectedVideo] = useState<AvailableVideo | null>(null)
  const [isDesktop, setIsDesktop] = useState(
    typeof window !== 'undefined' ? window.innerWidth >= 768 : true
  )

  const dropdownRef = useRef<HTMLDivElement>(null)
  const popoverRef = useRef<HTMLDivElement>(null)
  const previewCardRef = useRef<HTMLDivElement>(null)
  const triggerPreviewRef = useRef<HTMLDivElement>(null)
  const modalRef = useRef<HTMLDivElement>(null)
  const hoverTimeoutRef = useRef<any>(null)
  const triggerHoverTimeoutRef = useRef<any>(null)

  const [floatingPreviewPos, setFloatingPreviewPos] = useState<{
    top: number
    left: number
    maxHeight: number
  } | null>(null)

  const [triggerPreviewPos, setTriggerPreviewPos] = useState<{
    top: number
    left: number
    maxHeight: number
  } | null>(null)

  const effectiveScopeMode: VideoScopeMode = scopeMode || (selectedVideo ? 'video' : 'none')
  const activeFloatingVideo = isDesktop ? (inspectedVideo || hoveredVideo) : null

  const handleToggle = () => {
    clearTimeout(triggerHoverTimeoutRef.current)
    clearTimeout(hoverTimeoutRef.current)
    const next = !open
    if (onToggleOpen) {
      onToggleOpen(next)
    } else {
      setInternalOpen(next)
    }
    setShowSelectedPreview(false)
    setInspectedVideo(null)
    setHoveredVideo(null)
  }

  const handleClose = useCallback(() => {
    clearTimeout(triggerHoverTimeoutRef.current)
    clearTimeout(hoverTimeoutRef.current)
    if (onToggleOpen) {
      onToggleOpen(false)
    } else {
      setInternalOpen(false)
    }
    onClose?.()
    setHoveredVideo(null)
    setInspectedVideo(null)
    setShowSelectedPreview(false)
  }, [onToggleOpen, onClose])

  const handleChooseScope = (mode: VideoScopeMode, video: AvailableVideo | null) => {
    clearTimeout(triggerHoverTimeoutRef.current)
    clearTimeout(hoverTimeoutRef.current)
    if (onSelectScope) {
      onSelectScope(mode, video)
    } else if (onSelect) {
      onSelect(video)
    }
    handleClose()
  }

  // Calculate clamped viewport position for the floating preview card (docked beside the popover)
  const updateFloatingPreviewPosition = useCallback(() => {
    if (!popoverRef.current || !activeFloatingVideo || !isDesktop) {
      setFloatingPreviewPos(null)
      return
    }

    const popoverRect = popoverRef.current.getBoundingClientRect()
    const cardWidth = 352 // w-88 = 22rem = 352px
    const margin = 12
    const minPadding = 16

    // Horizontal dock: Prefer right of popover if space allows, otherwise left
    const spaceRight = window.innerWidth - popoverRect.right
    const spaceLeft = popoverRect.left

    let left: number
    if (spaceRight >= cardWidth + margin + minPadding) {
      left = popoverRect.right + margin
    } else if (spaceLeft >= cardWidth + margin + minPadding) {
      left = popoverRect.left - cardWidth - margin
    } else {
      left = Math.max(minPadding, Math.min(popoverRect.right + margin, window.innerWidth - cardWidth - minPadding))
    }

    const cardHeight = previewCardRef.current?.offsetHeight || 480
    const availableHeight = window.innerHeight - minPadding * 2

    // Vertical dock: Align bottom with popover bottom by default
    let top = popoverRect.bottom - cardHeight

    // If bottom-alignment pushes the top off-screen (top < minPadding), align with popover top instead
    if (top < minPadding) {
      top = Math.max(minPadding, popoverRect.top)
    }

    // Ensure the card bottom does not extend below the viewport
    if (top + cardHeight > window.innerHeight - minPadding) {
      top = Math.max(minPadding, window.innerHeight - cardHeight - minPadding)
    }

    setFloatingPreviewPos({
      top: Math.round(top),
      left: Math.round(left),
      maxHeight: Math.round(availableHeight),
    })
  }, [activeFloatingVideo, isDesktop])

  // Calculate clamped viewport position for the trigger hover preview card
  const updateTriggerPreviewPosition = useCallback(() => {
    if (!dropdownRef.current || !showSelectedPreview || open || !selectedVideo || !isDesktop) {
      setTriggerPreviewPos(null)
      return
    }

    const triggerRect = dropdownRef.current.getBoundingClientRect()
    const cardWidth = 352
    const margin = 12
    const minPadding = 16

    const cardHeight = triggerPreviewRef.current?.offsetHeight || 480
    const viewportAvailableHeight = window.innerHeight - minPadding * 2

    const spaceAbove = triggerRect.top - minPadding - margin
    const spaceBelow = window.innerHeight - minPadding - triggerRect.bottom - margin
    const spaceRight = window.innerWidth - minPadding - triggerRect.right - margin
    const spaceLeft = triggerRect.left - minPadding - margin

    let left = Math.max(minPadding, Math.min(triggerRect.left, window.innerWidth - cardWidth - minPadding))
    let top: number
    let maxHeight = viewportAvailableHeight

    if (spaceAbove >= cardHeight) {
      top = triggerRect.top - cardHeight - margin
    } else if (spaceBelow >= cardHeight) {
      top = triggerRect.bottom + margin
    } else if (spaceRight >= cardWidth) {
      left = triggerRect.right + margin
      top = Math.max(
        minPadding,
        Math.min(triggerRect.bottom - cardHeight, window.innerHeight - cardHeight - minPadding)
      )
    } else if (spaceLeft >= cardWidth) {
      left = triggerRect.left - cardWidth - margin
      top = Math.max(
        minPadding,
        Math.min(triggerRect.bottom - cardHeight, window.innerHeight - cardHeight - minPadding)
      )
    } else if (spaceAbove >= spaceBelow) {
      maxHeight = Math.max(160, spaceAbove)
      top = Math.max(minPadding, triggerRect.top - Math.min(cardHeight, maxHeight) - margin)
    } else {
      maxHeight = Math.max(160, spaceBelow)
      top = triggerRect.bottom + margin
    }

    setTriggerPreviewPos({
      top: Math.round(top),
      left: Math.round(left),
      maxHeight: Math.round(maxHeight),
    })
  }, [showSelectedPreview, open, selectedVideo, isDesktop])

  useLayoutEffect(() => {
    if (activeFloatingVideo && isDesktop) {
      updateFloatingPreviewPosition()
    } else {
      setFloatingPreviewPos(null)
    }
  }, [activeFloatingVideo, isDesktop, updateFloatingPreviewPosition])

  useLayoutEffect(() => {
    if (showSelectedPreview && !open && isDesktop) {
      updateTriggerPreviewPosition()
    } else {
      setTriggerPreviewPos(null)
    }
  }, [showSelectedPreview, open, isDesktop, updateTriggerPreviewPosition])

  useEffect(() => {
    const handleWindowEvents = () => {
      setIsDesktop(window.innerWidth >= 768)
      if (activeFloatingVideo && isDesktop) {
        updateFloatingPreviewPosition()
      }
      if (showSelectedPreview && isDesktop) {
        updateTriggerPreviewPosition()
      }
    }

    window.addEventListener('resize', handleWindowEvents)
    window.addEventListener('scroll', handleWindowEvents, { passive: true, capture: true })
    return () => {
      window.removeEventListener('resize', handleWindowEvents)
      window.removeEventListener('scroll', handleWindowEvents, true)
    }
  }, [activeFloatingVideo, showSelectedPreview, isDesktop, updateFloatingPreviewPosition, updateTriggerPreviewPosition])

  useEffect(() => {
    if (!open) return

    const handleClickOutside = (e: MouseEvent) => {
      const target = e.target as Node
      // If clicking inside the portaled mobile modal, DO NOT close
      if (modalRef.current && modalRef.current.contains(target)) {
        return
      }
      // If clicking inside the portaled desktop preview cards, DO NOT close
      if (previewCardRef.current && previewCardRef.current.contains(target)) {
        return
      }
      if (triggerPreviewRef.current && triggerPreviewRef.current.contains(target)) {
        return
      }
      if (dropdownRef.current && !dropdownRef.current.contains(target)) {
        handleClose()
      }
    }
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (inspectedVideo) {
          setInspectedVideo(null)
        } else {
          handleClose()
        }
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [open, handleClose, inspectedVideo])

  const handleMouseEnterVideo = (v: AvailableVideo) => {
    if (!isDesktop) return
    clearTimeout(hoverTimeoutRef.current)
    hoverTimeoutRef.current = setTimeout(() => {
      setHoveredVideo(v)
    }, 100)
  }

  const handleMouseLeaveVideo = () => {
    if (!isDesktop) return
    clearTimeout(hoverTimeoutRef.current)
    hoverTimeoutRef.current = setTimeout(() => {
      setHoveredVideo(null)
    }, 200)
  }

  const handleTriggerMouseEnter = () => {
    if (open || effectiveScopeMode !== 'video' || !selectedVideo || !isDesktop) return
    clearTimeout(triggerHoverTimeoutRef.current)
    triggerHoverTimeoutRef.current = setTimeout(() => {
      setShowSelectedPreview(true)
    }, 250)
  }

  const handleTriggerMouseLeave = () => {
    clearTimeout(triggerHoverTimeoutRef.current)
    triggerHoverTimeoutRef.current = setTimeout(() => {
      setShowSelectedPreview(false)
    }, 200)
  }

  const handleThreeDotsClick = (e: React.MouseEvent, v: AvailableVideo) => {
    e.stopPropagation()
    if (isDesktop) {
      setHoveredVideo(v)
      setInspectedVideo(v)
    } else {
      setInspectedVideo(v)
    }
  }

  const filteredVideos = videos.filter((v) => {
    const term = filter.toLowerCase()
    return (
      (v.title && v.title.toLowerCase().includes(term)) ||
      (v.channel && v.channel.toLowerCase().includes(term))
    )
  })

  return (
    <div className="relative inline-block flex-shrink-0 min-w-0" ref={dropdownRef}>
      {/* Trigger Button (Bottom-Left Chat Box) */}
      <div
        onMouseEnter={handleTriggerMouseEnter}
        onMouseLeave={handleTriggerMouseLeave}
        className="relative"
      >
        <div className="flex items-center gap-1 rounded-xl border border-[#2e2e2e] bg-[#161616] px-2 py-0.5 sm:px-2.5 sm:py-1 text-[11px] text-[#cccccc] hover:border-[#555555] hover:text-white transition-all shadow-sm max-w-[180px] xs:max-w-[220px] sm:max-w-[270px]">
          <button
            type="button"
            disabled={disabled}
            onClick={handleToggle}
            className="flex items-center gap-1.5 text-left disabled:opacity-50 select-none cursor-pointer py-0.5 min-w-0 flex-1 overflow-hidden"
            title="Select video scope: No Video Scope, All Library, or specific video"
          >
            {effectiveScopeMode === 'video' && selectedVideo ? (
              <>
                <Video size={13} className="text-white flex-shrink-0" />
                <span className="truncate font-medium text-[11px] text-white">
                  {selectedVideo.title || 'Selected Video'}
                </span>
                <ChevronUp size={11} className={`text-[#666666] transition-transform duration-200 ${open ? 'rotate-180' : ''}`} />
              </>
            ) : effectiveScopeMode === 'all' ? (
              <>
                <Layers size={13} className="text-white flex-shrink-0" />
                <span className="font-medium text-white truncate max-w-[120px] sm:max-w-none">
                  All Library Videos {videos.length > 0 ? `(${videos.length})` : ''}
                </span>
                <ChevronUp size={11} className={`text-[#666666] transition-transform duration-200 ${open ? 'rotate-180' : ''}`} />
              </>
            ) : (
              <>
                <VideoOff size={13} className="text-[#888888] flex-shrink-0" />
                <span className="text-[#aaaaaa] hover:text-white font-medium">
                  No Video Scope
                </span>
                <ChevronUp size={11} className={`text-[#666666] transition-transform duration-200 ${open ? 'rotate-180' : ''}`} />
              </>
            )}
          </button>

          {effectiveScopeMode === 'video' && selectedVideo && (
            <div className="flex items-center gap-0.5 border-l border-[#2e2e2e] pl-1.5 ml-1">
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation()
                  if (isDesktop) {
                    setShowSelectedPreview((prev) => !prev)
                  } else {
                    setInspectedVideo(selectedVideo)
                  }
                }}
                className="rounded p-1 hover:bg-[#282828] text-[#888888] hover:text-white transition-colors cursor-pointer"
                title="View video details and stats"
                aria-label="View video stats"
              >
                <MoreVertical size={13} />
              </button>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation()
                  clearTimeout(triggerHoverTimeoutRef.current)
                  handleChooseScope('none', null)
                  setShowSelectedPreview(false)
                }}
                className="rounded p-1 hover:bg-[#282828] text-[#888888] hover:text-white transition-colors cursor-pointer"
                title="Reset to No Video Scope"
                aria-label="Reset to No Video Scope"
              >
                <X size={12} />
              </button>
            </div>
          )}

          {effectiveScopeMode === 'all' && (
            <div className="flex items-center gap-0.5 border-l border-[#2e2e2e] pl-1.5 ml-1">
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation()
                  handleChooseScope('none', null)
                }}
                className="rounded p-1 hover:bg-[#282828] text-[#888888] hover:text-white transition-colors cursor-pointer"
                title="Reset to No Video Scope"
                aria-label="Reset to No Video Scope"
              >
                <X size={12} />
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Upward Dropdown Popover (Centered on mobile, docked above on desktop) */}
      {open && (
        <div
          ref={popoverRef}
          onMouseDown={(e) => e.stopPropagation()}
          onClick={(e) => e.stopPropagation()}
          className="fixed left-1/2 -translate-x-1/2 bottom-[82px] w-[calc(100vw-2rem)] max-w-sm sm:max-w-none sm:w-96 sm:absolute sm:left-0 sm:translate-x-0 sm:bottom-full sm:mb-2.5 rounded-2xl border border-[#2a2a2a] bg-[#111111] p-3 shadow-2xl animate-fade-in text-xs z-50"
        >
          <div className="flex items-center justify-between pb-2 mb-2 border-b border-[#1e1e1e]">
            <span className="font-semibold text-white tracking-wide">Select Video Scope</span>
            <span className="text-[10px] text-[#666666]">{videos.length} videos available</span>
          </div>

          <div className="relative mb-2">
            <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-[#666666]" />
            <input
              type="text"
              placeholder="Search researched videos..."
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              className="w-full rounded-lg border border-[#222222] bg-[#0c0c0c] py-1.5 pl-8 pr-3 text-xs text-white placeholder:text-[#555555] focus:border-[#555555] focus:outline-none"
              autoFocus
            />
          </div>

          <div className="max-h-60 sm:max-h-64 sm:max-h-[min(16rem,calc(100vh-240px))] overflow-y-auto space-y-1 custom-scrollbar">
            {/* Option 1: No Video Scope (Default) */}
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation()
                handleChooseScope('none', null)
              }}
              onMouseEnter={() => {
                if (isDesktop && !inspectedVideo) setHoveredVideo(null)
              }}
              className={`flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left transition-colors cursor-pointer ${
                effectiveScopeMode === 'none'
                  ? 'bg-[#222222] text-white font-medium'
                  : 'text-[#aaaaaa] hover:bg-[#181818] hover:text-white'
              }`}
            >
              <div className="flex items-center gap-2.5">
                <VideoOff size={15} className={effectiveScopeMode === 'none' ? 'text-white flex-shrink-0' : 'text-[#888888] flex-shrink-0'} />
                <div>
                  <div className="font-medium text-white flex items-center gap-1.5">
                    No Video Scope
                    <span className="text-[9px] px-1.5 py-0.5 rounded bg-[#2a2a2a] text-[#aaaaaa] font-normal">Default</span>
                  </div>
                  <div className="text-[10px] text-[#666666]">General AI assistant, skips video retrieval (fastest)</div>
                </div>
              </div>
              {effectiveScopeMode === 'none' && <Check size={14} className="text-white" />}
            </button>

            {/* Option 2: All Library Videos */}
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation()
                handleChooseScope('all', null)
              }}
              onMouseEnter={() => {
                if (isDesktop && !inspectedVideo) setHoveredVideo(null)
              }}
              className={`flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left transition-colors cursor-pointer ${
                effectiveScopeMode === 'all'
                  ? 'bg-[#222222] text-white font-medium'
                  : 'text-[#aaaaaa] hover:bg-[#181818] hover:text-white'
              }`}
            >
              <div className="flex items-center gap-2.5">
                <Layers size={15} className={effectiveScopeMode === 'all' ? 'text-white flex-shrink-0' : 'text-[#888888] flex-shrink-0'} />
                <div>
                  <div className="font-medium text-white">All Library Videos</div>
                  <div className="text-[10px] text-[#666666]">Query across all ingested transcripts</div>
                </div>
              </div>
              {effectiveScopeMode === 'all' && <Check size={14} className="text-white" />}
            </button>

            {/* Divider */}
            <div className="border-t border-[#1e1e1e] my-1 pt-1">
              <div className="px-2.5 py-1 text-[10px] font-semibold text-[#555555] uppercase tracking-wider">
                Individual Videos
              </div>
            </div>

            {/* Individual Researched Videos */}
            {filteredVideos.map((v) => {
              const isSelected = effectiveScopeMode === 'video' && selectedVideo?.db_id === v.db_id
              const isCurrentlyInspected = activeFloatingVideo?.db_id === v.db_id

              return (
                <div
                  key={v.db_id}
                  onMouseEnter={() => handleMouseEnterVideo(v)}
                  onMouseLeave={handleMouseLeaveVideo}
                  className={`group flex items-center justify-between rounded-lg pr-1.5 transition-all ${
                    isSelected ? 'bg-[#222222]' : isCurrentlyInspected ? 'bg-[#1c1c1c]' : 'hover:bg-[#181818]'
                  }`}
                >
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation()
                      handleChooseScope('video', v)
                    }}
                    className="flex flex-1 items-start gap-2.5 px-2.5 py-2 text-left transition-all cursor-pointer min-w-0"
                  >
                    {v.thumbnail_url ? (
                      <img
                        src={v.thumbnail_url}
                        alt={v.title || 'thumb'}
                        className="mt-0.5 h-8 w-12 rounded object-cover border border-[#2a2a2a] flex-shrink-0"
                        onError={(e) => {
                          (e.target as HTMLImageElement).style.display = 'none'
                        }}
                      />
                    ) : (
                      <Video size={14} className="mt-0.5 text-white flex-shrink-0" />
                    )}
                    <div className="min-w-0 flex-1">
                      <div className={`line-clamp-1 font-medium ${isSelected ? 'text-white' : 'text-[#dddddd] group-hover:text-white'}`}>
                        {v.title || 'Untitled Video'}
                      </div>
                      <div className="flex items-center gap-2 text-[10px] text-[#666666] mt-0.5">
                        <span className="truncate max-w-[100px] sm:max-w-[140px]">{v.channel || 'YouTube'}</span>
                        {v.views !== null && v.views !== undefined && (
                          <>
                            <span>•</span>
                            <span>{v.views >= 1000 ? `${(v.views / 1000).toFixed(0)}K views` : `${v.views} views`}</span>
                          </>
                        )}
                      </div>
                    </div>
                    {isSelected && <Check size={14} className="text-white flex-shrink-0 ml-1.5 self-center" />}
                  </button>

                  {/* 3-dot action button */}
                  <button
                    type="button"
                    onClick={(e) => handleThreeDotsClick(e, v)}
                    className={`flex h-7 w-7 items-center justify-center rounded-lg transition-colors cursor-pointer flex-shrink-0 ${
                      isCurrentlyInspected
                        ? 'text-white bg-[#2e2e2e]'
                        : 'text-[#666666] hover:text-white hover:bg-[#282828] active:bg-[#333333]'
                    }`}
                    title="View YouTube statistics"
                    aria-label="View YouTube statistics"
                  >
                    <MoreVertical size={14} />
                  </button>
                </div>
              )
            })}

            {filteredVideos.length === 0 && (
              <div className="py-4 text-center text-xs text-[#666666]">
                No researched videos found matching search.
              </div>
            )}
          </div>
        </div>
      )}

      {/* Floating YouTube Stats Preview Card docked beside menu (Desktop only, Portaled to avoid scrollbars/overflow) */}
      {isDesktop && activeFloatingVideo && typeof document !== 'undefined' && createPortal(
        <div
          ref={previewCardRef}
          style={{
            position: 'fixed',
            top: floatingPreviewPos ? `${floatingPreviewPos.top}px` : '16px',
            left: floatingPreviewPos ? `${floatingPreviewPos.left}px` : '-9999px',
            maxHeight: floatingPreviewPos ? `${floatingPreviewPos.maxHeight}px` : 'calc(100vh - 32px)',
            zIndex: 9999,
            visibility: floatingPreviewPos ? 'visible' : 'hidden',
          }}
          onMouseEnter={() => clearTimeout(hoverTimeoutRef.current)}
          onMouseLeave={handleMouseLeaveVideo}
          onMouseDown={(e) => e.stopPropagation()}
          onClick={(e) => e.stopPropagation()}
          className="animate-fade-in"
        >
          <VideoScopePreviewCard
            video={activeFloatingVideo}
            isSelected={effectiveScopeMode === 'video' && selectedVideo?.db_id === activeFloatingVideo.db_id}
            onClose={() => {
              setHoveredVideo(null)
              setInspectedVideo(null)
            }}
            onSelect={() => handleChooseScope('video', activeFloatingVideo)}
          />
        </div>,
        document.body
      )}

      {/* Floating Card for selected video when dropdown is closed (Desktop only, Portaled to avoid scrollbars/overflow) */}
      {isDesktop && showSelectedPreview && !open && effectiveScopeMode === 'video' && selectedVideo && typeof document !== 'undefined' && createPortal(
        <div
          ref={triggerPreviewRef}
          style={{
            position: 'fixed',
            top: triggerPreviewPos ? `${triggerPreviewPos.top}px` : '16px',
            left: triggerPreviewPos ? `${triggerPreviewPos.left}px` : '-9999px',
            maxHeight: triggerPreviewPos ? `${triggerPreviewPos.maxHeight}px` : 'calc(100vh - 32px)',
            zIndex: 9999,
            visibility: triggerPreviewPos ? 'visible' : 'hidden',
          }}
          onMouseEnter={() => clearTimeout(triggerHoverTimeoutRef.current)}
          onMouseLeave={handleTriggerMouseLeave}
          onMouseDown={(e) => e.stopPropagation()}
          onClick={(e) => e.stopPropagation()}
          className="animate-fade-in"
        >
          <VideoScopePreviewCard
            video={selectedVideo}
            isSelected={true}
            className="!max-h-full"
            onClose={() => setShowSelectedPreview(false)}
          />
        </div>,
        document.body
      )}

      {/* Full-viewport Modal Preview Card (Mobile / Tablets < 768px) */}
      {!isDesktop && inspectedVideo && typeof document !== 'undefined' && createPortal(
        <div
          ref={modalRef}
          className="fixed inset-0 z-[9999] flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm animate-fade-in"
          onClick={(e) => {
            if (e.target === e.currentTarget) {
              setInspectedVideo(null)
            }
          }}
        >
          <div onClick={(e) => e.stopPropagation()} className="max-w-full">
            <VideoScopePreviewCard
              video={inspectedVideo}
              isSelected={effectiveScopeMode === 'video' && selectedVideo?.db_id === inspectedVideo.db_id}
              onClose={() => setInspectedVideo(null)}
              onSelect={() => {
                handleChooseScope('video', inspectedVideo)
                setInspectedVideo(null)
              }}
            />
          </div>
        </div>,
        document.body
      )}
    </div>
  )
}
