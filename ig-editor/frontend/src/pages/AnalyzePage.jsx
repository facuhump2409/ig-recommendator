import { useState, useRef, useCallback } from 'react'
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

function SlidingDots({ total, current }) {
  if (total <= 1) return null
  const maxDots = 5
  if (total <= maxDots) {
    return (
      <div className="flex gap-1.5 justify-center mt-4">
        {Array.from({ length: total }).map((_, i) => (
          <div
            key={i}
            className={`rounded-full transition-all duration-300 ${
              i === current ? 'w-4 h-2 bg-primary' : 'w-2 h-2 bg-base-content/30'
            }`}
          />
        ))}
      </div>
    )
  }
  let start = Math.max(0, current - Math.floor(maxDots / 2))
  let end = start + maxDots
  if (end > total) { end = total; start = end - maxDots }
  return (
    <div className="flex gap-1.5 justify-center mt-4 items-center">
      {start > 0 && <div className="w-1.5 h-1.5 rounded-full bg-base-content/20" />}
      {Array.from({ length: end - start }).map((_, i) => {
        const idx = start + i
        return (
          <div
            key={idx}
            className={`rounded-full transition-all duration-300 ${
              idx === current ? 'w-4 h-2 bg-primary' : 'w-2 h-2 bg-base-content/30'
            }`}
          />
        )
      })}
      {end < total && <div className="w-1.5 h-1.5 rounded-full bg-base-content/20" />}
    </div>
  )
}

