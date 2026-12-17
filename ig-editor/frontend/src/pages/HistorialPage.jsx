import { useState, useEffect } from 'react'
import RecommendationCard from '../components/RecommendationCard.jsx'
import StoryRecommendationCard from '../components/StoryRecommendationCard.jsx'

function CopyButton({ text }) {
  const [copied, setCopied] = useState(false)
  const copy = async (e) => {
    e.stopPropagation()
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }
  return (
    <button onClick={copy} className="shrink-0 text-xs px-2 py-1 rounded-lg bg-base-content/5 hover:bg-base-content/10 transition-colors text-base-content/40 hover:text-base-content">
      {copied ? '✅' : '📋'}
    </button>
  )
}

/* ── Analysis list view ─────────────────────────────────── */

function AnalysisList({ analyses, onSelect, onDelete, formatDate }) {
  if (analyses.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-center">
        <div className="text-5xl mb-4 opacity-40">📋</div>
        <p className="text-base-content/70 font-medium">No hay análisis guardados</p>
        <p className="text-base-content/40 text-sm mt-1">Analizá fotos y tocá "Guardar análisis"</p>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      {analyses.map((a) => (
        <button
          key={a.id}
          onClick={() => onSelect(a.id)}
          className="w-full glass-card p-4 text-left transition-all hover:border-purple-500/20"
        >
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm text-base-content font-medium">
                {a.analysis_type === 'story' ? '📱 ' : '📸 '}
                {a.photo_count} foto{a.photo_count !== 1 ? 's' : ''} · {a.analysis_type === 'story' ? 'Story' : 'Feed'}
              </p>
              <p className="text-xs text-base-content/40 mt-0.5">{formatDate(a.created_at)}</p>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={(e) => { e.stopPropagation(); onDelete(a.id) }}
                className="text-xs text-base-content/30 hover:text-red-400 transition-colors px-2 py-1"
              >
                🗑️
              </button>
              <span className="text-base-content/30 text-sm">›</span>
            </div>
          </div>

          {a.preview_thumbnails?.length > 0 && (
            <div className="flex gap-1.5 mt-3">
              {a.preview_thumbnails.map((t, i) => (
                <img key={i} src={t.data} alt="" className="w-12 h-12 rounded-lg object-cover" />
              ))}
              {a.photo_count > 3 && (
                <div className="w-12 h-12 rounded-lg bg-base-content/5 flex items-center justify-center text-xs text-base-content/40">
                  +{a.photo_count - 3}
                </div>
              )}
            </div>
          )}
        </button>
      ))}
    </div>
  )
}

/* ── Section chips nav ──────────────────────────────────── */

function SectionNav({ sections, active, onChange }) {
  return (
    <div className="flex gap-2 overflow-x-auto pb-1 scrollbar-hide">
      {sections.map((s) => (
        <button
          key={s.key}
          onClick={() => onChange(s.key)}
          className={`shrink-0 px-3.5 py-1.5 rounded-full text-xs font-semibold transition-all ${
            active === s.key
              ? 'text-base-content ig-gradient shadow-lg shadow-purple-500/20'
              : 'text-base-content/50 bg-base-content/5 hover:bg-base-content/10'
          }`}
        >
          {s.icon} {s.label}
        </button>
      ))}
    </div>
  )
}

/* ── Detail view ────────────────────────────────────────── */

