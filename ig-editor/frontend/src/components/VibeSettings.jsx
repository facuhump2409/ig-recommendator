import { useEffect, useState } from 'react'

const FIELDS = [
  ['target_mood', '🎭 Mood'],
  ['target_palette', '🎨 Paleta'],
  ['editing_guidelines', '✏️ Edición'],
  ['composition_guidelines', '📐 Composición'],
  ['avoid', '🚫 Evitar'],
]

function Guidance({ guidance }) {
  return (
    <dl className="space-y-2">
      {FIELDS.map(([key, label]) => (
        <div key={key}>
          <dt className="text-xs font-medium text-base-content/60">{label}</dt>
          <dd className="text-xs text-base-content/50 leading-relaxed">{guidance[key]}</dd>
        </div>
      ))}
    </dl>
  )
}

export default function VibeSettings({ onSaved }) {
  const [presets, setPresets] = useState([])
  const [active, setActive] = useState(null)
  const [preset, setPreset] = useState(null)
  const [customText, setCustomText] = useState('')
  const [draft, setDraft] = useState(null)
  const [editing, setEditing] = useState(false)
  const [busy, setBusy] = useState(null) // 'preview' | 'save'
  const [error, setError] = useState(null)

  useEffect(() => {
    fetch('/vibe')
      .then(r => r.json())
      .then(data => {
        setPresets(data.presets)
        setActive(data.active)
        setEditing(!data.active)
        setPreset(data.active?.preset ?? null)
        setCustomText(data.active?.custom_text ?? '')
      })
      .catch(() => setError('No se pudo cargar tu vibe'))
  }, [])

  const request = async (url, body) => {
    const res = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `Error ${res.status}`)
    return data
  }

  const preview = async () => {
    setBusy('preview')
    setError(null)
    try {
      setDraft(await request('/vibe/preview', { preset, custom_text: customText }))
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(null)
    }
  }

  const save = async () => {
    setBusy('save')
    setError(null)
    try {
      const saved = await request('/vibe', draft)
      setActive(saved)
      setDraft(null)
      setEditing(false)
      onSaved?.(saved)
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(null)
    }
  }

  if (!editing && active) {
    return (
      <section className="glass-card p-4" aria-labelledby="vibe-title">
        <div className="flex items-start justify-between gap-3 mb-3">
          <div>
            <p id="vibe-title" className="text-xs font-medium text-base-content/50">🎯 Tu vibe objetivo</p>
            <p className="text-lg font-bold text-base-content">{active.label}</p>
            {active.custom_text && <p className="text-xs text-base-content/50 italic mt-0.5">“{active.custom_text}”</p>}
          </div>
          <button onClick={() => { setEditing(true); setDraft(null) }} className="btn btn-sm btn-outline">Cambiar</button>
        </div>
        <Guidance guidance={active} />
        <p className="text-[11px] text-base-content/30 mt-3">
          Se aplica a todos los análisis nuevos del feed. Los análisis anteriores no cambian.
        </p>
      </section>
    )
  }

  return (
    <section className="glass-card p-4 space-y-3" aria-labelledby="vibe-edit-title">
      <div>
        <p id="vibe-edit-title" className="font-semibold text-base-content">🎯 ¿Qué vibe querés para tu perfil?</p>
        <p className="text-xs text-base-content/50">
          Las recomendaciones usan esta vibe como objetivo y te explican cómo tu feed actual la apoya o se aleja.
        </p>
      </div>

      <div role="radiogroup" aria-label="Presets" className="grid grid-cols-2 gap-2">
        {presets.map(p => (
          <button
            key={p.key}
            role="radio"
            aria-checked={preset === p.key}
            onClick={() => { setPreset(preset === p.key ? null : p.key); setDraft(null) }}
            className={`text-left p-2.5 rounded-xl border text-xs transition-colors ${
              preset === p.key ? 'border-primary bg-primary/10' : 'border-base-content/10 hover:border-base-content/30'
            }`}
          >
            <span className="font-semibold text-base-content block">{p.label}</span>
            <span className="text-base-content/50 line-clamp-2">{p.target_mood}</span>
          </button>
        ))}
      </div>

      <label className="form-control">
        <span className="label-text text-xs text-base-content/60 mb-1">Contala con tus palabras (opcional)</span>
        <textarea
          className="textarea textarea-bordered text-sm"
          rows={3}
          maxLength={1000}
          value={customText}
          onChange={e => { setCustomText(e.target.value); setDraft(null) }}
          placeholder="Ej: quiero un feed más de playa y viajes, cálido, sin tanta ciudad"
        />
        <span className="text-[11px] text-base-content/30 mt-1 text-right">{customText.length}/1000</span>
      </label>

      {error && <div role="alert" className="alert alert-error text-xs">{error}</div>}

      {!draft ? (
        <div className="flex gap-2">
          <button
            onClick={preview}
            disabled={busy !== null || (!preset && !customText.trim())}
            className="btn btn-primary btn-sm flex-1 text-white"
          >
            {busy === 'preview' ? <><span className="loading loading-spinner loading-xs" /> Armando guía...</> : 'Ver guía'}
          </button>
          {active && <button onClick={() => setEditing(false)} className="btn btn-ghost btn-sm">Cancelar</button>}
        </div>
      ) : (
        <div className="space-y-3">
          <div className="bg-base-content/5 rounded-xl p-3">
            <p className="text-xs font-semibold text-base-content/70 mb-2">Revisá la guía antes de guardarla</p>
            <Guidance guidance={draft.guidance} />
          </div>
          <div className="flex gap-2">
            <button onClick={save} disabled={busy !== null} className="btn btn-primary btn-sm flex-1 text-white">
              {busy === 'save' ? 'Guardando...' : 'Guardar vibe'}
            </button>
            <button onClick={() => setDraft(null)} className="btn btn-ghost btn-sm">Editar</button>
          </div>
        </div>
      )}
    </section>
  )
}
