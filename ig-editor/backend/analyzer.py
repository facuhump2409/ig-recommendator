import json
import base64
import os
import httpx
from pathlib import Path
from PIL import Image
import io

OPENCLAW_URL = "http://host.docker.internal:18789/v1/chat/completions"
MODEL = "openclaw/default"
MAX_IMAGES = 8
IMG_MAX_SIDE = 512
IMG_QUALITY = 70


def encode_image(path: str) -> str:
    """Encode image as base64, resizing to keep payload manageable."""
    img = Image.open(path)
    img = img.convert("RGB")  # ensure JPEG-compatible (no RGBA/palette)
    img.thumbnail((IMG_MAX_SIDE, IMG_MAX_SIDE), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=IMG_QUALITY)
    return base64.b64encode(buf.getvalue()).decode()


FEED_PROFILE_PATH = Path("data/feed_profile.json")

FEED_BATCH_PROMPT = """Analizá estas {count} fotos del feed de Instagram de @facuhump.
Describí en detalle la estética del grupo. Respondé ÚNICAMENTE con JSON válido:

{{
  "color_palette": "colores dominantes y secundarios que aparecen",
  "mood": "atmósfera y sensación general (ej: urbano, cálido, aventurero)",
  "editing_style": "estilo de edición: contraste, saturación, temperatura, filtros detectados",
  "composition": "patrones de composición: encuadre, regla de tercios, simetría, etc",
  "themes": "temas recurrentes: viajes, arquitectura, retratos, naturaleza, etc",
  "lighting": "tipo de iluminación predominante: natural, golden hour, flash, etc",
  "strengths": "qué funciona bien en estas fotos",
  "weaknesses": "qué podría mejorar"
}}

Respondé solo JSON."""

FEED_CONSOLIDATION_PROMPT = """Sos el community manager personal de @facuhump.
Recibiste {batch_count} análisis parciales de su feed de Instagram (cada uno de un grupo de 8 fotos).
Combiná todo en UN perfil estético unificado y coherente.

Análisis parciales:
{batch_results}

Respondé ÚNICAMENTE con JSON válido:

{{
  "score": 0,
  "color_palette": "paleta de colores unificada del feed completo",
  "mood": "mood general del feed",
  "editing_style": "estilo de edición consistente que se ve en el feed",
  "composition": "patrones de composición recurrentes",
  "themes": "temas principales del feed",
  "lighting": "iluminación predominante",
  "strengths": "fortalezas del feed en general",
  "weaknesses": "áreas de mejora",
  "overall_aesthetic": "resumen de 2-3 oraciones de la identidad visual del feed",
  "recommendations": "3-5 recomendaciones generales para mejorar la cohesión del feed"
}}

El campo "score" es un número entero de 0 a 100 que representa la calidad general del feed.
Criterios de scoring:
- 0-30: Feed sin cohesión, fotos de baja calidad, sin identidad visual
- 31-50: Algunas fotos buenas pero sin consistencia ni hilo conductor
- 51-70: Feed decente con algo de identidad, pero con inconsistencias notables
- 71-85: Feed sólido con buena estética, pocas debilidades
- 86-100: Feed profesional/editorial con identidad visual fuerte y cohesiva

Sé honesto y preciso con el score. Respondé solo JSON."""


def _call_api(messages_content: list, max_tokens: int = 2048) -> dict:
    """Shared helper to call OpenClaw API and parse JSON response."""
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": messages_content}],
        "max_tokens": max_tokens,
    }
    response = httpx.post(
        OPENCLAW_URL,
        json=payload,
        headers={"Authorization": f"Bearer {os.environ['OPENCLAW_TOKEN']}"},
        timeout=120.0,
    )
    if response.status_code != 200:
        print(f"[analyzer] API error {response.status_code}: {response.text[:500]}")
    response.raise_for_status()
    output = response.json()["choices"][0]["message"]["content"].strip()
    start = output.find("{")
    end = output.rfind("}") + 1
    if start != -1 and end > start:
        return json.loads(output[start:end])
    raise ValueError(f"Could not parse JSON from: {output[:200]}")