function AnalysisDetail({ detail, onBack, formatDate }) {
  const [section, setSection] = useState('fotos')
  const [photoIdx, setPhotoIdx] = useState(0)
  const isStory = detail.analysis_type === 'story'

  const recs = isStory
    ? (detail.result.story_recommendations || [])
    : (detail.result.photo_recommendations?.slice().sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99)) || [])

  const sections = isStory
    ? [
        { key: 'fotos', icon: '📱', label: 'Stories' },
        ...(detail.result.story_sequence_tips ? [{ key: 'secuencia', icon: '🔄', label: 'Secuencia' }] : []),
        ...(detail.result.overall_story_strategy ? [{ key: 'estrategia', icon: '🎯', label: 'Estrategia' }] : []),
      ]
    : [
        { key: 'fotos', icon: '📸', label: 'Fotos' },
        ...(detail.result.caption_ideas?.length > 0
          ? [{ key: 'captions', icon: '💬', label: 'Captions' }]
          : []),
        ...(detail.result.posting_order?.length > 0
          ? [{ key: 'orden', icon: '🗓️', label: 'Orden' }]
          : []),
        ...(detail.result.feed_aesthetic_summary
          ? [{ key: 'resumen', icon: '📊', label: 'Resumen' }]
          : []),
        ...(detail.result.trend_analysis
          ? [{ key: 'tendencias', icon: '🔥', label: 'Tendencias' }]
          : []),
      ]

  const currentRec = recs[photoIdx]
  const currentThumb = detail.thumbnails?.find(t => t.photo_index === currentRec?.photo_index)

  return (
    <div>
      {/* Header: back + date */}
      <div className="flex items-center gap-3 mb-4">
        <button
          onClick={onBack}
          className="w-9 h-9 rounded-full bg-base-content/5 hover:bg-base-content/10 flex items-center justify-center text-base-content/50 hover:text-base-content transition-colors shrink-0"
        >
          ←
        </button>
        <div className="min-w-0">
          <p className="text-base-content font-semibold text-sm truncate">
            {isStory ? '📱 ' : '📸 '}{detail.photo_count} foto{detail.photo_count !== 1 ? 's' : ''} · {isStory ? 'Story' : 'Feed'}
          </p>
          <p className="text-xs text-base-content/40">
            {formatDate(detail.created_at)}
            {detail.result._meta?.policy_label && ` · Vibe: ${detail.result._meta.policy_label}`}
          </p>
        </div>
      </div>

      {/* Section chips */}
      <SectionNav sections={sections} active={section} onChange={setSection} />

      {/* Section content */}
      <div className="mt-4">

        {/* ── Fotos: one photo at a time ── */}
        {section === 'fotos' && recs.length > 0 && (
          <div>
            {/* Photo navigator */}
            {recs.length > 1 && (
              <div className="flex items-center justify-between mb-3">
                <button
                  onClick={() => setPhotoIdx(Math.max(0, photoIdx - 1))}
                  disabled={photoIdx === 0}
                  className="w-8 h-8 rounded-full bg-base-content/5 hover:bg-base-content/10 flex items-center justify-center text-sm text-base-content/50 hover:text-base-content disabled:opacity-20 disabled:cursor-default transition-all"
                >
                  ‹
                </button>
                <span className="text-xs text-base-content/40 font-medium">
                  {photoIdx + 1} / {recs.length}
                </span>
                <button
                  onClick={() => setPhotoIdx(Math.min(recs.length - 1, photoIdx + 1))}
                  disabled={photoIdx === recs.length - 1}
                  className="w-8 h-8 rounded-full bg-base-content/5 hover:bg-base-content/10 flex items-center justify-center text-sm text-base-content/50 hover:text-base-content disabled:opacity-20 disabled:cursor-default transition-all"
                >
                  ›
                </button>
              </div>
            )}

            {/* Photo dots */}
            {recs.length > 1 && (
              <div className="flex gap-1.5 justify-center mb-4">
                {recs.map((_, i) => (
                  <button
                    key={i}
                    onClick={() => setPhotoIdx(i)}
                    className={`rounded-full transition-all duration-300 ${
                      i === photoIdx ? 'w-4 h-2 ig-gradient' : 'w-2 h-2 bg-base-content/20 hover:bg-white/30'
                    }`}
                  />
                ))}
              </div>
            )}

            {/* Current photo card */}
            {currentRec && (
              isStory ? (
                <StoryRecommendationCard
                  rec={currentRec}
                  photoUrl={currentThumb?.data}
                  index={currentRec.photo_index - 1}
                />
              ) : (
                <RecommendationCard
                  rec={currentRec}
                  photoUrl={currentThumb?.data}
                  index={currentRec.photo_index - 1}
                />
              )
            )}
          </div>
        )}

        {/* ── Captions del post ── */}
        {section === 'captions' && detail.result.caption_ideas?.length > 0 && (
          <div className="glass-card p-5 space-y-2">
            {detail.result.caption_ideas.map((caption, i) => (
              <div key={i} className="flex items-start gap-2 bg-base-content/5 rounded-xl px-3 py-2">
                <p className="flex-1 text-sm text-base-content/70 leading-relaxed">{caption}</p>
                <CopyButton text={caption} />
              </div>
            ))}
          </div>
        )}

        {/* ── Orden de publicación ── */}
        {section === 'orden' && detail.result.posting_order?.length > 0 && (
          <div className="glass-card p-5">
            {detail.result.posting_order_rationale && (
              <p className="text-base-content/50 text-sm mb-4 leading-relaxed">{detail.result.posting_order_rationale}</p>
            )}
            <div className="flex gap-3 overflow-x-auto pb-1">
              {detail.result.posting_order
                .slice()
                .sort((a, b) => a.position - b.position)
                .map((item) => {
                  const thumb = detail.thumbnails?.find(t => t.photo_index === item.photo_index)
                  return (
                    <div key={item.position} className="flex flex-col items-center gap-1.5 shrink-0">
                      <div className="relative">
                        {thumb && (
                          <img src={thumb.data} className="w-16 h-16 rounded-xl object-cover" alt="" />
                        )}
                        <span
                          className="absolute -top-2 -left-2 w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold text-base-content"
                          style={{ background: 'linear-gradient(135deg, #a855f7, #ec4899)' }}
                        >
                          {item.position}
                        </span>
                      </div>
                      <p className="text-xs text-base-content/50 max-w-[64px] text-center line-clamp-2">{item.reason}</p>
                    </div>
                  )
                })}
            </div>
          </div>
        )}

        {/* ── Resumen del feed ── */}
        {section === 'resumen' && detail.result.feed_aesthetic_summary && (
          <div className="glass-card p-5">
            <p className="text-base-content/70 text-sm leading-relaxed">{detail.result.feed_aesthetic_summary}</p>
          </div>
        )}

        {/* ── Tendencias ── */}
        {section === 'tendencias' && detail.result.trend_analysis && (
          <div className="glass-card p-5">
            <p className="text-base-content/70 text-sm leading-relaxed">{detail.result.trend_analysis}</p>
          </div>
        )}

        {/* ── Story: Secuencia ── */}
        {section === 'secuencia' && detail.result.story_sequence_tips && (
          <div className="glass-card p-5">
            <p className="text-base-content/70 text-sm leading-relaxed">{detail.result.story_sequence_tips}</p>
          </div>
        )}

        {/* ── Story: Estrategia ── */}
        {section === 'estrategia' && detail.result.overall_story_strategy && (
          <div className="bg-primary/10 border border-primary/20 rounded-2xl p-4">
            <p className="text-xs font-semibold text-primary mb-1">🎯 Estrategia del día</p>
            <p className="text-xs text-base-content/50 leading-relaxed">{detail.result.overall_story_strategy}</p>
          </div>
        )}
      </div>
    </div>
  )
}

