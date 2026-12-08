import { useMemo, useState, useRef, useEffect } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { 
  ArrowLeft,
  User as UserIcon, 
  Settings as SettingsIcon, 
  LogOut, 
  ChevronRight,
  MoreVertical,
  HelpCircle,
  Ticket,
  Bug,
  FileText,
  Shield,
  Keyboard,
  Scale,
  ExternalLink,
} from 'lucide-react'
import { ReportIssueModal } from './feedback/ReportIssueModal'

const initialsFromName = (name?: string | null) => {
  if (!name) return 'RT'
  return name
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('')
}

interface UserMenuProps {
  collapsed?: boolean
}

function UserMenu({ collapsed = false }: UserMenuProps) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [isOpen, setIsOpen] = useState(false)
  const [helpOpen, setHelpOpen] = useState(false)
  const [legalOpen, setLegalOpen] = useState(false)
  const [mobileView, setMobileView] = useState<'root' | 'help' | 'legal'>('root')
  const [reportOpen, setReportOpen] = useState(false)
  const [imageFailed, setImageFailed] = useState(false)
  const menuRef = useRef<HTMLDivElement>(null)
  const mobileSheetRef = useRef<HTMLDivElement>(null)
  const helpCloseTimerRef = useRef<number | null>(null)
  const legalCloseTimerRef = useRef<number | null>(null)
  const openedByHoverRef = useRef(false)
  const legalOpenedByHoverRef = useRef(false)

  const openHelpMenu = () => {
    if (helpCloseTimerRef.current !== null) {
      window.clearTimeout(helpCloseTimerRef.current)
      helpCloseTimerRef.current = null
    }
    setHelpOpen(true)
  }

  const scheduleCloseHelpMenu = () => {
    if (helpCloseTimerRef.current !== null) {
      window.clearTimeout(helpCloseTimerRef.current)
    }
    helpCloseTimerRef.current = window.setTimeout(() => {
      openedByHoverRef.current = false
      setHelpOpen(false)
      setLegalOpen(false)
      helpCloseTimerRef.current = null
    }, 220)
  }

  const openLegalMenu = () => {
    if (legalCloseTimerRef.current !== null) {
      window.clearTimeout(legalCloseTimerRef.current)
      legalCloseTimerRef.current = null
    }
    setLegalOpen(true)
  }

  const scheduleCloseLegalMenu = () => {
    if (legalCloseTimerRef.current !== null) {
      window.clearTimeout(legalCloseTimerRef.current)
    }
    legalCloseTimerRef.current = window.setTimeout(() => {
      legalOpenedByHoverRef.current = false
      setLegalOpen(false)
      legalCloseTimerRef.current = null
    }, 220)
  }

  useEffect(() => {
    return () => {
      if (helpCloseTimerRef.current !== null) {
        window.clearTimeout(helpCloseTimerRef.current)
      }
      if (legalCloseTimerRef.current !== null) {
        window.clearTimeout(legalCloseTimerRef.current)
      }
    }
  }, [])

  const initials = useMemo(() => initialsFromName(user?.full_name || user?.username), [user])
  const shouldShowImage = Boolean(user?.profile_picture_url && !imageFailed)

  // Close when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      const target = event.target as Node
      const insideDesktop = menuRef.current?.contains(target)
      const insideMobile = mobileSheetRef.current?.contains(target)
      if (!insideDesktop && !insideMobile) {
        setIsOpen(false)
      }
    }

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setIsOpen(false)
      }
    }

    if (isOpen) {
      document.addEventListener('mousedown', handleClickOutside)
      document.addEventListener('keydown', handleKeyDown)
    } else {
      setHelpOpen(false)
      setLegalOpen(false)
      setMobileView('root')
    }

    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [isOpen])

  const handleNavigate = (path: string) => {
    setIsOpen(false)
    navigate(path)
  }

  const handleOpenNewTab = (path: string) => {
    setIsOpen(false)
    setHelpOpen(false)
    setLegalOpen(false)
    window.open(path, '_blank', 'noopener,noreferrer')
  }

  const handleLogout = async () => {
    setIsOpen(false)
    await logout()
  }

  return (
    <div ref={menuRef} className="relative w-full">
      {/* Desktop Popover Menu Dialog (>= sm) */}
      {isOpen && (
        <div
          className={`hidden sm:block absolute z-50 rounded-2xl border border-[#2e2e2e] bg-[#212121] p-1.5 shadow-2xl animate-fade-in text-white backdrop-blur-md select-none ${
            collapsed 
              ? 'left-14 bottom-0 w-64' 
              : 'bottom-full mb-2 left-0 right-0 w-full'
          }`}
          style={{ minWidth: '240px' }}
        >
          {/* Top User Card Header */}
          <button
            type="button"
            onClick={() => handleNavigate('/profile')}
            className="w-full flex items-center justify-between p-2.5 rounded-xl hover:bg-[#2c2c2c] transition-colors cursor-pointer text-left group"
          >
            <div className="flex items-center gap-3 min-w-0">
              {shouldShowImage ? (
                <img
                  src={user?.profile_picture_url ?? ''}
                  alt="User"
                  className="h-9 w-9 rounded-full border border-[#3a3a3a] object-cover flex-shrink-0"
                  referrerPolicy="no-referrer"
                  onError={() => setImageFailed(true)}
                />
              ) : (
                <div className="flex h-9 w-9 items-center justify-center rounded-full border border-[#3a3a3a] bg-[#333333] text-xs font-bold text-white flex-shrink-0">
                  {initials}
                </div>
              )}
              <div className="min-w-0 pr-1">
                <p className="truncate text-sm font-semibold text-white group-hover:text-white">
                  {user?.full_name || user?.username || 'User'}
                </p>
                <p className="truncate text-xs text-[#999999]">
                  {user?.username ? `@${user.username}` : user?.email || 'Account'}
                </p>
              </div>
            </div>
            <ChevronRight size={16} className="text-[#777777] group-hover:text-white group-hover:translate-x-0.5 transition-all flex-shrink-0" />
          </button>

          {/* Divider */}
          <div className="my-1 border-t border-[#2e2e2e]" />

          {/* Profile Action */}
          <button
            type="button"
            onClick={() => handleNavigate('/profile')}
            className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-medium text-[#cccccc] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
          >
            <UserIcon size={16} className="text-[#999999]" />
            <span>Profile</span>
          </button>

          {/* Settings Action */}
          <button
            type="button"
            onClick={() => handleNavigate('/settings')}
            className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-medium text-[#cccccc] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
          >
            <SettingsIcon size={16} className="text-[#999999]" />
            <span>Settings</span>
          </button>

          {/* Help Submenu Trigger */}
          <div
            className="relative"
            onPointerEnter={(e) => {
              if (e.pointerType === 'mouse') {
                openedByHoverRef.current = true
                openHelpMenu()
              }
            }}
            onPointerLeave={(e) => {
              if (e.pointerType === 'mouse') {
                scheduleCloseHelpMenu()
              }
            }}
          >
            <button
              type="button"
              onClick={() => {
                if (!helpOpen) {
                  openedByHoverRef.current = false
                  openHelpMenu()
                } else if (openedByHoverRef.current) {
                  openedByHoverRef.current = false
                } else {
                  setHelpOpen(false)
                }
              }}
              className={`w-full flex items-center justify-between px-3 py-2.5 rounded-xl text-xs font-medium transition-colors cursor-pointer ${
                helpOpen
                  ? 'bg-[#2c2c2c] text-white'
                  : 'text-[#cccccc] hover:bg-[#2c2c2c] hover:text-white'
              }`}
            >
              <span className="flex items-center gap-3">
                <HelpCircle size={16} className="text-[#999999]" />
                <span>Help</span>
              </span>
              <ChevronRight
                size={14}
                className={`text-[#777777] transition-transform ${
                  helpOpen ? 'rotate-90 sm:rotate-0' : ''
                }`}
              />
            </button>

            {helpOpen && (
              <div
                className="mt-1 ml-3 pl-2 border-l border-[#333333] sm:mt-0 sm:ml-0 sm:border-l-0 sm:absolute sm:left-full sm:bottom-0 sm:pl-2 sm:z-50"
                onPointerEnter={(e) => {
                  if (e.pointerType === 'mouse') {
                    openHelpMenu()
                  }
                }}
                onPointerLeave={(e) => {
                  if (e.pointerType === 'mouse') {
                    scheduleCloseHelpMenu()
                  }
                }}
              >
                <div className="w-full sm:w-56 rounded-xl sm:rounded-2xl sm:border sm:border-[#2e2e2e] sm:bg-[#212121] sm:p-1.5 sm:shadow-2xl text-white">
                  <button
                    type="button"
                    onClick={() => handleNavigate('/feedback')}
                    className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-medium text-[#cccccc] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
                  >
                    <Ticket size={14} className="text-[#999999]" />
                    <span>My Tickets</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setIsOpen(false)
                      setHelpOpen(false)
                      setReportOpen(true)
                    }}
                    className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-medium text-[#cccccc] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
                  >
                    <Bug size={14} className="text-[#999999]" />
                    <span>Report a Bug</span>
                  </button>

                  <div className="my-1 border-t border-[#2e2e2e]" />

                  <button
                    type="button"
                    onClick={() => handleNavigate('/help/shortcuts')}
                    className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-medium text-[#cccccc] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
                  >
                    <Keyboard size={14} className="text-[#999999]" />
                    <span>Keyboard Shortcuts</span>
                  </button>

                  <div className="my-1 border-t border-[#2e2e2e]" />

                  {/* Legal Nested Submenu */}
                  <div
                    className="relative"
                    onPointerEnter={(e) => {
                      if (e.pointerType === 'mouse') {
                        legalOpenedByHoverRef.current = true
                        openLegalMenu()
                      }
                    }}
                    onPointerLeave={(e) => {
                      if (e.pointerType === 'mouse') {
                        scheduleCloseLegalMenu()
                      }
                    }}
                  >
                    <button
                      type="button"
                      onClick={() => {
                        if (!legalOpen) {
                          legalOpenedByHoverRef.current = false
                          openLegalMenu()
                        } else if (legalOpenedByHoverRef.current) {
                          legalOpenedByHoverRef.current = false
                        } else {
                          setLegalOpen(false)
                        }
                      }}
                      className={`w-full flex items-center justify-between gap-2 px-3 py-2 rounded-xl text-xs font-medium transition-colors cursor-pointer ${
                        legalOpen
                          ? 'bg-[#2c2c2c] text-white'
                          : 'text-[#cccccc] hover:bg-[#2c2c2c] hover:text-white'
                      }`}
                    >
                      <span className="flex items-center gap-2.5">
                        <Scale size={14} className="text-[#999999]" />
                        <span>Legal</span>
                      </span>
                      <ChevronRight
                        size={13}
                        className={`text-[#777777] transition-transform ${
                          legalOpen ? 'rotate-90 sm:rotate-0' : ''
                        }`}
                      />
                    </button>

                    {legalOpen && (
                      <div
                        className="mt-1 ml-3 pl-2 border-l border-[#333333] sm:mt-0 sm:ml-0 sm:border-l-0 sm:absolute sm:left-full sm:bottom-0 sm:pl-2 sm:z-50"
                        onPointerEnter={(e) => {
                          if (e.pointerType === 'mouse') {
                            openLegalMenu()
                          }
                        }}
                        onPointerLeave={(e) => {
                          if (e.pointerType === 'mouse') {
                            scheduleCloseLegalMenu()
                          }
                        }}
                      >
                        <div className="w-full sm:w-52 rounded-xl sm:rounded-2xl sm:border sm:border-[#2e2e2e] sm:bg-[#212121] sm:p-1.5 sm:shadow-2xl text-white">
                          <button
                            type="button"
                            onClick={() => handleOpenNewTab('/help/usage')}
                            className="w-full flex items-center justify-between gap-2 px-3 py-2 rounded-xl text-xs font-medium text-[#cccccc] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
                          >
                            <span className="flex items-center gap-2.5">
                              <Shield size={13} className="text-[#999999]" />
                              <span>Usage policy</span>
                            </span>
                            <ExternalLink size={11} className="text-[#666666]" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleOpenNewTab('/help/privacy')}
                            className="w-full flex items-center justify-between gap-2 px-3 py-2 rounded-xl text-xs font-medium text-[#cccccc] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
                          >
                            <span className="flex items-center gap-2.5">
                              <Shield size={13} className="text-[#999999]" />
                              <span>Privacy policy</span>
                            </span>
                            <ExternalLink size={11} className="text-[#666666]" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleOpenNewTab('/help/terms')}
                            className="w-full flex items-center justify-between gap-2 px-3 py-2 rounded-xl text-xs font-medium text-[#cccccc] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
                          >
                            <span className="flex items-center gap-2.5">
                              <FileText size={13} className="text-[#999999]" />
                              <span>Terms of service</span>
                            </span>
                            <ExternalLink size={11} className="text-[#666666]" />
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Divider */}
          <div className="my-1 border-t border-[#2e2e2e]" />

          {/* Log Out Action */}
          <button
            type="button"
            onClick={handleLogout}
            className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-medium text-[#cccccc] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
          >
            <LogOut size={16} className="text-[#999999]" />
            <span>Log out</span>
          </button>
        </div>
      )}

      {/* Trigger Card (Collapsed vs Expanded) */}
      {collapsed ? (
        <div className="flex justify-center">
          <button
            type="button"
            onClick={() => setIsOpen(!isOpen)}
            title={user?.full_name || user?.username || 'Account'}
            className="relative cursor-pointer rounded-full p-0.5 hover:ring-2 hover:ring-[#444444] transition-all"
          >
            {shouldShowImage ? (
              <img
                src={user?.profile_picture_url ?? ''}
                alt="User profile"
                className="h-8 w-8 rounded-full border border-[#222222] object-cover"
                referrerPolicy="no-referrer"
                onError={() => setImageFailed(true)}
              />
            ) : (
              <div className="flex h-8 w-8 items-center justify-center rounded-full border border-[#222222] bg-[#1a1a1a] text-[10px] font-bold text-white">
                {initials}
              </div>
            )}
          </button>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => setIsOpen(!isOpen)}
          className={`w-full flex items-center justify-between p-2 rounded-xl transition-all cursor-pointer text-left ${
            isOpen ? 'bg-[#1e1e1e]' : 'hover:bg-[#151515]'
          }`}
        >
          <div className="flex items-center gap-3 min-w-0">
            {shouldShowImage ? (
              <img
                src={user?.profile_picture_url ?? ''}
                alt="User profile"
                className="h-9 w-9 rounded-full border border-[#282828] object-cover flex-shrink-0"
                referrerPolicy="no-referrer"
                onError={() => setImageFailed(true)}
              />
            ) : (
              <div className="flex h-9 w-9 items-center justify-center rounded-full border border-[#282828] bg-[#1a1a1a] text-xs font-bold text-white flex-shrink-0">
                {initials}
              </div>
            )}
            <div className="min-w-0 pr-1">
              <p className="truncate text-sm font-medium text-white">
                {user?.full_name || user?.username || 'Research User'}
              </p>
              <p className="truncate text-xs text-[#777777]">
                {user?.username ? `@${user.username}` : user?.email || 'Account'}
              </p>
            </div>
          </div>

          <MoreVertical size={16} className="text-[#555555] flex-shrink-0 hover:text-white transition-colors" />
        </button>
      )}

      <ReportIssueModal
        isOpen={reportOpen}
        onClose={() => setReportOpen(false)}
        defaultProductArea="general"
        defaultCategory="bug"
        onCreated={(ticket) => navigate(`/feedback?ticket=${ticket.id}`)}
      />

      {/* Mobile Bottom Sheet Drill-Down Menu (< sm) */}
      {isOpen &&
        createPortal(
          <div
            className="fixed inset-0 z-[100] flex items-end bg-black/60 backdrop-blur-xs sm:hidden"
            onClick={() => setIsOpen(false)}
          >
            <div
              ref={mobileSheetRef}
              className="w-full rounded-t-3xl border-t border-[#2e2e2e] bg-[#212121] px-4 pt-3 pb-[max(1.25rem,env(safe-area-inset-bottom))] text-white shadow-2xl select-none"
              onClick={(e) => e.stopPropagation()}
            >
              {/* Drag Handle */}
              <div className="mx-auto mb-4 h-1 w-10 rounded-full bg-[#4a4a4a]" />

              {mobileView === 'root' && (
                <div className="space-y-1">
                  <div className="px-3 py-2 text-xs text-[#999999] truncate">
                    {user?.email || (user?.username ? `@${user.username}` : 'Account')}
                  </div>

                  <button
                    type="button"
                    onClick={() => handleNavigate('/profile')}
                    className="w-full flex items-center gap-3 px-3 py-3 rounded-xl text-sm font-medium text-[#e4e4e7] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
                  >
                    <UserIcon size={18} className="text-[#999999]" />
                    <span>Profile</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => handleNavigate('/settings')}
                    className="w-full flex items-center gap-3 px-3 py-3 rounded-xl text-sm font-medium text-[#e4e4e7] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
                  >
                    <SettingsIcon size={18} className="text-[#999999]" />
                    <span>Settings</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => setMobileView('help')}
                    className="w-full flex items-center justify-between px-3 py-3 rounded-xl text-sm font-medium text-[#e4e4e7] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
                  >
                    <span className="flex items-center gap-3">
                      <HelpCircle size={18} className="text-[#999999]" />
                      <span>Help</span>
                    </span>
                    <ChevronRight size={16} className="text-[#777777]" />
                  </button>

                  <div className="my-2 border-t border-[#2e2e2e]" />

                  <button
                    type="button"
                    onClick={handleLogout}
                    className="w-full flex items-center gap-3 px-3 py-3 rounded-xl text-sm font-medium text-[#e4e4e7] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
                  >
                    <LogOut size={18} className="text-[#999999]" />
                    <span>Log out</span>
                  </button>
                </div>
              )}

              {mobileView === 'help' && (
                <div className="space-y-1">
                  <button
                    type="button"
                    onClick={() => setMobileView('root')}
                    className="w-full flex items-center gap-3 px-3 py-2.5 mb-1 rounded-xl text-sm font-semibold text-white hover:bg-[#2c2c2c] transition-colors cursor-pointer"
                  >
                    <ArrowLeft size={18} className="text-[#cccccc]" />
                    <span>Help</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => handleNavigate('/feedback')}
                    className="w-full flex items-center gap-3 px-3 py-3 rounded-xl text-sm font-medium text-[#e4e4e7] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
                  >
                    <Ticket size={18} className="text-[#999999]" />
                    <span>My Tickets</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setIsOpen(false)
                      setReportOpen(true)
                    }}
                    className="w-full flex items-center gap-3 px-3 py-3 rounded-xl text-sm font-medium text-[#e4e4e7] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
                  >
                    <Bug size={18} className="text-[#999999]" />
                    <span>Report a Bug</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => handleNavigate('/help/shortcuts')}
                    className="w-full flex items-center gap-3 px-3 py-3 rounded-xl text-sm font-medium text-[#e4e4e7] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
                  >
                    <Keyboard size={18} className="text-[#999999]" />
                    <span>Keyboard Shortcuts</span>
                  </button>

                  <div className="my-2 border-t border-[#2e2e2e]" />

                  <button
                    type="button"
                    onClick={() => setMobileView('legal')}
                    className="w-full flex items-center justify-between px-3 py-3 rounded-xl text-sm font-medium text-[#e4e4e7] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
                  >
                    <span className="flex items-center gap-3">
                      <Scale size={18} className="text-[#999999]" />
                      <span>Legal</span>
                    </span>
                    <ChevronRight size={16} className="text-[#777777]" />
                  </button>
                </div>
              )}

              {mobileView === 'legal' && (
                <div className="space-y-1">
                  <button
                    type="button"
                    onClick={() => setMobileView('help')}
                    className="w-full flex items-center gap-3 px-3 py-2.5 mb-1 rounded-xl text-sm font-semibold text-white hover:bg-[#2c2c2c] transition-colors cursor-pointer"
                  >
                    <ArrowLeft size={18} className="text-[#cccccc]" />
                    <span>Legal</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => handleOpenNewTab('/help/usage')}
                    className="w-full flex items-center justify-between px-3 py-3 rounded-xl text-sm font-medium text-[#e4e4e7] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
                  >
                    <span>Usage policy</span>
                    <ExternalLink size={15} className="text-[#777777]" />
                  </button>

                  <button
                    type="button"
                    onClick={() => handleOpenNewTab('/help/privacy')}
                    className="w-full flex items-center justify-between px-3 py-3 rounded-xl text-sm font-medium text-[#e4e4e7] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
                  >
                    <span>Privacy policy</span>
                    <ExternalLink size={15} className="text-[#777777]" />
                  </button>

                  <button
                    type="button"
                    onClick={() => handleOpenNewTab('/help/terms')}
                    className="w-full flex items-center justify-between px-3 py-3 rounded-xl text-sm font-medium text-[#e4e4e7] hover:bg-[#2c2c2c] hover:text-white transition-colors cursor-pointer"
                  >
                    <span>Terms of service</span>
                    <ExternalLink size={15} className="text-[#777777]" />
                  </button>
                </div>
              )}
            </div>
          </div>,
          document.body
        )}
    </div>
  )
}

export default UserMenu
