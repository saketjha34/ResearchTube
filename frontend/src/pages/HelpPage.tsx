import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, FileText, Keyboard, Scale, Shield } from 'lucide-react'

type HelpSection = 'terms' | 'privacy' | 'usage' | 'shortcuts'

const SECTION_META: Record<
  HelpSection,
  {
    eyebrow: string
    title: string
    subtitle: string
    updated: string
    icon: typeof FileText
  }
> = {
  terms: {
    eyebrow: 'LEGAL · TERMS',
    title: 'Terms of Service',
    subtitle: 'Terms governing your access to and use of ResearchTube AI.',
    updated: 'Last updated: December 8, 2026',
    icon: FileText,
  },
  privacy: {
    eyebrow: 'LEGAL · PRIVACY',
    title: 'Privacy Policy',
    subtitle: 'How ResearchTube AI collects, processes, stores, and protects your data.',
    updated: 'Last updated: December 8, 2026',
    icon: Shield,
  },
  usage: {
    eyebrow: 'LEGAL · ACCEPTABLE USE',
    title: 'Usage Policy',
    subtitle: 'Acceptable use standards for AI research, RAG chat, code sandboxes, and support.',
    updated: 'Last updated: December 8, 2026',
    icon: Scale,
  },
  shortcuts: {
    eyebrow: 'PRODUCTIVITY',
    title: 'Keyboard Shortcuts',
    subtitle: 'Navigate ResearchTube AI faster across research, chat, and support.',
    updated: 'Quick Reference',
    icon: Keyboard,
  },
}

const SHORTCUT_GROUPS = [
  {
    group: 'General & Navigation',
    items: [
      { keys: ['Ctrl / Cmd', 'K'], description: 'Open quick history search' },
      { keys: ['Esc'], description: 'Close active modal, dropdown, or image lightbox' },
    ],
  },
  {
    group: 'Research & Chat',
    items: [
      { keys: ['Enter'], description: 'Submit research prompt or send chat message' },
      { keys: ['Shift', 'Enter'], description: 'Insert a new line without sending' },
      { keys: ['Esc'], description: 'Stop active streaming response in Chat' },
    ],
  },
]

function PolicySection({
  number,
  title,
  children,
}: {
  number: string
  title: string
  children: React.ReactNode
}) {
  return (
    <section className="rounded-2xl border border-[#1f1f1f] bg-[#0b0b0b] p-6 sm:p-8 space-y-3.5">
      <h2 className="text-base sm:text-lg font-semibold text-white tracking-tight">
        <span className="font-mono text-xs sm:text-sm text-[#666666] mr-2.5">{number}</span>
        {title}
      </h2>
      <div className="text-sm sm:text-[15px] leading-7 text-[#b4b4bc] space-y-3">
        {children}
      </div>
    </section>
  )
}

