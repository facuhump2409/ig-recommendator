import { useState } from 'react'

const ADJUSTMENTS = [
  { key: 'brightness', label: 'Brillo', ig: 'Brightness' },
  { key: 'contrast', label: 'Contraste', ig: 'Contrast' },
  { key: 'temperature', label: 'Temperatura', ig: 'Warmth' },
  { key: 'saturation', label: 'Saturación', ig: 'Saturation' },
]

function AdjustmentRow({ label, ig, value }) {
  const pctAbs = Math.abs(value)
  return (
    <div className="flex items-center gap-2 py-1">
      <span className="text-xs text-base-content/50 w-[120px] shrink-0">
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
      </div>
      <span className={`text-xs font-mono w-8 text-right ${
        value > 0 ? 'text-purple-400' : value < 0 ? 'text-orange-400' : 'text-base-content/30'
      }`}>
        {value > 0 ? '+' : ''}{value}
      </span>
    </div>
  )
}

const STICKER_ICONS = {
  ubicación: '📍',
  encuesta: '📊',
  pregunta: '❓',
  emoji: '😊',
  hashtag: '#️⃣',
  mención: '@',
  música: '🎵',
  countdown: '⏳',
  quiz: '🧠',
}

function StickerChip({ sticker }) {
  const lower = sticker.toLowerCase()
  const icon = Object.entries(STICKER_ICONS).find(([k]) => lower.includes(k))?.[1] || '✨'
  return (
    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-primary/10 text-primary text-xs font-medium">
      {icon} {sticker}
    </span>
  )
}

export default function StoryRecommendationCard({ rec, photoUrl, index }) {
  const [expanded, setExpanded] = useState(true)

  const score = rec.score ?? 0
  const scoreColor = score >= 70 ? 'text-success' : score >= 50 ? 'text-warning' : 'text-error'

  return (
    <div className="glass-card overflow-hidden">
      {/* Header with photo and score */}
      <div
        className="flex items-center gap-3 p-3 cursor-pointer hover:bg-base-content/5 transition-colors"
        onClick={() => setExpanded(e => !e)}
      >
        {photoUrl && (
          <div className="relative">
            <img src={photoUrl} className="w-14 h-14 rounded-lg object-cover" alt="" />
            {/* 9:16 aspect indicator */}
            <div className="absolute inset-0 rounded-lg border-2 border-primary/30 pointer-events-none" />
          </div>
        )}
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-xs font-medium text-base-content/50">📱 Story {index + 1}</span>
            <span className={`text-sm font-bold ${scoreColor}`}>{score}/100</span>
          </div>
          <p className="text-xs text-base-content/40 line-clamp-1 mt-0.5">{rec.style_description}</p>
        </div>
        <span className="text-base-content/30 text-sm">{expanded ? '▲' : '▼'}</span>
      </div>

      {expanded && (
        <div className="px-4 pb-4 space-y-3 border-t border-base-content/5 pt-3">
          {/* Crop suggestion */}
          {rec.crop_suggestion && (
            <div>
              <p className="text-xs font-medium text-base-content/60 mb-1">✂️ Encuadre 9:16</p>
              <p className="text-xs text-base-content/40 leading-relaxed">{rec.crop_suggestion}</p>
            </div>
          )}

          {/* Filter recommendation */}
          {rec.filter_recommendation && (
            <div>
              <p className="text-xs font-medium text-base-content/60 mb-1">🎨 Filtro / Edición</p>
              <p className="text-xs text-base-content/40">{rec.filter_recommendation}</p>
            </div>
          )}

          {/* Editing adjustments */}
          <div>
            <p className="text-xs font-medium text-base-content/60 mb-1">⚙️ Ajustes de edición</p>
            {ADJUSTMENTS.map(({ key, label, ig }) => {
              const val = rec[key]
              if (val == null) return null
              return <AdjustmentRow key={key} label={label} ig={ig} value={val} />
            })}
          </div>

          {/* Text overlay */}
          {rec.text_overlay && (
            <div>
              <p className="text-xs font-medium text-base-content/60 mb-1.5">✍️ Texto sugerido</p>
              <div
                className="rounded-xl p-3 text-center"
                style={{
                  backgroundColor: 'rgba(0,0,0,0.6)',
                  border: `1px solid ${rec.text_overlay.color || '#fff'}30`,
                }}
              >
                <p
                  className="text-sm font-medium leading-snug"
                  style={{
                    color: rec.text_overlay.color || '#ffffff',
                    fontFamily: rec.text_overlay.font_style === 'Neón' ? 'cursive'
                      : rec.text_overlay.font_style === 'Máquina de escribir' ? 'monospace'
                      : rec.text_overlay.font_style === 'Fuerte' ? 'Impact, sans-serif'
                      : 'sans-serif',
                  }}
                >
                  {rec.text_overlay.text}
                </p>
                <p className="text-xs text-base-content/30 mt-1.5">
                  Fuente: {rec.text_overlay.font_style} · {rec.text_overlay.placement}
                </p>
              </div>
            </div>
          )}

          {/* Stickers */}
          {rec.stickers?.length > 0 && (
            <div>
              <p className="text-xs font-medium text-base-content/60 mb-1.5">🏷️ Stickers recomendados</p>
              <div className="flex flex-wrap gap-1.5">
                {rec.stickers.map((s, i) => <StickerChip key={i} sticker={s} />)}
              </div>
              {rec.sticker_details && (
                <p className="text-xs text-base-content/30 mt-1.5 leading-relaxed">{rec.sticker_details}</p>
              )}
            </div>
          )}

          {/* Music */}
          {rec.music_suggestion && (
            <div>
              <p className="text-xs font-medium text-base-content/60 mb-1">🎵 Música</p>
              <p className="text-xs text-base-content/40">{rec.music_suggestion}</p>
            </div>
          )}

          {/* Engagement tips */}
          {rec.engagement_tips && (
            <div className="bg-success/10 rounded-xl p-3">
              <p className="text-xs font-medium text-success mb-1">💬 Tips de engagement</p>
              <p className="text-xs text-base-content/50 leading-relaxed">{rec.engagement_tips}</p>
            </div>
          )}

          {/* Posting time */}
          {rec.posting_time && (
            <div className="flex items-center gap-1.5">
              <span className="text-xs">🕐</span>
              <span className="text-xs text-base-content/40">Mejor horario: <strong className="text-base-content/60">{rec.posting_time}</strong></span>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
