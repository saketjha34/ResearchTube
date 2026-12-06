import { useParams } from 'react-router-dom'

const SECTION_TITLES: Record<string, string> = {
  terms: 'Terms of Service',
  privacy: 'Privacy Policy',
  shortcuts: 'Keyboard Shortcuts',
}

export default function HelpPage() {
  const { section } = useParams<{ section?: string }>()
  const title = (section && SECTION_TITLES[section]) || 'Help'

  return (
    <div className="min-h-screen bg-black text-white flex items-center justify-center px-6">
      <div className="text-center space-y-3">
        <h1
          className="text-2xl sm:text-3xl font-bold tracking-tight text-white"
          style={{ fontFamily: "'Space Grotesk', sans-serif" }}
        >
          {title}
        </h1>
        <p className="text-xs uppercase tracking-[0.25em] text-[#777777]">Upcoming</p>
      </div>
    </div>
  )
}
