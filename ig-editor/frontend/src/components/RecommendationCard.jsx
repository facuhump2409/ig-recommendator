import { useState } from 'react'

const ADJUSTMENTS = [
  { key: 'brightness', label: 'Brillo', ig: 'Brightness' },
  { key: 'contrast', label: 'Contraste', ig: 'Contrast' },
  { key: 'temperature', label: 'Temperatura', ig: 'Warmth' },
  { key: 'saturation', label: 'Saturación', ig: 'Saturation' },
  { key: 'highlights', label: 'Iluminación', ig: 'Highlights' },
  { key: 'shadows', label: 'Sombras', ig: 'Shadows' },
  { key: 'sharpness', label: 'Nitidez', ig: 'Sharpen', unipolar: true },
]

const rankStyles = {
  1: { badge: 'text-yellow-400 border-yellow-500/50 bg-yellow-500/10', label: '🥇' },
  2: { badge: 'text-zinc-300 border-zinc-400/50 bg-zinc-400/10', label: '🥈' },
  3: { badge: 'text-amber-600 border-amber-700/50 bg-amber-700/10', label: '🥉' },
}

function CopyButton({ text }) {
  const [copied, setCopied] = useState(false)
  const copy = async (e) => {
    e.stopPropagation()
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }
  return (
    <button
      onClick={copy}
      className="shrink-0 text-xs px-2 py-1 rounded-lg bg-base-content/5 hover:bg-base-content/10 transition-colors text-base-content/40 hover:text-base-content"
    >
      {copied ? '✅' : '📋'}
    </button>
  )
}

function AdjustmentRow({ label, ig, value }) {
  const pctAbs = Math.abs(value)
  return (
    <div className="flex items-center gap-2 py-1.5">
      <span className="text-xs text-base-content/50 w-[140px] shrink-0">
        {label} <span className="text-base-content/25 italic">({ig})</span>
      </span>
      <div className="flex-1 relative h-1 bg-base-content/8 rounded-full min-w-0">
        <div
          className="absolute top-0 h-full rounded-full"
          style={{
            left: value >= 0 ? '50%' : `${50 - pctAbs / 2}%`,
            width: `${pctAbs / 2}%`,
            background: value > 0 ? '#a855f7' : '#f97316',
          }}
        />
        <div className="absolute left-1/2 top-0 w-px h-full bg-base-content/20" />
      </div>
      <span className={`text-xs font-mono w-10 text-right shrink-0 font-semibold ${
        value > 0 ? 'text-primary' : value < 0 ? 'text-accent' : 'text-base-content/30'
      }`}>
        {value > 0 ? '+' : ''}{value}
      </span>
    </div>
  )
}

export default function RecommendationCard({ rec, photo, photoUrl, index }) {

  const rs = rankStyles[rec.rank] ?? { badge: 'text-zinc-500 border-zinc-700/50 bg-zinc-700/10', label: `#${rec.rank}` }

  const includeBadge = rec.include === false
    ? <span className="badge badge-error badge-sm gap-1">❌ No publicar</span>
    : <span className="badge badge-success badge-sm gap-1">✅ Publicar</span>

  const scorePct = rec.score != null ? Math.max(0, Math.min(100, rec.score)) : 0

  const adjustments = ADJUSTMENTS.map(({ key, label, ig, unipolar }) => ({
    key, label, ig, value: rec[key] ?? 0, unipolar,
  }))
  const hasAdjustments = adjustments.some(a => a.value !== 0)

  const copyAdjustmentsText = adjustments
    .filter(a => a.value !== 0)
    .map(a => `${a.label}: ${a.value > 0 ? '+' : ''}${a.value}`)
    .join('\n')

  return (
    <div
      className={`glass-card overflow-hidden transition-all ${
        rec.rank === 1 ? 'border-primary/30' : rec.include === false ? 'border-error/30' : ''
      }`}
    >
      {/* Main row — photo + score + description */}
      <div className="flex gap-4 p-4">
        {(photoUrl || photo) && (
          <div className="relative shrink-0">
            <img
              src={photoUrl || URL.createObjectURL(photo)}
              alt={`Photo ${index + 1}`}
              className="w-20 h-20 object-cover rounded-xl"
            />
            {rec.rank != null && (
              <div className={`absolute -top-2.5 -left-2.5 w-8 h-8 rounded-full border flex items-center justify-center text-xs font-bold ${rs.badge}`}>
                {rs.label}
              </div>
            )}
          </div>
        )}

        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2 mb-2">
            {includeBadge}
            {rec.score != null && (
              <span className="text-xs text-base-content/50">Score: <span className="text-base-content font-bold">{rec.score}</span>/100</span>
            )}
          </div>

          {rec.score != null && (
            <div className="w-full h-1.5 bg-base-content/10 rounded-full overflow-hidden mb-2">
              <div
                className="h-full rounded-full"
                style={{ width: `${scorePct}%`, background: 'linear-gradient(90deg, #a855f7, #ec4899, #f97316)' }}
              />
            </div>
          )}

          <p className="text-sm text-base-content/80 leading-snug">{rec.style_description}</p>
          {rec.fit_notes && (
            <p className="text-xs text-base-content/40 mt-1 italic">{rec.fit_notes}</p>
          )}
        </div>
      </div>

      {/* Adjustments — always visible */}
      <div className="px-4 pb-3">
        <div className="flex items-center justify-between mb-1">
          <p className="text-xs uppercase tracking-wider text-base-content/30 font-medium">Ajustes de edición</p>
          {hasAdjustments && <CopyButton text={copyAdjustmentsText} />}
        </div>
        {hasAdjustments ? (
          <div className="space-y-0">
            {adjustments.filter(a => a.value !== 0).map(a => (
              <AdjustmentRow key={a.key} label={a.label} ig={a.ig} value={a.value} />
            ))}
          </div>
        ) : (
          <p className="text-xs text-base-content/30 italic py-1">Sin ajustes — publicar tal cual</p>
        )}
      </div>

    </div>
  )
}