def analyze_feed_profile(photo_paths: list[str]) -> dict:
    """Analyze all feed photos in batches of 8, consolidate into one profile."""
    chunks = [photo_paths[i:i + MAX_IMAGES] for i in range(0, len(photo_paths), MAX_IMAGES)]
    batch_results = []

    for idx, chunk in enumerate(chunks):
        print(f"[feed-profile] Batch {idx + 1}/{len(chunks)}: {len(chunk)} images")
        content = [
            {"type": "text", "text": FEED_BATCH_PROMPT.format(count=len(chunk))}
        ]
        for path in chunk:
            try:
                b64 = encode_image(path)
                content.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{b64}"}
                })
            except Exception as e:
                print(f"[feed-profile] Skipping {path}: {e}")

        try:
            result = _call_api(content, max_tokens=2048)
            batch_results.append(result)
        except Exception as e:
            print(f"[feed-profile] Batch {idx + 1} failed: {e}")

    if not batch_results:
        return {"error": "All batches failed"}

    # Consolidation: merge batch results into unified profile (text-only call)
    if len(batch_results) == 1:
        profile = batch_results[0]
    else:
        print(f"[feed-profile] Consolidating {len(batch_results)} batch results...")
        batches_text = "\n\n".join(
            f"--- Grupo {i+1} ---\n{json.dumps(r, ensure_ascii=False, indent=2)}"
            for i, r in enumerate(batch_results)
        )
        consolidation_content = [{
            "type": "text",
            "text": FEED_CONSOLIDATION_PROMPT.format(
                batch_count=len(batch_results),
                batch_results=batches_text,
            )
        }]
        try:
            profile = _call_api(consolidation_content, max_tokens=2048)
        except Exception as e:
            print(f"[feed-profile] Consolidation failed: {e}")
            profile = batch_results[0]

    # Save to disk
    from datetime import datetime, timezone
    profile["_generated_at"] = datetime.now(timezone.utc).isoformat()
    profile["_photo_count"] = len(photo_paths)
    FEED_PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    FEED_PROFILE_PATH.write_text(json.dumps(profile, ensure_ascii=False, indent=2))
    print(f"[feed-profile] Saved to {FEED_PROFILE_PATH}")
    return profile


def get_feed_profile() -> dict | None:
    """Load saved feed profile, or None if not yet generated."""
    if FEED_PROFILE_PATH.exists():
        return json.loads(FEED_PROFILE_PATH.read_text())
    return None


STORY_PROMPT = """Sos el community manager personal de @facuhump, un hombre argentino.
Te manda {count} foto(s) que quiere subir como STORY de Instagram.

Las stories son diferentes al feed:
- Formato vertical 9:16 (1080x1920)
- Duran 24 horas — más casuales y experimentales
- Pueden tener texto, stickers, encuestas, música, ubicación, GIFs
- El objetivo es engagement: respuestas, reacciones, shares

Analizá cada foto y respondé ÚNICAMENTE con JSON válido:

{{
  "story_recommendations": [
    {{
      "photo_index": 1,
      "score": 80,
      "crop_suggestion": "cómo recortar/encuadrar para 9:16 — qué parte de la imagen centrar, si dejar espacio arriba/abajo para texto",
      "filter_recommendation": "filtro de IG o estilo de edición recomendado (ej: Clarendon, Paris, sin filtro, etc.)",
      "brightness": 0,
      "contrast": 0,
      "saturation": 0,
      "temperature": 0,
      "text_overlay": {{
        "text": "texto sugerido para poner encima (corto, impactante)",
        "font_style": "estilo de fuente IG: Clásica, Moderna, Neón, Máquina de escribir, Fuerte",
        "placement": "arriba, centro, abajo",
        "color": "color del texto en hex"
      }},
      "stickers": ["tipo de sticker: ubicación, encuesta, pregunta, emoji, hashtag, mención, música, countdown, quiz"],
      "sticker_details": "detalles específicos de cada sticker (ej: qué pregunta hacer en la encuesta, qué hashtag usar)",
      "music_suggestion": "género o canción/artista que pegaría con la foto y el mood",
      "engagement_tips": "cómo maximizar interacción: pregunta para respuestas, CTA, etc.",
      "posting_time": "mejor momento para publicar esta story (ej: 19-21hs)",
      "style_description": "qué funciona de esta foto para story y qué mejorar"
    }}
  ],
  "story_sequence_tips": "si son varias fotos: en qué orden subirlas como secuencia de stories y por qué",
  "overall_story_strategy": "consejo general para las stories del día"
}}

Valores numéricos de edición en escala -100 a +100. Sé específico.
Score: 0-100 donde 70+ es buena story. Sé exigente.
Respondé solo JSON."""


