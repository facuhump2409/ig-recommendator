import { useState, useRef, useEffect, useMemo } from 'react'
import RecommendationCard from '../components/RecommendationCard.jsx'
import StoryRecommendationCard from '../components/StoryRecommendationCard.jsx'

const LIMITS = { feed: 10, story: 5 }
const UPLOAD_SIDE = 1024
const PREVIEW_SIDE = 600

function CopyButton({ text }) {
  const [copied, setCopied] = useState(false)
  const copy = async (e) => {
    e.stopPropagation()
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }
  return (
    <button onClick={copy} aria-label="Copiar" className="shrink-0 text-xs px-2 py-1 rounded-lg bg-base-content/5 hover:bg-base-content/10 transition-colors text-base-content/40 hover:text-base-content">
      {copied ? '✅' : '📋'}
    </button>
  )
}

async function decodeImage(file) {
  if (window.createImageBitmap) {
    try {
      return await createImageBitmap(file, { imageOrientation: 'from-image' })
    } catch { /* fall back to <img> */ }
  }
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file)
    const img = new Image()
    img.onload = () => { URL.revokeObjectURL(url); resolve(img) }
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('decode')) }
    img.src = url
  })
}

function drawScaled(img, maxSide) {
  const scale = Math.min(maxSide / img.width, maxSide / img.height, 1)
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(img.width * scale)
  canvas.height = Math.round(img.height * scale)
  canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height)
  return canvas
}

// Resize in the browser so a 10-photo upload is a few MB instead of tens.
async function preparePhoto(file) {
  const img = await decodeImage(file)
  const upload = await new Promise(resolve => drawScaled(img, UPLOAD_SIDE).toBlob(resolve, 'image/jpeg', 0.88))
  const preview = drawScaled(img, PREVIEW_SIDE).toDataURL('image/jpeg', 0.82)
  img.close?.()
  if (!upload) throw new Error('encode')
  return { id: crypto.randomUUID?.() ?? `${Date.now()}-${Math.random()}`, name: file.name, upload, preview }
}

async function readError(res) {
  try {
    const data = await res.json()
    const detail = data.detail
    if (detail && typeof detail === 'object') return { code: detail.code, message: detail.message }
    return { message: typeof detail === 'string' ? detail : `Error ${res.status}` }
  } catch {
    return { message: `Error ${res.status}` }
  }
}

const STATUS_STYLES = {
  pending: 'ring-base-content/10',
  done: 'ring-success',
  failed: 'ring-error',
}

function PhotoTile({ item, index, status: rawStatus, onRemove, disabled }) {
  const status = rawStatus === 'pending' && !disabled ? undefined : rawStatus
  return (
    <div className={`relative aspect-square rounded-xl overflow-hidden bg-base-300 ring-2 ${STATUS_STYLES[status] ?? 'ring-transparent'}`}>
      <img src={item.preview} alt={`Foto ${index + 1}: ${item.name}`} className="w-full h-full object-cover" />
      <span className="absolute top-1 left-1 min-w-5 h-5 px-1 rounded-full bg-black/70 text-white text-[11px] font-bold flex items-center justify-center">
        {index + 1}
      </span>
      {status === 'pending' && (
        <div className="absolute inset-0 bg-black/40 flex items-center justify-center">
          <span className="loading loading-spinner loading-sm text-white" aria-label="Analizando" />
        </div>
      )}
      {status === 'done' && <span className="absolute bottom-1 right-1 text-sm" aria-label="Analizada">✅</span>}
      {status === 'failed' && <span className="absolute bottom-1 right-1 text-sm" aria-label="Falló">⚠️</span>}
      {!disabled && (
        <button
          onClick={() => onRemove(index)}
          aria-label={`Quitar foto ${index + 1}`}
          className="absolute top-1 right-1 w-6 h-6 rounded-full bg-black/70 hover:bg-red-600 focus:bg-red-600 text-white text-xs flex items-center justify-center"
        >
          ✕
        </button>
      )}
    </div>
  )
}

