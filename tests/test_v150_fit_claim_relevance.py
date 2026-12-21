"""Relevance gates for highlight/title assembly (#59).

Two deterministic, evidence-backed rules:

* Fitted-by-default leggings category names (打底裤/紧身裤/...) block opposing
  loose leg shapes (wide/straight/bootcut/flare) unless the name itself commits
  to a loose/straight cut. "打底裤" is a category prior, NOT a generated slim
  claim, and a bare "wide waistband" detail must not be mistaken for wide leg.
* Strong functional claims (waterproof/...) are blocked unless the Chinese
  product name carries matching evidence. Generic bank keywords cannot invent
  a performance feature.
"""
from app import short_pair_v150 as m
from app.fact_compose_v150 import (extract_extended_facts, fit_policy,
                                  claim_policy)

CAT = "UK女士保暖裤"


def _facts(name):
    return extract_extended_facts({"name": name}, CAT)


def _row(phrase, role="longtail", rid=None):
    return {"id": rid, "phrase": phrase, "role": role,
            "normalized": m.normalized(phrase)}


# ---------- fitted category default ----------

def test_leggings_name_defaults_fitted_without_slim_word():
    f = _facts("女士时尚休闲万圣节印花打底裤")
    assert f.get("fitted_default") is True
    assert f.get("loose_shape") is None
    fp = fit_policy(f)
    assert fp["block_loose"] is True


def test_explicit_straight_cut_disables_fitted_default():
    f = _facts("女士直筒阔腿打底裤宽松休闲裤")
    assert f.get("loose_shape") is True
    assert f.get("fitted_default") is None
    fp = fit_policy(f)
    assert fp["loose"] is True
    assert fp["block_loose"] is False


def test_base_word_separated_by_warmth_word_still_fitted():
    # "打底保暖裤" does not contain the contiguous "打底裤" hint but is a
    # fitted legging; the 打底 + trouser-noun fallback must recognise it.
    f = _facts("女士冬季加绒收腹提臀打底保暖裤")
    assert f.get("fitted_default") is True
    assert fit_policy(f)["block_loose"] is True


def test_base_layer_top_without_trouser_noun_is_not_fitted():
    f = _facts("女士秋冬打底衫长袖上衣")
    assert f.get("fitted_default") is None


def test_non_fitted_bottoms_category_has_no_default_block():
    # A generic casual-trousers name must not inherit the leggings prior.
    f = _facts("女士休闲长裤通勤西裤")
    assert f.get("fitted_default") is None
    assert fit_policy(f)["block_loose"] is False


def test_fit_conflict_covers_wide_straight_and_bootcut():
    fp = {"block_loose": True}
    for p in ("Wide Leg Leggings", "Straight Fit Trousers",
              "Bootcut Yoga Pants", "Flared Leggings"):
        assert m._fit_conflict(p, fp) is True, p
    # Bare adjective describing a waistband is not a leg-shape claim.
    assert m._fit_conflict("Wide Waistband", fp) is False
    # No policy / loose item: gate disabled.
    assert m._fit_conflict("Wide Leg Leggings", None) is False
    assert m._fit_conflict("Wide Leg Leggings", {"block_loose": False}) is False


# ---------- evidence-backed functional claims ----------

def test_waterproof_claim_requires_chinese_evidence():
    missing = claim_policy(_facts("女士加绒保暖打底裤"))
    assert "waterproof" in " ".join(missing["unsupported_terms"])
    assert m._claim_conflict("printed waterproof leggings", missing) is True
    assert m._claim_conflict("Water Resistant Ski Pants", missing) is True

    supported = claim_policy(_facts("女士防水加绒打底裤"))
    assert "waterproof" not in " ".join(supported["unsupported_terms"])
    assert m._claim_conflict("waterproof thermal leggings", supported) is False


def test_lace_and_drawstring_details_require_evidence():
    missing = claim_policy(_facts("女士时尚印花打底裤"))
    assert m._claim_conflict("lace trim christmas leggings", missing) is True
    assert m._claim_conflict("drawstring waist thermal leggings", missing) is True

    supported = claim_policy(_facts("女士蕾丝花边抽绳腰打底裤"))
    assert m._claim_conflict("lace trim leggings", supported) is False
    assert m._claim_conflict("drawstring waist leggings", supported) is False


def test_claim_gate_requires_full_multiword_term():
    # A shared generic token alone must not trip a multi-word claim match.
    policy = {"unsupported_terms": ("water resistant",)}
    assert m._claim_conflict("water bottle pocket leggings", policy) is False
    assert m._claim_conflict("water resistant leggings", policy) is True
    assert m._claim_conflict("anything", None) is False


# ---------- composer-level exclusion ----------

def test_highlight_pool_drops_unsupported_leg_shape_and_claim():
    fp = fit_policy(_facts("女士印花打底裤"))
    cp = claim_policy(_facts("女士印花打底裤"))
    attrs = [_row("High Waisted", "attribute", 1),
             _row("Tummy Control", "attribute", 2)]
    # The only keyword carries both unsupported signals; after gating the
    # composer must not emit it even as an under-length review prefix.
    tails = [_row("Wide Leg Waterproof Printed Leggings", rid=10)]
    out = m.compose_highlight(
        attrs, tails, set(), m.parse_tags({}),
        fit_policy=fp, claim_policy=cp)
    text = (out.get("highlight") or "").lower()
    assert "waterproof" not in text
    assert "wide leg" not in text


def test_title_drops_unsupported_waterproof_tail():
    cp = claim_policy(_facts("女士印花打底裤"))
    tails = [_row("Waterproof Womens Thermal Leggings", rid=1)]
    out = m.compose_title(tails, m.parse_tags({}), claim_policy=cp)
    assert "waterproof" not in (out.get("title") or "").lower()
    assert out.get("review") is True
