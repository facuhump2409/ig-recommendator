import { useState, useEffect } from 'react'
import FeedPage from './pages/FeedPage.jsx'
import AnalyzePage from './pages/AnalyzePage.jsx'
import HistorialPage from './pages/HistorialPage.jsx'
import ProfilePage from './pages/ProfilePage.jsx'

const TABS = [
  { key: 'feed', label: 'Feed' },
  { key: 'analyze', label: 'Analizar' },
  { key: 'profile', label: 'Perfil' },
  { key: 'historial', label: 'Historial' },
]

function ThemeToggle() {
  const [dark, setDark] = useState(() => {
    if (typeof window !== 'undefined') {
      return (localStorage.getItem('theme') || 'dark') === 'dark'
    }
    return true
  })

  useEffect(() => {
    const theme = dark ? 'dark' : 'light'
    document.documentElement.setAttribute('data-theme', theme)
    localStorage.setItem('theme', theme)
  }, [dark])

  return (
    <label className="swap swap-rotate btn btn-ghost btn-circle btn-sm">
      <input
        type="checkbox"
        checked={!dark}
        onChange={() => setDark(d => !d)}
      />
      {/* Sun icon – shown when dark (checkbox unchecked) */}
      <svg className="swap-off fill-current w-5 h-5" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <path d="M5.64,17l-.71.71a1,1,0,0,0,0,1.41,1,1,0,0,0,1.41,0l.71-.71A1,1,0,0,0,5.64,17ZM5,12a1,1,0,0,0-1-1H3a1,1,0,0,0,0,2H4A1,1,0,0,0,5,12Zm7-7a1,1,0,0,0,1-1V3a1,1,0,0,0-2,0V4A1,1,0,0,0,12,5ZM5.64,7.05a1,1,0,0,0,.7.29,1,1,0,0,0,.71-.29,1,1,0,0,0,0-1.41l-.71-.71A1,1,0,0,0,4.93,6.34Zm12,.29a1,1,0,0,0,.7-.29l.71-.71a1,1,0,1,0-1.41-1.41L17,5.64a1,1,0,0,0,0,1.41A1,1,0,0,0,17.66,7.34ZM21,11H20a1,1,0,0,0,0,2h1a1,1,0,0,0,0-2Zm-9,8a1,1,0,0,0-1,1v1a1,1,0,0,0,2,0V20A1,1,0,0,0,12,19ZM18.36,17A1,1,0,0,0,17,18.36l.71.71a1,1,0,0,0,1.41,0,1,1,0,0,0,0-1.41ZM12,6.5A5.5,5.5,0,1,0,17.5,12,5.51,5.51,0,0,0,12,6.5Zm0,9A3.5,3.5,0,1,1,15.5,12,3.5,3.5,0,0,1,12,15.5Z" />
      </svg>
      {/* Moon icon – shown when light (checkbox checked) */}
      <svg className="swap-on fill-current w-5 h-5" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <path d="M21.64,13a1,1,0,0,0-1.05-.14,8.05,8.05,0,0,1-3.37.73A8.15,8.15,0,0,1,9.08,5.49a8.59,8.59,0,0,1,.25-2A1,1,0,0,0,8,2.36,10.14,10.14,0,1,0,22,14.05,1,1,0,0,0,21.64,13Zm-9.5,6.69A8.14,8.14,0,0,1,7.08,5.22v.27A10.15,10.15,0,0,0,17.22,15.63a9.79,9.79,0,0,0,2.1-.22A8.11,8.11,0,0,1,12.14,19.73Z" />
      </svg>
    </label>
  )
}

export default function App() {
  const [tab, setTab] = useState('feed')
  const [analyzeNotify, setAnalyzeNotify] = useState(false)
  const [vibeVersion, setVibeVersion] = useState(0)
  const [profileVersion, setProfileVersion] = useState(0)

  const handleAnalysisDone = () => {
    if (tab !== 'analyze') setAnalyzeNotify(true)
  }

  const switchTab = (key) => {
    setTab(key)
    if (key === 'analyze') {
      setAnalyzeNotify(false)
      setVibeVersion(v => v + 1)
    }
  }

  return (
    <div className="min-h-screen flex flex-col bg-base-100">
      {/* Header + tabs */}
      <header className="sticky top-0 z-40 bg-base-100 border-b border-base-content/10">
        <div className="max-w-xl mx-auto px-4">
          {/* Title row */}
          <div className="flex items-center justify-between py-2.5">
            <div className="w-9" /> {/* spacer for centering */}
            <h1 className="text-lg font-bold tracking-tight ig-gradient-text flex items-center gap-2">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                <defs>
                  <linearGradient id="ig-grad" x1="0" y1="24" x2="24" y2="0">
                    <stop offset="0%" stopColor="#f97316" />
                    <stop offset="50%" stopColor="#ec4899" />
                    <stop offset="100%" stopColor="#a855f7" />
                  </linearGradient>
                </defs>
                <rect x="2" y="2" width="20" height="20" rx="6" stroke="url(#ig-grad)" strokeWidth="2" />
                <circle cx="12" cy="12" r="5" stroke="url(#ig-grad)" strokeWidth="2" />
                <circle cx="17.5" cy="6.5" r="1.5" fill="url(#ig-grad)" />
              </svg>
              IG Editor
            </h1>
            <ThemeToggle />
          </div>
          {/* Tab bar */}
          <div role="tablist" className="tabs tabs-bordered -mb-px">
            {TABS.map(({ key, label }) => (
              <button
                key={key}
                role="tab"
                aria-selected={tab === key}
                onClick={() => switchTab(key)}
                className={`tab tab-bordered font-semibold text-sm transition-colors relative ${
                  tab === key
                    ? 'tab-active !border-primary text-primary'
                    : 'text-base-content/40 hover:text-base-content/60'
                }`}
              >
                {label}
                {key === 'analyze' && analyzeNotify && (
                  <span className="absolute -top-0.5 -right-0.5 w-2.5 h-2.5 rounded-full bg-success animate-pulse" />
                )}
              </button>
            ))}
          </div>
        </div>
      </header>

      {/* Content — all pages stay mounted so background work survives tab switches */}
      <main className="flex-1 max-w-xl mx-auto w-full px-4 py-5">
        <div className={tab === 'feed' ? '' : 'hidden'}><FeedPage onImported={() => setProfileVersion(v => v + 1)} /></div>
        <div className={tab === 'analyze' ? '' : 'hidden'}><AnalyzePage onAnalysisDone={handleAnalysisDone} onGoToProfile={() => switchTab('profile')} vibeVersion={vibeVersion} /></div>
        <div className={tab === 'profile' ? '' : 'hidden'}><ProfilePage profileVersion={profileVersion} onVibeSaved={() => setVibeVersion(v => v + 1)} onProfileUpdated={() => setVibeVersion(v => v + 1)} /></div>
        <div className={tab === 'historial' ? '' : 'hidden'}><HistorialPage /></div>
      </main>
    </div>
  )
}