export default function AnalyzePage({ onAnalysisDone }) {
  const [mode, setMode] = useState('feed') // 'feed' | 'story'
  const [photos, setPhotos] = useState([])
  const [current, setCurrent] = useState(0)
  const [fading, setFading] = useState(false)
  const [analyzing, setAnalyzing] = useState(false)
  const [results, setResults] = useState(null)
  const [error, setError] = useState(null)
  const [saving, setSaving] = useState(false)
  const [savedId, setSavedId] = useState(null)
  const [progress, setProgress] = useState('')
  const inputRef = useRef()

  const [previewUrls, setPreviewUrls] = useState([])

  // Resize an image file to a 600x600 thumbnail (matching backend /profile-cache)
  const createThumbnail = (file) => {
    return new Promise((resolve) => {
      const img = new Image()
      const raw = URL.createObjectURL(file)
      img.onload = () => {
        const size = 600
        const scale = Math.min(size / img.width, size / img.height, 1)
        const w = Math.round(img.width * scale)
        const h = Math.round(img.height * scale)
        const canvas = document.createElement('canvas')
        canvas.width = w
        canvas.height = h
        canvas.getContext('2d').drawImage(img, 0, 0, w, h)
        URL.revokeObjectURL(raw)
        resolve(canvas.toDataURL('image/jpeg', 0.82))
      }
      img.src = raw
    })
  }

  const handleFiles = async (files) => {
    const valid = Array.from(files).filter(f => f.type.startsWith('image/')).slice(0, 10)
    const thumbs = await Promise.all(valid.map(createThumbnail))
    setPhotos(prev => {
      const next = [...prev, ...valid].slice(0, 10)
      setCurrent(prev.length === 0 ? 0 : prev.length)
      return next
    })
    setPreviewUrls(prev => [...prev, ...thumbs].slice(0, 10))
  }

  const handleDrop = (e) => {
    e.preventDefault()
    handleFiles(e.dataTransfer.files)
  }

  const removePhoto = (i) => {
    setPhotos(prev => {
      const next = prev.filter((_, idx) => idx !== i)
      setCurrent(c => Math.min(c, Math.max(0, next.length - 1)))
      return next
    })
    setPreviewUrls(prev => prev.filter((_, idx) => idx !== i))
  }

  const navigate = useCallback((dir) => {
    if (photos.length === 0) return
    setFading(true)
    setTimeout(() => {
      setCurrent(prev => {
        const next = prev + dir
        if (next < 0) return photos.length - 1
        if (next >= photos.length) return 0
        return next
      })
      setFading(false)
    }, 150)
  }, [photos.length])

  const analyze = async () => {
    if (photos.length === 0) return
    setAnalyzing(true)
    setError(null)
    setResults(null)
    setSavedId(null)
    setProgress('Subiendo fotos...')

    const formData = new FormData()
    photos.forEach(p => formData.append('photos', p))

    const endpoint = mode === 'story' ? '/analyze-stories' : '/analyze'

    try {
      setProgress(mode === 'story' ? 'Analizando stories con IA...' : 'Tu CM está analizando con IA...')
      const res = await fetch(endpoint, { method: 'POST', body: formData })
      const data = await res.json()
      if (data.error) {
        setError(data.error)
      } else {
        setResults(data)
        // Auto-save to historial
        setProgress('Guardando en Historial...')
        try {
          const thumbnails = previewUrls.map((d, i) => ({ photo_index: i + 1, data: d }))
          const saveRes = await fetch('/analyses', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ result: data, thumbnails, type: mode }),
          })
          const saveData = await saveRes.json()
          setSavedId(saveData.id)
        } catch (e) {
          // save failed silently, user can still manually save
        }
        onAnalysisDone?.()
      }
    } catch (e) {
      setError('Error de conexión')
    } finally {
      setAnalyzing(false)
      setProgress('')
    }
  }

  const saveAnalysis = async () => {
    if (!results) return
    setSaving(true)
    try {
      const thumbnails = previewUrls.map((data, i) => ({ photo_index: i + 1, data }))
      const res = await fetch('/analyses', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ result: results, thumbnails, type: mode }),
      })
      const data = await res.json()
      setSavedId(data.id)
    } catch (e) {
      setError('Error guardando análisis')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div>
      {/* Header row */}
      <div className="flex items-center justify-between mb-3">
        <div>
          <h2 className="text-2xl font-bold ig-gradient-text">Analizar Fotos</h2>
          {photos.length > 0 && (
            <p className="text-base-content/40 text-sm mt-0.5">{photos.length} foto{photos.length !== 1 ? 's' : ''} seleccionada{photos.length !== 1 ? 's' : ''}</p>
          )}
        </div>
        {photos.length > 0 && photos.length < (mode === 'story' ? 5 : 10) && (
          <button
            onClick={() => inputRef.current.click()}
            className="btn btn-sm btn-primary text-white"
          >
            ＋ Agregar
          </button>
        )}
      </div>

      {/* Mode toggle */}
      <div className="flex gap-1 p-1 bg-base-content/5 rounded-xl mb-5">
        <button
          onClick={() => { setMode('feed'); setResults(null); setError(null) }}
          className={`flex-1 py-2 rounded-lg text-sm font-medium transition-all ${
            mode === 'feed'
              ? 'bg-primary text-white shadow-sm'
              : 'text-base-content/40 hover:text-base-content/60'
          }`}
        >
          📸 Feed Post
        </button>
        <button
          onClick={() => { setMode('story'); setResults(null); setError(null) }}
          className={`flex-1 py-2 rounded-lg text-sm font-medium transition-all ${
            mode === 'story'
              ? 'bg-primary text-white shadow-sm'
              : 'text-base-content/40 hover:text-base-content/60'
          }`}
        >
          📱 Story
        </button>
      </div>

      {/* Hidden file input */}
      <input
        ref={inputRef}
        type="file"
        multiple
        accept="image/*"
        className="hidden"
        onChange={e => handleFiles(e.target.files)}
      />

      {photos.length === 0 ? (
        /* Drop zone — shown when no photos */
        <div
          onDrop={handleDrop}
          onDragOver={e => e.preventDefault()}
          onClick={() => inputRef.current.click()}
          className="ig-gradient-border rounded-2xl p-8 text-center cursor-pointer transition-all mb-4"
          style={{ backgroundColor: 'rgba(168,85,247,0.04)' }}
        >
          <p className="text-4xl mb-3">⬆️</p>
          <p className="text-base-content/80 font-medium">Arrastrá tus fotos o tocá para seleccionar</p>
          <p className="text-base-content/40 text-sm mt-1">Máximo {mode === 'story' ? '5' : '10'} fotos · JPG, PNG</p>
        </div>
      ) : (
        /* Carousel — same style as FeedPage */
        <div className="glass-card p-3 max-w-sm mx-auto mb-4">
          <div className="relative group">
            {/* Counter badge */}
            <div className="absolute top-3 right-3 z-10 bg-black/60 backdrop-blur-sm text-white text-xs font-semibold px-2 py-1 rounded-full">
              {current + 1}/{photos.length}
            </div>

            {/* Remove button */}
            <button
              onClick={() => removePhoto(current)}
              className="absolute top-3 left-3 z-10 w-8 h-8 rounded-full bg-black/60 hover:bg-red-600 backdrop-blur-sm border border-white/10 flex items-center justify-center text-white text-sm transition-colors"
              aria-label="Eliminar foto"
            >
              ✕
            </button>

            {/* Image */}
            <div className="aspect-square w-full rounded-xl overflow-hidden bg-base-300">
              <img
                key={current}
                src={previewUrls[current]}
                alt={`Foto ${current + 1}`}
                className="w-full h-full object-cover rounded-xl"
                style={{
                  opacity: fading ? 0 : 1,
                  transition: 'opacity 0.15s ease-in-out',
                }}
              />
            </div>

            {/* Prev arrow */}
            {photos.length > 1 && (
              <button
                onClick={() => navigate(-1)}
                aria-label="Anterior"
                className={`
                  absolute left-2 top-1/2 -translate-y-1/2 z-10
                  w-9 h-9 rounded-full bg-black/40 backdrop-blur-sm border border-base-content/10
                  flex items-center justify-center text-base-content text-lg
                  transition-opacity duration-200
                  md:opacity-0 md:group-hover:opacity-100
                  opacity-100
                  hover:bg-black/60
                `}
              >
                ‹
              </button>
            )}

            {/* Next arrow */}
            {photos.length > 1 && (
              <button
                onClick={() => navigate(1)}
                aria-label="Siguiente"
                className={`
                  absolute right-2 top-1/2 -translate-y-1/2 z-10
                  w-9 h-9 rounded-full bg-black/40 backdrop-blur-sm border border-base-content/10
                  flex items-center justify-center text-base-content text-lg
                  transition-opacity duration-200
                  md:opacity-0 md:group-hover:opacity-100
                  opacity-100
                  hover:bg-black/60
                `}
              >
                ›
              </button>
            )}
          </div>

          {/* Dots */}
          <SlidingDots total={photos.length} current={current} />
        </div>
      )}

      {/* Analyze button */}
      <button
        onClick={analyze}
        disabled={analyzing || photos.length === 0}
        className="w-full py-3.5 rounded-2xl font-bold text-white text-base mb-6 transition-opacity disabled:opacity-40"
        style={{ background: 'linear-gradient(135deg, #a855f7, #ec4899, #f97316)' }}
      >
        {analyzing
          ? `⏳ ${mode === 'story' ? 'Analizando stories...' : 'Tu CM está analizando...'}`
          : `✨ Analizar${photos.length > 0 ? ` ${photos.length} foto${photos.length !== 1 ? 's' : ''}` : ''} ${mode === 'story' ? 'para Story' : 'con IA'}`}
      </button>

      {/* Loading spinner with progress */}
      {analyzing && (
        <div className="flex flex-col items-center py-10 gap-3 text-base-content/50">
          <div
            className="w-12 h-12 rounded-full border-4 border-transparent border-t-pink-500 border-r-purple-500 animate-spin"
          />
          <p className="font-medium">{progress || 'Analizando...'}</p>
          <p className="text-sm text-base-content/40">Podés cambiar de pestaña — el resultado se guarda automáticamente en Historial</p>
        </div>
      )}

      {error && (
        <div className="alert alert-error text-sm mb-4">
          {error}
        </div>
      )}

      {results && (
        <div className="space-y-4">

          {/* Auto-saved indicator */}
          {savedId && (
            <div className="text-center text-xs text-success py-2">✅ Guardado automáticamente en Historial</div>
          )}
          {!savedId && results && (
            <button
              onClick={saveAnalysis}
              disabled={saving}
              className="btn btn-outline btn-sm w-full"
            >
              {saving ? '⏳ Guardando...' : '💾 Guardar análisis'}
            </button>
          )}

          {mode === 'story' ? (
            /* ===== STORY RESULTS ===== */
            <>
              {/* Story recommendations */}
              <div>
                <h3 className="font-semibold text-base-content mb-3 flex items-center gap-2">
                  <span>📱</span>
                  <span className="ig-gradient-text">Recomendaciones de Stories</span>
                </h3>
                <div className="space-y-4">
                  {results.story_recommendations?.map((rec, i) => (
                    <StoryRecommendationCard
                      key={i}
                      rec={rec}
                      photoUrl={previewUrls[rec.photo_index - 1] ?? previewUrls[i]}
                      index={rec.photo_index - 1}
                    />
                  ))}
                </div>
              </div>

              {/* Story sequence tips */}
              {results.story_sequence_tips && (
                <div className="glass-card p-5">
                  <h3 className="font-semibold text-base-content mb-2 flex items-center gap-2">
                    <span>🔄</span>
                    <span className="ig-gradient-text">Secuencia de stories</span>
                  </h3>
                  <p className="text-base-content/70 text-sm leading-relaxed">{results.story_sequence_tips}</p>
                </div>
              )}

              {/* Overall strategy */}
              {results.overall_story_strategy && (
                <div className="bg-primary/10 border border-primary/20 rounded-2xl p-4">
                  <p className="text-xs font-semibold text-primary mb-1">🎯 Estrategia del día</p>
                  <p className="text-xs text-base-content/50 leading-relaxed">{results.overall_story_strategy}</p>
                </div>
              )}
            </>
          ) : (
            /* ===== FEED RESULTS ===== */
            <>
              {/* Per-photo recommendations — FIRST */}
              <div>
                <h3 className="font-semibold text-base-content mb-3 flex items-center gap-2">
                  <span>📸</span>
                  <span className="ig-gradient-text">Recomendaciones por foto</span>
                </h3>
                <p className="text-base-content/40 text-xs mb-3">Abrí cada foto en Instagram → Editar y aplicá estos valores.</p>

                {/* Post captions */}
                {results.caption_ideas?.length > 0 && (
                  <div className="glass-card p-4 mb-4">
                    <p className="text-xs uppercase tracking-wider text-base-content/30 font-medium mb-2">💬 Captions para el post</p>
                    <div className="space-y-2">
                      {results.caption_ideas.map((caption, i) => (
                        <div key={i} className="flex items-start gap-2 bg-base-content/5 rounded-xl px-3 py-2">
                          <p className="flex-1 text-sm text-base-content/70 leading-relaxed">{caption}</p>
                          <CopyButton text={caption} />
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                <div className="space-y-4">
                  {results.photo_recommendations
                    ?.slice()
                    .sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99))
                    .map((rec, i) => (
                      <RecommendationCard
                        key={i}
                        rec={rec}
                        photo={photos[rec.photo_index - 1] ?? photos[i]}
                        photoUrl={previewUrls[rec.photo_index - 1] ?? previewUrls[i]}
                        index={rec.photo_index - 1}
                      />
                    ))}
                </div>
              </div>

              {/* Posting order */}
              {results.posting_order?.length > 0 && (
                <div className="glass-card p-5">
                  <h3 className="font-semibold text-base-content mb-1 flex items-center gap-2">
                    <span>🗓️</span>
                    <span className="ig-gradient-text">Orden de publicación</span>
                  </h3>
                  {results.posting_order_rationale && (
                    <p className="text-base-content/40 text-xs mb-3">{results.posting_order_rationale}</p>
                  )}
                  <div className="flex gap-3 overflow-x-auto pb-1">
                    {results.posting_order
                      .slice()
                      .sort((a, b) => a.position - b.position)
                      .map((item) => {
                        const url = previewUrls[item.photo_index - 1]
                        return (
                          <div key={item.position} className="flex flex-col items-center gap-1.5 shrink-0">
                            <div className="relative">
                              {url && (
                                <img
                                  src={url}
                                  className="w-16 h-16 rounded-xl object-cover"
                                  alt=""
                                />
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

              {/* Feed aesthetic summary */}
              <div className="glass-card p-5">
                <h3 className="font-semibold text-base-content mb-2 flex items-center gap-2">
                  <span>📊</span>
                  <span className="ig-gradient-text">Resumen del Feed</span>
                </h3>
                <p className="text-base-content/70 text-sm leading-relaxed">{results.feed_aesthetic_summary}</p>
              </div>

              {/* Trend analysis */}
              <div className="glass-card p-5">
                <h3 className="font-semibold text-base-content mb-2 flex items-center gap-2">
                  <span>🔥</span>
                  <span className="ig-gradient-text">Tendencias</span>
                </h3>
                <p className="text-base-content/70 text-sm leading-relaxed">{results.trend_analysis}</p>
              </div>

              {/* Content ideas */}
              {results.content_ideas?.length > 0 && (
                <div className="glass-card p-5">
                  <h3 className="font-semibold text-base-content mb-3 flex items-center gap-2">
                    <span>💡</span>
                    <span className="ig-gradient-text">Ideas de contenido</span>
                  </h3>
                  <div className="space-y-3">
                    {results.content_ideas.map((idea, i) => (
                      <div key={i} className="flex gap-3">
                        <span className="ig-gradient-text font-bold shrink-0">{i + 1}.</span>
                        <div>
                          <p className="text-base-content font-medium text-sm">{idea.idea}</p>
                          <p className="text-base-content/50 text-xs mt-0.5">{idea.description}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  )
}