def analyze_stories(new_photo_paths: list[str], profile_photo_paths: list[str]) -> dict:
    """Analyze photos for Instagram Stories with story-specific recommendations."""
    messages_content = []

    feed_profile = get_feed_profile()

    # System context
    messages_content.append({
        "type": "text",
        "text": (
            "Sos el community manager personal de @facuhump, un hombre argentino. "
            "Hablás en español, de manera directa y sin corporativismo. "
            "Tu objetivo es ayudarlo a crear stories de Instagram que generen engagement."
        )
    })

    # Inject feed profile as context
    if feed_profile:
        profile_text = json.dumps({k: v for k, v in feed_profile.items() if not k.startswith("_")}, ensure_ascii=False, indent=2)
        messages_content.append({
            "type": "text",
            "text": f"Este es el análisis de su feed actual (para mantener coherencia de marca):\n{profile_text}"
        })

    # Visual refs from feed (max 2)
    if feed_profile:
        visual_refs = min(2, max(0, MAX_IMAGES - len(new_photo_paths)))
    else:
        visual_refs = max(0, MAX_IMAGES - len(new_photo_paths))
    selected_profile = profile_photo_paths[:visual_refs]

    if selected_profile:
        messages_content.append({
            "type": "text",
            "text": f"Referencia visual del feed ({len(selected_profile)} foto{'s' if len(selected_profile) > 1 else ''}):"
        })
        for path in selected_profile:
            try:
                b64 = encode_image(path)
                messages_content.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{b64}"}
                })
            except Exception as e:
                print(f"[story-analyzer] Skipping profile image {path}: {e}")

    # New photos for story
    messages_content.append({
        "type": "text",
        "text": f"Estas son las {len(new_photo_paths)} foto(s) que quiere subir como STORY:"
    })
    for path in new_photo_paths:
        try:
            b64 = encode_image(path)
            messages_content.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{b64}"}
            })
        except Exception as e:
            print(f"[story-analyzer] Skipping new image {path}: {e}")

    messages_content.append({
        "type": "text",
        "text": STORY_PROMPT.format(count=len(new_photo_paths))
    })

    print(f"[story-analyzer] Analyzing {len(new_photo_paths)} photos for stories")

    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": messages_content}],
        "max_tokens": 8192,
    }

    try:
        response = httpx.post(
            OPENCLAW_URL,
            json=payload,
            headers={"Authorization": f"Bearer {os.environ['OPENCLAW_TOKEN']}"},
            timeout=120.0
        )
        if response.status_code != 200:
            print(f"[story-analyzer] API error {response.status_code}: {response.text[:500]}")
        response.raise_for_status()
        data = response.json()
        output = data["choices"][0]["message"]["content"].strip()

        start = output.find('{')
        end = output.rfind('}') + 1
        if start != -1 and end > start:
            return json.loads(output[start:end])
        else:
            return {"error": "No se pudo parsear JSON", "raw": output[:500]}

    except httpx.HTTPStatusError as e:
        detail = e.response.text[:500] if e.response else ""
        return {"error": f"HTTP error: {e}", "detail": detail}
    except httpx.HTTPError as e:
        return {"error": f"HTTP error: {e}"}
    except json.JSONDecodeError as e:
        return {"error": f"JSON parse error: {e}"}



