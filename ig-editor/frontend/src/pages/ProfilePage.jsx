import { useState, useEffect } from 'react'
import VibeSettings from '../components/VibeSettings.jsx'

const SECTIONS = [
  { icon: '✅', label: 'Fortalezas', key: 'strengths' },
  { icon: '⚠️', label: 'Debilidades', key: 'weaknesses' },
  { icon: '🎨', label: 'Paleta de color', key: 'color_palette' },
  { icon: '✏️', label: 'Estilo de edición', key: 'editing_style' },
  { icon: '📐', label: 'Composición', key: 'composition' },
  { icon: '💡', label: 'Iluminación', key: 'lighting' },
  { icon: '🎭', label: 'Mood', key: 'mood' },
  { icon: '📌', label: 'Temas', key: 'themes' },
]

function ScoreRing({ score, size = 120 }) {
  const radius = (size - 12) / 2
  const circumference = 2 * Math.PI * radius
  const progress = (score / 100) * circumference
  const color = score >= 71 ? '#22c55e' : score >= 51 ? '#f59e0b' : '#ef4444'

  return (
    <div className="relative inline-flex items-center justify-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="currentColor" className="text-base-content/10" strokeWidth="8" />
        <circle
          cx={size / 2} cy={size / 2} r={radius} fill="none"
          stroke={color} strokeWidth="8" strokeLinecap="round"
          strokeDasharray={circumference} strokeDashoffset={circumference - progress}
          style={{ transition: 'stroke-dashoffset 1s ease-out' }}
        />
      </svg>
      <div className="absolute flex flex-col items-center">
        <span className="text-3xl font-bold" style={{ color }}>{score}</span>
        <span className="text-xs text-base-content/40">/ 100</span>
      </div>
    </div>
  )
}

