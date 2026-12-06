import { useEffect } from 'react'
import { FileText, Keyboard, Shield, X } from 'lucide-react'

export type HelpModalTab = 'terms' | 'privacy' | 'shortcuts'

interface HelpInfoModalProps {
  activeTab: HelpModalTab | null
  onChangeTab: (tab: HelpModalTab) => void
  onClose: () => void
}

const SHORTCUTS = [
  { keys: ['Ctrl', 'K'], description: 'Open quick search' },
  { keys: ['Enter'], description: 'Send chat message or research prompt' },
  { keys: ['Shift', 'Enter'], description: 'Insert a new line in chat or ticket input' },
  { keys: ['Esc'], description: 'Close active modal, lightbox, or dropdown' },
]

export function HelpInfoModal({ activeTab, onChangeTab, onClose }: HelpInfoModalProps) {
  useEffect(() => {
    if (!activeTab) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [activeTab, onClose])

  if (!activeTab) return null

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl rounded-2xl border border-[#2a2a2a] bg-[#111111] text-white shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-[#1f1f1f] px-6 py-4">
          <div className="flex items-center gap-2">
            {(
              [
                { id: 'terms', label: 'Terms of Service', icon: FileText },
                { id: 'privacy', label: 'Privacy Policy', icon: Shield },
                { id: 'shortcuts', label: 'Keyboard Shortcuts', icon: Keyboard },
              ] as const
            ).map(({ id, label, icon: Icon }) => {
              const active = activeTab === id
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => onChangeTab(id)}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                    active
                      ? 'bg-white text-black'
                      : 'text-[#999999] hover:bg-[#1c1c1c] hover:text-white'
                  }`}
                >
                  <Icon size={13} />
                  <span>{label}</span>
                </button>
              )
            })}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-[#888888] hover:bg-[#1e1e1e] hover:text-white transition-colors cursor-pointer"
          >
            <X size={16} />
          </button>
        </div>

        {/* Body */}
        <div className="max-h-[68vh] overflow-y-auto px-6 py-5 text-xs leading-relaxed text-[#cccccc] space-y-4">
          {activeTab === 'terms' && (
            <>
              <h2 className="text-base font-bold text-white">ResearchTube Terms of Service</h2>
              <p className="text-[#999999]">
                By accessing or using ResearchTube, you agree to use the platform responsibly for
                lawful research, video analysis, and educational workflows.
              </p>
              <div className="space-y-2 rounded-xl border border-[#1f1f1f] bg-[#161616] p-4">
                <p className="font-semibold text-white">1. Acceptable Use</p>
                <p className="text-[#aaaaaa]">
                  You are responsible for the URLs, prompts, and attachments you submit. Do not
                  attempt to abuse rate limits, bypass authentication, or upload malicious files.
                </p>
              </div>
              <div className="space-y-2 rounded-xl border border-[#1f1f1f] bg-[#161616] p-4">
                <p className="font-semibold text-white">2. AI-Generated Outputs</p>
                <p className="text-[#aaaaaa]">
                  Research reports, summaries, and chat responses are generated automatically from
                  video transcripts and retrieved sources. Always verify critical facts before
                  relying on them in production decisions.
                </p>
              </div>
              <div className="space-y-2 rounded-xl border border-[#1f1f1f] bg-[#161616] p-4">
                <p className="font-semibold text-white">3. Service Availability</p>
                <p className="text-[#aaaaaa]">
                  Features and quotas may evolve over time. You can report bugs or request
                  improvements anytime from Help &gt; Report a Bug.
                </p>
              </div>
            </>
          )}

          {activeTab === 'privacy' && (
            <>
              <h2 className="text-base font-bold text-white">ResearchTube Privacy Policy</h2>
              <p className="text-[#999999]">
                We collect only the information required to authenticate your account, store your
                research runs and chat history, and resolve your support tickets.
              </p>
              <div className="space-y-2 rounded-xl border border-[#1f1f1f] bg-[#161616] p-4">
                <p className="font-semibold text-white">1. Account & Workspace Data</p>
                <p className="text-[#aaaaaa]">
                  Your profile details, saved research runs, and chat sessions are scoped to your
                  authenticated account.
                </p>
              </div>
              <div className="space-y-2 rounded-xl border border-[#1f1f1f] bg-[#161616] p-4">
                <p className="font-semibold text-white">2. Support Tickets & Attachments</p>
                <p className="text-[#aaaaaa]">
                  Screenshots, logs, and descriptions submitted via Report a Bug are stored securely
                  and synced to our issue tracker solely to diagnose and resolve your request. You
                  can delete resolved or closed tickets from your dashboard at any time.
                </p>
              </div>
            </>
          )}

          {activeTab === 'shortcuts' && (
            <>
              <h2 className="text-base font-bold text-white">Keyboard Shortcuts</h2>
              <p className="text-[#999999]">
                Navigate ResearchTube faster using these keyboard shortcuts.
              </p>
              <div className="divide-y divide-[#1f1f1f] rounded-xl border border-[#1f1f1f] bg-[#161616]">
                {SHORTCUTS.map((item) => (
                  <div
                    key={item.description}
                    className="flex items-center justify-between px-4 py-3"
                  >
                    <span className="text-[#cccccc]">{item.description}</span>
                    <div className="flex items-center gap-1.5">
                      {item.keys.map((key) => (
                        <kbd
                          key={key}
                          className="rounded-md border border-[#333333] bg-[#202020] px-2 py-0.5 font-mono text-[11px] font-semibold text-white"
                        >
                          {key}
                        </kbd>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
