"""Target-vibe settings and the fixed recommendation rubric."""
import json
from datetime import datetime, timezone

RUBRIC_VERSION = 1
RUBRIC = {
    "version": RUBRIC_VERSION,
    "weights": {"vibe_fit": 0.45, "quality": 0.30, "feed_cohesion": 0.25},
    "include_min_score": 70,
    "include_min_quality": 50,
    "max_included": 6,
}

GUIDANCE_FIELDS = {
    "target_mood": 300,
    "target_palette": 300,
    "editing_guidelines": 600,
    "composition_guidelines": 400,
    "avoid": 400,
}

PRESETS = {
    "viajero_editorial": {
        "label": "Viajero editorial",
        "target_mood": "Masculino, viajero y auténtico, con una estética cuidada pero espontánea.",
        "target_palette": "Azules, grises y tonos tierra, con dorados naturales en escenas cálidas.",
        "editing_guidelines": "Conservar colores naturales y tonos de piel; equilibrar sombras y altas luces según cada escena, con contraste moderado.",
        "composition_guidelines": "Alternar retratos ambientales, arquitectura y paisajes; dar protagonismo al lugar sin perder al sujeto.",
        "avoid": "Pieles artificiales, nieve o cielos quemados, sombras empastadas y saturación excesiva.",
    },
    "calido_natural": {
        "label": "Cálido y natural",
        "target_mood": "Relajado, auténtico y luminoso, como un recuerdo de viaje bien contado.",
        "target_palette": "Tonos tierra, dorados, verdes suaves y blancos cálidos.",
        "editing_guidelines": "Temperatura levemente cálida, contraste suave, sombras levantadas, saturación moderada sin pieles naranjas.",
        "composition_guidelines": "Encuadres abiertos con aire, luz natural y golden hour, sujetos integrados al entorno.",
        "avoid": "Flash duro, colores neón, HDR exagerado y cielos quemados.",
    },
    "urbano_contrastado": {
        "label": "Urbano y contrastado",
        "target_mood": "Enérgico, moderno y con actitud de ciudad.",
        "target_palette": "Negros profundos, grises, acentos de color fuertes y luces de neón.",
        "editing_guidelines": "Contraste alto, negros densos, nitidez marcada, temperatura neutra o fría, saturación selectiva.",
        "composition_guidelines": "Líneas fuertes, geometría arquitectónica, perspectivas bajas y escenas callejeras.",
        "avoid": "Looks lavados, tonos pastel y fondos desprolijos sin intención.",
    },
    "minimalista": {
        "label": "Minimalista y limpio",
        "target_mood": "Calmo, ordenado y sofisticado.",
        "target_palette": "Blancos, beiges, grises claros y un solo color de acento.",
        "editing_guidelines": "Exposición luminosa, contraste bajo a medio, saturación contenida, blancos limpios sin dominantes.",
        "composition_guidelines": "Mucho espacio negativo, un sujeto claro, simetría y fondos simples.",
        "avoid": "Escenas recargadas, muchos colores compitiendo y viñetas pesadas.",
    },
    "cinematografico": {
        "label": "Cinematográfico / moody",
        "target_mood": "Íntimo, nostálgico y con sensación de película.",
        "target_palette": "Verde azulado en sombras, tonos piel cálidos, colores apagados.",
        "editing_guidelines": "Sombras profundas, altas luces contenidas, saturación baja, temperatura dividida (sombras frías, luces cálidas).",
        "composition_guidelines": "Encuadres panorámicos, siluetas, luz lateral y momentos espontáneos.",
        "avoid": "Colores chillones, sobreexposición y fotos planas sin profundidad.",
    },
    "vibrante": {
        "label": "Vibrante y colorido",
        "target_mood": "Alegre, divertido y lleno de energía.",
        "target_palette": "Colores saturados y complementarios, cielos azules y tonos tropicales.",
        "editing_guidelines": "Saturación y vibrancia altas sin quemar pieles, contraste medio, temperatura según la escena.",
        "composition_guidelines": "Sujetos en primer plano, color como protagonista, escenas de acción y viaje.",
        "avoid": "Looks grises o desaturados y sombras muy oscuras.",
    },
}