function ScoreChart({ history }) {
  const scored = history.filter(item => Number.isFinite(item.score))
  if (scored.length < 2) return null

  const scores = scored.map(h => h.score)
  const min = Math.max(0, Math.min(...scores) - 10)
  const max = Math.min(100, Math.max(...scores) + 10)
  const range = max - min || 1

  const w = 300
  const h = 120
  const padX = 30
  const padY = 10
  const chartW = w - padX * 2
  const chartH = h - padY * 2

  const points = scored.map((item, i) => {
    const x = padX + (i / (scored.length - 1)) * chartW
    const y = padY + chartH - (((item.score - min) / range) * chartH)
    return { x, y, score: item.score, date: item.created_at }
  })

  const linePath = points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x} ${p.y}`).join(' ')
  const areaPath = `${linePath} L ${points[points.length - 1].x} ${padY + chartH} L ${points[0].x} ${padY + chartH} Z`

  return (
    <div className="glass-card p-4">
      <p className="text-xs font-medium text-base-content/50 mb-3">📈 Evolución del score</p>
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full" style={{ maxHeight: 140 }}>
        <defs>
          <linearGradient id="chart-grad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#a855f7" stopOpacity="0.3" />
            <stop offset="100%" stopColor="#a855f7" stopOpacity="0" />
          </linearGradient>
        </defs>
        {/* Grid lines */}
        {[min, Math.round((min + max) / 2), max].map(v => {
          const y = padY + chartH - (((v - min) / range) * chartH)
          return (
            <g key={v}>
              <line x1={padX} y1={y} x2={w - padX} y2={y} stroke="currentColor" className="text-base-content/10" strokeDasharray="4" />
              <text x={padX - 4} y={y + 3} textAnchor="end" className="fill-base-content/30" fontSize="9">{v}</text>
            </g>
          )
        })}
        {/* Area */}
        <path d={areaPath} fill="url(#chart-grad)" />
        {/* Line */}
        <path d={linePath} fill="none" stroke="#a855f7" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        {/* Dots */}
        {points.map((p, i) => (
          <g key={i}>
            <circle cx={p.x} cy={p.y} r="4" fill="#a855f7" stroke="white" strokeWidth="2" />
            <text x={p.x} y={padY + chartH + 12} textAnchor="middle" className="fill-base-content/30" fontSize="8">
              {new Date(p.date).toLocaleDateString('es-AR', { day: '2-digit', month: 'short' })}
            </text>
          </g>
        ))}
      </svg>
    </div>
  )
}

function HistoryList({ history, selected, onSelect }) {
  return (
    <div className="glass-card p-4">
      <p className="text-xs font-medium text-base-content/50 mb-3">🕐 Análisis anteriores</p>
      <div className="space-y-2 max-h-60 overflow-y-auto">
        {history.slice().reverse().map((item) => {
          const date = new Date(item.created_at)
          const isActive = selected?.id === item.id
          return (
            <button
              key={item.id}
              onClick={() => onSelect(item)}
              className={`w-full flex items-center justify-between p-2.5 rounded-xl text-left transition-colors ${
                isActive ? 'bg-primary/10 border border-primary/30' : 'bg-base-content/5 hover:bg-base-content/10'
              }`}
            >
              <div>
                <p className="text-xs font-medium text-base-content/70">
                  {date.toLocaleDateString('es-AR', { day: '2-digit', month: 'long', year: 'numeric' })}
                </p>
                <p className="text-xs text-base-content/30">
                  {date.toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit' })} · {item.photo_count} fotos
                </p>
              </div>
              <div className="flex items-center gap-1.5">
                <span className={`text-lg font-bold ${
                  (item.score ?? 0) >= 71 ? 'text-success' : (item.score ?? 0) >= 51 ? 'text-warning' : 'text-error'
                }`}>
                  {item.score ?? '–'}
                </span>
              </div>
            </button>
          )
        })}
      </div>
    </div>
  )
}

export default function ProfilePage({ onVibeSaved, onProfileUpdated, profileVersion }) {
  const [profile, setProfile] = useState(null)
  const [history, setHistory] = useState([])
  const [running, setRunning] = useState(false)
  const [selected, setSelected] = useState(null)
  const [loading, setLoading] = useState(true)
  const [refreshError, setRefreshError] = useState(null)

  useEffect(() => {
    const load = async () => {
      setLoading(true)
      try {
        const [profRes, histRes] = await Promise.all([
          fetch('/feed-profile'),
          fetch('/feed-profile-history'),
        ])
        const profData = await profRes.json()
        const histData = await histRes.json()
        setProfile(profData.profile)
        setRunning(profData.running)
        setRefreshError(profData.error)
        setHistory(histData.history || [])
      } catch (e) {
        // silent
      } finally {
        setLoading(false)
      }
    }
    load()
  }, [profileVersion])

  // Poll while running
  useEffect(() => {
    if (!running) return
    const interval = setInterval(async () => {
      try {
        const res = await fetch('/feed-profile')
        const data = await res.json()
        setRunning(data.running)
        if (!data.running) setRefreshError(data.error)
        if (!data.running && data.profile) {
          setProfile(data.profile)
          onProfileUpdated?.()
          const histRes = await fetch('/feed-profile-history')
          const histData = await histRes.json()
          setHistory(histData.history || [])
        }
      } catch (e) { /* silent */ }
    }, 5000)
    return () => clearInterval(interval)
  }, [running])

  const displayProfile = selected?.profile || profile
  const displayScore = selected?.score ?? displayProfile?.score

  if (loading) {
    return (
      <div className="flex flex-col items-center py-20 gap-3">
        <div className="w-10 h-10 rounded-full border-4 border-transparent border-t-primary animate-spin" />
        <p className="text-sm text-base-content/40">Cargando perfil...</p>
      </div>
    )
  }

  const refresh = async () => {
    setRefreshError(null)
    try {
      const res = await fetch('/feed-profile', { method: 'POST' })
      if (!res.ok) throw new Error()
      setRunning(true)
    } catch {
      setRefreshError('No se pudo iniciar la actualización')
    }
  }

  return (
    <div className="space-y-4">
      <VibeSettings onSaved={onVibeSaved} />

      {/* Header */}
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold ig-gradient-text">Perfil del Feed</h2>
          <p className="text-base-content/40 text-sm mt-0.5">
            {selected
              ? `Análisis del ${new Date(selected.created_at).toLocaleDateString('es-AR', { day: '2-digit', month: 'long', year: 'numeric' })}`
              : profile
              ? profile._source === 'initial_visual_review'
                ? `Perfil inicial · revisión visual de ${profile._photo_count} fotos`
                : profile._source === 'local_ai_reviewed'
                ? `Perfil inicial · análisis local y revisión de ${profile._photo_count} fotos`
                : `Tu estética actual · ${profile._photo_count} fotos analizadas`
              : 'Todavía no hay un perfil de tu feed'}
          </p>
          {selected && (
            <button onClick={() => setSelected(null)} className="text-xs text-primary mt-1 hover:underline">
              ← Volver al actual
            </button>
          )}
        </div>
        {!selected && (
          <button onClick={refresh} disabled={running} className="btn btn-sm btn-outline shrink-0">
            {running ? 'Actualizando...' : 'Actualizar perfil'}
          </button>
        )}
      </div>

      {refreshError && !running && (
        <div role="alert" className="alert alert-error text-sm">
          <span>
            No se pudo actualizar el perfil: {refreshError}
            {profile && ' Se sigue usando el último perfil válido.'}
          </span>
        </div>
      )}

      {!profile && !running && (
        <div className="glass-card p-6 text-center">
          <div className="text-4xl mb-2 opacity-40">🧠</div>
          <p className="text-sm text-base-content/50">
            Importá tu export de Instagram desde la pestaña Feed. Las recomendaciones necesitan el perfil para compararse con tu Instagram.
          </p>
        </div>
      )}

      {/* Running indicator */}
      {running && !selected && (
        <div className="glass-card p-4">
          <div className="flex items-center gap-2">
            <div className="w-4 h-4 rounded-full border-2 border-transparent border-t-primary animate-spin" />
            <span className="text-sm text-base-content/50">Analizando perfil del feed...</span>
          </div>
        </div>
      )}

      {/* Score */}
      {displayScore != null && (
        <div className="glass-card p-6 flex flex-col items-center gap-3">
          <ScoreRing score={displayScore} />
          <p className="text-xs text-base-content/40 text-center max-w-xs">
            {displayScore >= 71
              ? '¡Tu feed tiene buena estética! Seguí así 🎯'
              : displayScore >= 51
              ? 'Tu feed va por buen camino — seguí las recomendaciones 💪'
              : 'Hay mucho potencial — aplicá las recomendaciones para mejorar 🚀'}
          </p>
        </div>
      )}

      {/* Chart */}
      {history.length >= 2 && <ScoreChart history={history} />}

      {/* Overall aesthetic */}
      {displayProfile?.overall_aesthetic && (
        <div className="glass-card p-4">
          <p className="text-xs font-medium text-base-content/50 mb-2">🎯 Resumen</p>
          <p className="text-sm text-base-content/70 leading-relaxed">{displayProfile.overall_aesthetic}</p>
        </div>
      )}

      {/* Sections */}
      {displayProfile && (
        <div className="glass-card p-4 space-y-3">
          {SECTIONS.map(({ icon, label, key }) => displayProfile[key] && (
            <div key={key}>
              <p className="text-xs font-medium text-base-content/60 mb-0.5">{icon} {label}</p>
              <p className="text-xs text-base-content/40 leading-relaxed">{displayProfile[key]}</p>
            </div>
          ))}
        </div>
      )}

      {/* Recommendations */}
      {displayProfile?.recommendations && (
        <div className="bg-primary/10 border border-primary/20 rounded-2xl p-4">
          <p className="text-xs font-semibold text-primary mb-2">🚀 Recomendaciones para tus próximas fotos</p>
          <p className="text-xs text-base-content/50 leading-relaxed whitespace-pre-line">{displayProfile.recommendations}</p>
        </div>
      )}

      {/* History list */}
      {history.length > 0 && <HistoryList history={history} selected={selected} onSelect={setSelected} />}
    </div>
  )
}
