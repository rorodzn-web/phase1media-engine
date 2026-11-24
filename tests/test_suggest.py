"""Context-aware graphics: suggestions come only from what is said, with evidence; nothing is invented."""
from p1m.graphics.suggest import parse_number, suggest
from p1m.timeline.schema import Timeline


def _tl_tx(text: str):
    words = [{"text": w, "start": round(i * 0.3, 3), "end": round(i * 0.3 + 0.25, 3), "prob": 0.95}
             for i, w in enumerate(text.split())]
    dur = len(words) * 0.3 + 3
    tl = Timeline.model_validate({"project": "t", "sources": {"s": {"path": "x.mp4", "duration": dur}},
                                  "clips": [{"id": "c", "source": "s", "src_in": 0, "src_out": dur}]})
    return tl, {"s": {"segments": [{"start": 0, "end": dur, "text": text, "words": words}]}}


def test_parse_number():
    assert parse_number(["6,000"]) == (6000.0, 1)
    assert parse_number(["$1.2", "million"]) == (1200000.0, 2)
    assert parse_number(["74%"]) == (74.0, 1)
    assert parse_number(["four", "bedrooms"]) == (4.0, 1)
    assert parse_number(["agent"]) is None


def test_follower_growth_gets_counter_and_arc():
    tl, tx = _tl_tx("When I started I grew my account to 6,000 followers in a year")
    s = suggest(tl, tx, has_track=True)
    eff = {x.effect: x for x in s}
    assert eff["counter_pill"].params["value_to"] == 6000 and eff["counter_pill"].params["label"] == "followers"
    assert eff["counter_pill"].auto and "6,000 followers" in eff["counter_pill"].evidence
    assert eff["neon_arc"].params["layer"] == "behind_subject"


def test_price_and_property_stats():
    tl, tx = _tl_tx("This home is listed at $1.2 million with four bedrooms three bathrooms and 3,000 square feet")
    s = {x.effect: x for x in suggest(tl, tx)}
    price, ps = s["price_display"], s["property_stats"]
    assert price.params["price"] == 1200000
    assert ps.params["beds"] == 4 and ps.params["baths"] == 3 and ps.params["sqft"] == 3000
    # said in one breath: the price card hands off to the stats strip (no overlap, both readable)
    assert price.end <= ps.start and price.end - price.start >= 1.1  # ~1.2 s readable, then the hand-off


def test_property_stats_alone():
    tl, tx = _tl_tx("Inside you will find four bedrooms three bathrooms and just over 3,000 square feet")
    s = {x.effect: x for x in suggest(tl, tx)}
    assert s["property_stats"].params == {**s["property_stats"].params, "beds": 4, "baths": 3, "sqft": 3000}


def test_percentage():
    tl, tx = _tl_tx("Listings with video get 403% more inquiries")
    s = suggest(tl, tx)
    assert s[0].effect == "percentage" and s[0].params["value"] == 403


def test_no_numbers_no_data_graphics_and_features_need_a_human():
    tl, tx = _tl_tx("What if you can give your child something that lasts a lifetime")
    assert [x for x in suggest(tl, tx) if x.auto] == []
    tl, tx = _tl_tx("Look at this kitchen island")
    s = suggest(tl, tx)
    assert s and all(x.effect == "feature_callout" and not x.auto for x in s)