export default function HelpPage() {
  const { section } = useParams<{ section?: string }>()
  const active: HelpSection =
    section === 'privacy' || section === 'usage' || section === 'shortcuts' ? section : 'terms'

  const meta = SECTION_META[active]
  const Icon = meta.icon

  return (
    <div className="min-h-screen bg-black text-white flex flex-col">
      {/* Minimal Top Navigation Bar */}
      <header className="sticky top-0 z-20 border-b border-[#181818] bg-black/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-4xl items-center justify-between px-4 sm:px-8 py-4">
          <Link
            to="/research"
            className="text-xs font-bold tracking-[0.35em] text-white hover:opacity-80 transition-opacity"
          >
            RESEARCHTUBE
          </Link>
          <Link
            to="/research"
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#262626] bg-[#111111] px-3.5 py-2 text-xs font-medium text-[#cccccc] hover:border-[#3e3e3e] hover:text-white transition-colors"
          >
            <ArrowLeft size={13} />
            <span>Back to App</span>
          </Link>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto w-full max-w-4xl flex-1 px-4 sm:px-8 py-10 sm:py-12 space-y-8">
        {/* Document Header */}
        <div className="border-b border-[#181818] pb-7 space-y-3">
          <div className="flex items-center gap-2 text-xs font-mono uppercase tracking-[0.22em] text-[#777777]">
            <Icon size={14} />
            <span>{meta.eyebrow}</span>
          </div>
          <h1
            className="text-3xl sm:text-4xl font-bold tracking-tight text-white"
            style={{ fontFamily: "'Space Grotesk', sans-serif" }}
          >
            {meta.title}
          </h1>
          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <p className="text-sm sm:text-base text-[#9a9aa2]">{meta.subtitle}</p>
            <span className="text-xs font-mono text-[#666666]">{meta.updated}</span>
          </div>
        </div>

        {/* Section Body */}
        {active === 'terms' && (
          <div className="space-y-5">
            <PolicySection number="01" title="Acceptance of Terms & Eligibility">
              <p>
                By accessing, registering for, or using ResearchTube AI (&ldquo;Platform&rdquo;,
                &ldquo;Service&rdquo;), you agree to be bound by these Terms of Service, our
                Privacy Policy, and our Usage Policy. If you do not agree to all of these terms, you
                must discontinue use of the Service immediately.
              </p>
              <p>
                You must be at least 13 years old (or the minimum legal age in your jurisdiction)
                to create an account. If you use ResearchTube AI on behalf of a team, university, or
                company, you represent that you are authorized to accept these terms on its behalf.
              </p>
            </PolicySection>

            <PolicySection number="02" title="Scope of the ResearchTube AI Platform">
              <p>
                ResearchTube AI provides an integrated research and conversational intelligence suite,
                including:
              </p>
              <ul className="list-disc pl-5 space-y-2 text-[#b4b4bc]">
                <li>
                  <strong className="text-white">Autonomous Multi-Agent Research Pipeline:</strong>{' '}
                  Decomposes technical queries, discovers YouTube videos, extracts transcripts, and
                  synthesizes structured research reports and 2D knowledge graphs.
                </li>
                <li>
                  <strong className="text-white">Conversational Video RAG Assistant:</strong>{' '}
                  Multi-turn Q&amp;A grounded in indexed transcript chunks via Hybrid Search
                  (pgvector + BM25 Reciprocal Rank Fusion) with timestamped source citations.
                </li>
                <li>
                  <strong className="text-white">Ephemeral Code Sandboxes &amp; Web Search:</strong>{' '}
                  Isolated Python and C++20 execution micro-VMs alongside optional live web search
                  and page extraction.
                </li>
                <li>
                  <strong className="text-white">Support &amp; Issue Tracking:</strong> In-app bug
                  reporting, screenshot uploads, and ticket status tracking synchronized with our
                  engineering issue tracker.
                </li>
              </ul>
            </PolicySection>

            <PolicySection number="03" title="Account Registration, OAuth & Session Security">
              <p>
                You may register using a local email/password account or Google OAuth 2.0. You agree
                to provide accurate account information and keep your login credentials confidential.
                All session tokens (short-lived JWT access tokens and rotating refresh tokens) are
                scoped strictly to your account and must not be extracted, shared, or automated to
                bypass per-user rate limits.
              </p>
            </PolicySection>

            <PolicySection number="04" title="AI-Generated Outputs & Verification Disclaimer">
              <p>
                Reports, video evaluations, relevance scores, knowledge graphs, and chat responses
                are generated probabilistically by large language models from retrieved transcripts
                and web content. Because automated extraction and synthesis can miss nuance or
                contain inaccuracies:
              </p>
              <ul className="list-disc pl-5 space-y-2 text-[#b4b4bc]">
                <li>
                  ResearchTube AI outputs are intended for educational, engineering, and exploratory
                  research purposes only.
                </li>
                <li>
                  Outputs do not constitute professional legal, medical, financial, or
                  production-security advice.
                </li>
                <li>
                  You should always verify cited video timestamps, code snippets, and external URLs
                  before deploying them in critical systems.
                </li>
              </ul>
            </PolicySection>

            <PolicySection number="05" title="User Content, Public Sharing & Forking">
              <p>
                You retain ownership of the research prompts, follow-up chat messages, and bug-report
                attachments you submit. By enabling a public share link for a research report or chat
                conversation, you grant anyone holding that link permission to view the shared
                snapshot and, for shared chats, fork a copy into their own workspace until you
                revoke sharing.
              </p>
            </PolicySection>

            <PolicySection number="06" title="Third-Party APIs & Content Sources">
              <p>
                ResearchTube AI relies on external infrastructure and APIs, including Google
                (YouTube Data API v3 and OAuth 2.0), LLM and embedding providers (OpenAI / Google
                Gemini), E2B Cloud Micro-VMs, DuckDuckGo / Firecrawl, and Supabase. Video metadata
                and transcripts remain the property of their respective creators and platforms, and
                your use of YouTube-derived content remains subject to YouTube&apos;s Terms of
                Service.
              </p>
            </PolicySection>

            <PolicySection number="07" title="Rate Limits, Availability & Modifications">
              <p>
                To protect system stability and upstream API quotas, ResearchTube AI enforces
                rate limits across research runs, streaming chat turns, code execution, and ticket
                submissions. We may modify, suspend, or discontinue features at any time without prior
                liability.
              </p>
            </PolicySection>

            <PolicySection number="08" title="Account Deletion & Termination">
              <p>
                You may permanently delete your account at any time from your Profile or Settings
                page, which deletes your user record and cascades removal of associated runs,
                sessions, and stored data. We reserve the right to suspend or terminate accounts
                that violate our Usage Policy or compromise platform security.
              </p>
            </PolicySection>

            <PolicySection number="09" title="Limitation of Liability">
              <p>
                To the maximum extent permitted by applicable law, ResearchTube AI is provided on an
                &ldquo;as is&rdquo; and &ldquo;as available&rdquo; basis without warranties of any
                kind, whether express or implied. In no event shall the operators or contributors of
                ResearchTube AI be liable for indirect, incidental, special, consequential, or
                data-loss damages arising out of your use of the Service.
              </p>
            </PolicySection>
          </div>
        )}

        {active === 'privacy' && (
          <div className="space-y-5">
            <PolicySection number="01" title="Categories of Information We Collect">
              <p>We collect only the data necessary to operate, secure, and improve ResearchTube AI:</p>
              <ul className="list-disc pl-5 space-y-2 text-[#b4b4bc]">
                <li>
                  <strong className="text-white">Account &amp; Identity Information:</strong> Full
                  name, username, email address, Argon2-hashed password (for local accounts), or
                  Google OAuth subject ID and profile picture URL.
                </li>
                <li>
                  <strong className="text-white">Research &amp; Conversational Content:</strong>{' '}
                  Submitted queries, selected YouTube video IDs, retrieved transcript segments,
                  768-dimensional vector embeddings, generated reports, chat messages, and cited
                  sources.
                </li>
                <li>
                  <strong className="text-white">Code Sandbox Inputs &amp; Outputs:</strong>{' '}
                  Python or C++ code executed at your request and resulting stdout/stderr or
                  generated artifacts.
                </li>
                <li>
                  <strong className="text-white">Support &amp; Diagnostic Metadata:</strong>{' '}
                  Ticket titles, descriptions, reproduction steps, optional screenshots or log
                  files (`.png`, `.jpg`, `.webp`, `.txt`, `.json`), active route URL, browser user
                  agent, and viewport dimensions when submitting a bug report.
                </li>
              </ul>
            </PolicySection>

            <PolicySection number="02" title="How We Use Your Information">
              <ul className="list-disc pl-5 space-y-2 text-[#b4b4bc]">
                <li>Authenticate your identity, rotate refresh tokens, and enforce rate limits.</li>
                <li>
                  Orchestrate multi-agent YouTube research, index transcripts into PostgreSQL
                  (`pgvector` + full-text `tsvector`), and stream RAG-grounded chat answers.
                </li>
                <li>
                  Run ephemeral Python/C++ code execution or live web searches when explicitly
                  requested in Chat.
                </li>
                <li>
                  Diagnose, track, and respond to bug reports and feature requests submitted via
                  Report a Bug and My Tickets.
                </li>
                <li>Send transactional password-reset emails when requested by you.</li>
              </ul>
            </PolicySection>

            <PolicySection number="03" title="Infrastructure & Third-Party Subprocessors">
              <p>
                To deliver the Service, specific portions of your data are processed by trusted
                subprocessors strictly for functionality:
              </p>
              <ul className="list-disc pl-5 space-y-2 text-[#b4b4bc]">
                <li>
                  <strong className="text-white">PostgreSQL &amp; Supabase:</strong> Primary
                  relational/vector persistence (`pgvector`) and S3-compatible object storage
                  (`feedback-attachments`) for support uploads.
                </li>
                <li>
                  <strong className="text-white">AI Model Providers (OpenAI / Google Gemini):</strong>{' '}
                  Process prompts, transcript chunks, and chat context to generate embeddings,
                  reports, and streaming replies.
                </li>
                <li>
                  <strong className="text-white">YouTube Data API v3:</strong> Fetches public
                  video metadata and transcripts for researched videos.
                </li>
                <li>
                  <strong className="text-white">E2B Sandboxes &amp; Firecrawl / DuckDuckGo:</strong>{' '}
                  Executes isolated code snippets in ephemeral VMs and retrieves live web snippets
                  when enabled.
                </li>
                <li>
                  <strong className="text-white">GitHub Issues:</strong> Mirrors submitted support
                  tickets and follow-up comments so our engineering team can triage and resolve
                  issues.
                </li>
                <li>
                  <strong className="text-white">LangSmith (Optional):</strong> When observability
                  is explicitly enabled in deployment configuration, execution traces are logged for
                  pipeline debugging.
                </li>
              </ul>
            </PolicySection>

            <PolicySection number="04" title="Public Sharing & Forking">
              <p>
                Research reports and chat sessions are private to your account by default. If you
                explicitly click Share to generate a public link, that specific report or
                conversation becomes accessible to anyone with the URL until you disable sharing or
                revoke the share token.
              </p>
            </PolicySection>

            <PolicySection number="05" title="Data Retention & Deletion Controls">
              <p>You maintain direct control over your stored data:</p>
              <ul className="list-disc pl-5 space-y-2 text-[#b4b4bc]">
                <li>
                  <strong className="text-white">Individual Records:</strong> You can rename,
                  archive, or delete research runs and chat sessions directly from the sidebar.
                </li>
                <li>
                  <strong className="text-white">Support Tickets &amp; S3 Cleanup:</strong>{' '}
                  Deleting any support ticket from My Tickets removes the ticket, its timeline
                  comments, and its uploaded attachment files from Supabase S3 object storage.
                </li>
                <li>
                  <strong className="text-white">Full Account Deletion:</strong> Deleting your
                  account removes your user record and cascades deletion across associated
                  workspace tables.
                </li>
              </ul>
            </PolicySection>

            <PolicySection number="06" title="Security Architecture">
              <p>
                We apply defense-in-depth practices including Argon2 password hashing, SHA-256
                hashed refresh tokens with 30-second rotation grace windows, per-user SlowAPI rate
                limiting, parameterized SQLAlchemy queries, and HMAC SHA-256 signature verification
                for incoming GitHub webhooks.
              </p>
            </PolicySection>
          </div>
        )}

        {active === 'usage' && (
          <div className="space-y-5">
            <PolicySection number="01" title="Permitted Research & Educational Use">
              <p>
                ResearchTube AI is built for legitimate technical research, software engineering
                learning, architecture synthesis, video transcript exploration, and interactive
                code experimentation. You are encouraged to analyze public educational lectures,
                conference talks, and coding tutorials responsibly.
              </p>
            </PolicySection>

            <PolicySection number="02" title="Prohibited Technical & Platform Abuse">
              <p>To keep the Service fast, safe, and available for everyone, you must not:</p>
              <ul className="list-disc pl-5 space-y-2 text-[#b4b4bc]">
                <li>
                  Circumvent, disable, or probe rate limits (`SlowAPI`), JWT authentication, OAuth
                  state checks, or access controls.
                </li>
                <li>
                  Use automated scripts, bots, or headless browsers to bulk-trigger research runs or
                  exhaust upstream YouTube/LLM quotas.
                </li>
                <li>
                  Impersonate other users, flood the support system with spam tickets, or inject
                  forged webhook payloads.
                </li>
              </ul>
            </PolicySection>

            <PolicySection number="03" title="Code Execution Sandbox Rules (Python & C++)">
              <p>
                Chat includes access to isolated E2B cloud micro-VMs for running Python and C++20
                examples. When using sandboxes, you may not:
              </p>
              <ul className="list-disc pl-5 space-y-2 text-[#b4b4bc]">
                <li>Run cryptocurrency miners, fork bombs, or resource-exhaustion loops.</li>
                <li>
                  Perform port scanning, network attacks, credential harvesting, or unauthorized
                  external probing from inside a sandbox container.
                </li>
                <li>Attempt sandbox escapes or tamper with container runtime metadata.</li>
              </ul>
            </PolicySection>

            <PolicySection number="04" title="Support Tickets & Attachment Standards">
              <p>
                When using Report a Bug, only upload screenshots or diagnostic logs relevant to the
                issue (`.png`, `.jpg`, `.webp`, `.txt`, `.json`, max 3 files at 5 MB each). Do not
                upload passwords, private API keys, financial credentials, or unlawful media in
                screenshots or log payloads.
              </p>
            </PolicySection>

            <PolicySection number="05" title="High-Risk & Attribution Responsibility">
              <p>
                Do not rely solely on unverified AI summaries or code outputs for medical diagnosis,
                legal representation, safety-critical engineering, or automated financial trading.
                Always cite original video creators when publishing or sharing insights derived from
                their work.
              </p>
            </PolicySection>

            <PolicySection number="06" title="Enforcement">
              <p>
                Violations of this Usage Policy may result in temporary rate throttling, revocation
                of sandbox or research privileges, removal of shared links, or permanent account
                termination without notice.
              </p>
            </PolicySection>
          </div>
        )}

        {active === 'shortcuts' && (
          <div className="space-y-5">
            {SHORTCUT_GROUPS.map((sectionGroup) => (
              <div
                key={sectionGroup.group}
                className="rounded-2xl border border-[#1f1f1f] bg-[#0b0b0b] overflow-hidden"
              >
                <div className="border-b border-[#1a1a1a] px-6 py-3.5">
                  <h2 className="text-xs font-semibold uppercase tracking-[0.18em] text-[#888888]">
                    {sectionGroup.group}
                  </h2>
                </div>
                <div className="divide-y divide-[#171717]">
                  {sectionGroup.items.map((item) => (
                    <div
                      key={item.description}
                      className="flex items-center justify-between gap-4 px-6 py-4 text-sm"
                    >
                      <span className="text-[#d4d4d8]">{item.description}</span>
                      <div className="flex items-center gap-1.5 flex-shrink-0">
                        {item.keys.map((key) => (
                          <kbd
                            key={key}
                            className="rounded-md border border-[#2e2e2e] bg-[#171717] px-2.5 py-1 font-mono text-xs font-semibold text-white"
                          >
                            {key}
                          </kbd>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </main>
    </div>
  )
}