MAX_CUSTOM_TEXT = 1000


class PolicyError(ValueError):
    pass


def init_tables(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS vibe_policies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            policy_json TEXT NOT NULL
        )
    """)


def normalize_guidance(raw: dict) -> dict:
    """Validate and bound the structured guidance fields."""
    guidance = {}
    for field, limit in GUIDANCE_FIELDS.items():
        value = raw.get(field)
        if not isinstance(value, str) or not value.strip():
            raise PolicyError(f"Falta el campo '{field}'")
        guidance[field] = " ".join(value.split())[:limit]
    return guidance


def build_policy(preset: str | None, custom_text: str, guidance: dict) -> dict:
    if preset is not None and preset not in PRESETS:
        raise PolicyError("Preset desconocido")
    custom_text = (custom_text or "").strip()
    if len(custom_text) > MAX_CUSTOM_TEXT:
        raise PolicyError(f"La descripción no puede superar {MAX_CUSTOM_TEXT} caracteres")
    if preset is None and not custom_text:
        raise PolicyError("Elegí un preset o escribí tu vibe")
    label = PRESETS[preset]["label"] if preset else "Vibe personalizada"
    return {
        "preset": preset,
        "label": label,
        "custom_text": custom_text,
        **normalize_guidance(guidance),
        "rubric": RUBRIC,
    }


def save_policy(conn, policy: dict) -> dict:
    created_at = datetime.now(timezone.utc).isoformat()
    cur = conn.execute(
        "INSERT INTO vibe_policies (created_at, policy_json) VALUES (?, ?)",
        (created_at, json.dumps(policy, ensure_ascii=False)),
    )
    conn.commit()
    return {"id": cur.lastrowid, "created_at": created_at, **policy}


def _row_to_policy(row) -> dict | None:
    if row is None:
        return None
    return {"id": row["id"], "created_at": row["created_at"], **json.loads(row["policy_json"])}


def get_active_policy(conn) -> dict | None:
    return _row_to_policy(conn.execute(
        "SELECT id, created_at, policy_json FROM vibe_policies ORDER BY id DESC LIMIT 1"
    ).fetchone())


def get_policy(conn, policy_id: int) -> dict | None:
    return _row_to_policy(conn.execute(
        "SELECT id, created_at, policy_json FROM vibe_policies WHERE id = ?", (policy_id,)
    ).fetchone())


def policy_prompt_text(policy: dict) -> str:
    lines = [
        f"VIBE OBJETIVO: {policy['label']}",
        f"- Mood buscado: {policy['target_mood']}",
        f"- Paleta buscada: {policy['target_palette']}",
        f"- Guía de edición: {policy['editing_guidelines']}",
        f"- Guía de composición: {policy['composition_guidelines']}",
        f"- Evitar: {policy['avoid']}",
    ]
    if policy.get("custom_text"):
        lines.append(f"- En palabras del dueño: {policy['custom_text']}")
    return "\n".join(lines)


def score_photo(rec: dict, rubric: dict) -> int:
    weights = rubric["weights"]
    total = sum(rec[key] * weight for key, weight in weights.items())
    return int(round(total))


def rank_recommendations(recs: list[dict], rubric: dict) -> list[dict]:
    """Deterministically score, rank, and select photos under the rubric."""
    for rec in recs:
        rec["score"] = score_photo(rec, rubric)
    ordered = sorted(
        recs,
        key=lambda r: (-r["score"], -r["vibe_fit"], -r["quality"], r["photo_index"]),
    )
    included = 0
    for rank, rec in enumerate(ordered, start=1):
        rec["rank"] = rank
        eligible = rec["score"] >= rubric["include_min_score"] and rec["quality"] >= rubric["include_min_quality"]
        rec["include"] = eligible and included < rubric["max_included"]
        included += rec["include"]
    return ordered