export default function AnalyzePage({ onAnalysisDone, onGoToProfile, vibeVersion }) {
  const [mode, setMode] = useState('feed') // 'feed' | 'story'
  const [items, setItems] = useState([])
  const [preparing, setPreparing] = useState(false)
  const [phase, setPhase] = useState(null) // 'uploading' | 'analyzing' | 'saving'
  const [statuses, setStatuses] = useState({})
  const [synthesisDone, setSynthesisDone] = useState(false)
  const [elapsed, setElapsed] = useState(0)
  const [results, setResults] = useState(null)
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState(null)
  const [saving, setSaving] = useState(false)
  const [savedId, setSavedId] = useState(null)
  const [dragging, setDragging] = useState(false)
  const [activeVibe, setActiveVibe] = useState(undefined)
  const [snapshot, setSnapshot] = useState(undefined)
  const inputRef = useRef()
  const abortRef = useRef(null)

  const limit = LIMITS[mode]
  const analyzing = phase !== null
  const previewUrls = useMemo(() => items.map(i => i.preview), [items])
  const doneCount = Object.values(statuses).filter(s => s === 'done').length

  useEffect(() => {
    let cancelled = false
    Promise.all([fetch('/vibe').then(r => r.json()), fetch('/feed-profile').then(r => r.json())])
      .then(([v, f]) => {
        if (cancelled) return
        setActiveVibe(v.active)
        setSnapshot(f.profile ? { id: f.snapshot_id, photoCount: f.profile._photo_count } : null)
      })
      .catch(() => { if (!cancelled) { setActiveVibe(null); setSnapshot(null) } })
    return () => { cancelled = true }
  }, [vibeVersion])

  useEffect(() => {
    if (!analyzing) return
    const start = Date.now()
    setElapsed(0)
    const t = setInterval(() => setElapsed(Math.round((Date.now() - start) / 1000)), 1000)
    return () => clearInterval(t)
  }, [analyzing])

  const resetResults = () => {
    setResults(null)
    setSavedId(null)
    setStatuses({})
    setError(null)
  }

  const handleFiles = async (fileList) => {
    const files = Array.from(fileList || [])
    const images = files.filter(f => f.type.startsWith('image/') || /\.(heic|heif)$/i.test(f.name))
    const room = limit - items.length
    const accepted = images.slice(0, Math.max(0, room))
    const skipped = []
    if (images.length < files.length) skipped.push(`${files.length - images.length} archivo(s) no son imágenes`)
    if (images.length > accepted.length) skipped.push(`máximo ${limit} fotos ${mode === 'story' ? 'para stories' : 'por análisis'}`)
    if (accepted.length === 0) {
      setNotice(skipped.length ? `No se agregaron fotos: ${skipped.join(' · ')}` : null)
      return
    }
    setPreparing(true)
    resetResults()
    const prepared = await Promise.allSettled(accepted.map(preparePhoto))
    const ok = prepared.filter(p => p.status === 'fulfilled').map(p => p.value)
    const failed = prepared.length - ok.length
    if (failed) skipped.push(`${failed} foto(s) no se pudieron leer en este navegador`)
    setItems(prev => [...prev, ...ok].slice(0, limit))
    setNotice(skipped.length ? `Algunas fotos no se agregaron: ${skipped.join(' · ')}` : null)
    setPreparing(false)
  }

  const removePhoto = (i) => {
    setItems(prev => prev.filter((_, idx) => idx !== i))
    resetResults()
    setNotice(null)
  }

  const switchMode = (next) => {
    if (analyzing) return
    setMode(next)
    resetResults()
    setNotice(items.length > LIMITS[next] ? `Las stories admiten hasta ${LIMITS[next]} fotos: quitá ${items.length - LIMITS[next]} para continuar.` : null)
  }

  const save = async (data) => {
    setSaving(true)
    try {
      const thumbnails = previewUrls.map((d, i) => ({ photo_index: i + 1, data: d }))
      const res = await fetch('/analyses', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ result: data, thumbnails, type: mode }),
      })
      if (!res.ok) throw new Error((await readError(res)).message)
      setSavedId((await res.json()).id)
    } catch (e) {
      setError(`No se pudo guardar en Historial: ${e.message}`)
    } finally {
      setSaving(false)
    }
  }

  const runStory = async (signal) => {
    const formData = new FormData()
    items.forEach(item => formData.append('photos', item.upload, `${item.id}.jpg`))
    const res = await fetch('/analyze-stories', { method: 'POST', body: formData, signal })
    if (!res.ok) throw new Error((await readError(res)).message)
    setPhase('analyzing')
    const data = await res.json()
    if (data.error) throw new Error(data.error)
    return data
  }

  const runFeed = async (signal, previous) => {
    const formData = new FormData()
    items.forEach(item => formData.append('photos', item.upload, `${item.id}.jpg`))
    if (previous) {
      formData.append('policy_id', previous._meta.policy_id)
      formData.append('snapshot_id', previous._meta.snapshot_id)
      formData.append('reuse', JSON.stringify(previous.photo_recommendations))
    }
    const res = await fetch('/analyze', { method: 'POST', body: formData, signal })
    if (!res.ok) {
      const err = await readError(res)
      const e = new Error(err.message)
      e.code = err.code
      throw e
    }
    setPhase('analyzing')
    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let nl
      while ((nl = buffer.indexOf('\n')) >= 0) {
        const line = buffer.slice(0, nl).trim()
        buffer = buffer.slice(nl + 1)
        if (!line) continue
        const event = JSON.parse(line)
        if (event.type === 'start') {
          const next = {}
          for (let i = 1; i <= event.photo_count; i++) next[i] = event.reused.includes(i) ? 'done' : 'pending'
          setStatuses(next)
        } else if (event.type === 'photo') {
          setStatuses(prev => ({ ...prev, [event.photo_index]: event.status }))
        } else if (event.type === 'synthesis') {
          setSynthesisDone(event.status === 'done')
        } else if (event.type === 'result') {
          return event.result
        } else if (event.type === 'error') {
          throw new Error(event.error)
        }
      }
    }
    throw new Error('La conexión se cortó antes de terminar el análisis')
  }

  const analyze = async ({ retry = false } = {}) => {
    if (items.length === 0 || items.length > limit) return
    const previous = retry ? results : null
    const statusesBefore = statuses
    const controller = new AbortController()
    abortRef.current = controller
    setPhase('uploading')
    setError(null)
    setNotice(null)
    setSynthesisDone(false)
    setSavedId(null)
    if (!retry) {
      setResults(null)
      setStatuses({})
    }
    try {
      const data = mode === 'story' ? await runStory(controller.signal) : await runFeed(controller.signal, previous)
      setResults(data)
      if (mode === 'story' || data.complete) {
        setPhase('saving')
        await save(data)
      }
      onAnalysisDone?.()
    } catch (e) {
      if (retry) {
        setStatuses(statusesBefore)
      } else {
        setStatuses(prev => Object.fromEntries(Object.entries(prev).filter(([, st]) => st !== 'pending')))
      }
      if (e.name === 'AbortError') {
        setNotice('Análisis cancelado.')
      } else if (e.code === 'no_vibe' || e.code === 'no_snapshot') {
        setError({ code: e.code, message: e.message })
      } else {
        setError(e.message === 'Failed to fetch' ? 'Error de conexión con el servidor' : e.message)
      }
    } finally {
      abortRef.current = null
      setPhase(null)
    }
  }

  const cancel = () => abortRef.current?.abort()

  const failedPhotos = results?.failed_photos ?? []
  const incomplete = mode === 'feed' && results && results.complete === false
  const blocked = mode === 'feed' && (activeVibe === null || snapshot === null)

  const progressText = (() => {
    if (phase === 'uploading') return `Subiendo ${items.length} foto${items.length !== 1 ? 's' : ''}...`
    if (phase === 'saving') return 'Guardando en Historial...'
    if (mode === 'story') return 'Analizando stories con IA...'
    const total = Object.keys(statuses).length || items.length
    return `${doneCount}/${total} fotos analizadas${synthesisDone ? ' · orden del feed listo' : ''}`
  })()

  return (
    <div>
      {/* Header row */}
      <div className="mb-3">
        <h2 className="text-2xl font-bold ig-gradient-text">Analizar Fotos</h2>
        <p className="text-base-content/40 text-sm mt-0.5">
          {items.length > 0
            ? `${items.length}/${limit} foto${items.length !== 1 ? 's' : ''} seleccionada${items.length !== 1 ? 's' : ''}`
            : `Elegí hasta ${limit} fotos`}
        </p>
      </div>

      {/* Mode toggle */}
      <div role="tablist" aria-label="Tipo de análisis" className="flex gap-1 p-1 bg-base-content/5 rounded-xl mb-4">
        {[['feed', '📸 Feed Post'], ['story', '📱 Story']].map(([key, label]) => (
          <button
            key={key}
            role="tab"
            aria-selected={mode === key}
            disabled={analyzing}
            onClick={() => switchMode(key)}
            className={`flex-1 py-2 rounded-lg text-sm font-medium transition-all ${
              mode === key ? 'bg-primary text-white shadow-sm' : 'text-base-content/40 hover:text-base-content/60'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Active vibe */}
      {mode === 'feed' && activeVibe !== undefined && (
        activeVibe ? (
          <div className="flex items-center justify-between gap-3 bg-primary/10 border border-primary/20 rounded-xl px-3 py-2 mb-4">
            <p className="text-xs text-base-content/70 min-w-0">
              🎯 Vibe objetivo: <span className="font-semibold text-base-content">{activeVibe.label}</span>
              {snapshot && <span className="text-base-content/40"> · feed analizado con {snapshot.photoCount} fotos</span>}
            </p>
            <button onClick={onGoToProfile} className="text-xs text-primary hover:underline shrink-0">Cambiar</button>
          </div>
        ) : (
          <div className="alert alert-warning text-sm mb-4">
            <span>Elegí la vibe que querés para tu perfil antes de analizar.</span>
            <button onClick={onGoToProfile} className="btn btn-sm">Ir a Perfil</button>
          </div>
        )
      )}
      {mode === 'feed' && activeVibe && snapshot === null && (
        <div className="alert alert-warning text-sm mb-4">
          <span>No hay un perfil de tu feed. Actualizalo para que las recomendaciones se basen en tu Instagram.</span>
          <button onClick={onGoToProfile} className="btn btn-sm">Ir a Perfil</button>
        </div>
      )}

      {/* Hidden file input */}
      <input
        ref={inputRef}
        type="file"
        multiple
        accept="image/*,.heic,.heif"
        className="hidden"
        onChange={e => { handleFiles(e.target.files); e.target.value = '' }}
      />

      {/* Drop zone + selection grid */}
      <div
        onDrop={e => { e.preventDefault(); setDragging(false); if (!analyzing) handleFiles(e.dataTransfer.files) }}
        onDragOver={e => { e.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        className={`rounded-2xl transition-all mb-4 ${dragging ? 'ring-2 ring-primary bg-primary/5' : ''}`}
      >
        {items.length === 0 ? (
          <button
            type="button"
            onClick={() => inputRef.current.click()}
            disabled={preparing}
            className="w-full ig-gradient-border rounded-2xl p-8 text-center cursor-pointer"
            style={{ backgroundColor: 'rgba(168,85,247,0.04)' }}
          >
            <p className="text-4xl mb-3">⬆️</p>
            <p className="text-base-content/80 font-medium">
              {preparing ? 'Preparando fotos...' : 'Arrastrá tus fotos o tocá para seleccionar'}
            </p>
            <p className="text-base-content/40 text-sm mt-1">Hasta {limit} fotos · JPG, PNG, HEIC</p>
          </button>
        ) : (
          <div className="glass-card p-3">
            <div className="grid grid-cols-4 sm:grid-cols-5 gap-2">
              {items.map((item, i) => (
                <PhotoTile
                  key={item.id}
                  item={item}
                  index={i}
                  status={statuses[i + 1]}
                  onRemove={removePhoto}
                  disabled={analyzing}
                />
              ))}
              {items.length < limit && !analyzing && (
                <button
                  type="button"
                  onClick={() => inputRef.current.click()}
                  disabled={preparing}
                  aria-label="Agregar fotos"
                  className="aspect-square rounded-xl border-2 border-dashed border-base-content/20 hover:border-primary text-base-content/40 hover:text-primary flex flex-col items-center justify-center text-xs gap-1"
                >
                  {preparing ? <span className="loading loading-spinner loading-sm" /> : <span className="text-2xl leading-none">＋</span>}
                  {!preparing && 'Agregar'}
                </button>
              )}
            </div>
            <p className="text-[11px] text-base-content/30 mt-2">El número es el orden en que subiste las fotos. Podés arrastrar más fotos acá.</p>
          </div>
        )}
      </div>

      {notice && <div role="status" className="alert alert-info text-sm mb-4">{notice}</div>}

      {/* Analyze / cancel */}
      {analyzing ? (
        <button onClick={cancel} disabled={phase === 'saving'} className="btn btn-outline w-full mb-4">
          Cancelar análisis
        </button>
      ) : (
        <button
          onClick={() => analyze()}
          disabled={preparing || items.length === 0 || items.length > limit || blocked}
          className="w-full py-3.5 rounded-2xl font-bold text-white text-base mb-4 transition-opacity disabled:opacity-40"
          style={{ background: 'linear-gradient(135deg, #a855f7, #ec4899, #f97316)' }}
        >
          {`✨ Analizar${items.length > 0 ? ` ${items.length} foto${items.length !== 1 ? 's' : ''}` : ''} ${mode === 'story' ? 'para Story' : 'con IA'}`}
        </button>
      )}

      {/* Real progress */}
      {analyzing && (
        <div role="status" aria-live="polite" className="glass-card p-4 mb-4">
          <div className="flex items-center justify-between text-sm">
            <span className="font-medium text-base-content/80">{progressText}</span>
            <span className="text-base-content/40 tabular-nums">{elapsed}s</span>
          </div>
          {mode === 'feed' && phase === 'analyzing' && (
            <progress className="progress progress-primary w-full mt-2" value={doneCount} max={Object.keys(statuses).length || items.length} />
          )}
          <p className="text-xs text-base-content/40 mt-2">Las fotos se analizan en paralelo. Podés cambiar de pestaña mientras tanto.</p>
        </div>
      )}

      {error && (
        <div role="alert" className="alert alert-error text-sm mb-4">
          <span>{typeof error === 'string' ? error : error.message}</span>
          {typeof error === 'object' && <button onClick={onGoToProfile} className="btn btn-sm">Ir a Perfil</button>}
        </div>
      )}

      {/* Partial failure */}
      {incomplete && !analyzing && (
        <div role="alert" className="alert alert-warning text-sm mb-4 flex-col items-start">
          <p className="font-semibold">
            {failedPhotos.length > 0
              ? `No se pudieron analizar ${failedPhotos.length} foto${failedPhotos.length !== 1 ? 's' : ''}: ${failedPhotos.map(f => `#${f.photo_index}`).join(', ')}`
              : 'No se pudo armar el orden de publicación'}
          </p>
          <p className="text-xs opacity-80">
            {failedPhotos[0]?.error ?? results.synthesis_error} · El análisis no se guardó porque está incompleto. Al reintentar se reutilizan las fotos que ya salieron bien.
          </p>
          <button onClick={() => analyze({ retry: true })} className="btn btn-sm btn-warning">Reintentar lo que falló</button>
        </div>
      )}

      {results && (
        <div className="space-y-4">

          {/* Save state */}
          {savedId && (
            <div className="text-center text-xs text-success py-2">✅ Guardado automáticamente en Historial</div>
          )}
          {!savedId && !incomplete && !analyzing && (
            <button onClick={() => save(results)} disabled={saving} className="btn btn-outline btn-sm w-full">
              {saving ? '⏳ Guardando...' : '💾 Guardar análisis'}
            </button>
          )}
          {mode === 'feed' && results._meta && (
            <p className="text-center text-[11px] text-base-content/30">
              Vibe: {results._meta.policy_label} · analizado en {results._meta.seconds}s
            </p>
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
                <p className="text-base-content/40 text-xs mb-3">Ordenadas por puntaje según tu vibe. Abrí cada foto en Instagram → Editar y aplicá estos valores.</p>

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
                        key={rec.photo_index ?? i}
                        rec={rec}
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
              {results.feed_aesthetic_summary && <div className="glass-card p-5">
                <h3 className="font-semibold text-base-content mb-2 flex items-center gap-2">
                  <span>📊</span>
                  <span className="ig-gradient-text">Resumen del Feed</span>
                </h3>
                <p className="text-base-content/70 text-sm leading-relaxed">{results.feed_aesthetic_summary}</p>
              </div>}

              {/* Trend analysis */}
              {results.trend_analysis && <div className="glass-card p-5">
                <h3 className="font-semibold text-base-content mb-2 flex items-center gap-2">
                  <span>🔥</span>
                  <span className="ig-gradient-text">Tendencias</span>
                </h3>
                <p className="text-base-content/70 text-sm leading-relaxed">{results.trend_analysis}</p>
              </div>}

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