/* ── Main page ──────────────────────────────────────────── */

export default function HistorialPage() {
  const [analyses, setAnalyses] = useState([])
  const [loading, setLoading] = useState(true)
  const [selectedId, setSelectedId] = useState(null)
  const [detail, setDetail] = useState(null)
  const [loadingDetail, setLoadingDetail] = useState(false)

  const loadList = async () => {
    setLoading(true)
    try {
      const res = await fetch('/analyses')
      const data = await res.json()
      setAnalyses(data.analyses || [])
    } catch (e) {
      // silent
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { loadList() }, [])

  const selectAnalysis = async (id) => {
    setSelectedId(id)
    setLoadingDetail(true)
    try {
      const res = await fetch(`/analyses/${id}`)
      const data = await res.json()
      setDetail(data)
    } catch (e) {
      setDetail(null)
    } finally {
      setLoadingDetail(false)
    }
  }

  const goBack = () => {
    setSelectedId(null)
    setDetail(null)
  }

  const deleteAnalysis = async (id) => {
    if (!confirm('¿Eliminar este análisis?')) return
    try {
      await fetch(`/analyses/${id}`, { method: 'DELETE' })
      setAnalyses(prev => prev.filter(a => a.id !== id))
      if (selectedId === id) goBack()
    } catch (e) {
      // silent
    }
  }

  const formatDate = (iso) => {
    const d = new Date(iso)
    return d.toLocaleDateString('es-AR', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
  }

  // Detail view
  if (selectedId) {
    if (loadingDetail) {
      return (
        <div className="flex justify-center py-20">
          <div className="w-8 h-8 rounded-full border-4 border-transparent border-t-pink-500 border-r-purple-500 animate-spin" />
        </div>
      )
    }
    if (detail) {
      return <AnalysisDetail detail={detail} onBack={goBack} formatDate={formatDate} />
    }
  }

  // List view
  return (
    <div>
      <h2 className="text-2xl font-bold ig-gradient-text mb-5">Historial</h2>

      {loading ? (
        <div className="space-y-3">
          {[1, 2, 3].map(i => (
            <div key={i} className="glass-card p-4">
              <div className="h-4 w-40 skeleton rounded mb-2" />
              <div className="h-3 w-24 skeleton rounded" />
            </div>
          ))}
        </div>
      ) : (
        <AnalysisList
          analyses={analyses}
          onSelect={selectAnalysis}
          onDelete={deleteAnalysis}
          formatDate={formatDate}
        />
      )}
    </div>
  )
}
