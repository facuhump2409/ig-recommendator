import { useState, useEffect, useCallback } from 'react'

function SlidingDots({ total, current }) {
  // Show at most 5 dots, sliding window around current
  const maxDots = 5
  if (total <= maxDots) {
    return (
      <div className="flex gap-1.5 justify-center mt-4">
        {Array.from({ length: total }).map((_, i) => (
          <div
            key={i}
            className={`rounded-full transition-all duration-300 ${
              i === current
                ? 'w-4 h-2 bg-primary'
                : 'w-2 h-2 bg-base-content/30'
            }`}
          />
        ))}
      </div>
    )
  }

  // Sliding window: keep current near center
  let start = Math.max(0, current - Math.floor(maxDots / 2))
  let end = start + maxDots
  if (end > total) {
    end = total
    start = end - maxDots
  }

  return (
    <div className="flex gap-1.5 justify-center mt-4 items-center">
      {start > 0 && <div className="w-1.5 h-1.5 rounded-full bg-base-content/20" />}
      {Array.from({ length: end - start }).map((_, i) => {
        const idx = start + i
        return (
          <div
            key={idx}
            className={`rounded-full transition-all duration-300 ${
              idx === current
                ? 'w-4 h-2 bg-primary'
                : 'w-2 h-2 bg-base-content/30'
            }`}
          />
        )
      })}
      {end < total && <div className="w-1.5 h-1.5 rounded-full bg-base-content/20" />}
    </div>
  )
}

export default function FeedPage({ onImported }) {
  const [images, setImages] = useState([])
  const [loading, setLoading] = useState(false)
  const [importing, setImporting] = useState(false)
  const [imported, setImported] = useState(false)
  const [error, setError] = useState(null)
  const [current, setCurrent] = useState(0)
  const [fading, setFading] = useState(false)

  const loadCache = async () => {
    setLoading(true)
    try {
      const res = await fetch('/profile-cache')
      const data = await res.json()
      setImages(data.images || [])
      setCurrent(0)
    } catch (e) {
      setError('Error cargando cache')
    } finally {
      setLoading(false)
    }
  }

  const importExport = async (event) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setImporting(true)
    setImported(false)
    setError(null)
    try {
      const body = new FormData()
      body.append('archive', file)
      const res = await fetch('/import-instagram', { method: 'POST', body })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'No se pudo importar el archivo')
      await loadCache()
      setImported(true)
      onImported?.()
    } catch (e) {
      setError(e.message || 'Error de conexión')
    } finally {
      setImporting(false)
    }
  }

  useEffect(() => { loadCache() }, [])

  const navigate = useCallback((dir) => {
    if (images.length === 0) return
    setFading(true)
    setTimeout(() => {
      setCurrent(prev => {
        const next = prev + dir
        if (next < 0) return images.length - 1
        if (next >= images.length) return 0
        return next
      })
      setFading(false)
    }, 150)
  }, [images.length])

  // Keyboard navigation
  useEffect(() => {
    const handler = (e) => {
      if (e.key === 'ArrowLeft') navigate(-1)
      if (e.key === 'ArrowRight') navigate(1)
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [navigate])

  const img = images[current]

  return (
    <div>
      {/* Header row */}
      <div className="flex items-center justify-between mb-5">
        <div>
          <h2 className="text-2xl font-bold ig-gradient-text">Tu Feed</h2>
          <p className="text-base-content/50 text-sm mt-0.5">{images.length} fotos en cache</p>
        </div>
        <label className={`btn btn-sm btn-primary text-white ${importing ? 'btn-disabled' : ''}`}>
          {importing ? 'Importando...' : 'Importar ZIP'}
          <input type="file" accept=".zip,application/zip" className="hidden" disabled={importing} onChange={importExport} />
        </label>
      </div>

      <p className="text-xs text-base-content/50 mb-4">
        Importá el ZIP HTML de Instagram. Las fotos del feed se guardan en la app y se envían a OpenClaw para analizar el perfil.
      </p>
      <details className="glass-card p-3 mb-4 text-xs text-base-content/60">
        <summary className="cursor-pointer font-semibold">¿Cómo descargo mi información?</summary>
        <ol className="list-decimal pl-5 mt-2 space-y-1">
          <li>En Instagram, abrí Configuración y privacidad → Centro de cuentas.</li>
          <li>Entrá en Tu información y permisos → Descargar tu información.</li>
          <li>Elegí tu cuenta, descargar al dispositivo y las publicaciones; seleccioná formato HTML.</li>
          <li>Cuando esté listo, descargá el ZIP e importalo acá sin descomprimirlo.</li>
        </ol>
      </details>
      {imported && (
        <div role="status" className="mb-4 p-3 bg-success/20 border border-success/30 rounded-xl text-sm">
          Fotos importadas. Consultá el progreso y posibles errores en Perfil.
        </div>
      )}
      {error && (
        <div className="mb-4 p-3 bg-error/20 border border-error/30 rounded-xl text-error text-sm">
          {error}
        </div>
      )}

      {loading ? (
        /* Skeleton */
        <div className="glass-card p-2">
          <div className="aspect-square skeleton-shimmer rounded-xl" />
        </div>
      ) : images.length === 0 ? (
        /* Empty state */
        <div className="flex flex-col items-center justify-center py-20 text-center">
          <div className="text-5xl mb-4 opacity-40">📷</div>
          <p className="text-base-content/70 font-medium">No hay fotos en cache</p>
          <p className="text-base-content/40 text-sm mt-1">Importá tu export HTML de Instagram para empezar</p>
        </div>
      ) : (
        /* Carousel */
        <div className="glass-card p-3 max-w-sm mx-auto">
          {/* Photo container */}
          <div className="relative group">
            {/* Counter badge */}
            <div className="absolute top-3 right-3 z-10 bg-black/60 backdrop-blur-sm text-white text-xs font-semibold px-2 py-1 rounded-full">
              {current + 1}/{images.length}
            </div>

            {/* Image */}
            <div className="aspect-square w-full rounded-xl overflow-hidden bg-base-300">
              <img
                key={current}
                src={img?.data || img}
                alt={`Feed ${current + 1}`}
                className="w-full h-full object-cover rounded-xl"
                style={{
                  opacity: fading ? 0 : 1,
                  transition: 'opacity 0.15s ease-in-out',
                }}
              />
            </div>

            {/* Prev arrow */}
            <button
              onClick={() => navigate(-1)}
              aria-label="Anterior"
              className={`
                absolute left-2 top-1/2 -translate-y-1/2 z-10
                w-9 h-9 rounded-full bg-black/40 backdrop-blur-sm border border-white/10
                flex items-center justify-center text-white text-lg
                transition-opacity duration-200
                md:opacity-0 md:group-hover:opacity-100
                opacity-100
                hover:bg-black/60
              `}
            >
              ‹
            </button>

            {/* Next arrow */}
            <button
              onClick={() => navigate(1)}
              aria-label="Siguiente"
              className={`
                absolute right-2 top-1/2 -translate-y-1/2 z-10
                w-9 h-9 rounded-full bg-black/40 backdrop-blur-sm border border-white/10
                flex items-center justify-center text-white text-lg
                transition-opacity duration-200
                md:opacity-0 md:group-hover:opacity-100
                opacity-100
                hover:bg-black/60
              `}
            >
              ›
            </button>
          </div>

          {/* Dots */}
          <SlidingDots total={images.length} current={current} />
        </div>
      )}
    </div>
  )
}