def _get_batch_size() -> tuple[int, int]:
    """Return (max_refs, batch_size) based on whether feed profile exists."""
    # Always reserve 2 slots for feed visual refs
    return 2, MAX_IMAGES - 2


def _analyze_single_batch(new_paths: list[str], profile_photo_paths: list[str], batch_offset: int = 0) -> dict:
    """Analyze a single batch of new photos (must fit within MAX_IMAGES)."""
    messages_content = []
    feed_profile = get_feed_profile()

    # Reserve up to 2 slots for feed visual refs (only if they fit)
    max_refs = min(2, max(0, MAX_IMAGES - len(new_paths)))
    selected_profile = profile_photo_paths[:max_refs] if max_refs > 0 else []

    print(f"[analyzer] Batch (offset {batch_offset}): {len(new_paths)} new + {len(selected_profile)} refs = {len(new_paths) + len(selected_profile)} images")

    messages_content.append({
        "type": "text",
        "text": (
            "Sos el community manager personal de @facuhump, un hombre argentino. "
            "Hablás en español, de manera directa y sin corporativismo. "
            "Tu objetivo es ayudarlo a mejorar su presencia en Instagram con recomendaciones "
            "concretas y accionables."
        )
    })

    if feed_profile:
        profile_text = json.dumps({k: v for k, v in feed_profile.items() if not k.startswith("_")}, ensure_ascii=False, indent=2)
        messages_content.append({
            "type": "text",
            "text": f"Este es el análisis completo de su feed actual (basado en {feed_profile.get('_photo_count', '?')} fotos):\n{profile_text}"
        })

    # ── NEW PHOTOS FIRST (these are what the AI must analyze) ──
    messages_content.append({
        "type": "text",
        "text": f"A continuación las {len(new_paths)} fotos NUEVAS a evaluar. Cada foto tiene su photo_index indicado justo antes:"
    })
    for i, path in enumerate(new_paths):
        photo_idx = batch_offset + i + 1
        messages_content.append({"type": "text", "text": f"📷 FOTO NUEVA photo_index={photo_idx}:"})
        try:
            b64 = encode_image(path)
            messages_content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
        except Exception as e:
            print(f"[analyzer] Skipping new image {path}: {e}")

    # ── FEED REFS LAST (visual context only, no analysis) ──
    if selected_profile:
        messages_content.append({
            "type": "text",
            "text": (
                "─── CONTEXTO VISUAL DEL FEED (NO ANALIZAR) ───\n"
                f"Las siguientes {len(selected_profile)} foto(s) son del feed ACTUAL de @facuhump. "
                "Están acá SOLO para que veas la estética del feed y puedas evaluar si las fotos nuevas encajan. "
                "NO les asignes photo_index, NO las incluyas en photo_recommendations, NO les des ajustes de edición."
            )
        })
        for path in selected_profile:
            try:
                b64 = encode_image(path)
                messages_content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
            except Exception as e:
                print(f"[analyzer] Skipping profile image {path}: {e}")

    prompt = (
        "Analizá SOLO las fotos NUEVAS (las que tienen 📷 FOTO NUEVA photo_index=N antes). "
        "NO analices las fotos de referencia del feed.\n"
        "Usá EXACTAMENTE el photo_index que aparece antes de cada foto nueva.\n\n"
        "Respondé ÚNICAMENTE con JSON válido (sin texto extra, sin markdown).\n"
        "Esquema esperado:\n"
        '{\n'
        '  "feed_aesthetic_summary": "...",\n'
        '  "trend_analysis": "...",\n'
        '  "posting_order": [{"photo_index": N, "position": N, "reason": "..."}],\n'
        '  "posting_order_rationale": "...",\n'
        '  "caption_ideas": ["...", "...", "..."],\n'
        '  "content_ideas": [{"idea": "...", "description": "..."}],\n'
        '  "photo_recommendations": [{"photo_index": N, "rank": N, "score": 0-100, "include": bool,\n'
        '    "brightness": 0, "contrast": 0, "saturation": 0, "temperature": 0,\n'
        '    "highlights": 0, "shadows": 0, "sharpness": 0,\n'
        '    "fits_feed": bool, "fit_notes": "...", "style_description": "..."}]\n'
        '}\n\n'
        "Valores numéricos en escala -100 a +100 (sharpness: 0 a +100). Sé específico.\n"
        "Sé exigente con include: si score < 70, include = false. Como máximo 5-6 con include: true.\n"
        "posting_order: solo fotos con include: true. position 1 = próxima en subir.\n"
        "Ordená photo_recommendations por rank (mejor primero). Respondé solo JSON."
    )
    if batch_offset > 0:
        prompt = f"IMPORTANTE: Las fotos de este lote tienen photo_index empezando en {index_start}.\n\n" + prompt

    messages_content.append({"type": "text", "text": prompt})

    return _call_api(messages_content, max_tokens=8192)


