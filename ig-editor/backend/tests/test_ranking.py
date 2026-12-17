import pytest

import pipeline
import vibe
from conftest import photo_reply


def rec(index, vibe_fit, quality, feed_cohesion=70):
    return pipeline.validate_photo(photo_reply(index, vibe_fit, feed_cohesion, quality), index)


def test_ranking_uses_weighted_rubric_and_stable_tie_breaks():
    recs = [
        rec(1, vibe_fit=80, quality=60),   # 0.45*80 + 0.30*60 + 0.25*70 = 71.5 -> 72
        rec(2, vibe_fit=60, quality=80),   # 27 + 24 + 17.5 = 68.5 -> 68
        rec(3, vibe_fit=80, quality=60),   # same score and sub-scores as photo 1
        rec(4, vibe_fit=90, quality=90),   # 40.5 + 27 + 17.5 = 85
    ]

    ranked = vibe.rank_recommendations(recs, vibe.RUBRIC)

    assert [(r["photo_index"], r["score"], r["rank"]) for r in ranked] == [
        (4, 85, 1), (1, 72, 2), (3, 72, 3), (2, 68, 4),
    ]
    assert [r["include"] for r in ranked] == [True, True, True, False]


def test_ranking_caps_included_photos_and_requires_minimum_quality():
    recs = [rec(i, vibe_fit=95, quality=90) for i in range(1, 9)]
    recs.append(rec(9, vibe_fit=100, quality=40, feed_cohesion=100))  # 45+12+25 = 82 but quality < 50

    ranked = vibe.rank_recommendations(recs, vibe.RUBRIC)

    included = [r["photo_index"] for r in ranked if r["include"]]
    assert included == [1, 2, 3, 4, 5, 6]
    assert next(r for r in ranked if r["photo_index"] == 9)["include"] is False


def test_same_model_scores_produce_identical_ranking():
    first = vibe.rank_recommendations([rec(i, 60 + i, 70) for i in range(1, 6)], vibe.RUBRIC)
    second = vibe.rank_recommendations([rec(i, 60 + i, 70) for i in reversed(range(1, 6))], vibe.RUBRIC)

    assert [(r["photo_index"], r["score"], r["include"]) for r in first] == \
        [(r["photo_index"], r["score"], r["include"]) for r in second]


def test_validate_photo_clamps_values_and_infers_feed_relation():
    raw = photo_reply(3, vibe_fit=140, feed_cohesion=30, quality=-5)
    raw.update(feed_relation="otra cosa", brightness=250, sharpness=-20, contrast="12")

    result = pipeline.validate_photo(raw, 3)

    assert (result["vibe_fit"], result["feed_cohesion"], result["quality"]) == (100, 30, 0)
    assert (result["brightness"], result["contrast"], result["sharpness"]) == (100, 12, 0)
    assert result["feed_relation"] == "choca"
    assert result["fits_feed"] is False
    assert result["fit_notes"] == "feed 3"


def test_validate_photo_rejects_missing_explanations():
    raw = photo_reply(1, 70)
    raw["vibe_reason"] = "  "

    with pytest.raises(pipeline.AnalysisError):
        pipeline.validate_photo(raw, 1)


def test_posting_order_keeps_set_sequence_for_included_photos_and_appends_missing():
    ranked = vibe.rank_recommendations(
        [rec(1, 90, 90), rec(2, 85, 85), rec(3, 30, 30), rec(4, 80, 80)], vibe.RUBRIC
    )
    sequence = [
        {"photo_index": 3, "reason": "c"},
        {"photo_index": 2, "reason": "b"},
        {"photo_index": 1, "reason": "a"},
    ]

    order = pipeline.build_posting_order(ranked, sequence)

    assert [(o["photo_index"], o["position"]) for o in order] == [(2, 1), (1, 2), (4, 3)]
    assert order[2]["reason"] == "foto 4"


def test_validate_synthesis_drops_duplicates_and_out_of_range_indices():
    raw = {"posting_order": [
        {"photo_index": 2}, {"photo_index": 2}, {"photo_index": 11}, {"photo_index": "x"}, {"photo_index": 1},
    ]}

    result = pipeline.validate_synthesis(raw, count=10)

    assert [o["photo_index"] for o in result["sequence"]] == [2, 1]


def test_build_policy_validates_input():
    guidance = {k: vibe.PRESETS["minimalista"][k] for k in vibe.GUIDANCE_FIELDS}

    with pytest.raises(vibe.PolicyError):
        vibe.build_policy("no-existe", "", guidance)
    with pytest.raises(vibe.PolicyError):
        vibe.build_policy(None, "", guidance)
    with pytest.raises(vibe.PolicyError):
        vibe.build_policy(None, "x" * (vibe.MAX_CUSTOM_TEXT + 1), guidance)
    with pytest.raises(vibe.PolicyError):
        vibe.build_policy("minimalista", "", {**guidance, "avoid": ""})

    policy = vibe.build_policy("minimalista", "", guidance)
    assert policy["label"] == "Minimalista y limpio"
    assert policy["rubric"] == vibe.RUBRIC


def test_prepare_image_bounds_size_and_rejects_non_images():
    import io
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (2000, 1000), (10, 20, 30)).save(buf, format="PNG")

    out = pipeline.prepare_image(buf.getvalue(), max_side=512)

    with Image.open(io.BytesIO(out)) as img:
        assert (img.format, img.size) == ("JPEG", (512, 256))
    with pytest.raises(pipeline.UploadImageError):
        pipeline.prepare_image(b"not an image")
    with pytest.raises(pipeline.UploadImageError):
        pipeline.prepare_image(b"0" * (pipeline.MAX_UPLOAD_BYTES + 1))
