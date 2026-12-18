import json
import base64
import os
import httpx
from pathlib import Path
from PIL import Image
import io
from concurrent.futures import ThreadPoolExecutor
from PIL import ImageOps

OPENCLAW_URL = os.environ.get("OPENCLAW_URL", "http://host.docker.internal:18789/v1/chat/completions")
OPENCLAW_AGENT = os.environ.get("OPENCLAW_AGENT", "openclaw/ig-editor")
FEED_MODEL = os.environ.get("IG_FEED_MODEL", "github-copilot/gpt-6.3-astra")
# Stories keep the gateway's default agent and model.
MODEL = "openclaw/default"
MAX_IMAGES = 8
IMG_MAX_SIDE = 512
IMG_QUALITY = 70


def encode_image(path: str) -> str:
    """Encode image as base64, resizing to keep payload manageable."""
    img = Image.open(path)
    img = ImageOps.exif_transpose(img).convert("RGB")  # ensure JPEG-compatible (no RGBA/palette)
    img.thumbnail((IMG_MAX_SIDE, IMG_MAX_SIDE), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=IMG_QUALITY)
    return base64.b64encode(buf.getvalue()).decode()


FEED_PROFILE_PATH = Path("data/feed_profile.json")

DEFAULT_PROFILE = {
    "color_palette": "Azules, grises y blancos fríos en nieve y arquitectura; dorados y tonos tierra en escenas cálidas. Hay acentos intensos aislados.",
    "mood": "Viajero, masculino y espontáneo, con momentos contemplativos y otros más activos.",
    "editing_style": "La luz y el contraste varían entre escenas. Conviene mantener una edición natural y adaptar el balance de blancos a cada imagen; no se puede identificar un filtro concreto con certeza.",
    "composition": "Alterna retratos ambientales con paisajes, arquitectura y detalles del viaje. En varios retratos el lugar aporta contexto sin dejar de destacar al sujeto.",
    "themes": "Viajes, retratos, paisajes, arquitectura, actividades al aire libre y detalles cotidianos.",
    "lighting": "Luz natural fría, atardeceres cálidos y escenas nocturnas. Algunas fotos tienen contraluces fuertes o sombras profundas.",
    "strengths": "Variedad de lugares y momentos, retratos integrados al entorno y una mezcla de escenas amplias y detalles que cuentan un viaje.",
    "weaknesses": "Las sombras profundas pueden ocultar al sujeto, y las altas luces de nieve o cielo necesitan control. La mezcla de luces frías y cálidas requiere ajustes individuales para que el conjunto sea coherente.",
    "overall_aesthetic": "Un diario visual de viajes con retratos masculinos, paisajes y arquitectura, entre escenas frías, atardeceres cálidos y algunas imágenes nocturnas. La identidad funciona mejor si conserva la luz y los colores naturales de cada lugar.",
    "recommendations": "En contraluces, levantá sombras con moderación sin aclarar el fondo de más. En nieve y cielos, recuperá altas luces y conservá blancos neutros. En retratos, protegé tonos de piel y evitá saturación o calidez excesivas. En escenas nocturnas, conservá profundidad sin empastar sombras ni exagerar la nitidez. Alterná retratos ambientales y vistas del lugar para mantener variedad.",
    "_photo_count": 20,
    "_source": "initial_visual_review",
}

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
  "weaknesses": "qué podría mejorar",
  "overall_aesthetic": "resumen de 2-3 oraciones de la identidad visual del grupo"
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
    """Call the lightweight ig-editor agent and parse its JSON response."""
    headers = {"Authorization": f"Bearer {os.environ['OPENCLAW_TOKEN']}"}
    if FEED_MODEL:
        headers["x-openclaw-model"] = FEED_MODEL
    response = httpx.post(
        OPENCLAW_URL,
        json={
            "model": OPENCLAW_AGENT,
            "messages": [{"role": "user", "content": messages_content}],
            "max_tokens": max_tokens,
        },
        headers=headers,
        timeout=150.0,
    )
    if response.status_code != 200:
        print(f"[analyzer] API error {response.status_code}")
    response.raise_for_status()
    output = response.json()["choices"][0]["message"]["content"].strip()
    start = output.find("{")
    end = output.rfind("}") + 1
    if start != -1 and end > start:
        return json.loads(output[start:end])
    raise ValueError("Could not parse JSON from model output")


class FeedProfileError(RuntimeError):
    pass


def _analyze_feed_batch(index: int, chunk: list[str]) -> tuple[dict | None, int]:
    content = [{"type": "text", "text": FEED_BATCH_PROMPT.format(count=len(chunk))}]
    encoded = 0
    for path in chunk:
        try:
            content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encode_image(path)}"}})
            encoded += 1
        except Exception as e:
            print(f"[feed-profile] Skipping {os.path.basename(path)}: {e}")
    if not encoded:
        return None, 0
    try:
        return _call_api(content, max_tokens=2048), encoded
    except Exception as e:
        print(f"[feed-profile] Batch {index + 1} failed: {e}")
        return None, 0


def analyze_feed_profile(photo_paths: list[str]) -> dict:
    """Analyze feed photos in parallel batches and consolidate them into one profile.

    Raises FeedProfileError without touching the saved profile when nothing usable comes back.
    """
    chunks = [photo_paths[i:i + MAX_IMAGES] for i in range(0, len(photo_paths), MAX_IMAGES)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(lambda args: _analyze_feed_batch(*args), enumerate(chunks)))
    batch_results = [r for r, _ in outcomes if r is not None]
    analyzed = sum(n for r, n in outcomes if r is not None)
    if not batch_results:
        raise FeedProfileError("No se pudo analizar ninguna foto del feed")
    if analyzed != len(photo_paths):
        raise FeedProfileError("No se pudieron analizar todas las fotos del feed")

    if len(batch_results) == 1:
        profile = batch_results[0]
    else:
        batches_text = "\n\n".join(
            f"--- Grupo {i+1} ---\n{json.dumps(r, ensure_ascii=False, indent=2)}"
            for i, r in enumerate(batch_results)
        )
        try:
            profile = _call_api([{
                "type": "text",
                "text": FEED_CONSOLIDATION_PROMPT.format(batch_count=len(batch_results), batch_results=batches_text),
            }], max_tokens=2048)
        except Exception as e:
            raise FeedProfileError(f"Falló la consolidación del perfil: {e}") from e

    if not is_valid_profile(profile):
        raise FeedProfileError("La IA devolvió un perfil incompleto")

    from datetime import datetime, timezone
    profile["_generated_at"] = datetime.now(timezone.utc).isoformat()
    profile["_photo_count"] = analyzed
    profile["_requested_count"] = len(photo_paths)
    FEED_PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = FEED_PROFILE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(profile, ensure_ascii=False, indent=2))
    tmp.replace(FEED_PROFILE_PATH)
    print(f"[feed-profile] Saved profile from {analyzed}/{len(photo_paths)} photos")
    return profile


REQUIRED_PROFILE_KEYS = ("color_palette", "mood", "editing_style", "overall_aesthetic")


def is_valid_profile(profile) -> bool:
    return (
        isinstance(profile, dict)
        and "error" not in profile
        and all(isinstance(profile.get(k), str) and profile[k].strip() for k in REQUIRED_PROFILE_KEYS)
    )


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