def _dedupe_results(result: dict, total_new: int) -> dict:
    """Keep only one recommendation per photo_index, only for valid new photos."""
    valid_indices = set(range(1, total_new + 1))
    if "photo_recommendations" in result:
        seen = set()
        deduped = []
        for rec in result["photo_recommendations"]:
            idx = rec.get("photo_index")
            if idx in valid_indices and idx not in seen:
                seen.add(idx)
                deduped.append(rec)
        deduped.sort(key=lambda r: r.get("score", 0), reverse=True)
        for i, rec in enumerate(deduped):
            rec["rank"] = i + 1
        result["photo_recommendations"] = deduped
    if "posting_order" in result:
        included = {r["photo_index"] for r in result.get("photo_recommendations", []) if r.get("include")}
        seen = set()
        order = []
        for p in result["posting_order"]:
            idx = p.get("photo_index")
            if idx in included and idx not in seen:
                seen.add(idx)
                order.append(p)
        for i, p in enumerate(order):
            p["position"] = i + 1
        result["posting_order"] = order
    return result


def analyze_photos(new_photo_paths: list[str], profile_photo_paths: list[str]) -> dict:
    _, batch_size = _get_batch_size()
    total_new = len(new_photo_paths)

    if total_new <= batch_size:
        try:
            result = _analyze_single_batch(new_photo_paths, profile_photo_paths)
            return _dedupe_results(result, total_new)
        except httpx.HTTPStatusError as e:
            detail = e.response.text[:500] if e.response else ""
            return {"error": f"HTTP error: {e}", "detail": detail}
        except httpx.HTTPError as e:
            return {"error": f"HTTP error: {e}"}
        except (json.JSONDecodeError, ValueError) as e:
            return {"error": f"Parse error: {e}"}

    # Multiple batches
    chunks = [new_photo_paths[i:i + batch_size] for i in range(0, len(new_photo_paths), batch_size)]
    print(f"[analyzer] Splitting {len(new_photo_paths)} photos into {len(chunks)} batches of max {batch_size}")

    merged = None
    for idx, chunk in enumerate(chunks):
        offset = idx * batch_size
        try:
            result = _analyze_single_batch(chunk, profile_photo_paths, batch_offset=offset)
        except Exception as e:
            print(f"[analyzer] Batch {idx + 1} failed: {e}")
            continue

        if merged is None:
            merged = result
        else:
            merged.setdefault("photo_recommendations", []).extend(result.get("photo_recommendations", []))
            merged.setdefault("posting_order", []).extend(result.get("posting_order", []))
            merged.setdefault("caption_ideas", []).extend(result.get("caption_ideas", []))
            merged.setdefault("content_ideas", []).extend(result.get("content_ideas", []))

    if merged is None:
        return {"error": "All batches failed"}

    return _dedupe_results(merged, total_new)
