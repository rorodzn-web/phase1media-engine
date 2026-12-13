"""HQ Graphics step (engine to-do v5 step 9): options, script reading (nothing invented), overlay spacing, catalog."""
import copy

import pytest

from p1m.recipes import graphics_pack as gp
from p1m.recipes.beats import load_beats
from p1m.recipes.context import Ctx
from p1m.recipes.graphics_pack import GraphicsOptions, build_graphics, catalog_section, find_lists, find_numbers
from p1m.timeline.batch import apply_batch
from p1m.timeline.schema import Timeline

SCRIPT = ("Here are three things buyers miss. First, the roof. Second, the drains. Third, the windows. "
          "Prices rose 12 percent this year and we sold 40 homes in 9 weeks. I'm 100 percent sure. "
          "Pro tip: always check the attic before you sign. Back in 2019 it was different.")


class _Proj:
    def __init__(self, root):
        self.root, self.meta = root, {"sources": {}}

    def dir(self, key):
        return self.root / key


def _ctx(tmp_path, text=SCRIPT, **kw):
    toks = text.split()
    ws, t = [], 0.2
    for w in toks:
        ws.append({"text": w, "start": round(t, 3), "end": round(t + 0.25, 3)})
        t += 0.32 + (0.25 if w.endswith((".", ",", ":")) else 0)
    end = round(t + 3.0, 3)
    tl = Timeline.model_validate({"project": "t", "sources": {"s": {"path": "x.mp4"}},
                                  "clips": [{"id": "c001", "source": "s", "src_in": 0.0, "src_out": end}],
                                  "captions": {"items": [{"id": "cap000", "start": 0.2, "end": t, "words": ws}]},
                                  "output": {"width": 1080, "height": 1920}})
    words = [{"i": i, "text": w["text"], "start": w["start"], "end": w["end"]} for i, w in enumerate(ws)]
    return Ctx(project=_Proj(tmp_path), tl=tl, words=words, end=round(tl.duration, 3), width=1080, height=1920,
               cuts=[], **kw), tl


def _run(tmp_path, graphics, text=SCRIPT):
    ctx, tl = _ctx(tmp_path, text)
    beats = load_beats(ctx, None, "balanced")
    build_graphics(ctx, beats, copy.deepcopy(graphics))
    if ctx.steps:
        apply_batch(tl, {}, {"steps": ctx.steps})                  # the plan must stay valid
    return ctx


def _placed(ctx):
    note = next((n for n in ctx.notes if n.startswith("Graphics: ")), "")
    return note


def test_options_accept_push4_shapes_and_reject_unknown_ids():
    o = GraphicsOptions.from_dict({"listicles": {"on": True, "kinds": []}, "charts": {"on": True, "kinds": ["donut"]},
                                   "cards": {"on": False, "kinds": ["quote"]}, "overlays": ["follow_cta"]})
    assert (o.groups["listicles"].mode, o.groups["charts"].mode, o.groups["cards"].mode) == ("auto", "manual", "off")
    assert o.groups["overlays"].mode == "manual" and o.groups["overlays"].kinds == ["follow_cta"]
    assert GraphicsOptions.from_dict({"font": "bebas_neue"}).font == "bebas"
    for bad in ({"look": "neon"}, {"charts": {"mode": "manual", "kinds": ["quote"]}}, {"cards": {"mode": "loud"}}):
        with pytest.raises(KeyError):
            GraphicsOptions.from_dict(bad)
    t = GraphicsOptions.from_dict({"overlay_text": {"name_tag": {"name": "x" * 90}, "countdown": {"seconds": 300}}}).text
    assert len(t["name_tag"]["name"]) == 40 and "countdown" not in t


def test_script_reading_finds_only_what_is_said(tmp_path):
    ctx, _ = _ctx(tmp_path)
    lists = find_lists(ctx)
    assert len(lists) == 1 and [m["n"] for m in lists[0]] == [1, 2, 3]
    assert " ".join(ctx.words[i]["text"] for i in lists[0][0]["item"]).startswith("roof")
    nums = {(n["value"], n["pct"], n["label"]) for n in find_numbers(ctx)}
    assert (12, True, "") in nums and (40, False, "homes") in nums and (9, False, "weeks") in nums
    assert not any(v in (100, 2019, 3) for v, _, _ in nums)     # figure of speech, a year, a list count


def test_auto_builds_from_the_script_and_off_builds_nothing(tmp_path):
    ctx = _run(tmp_path, {"listicles": {"mode": "auto"}, "charts": {"mode": "auto"}, "cards": {"mode": "auto"},
                          "overlays": {"mode": "off"}})
    note = _placed(ctx)
    assert "Numbered Stack" in note and "Pro Tip Card" in note and ("Big Stat" in note or "Goal Progress" in note)
    ctx = _run(tmp_path, {g: {"mode": "off"} for g in gp.GROUPS})
    assert not any(s["op"] == "add_graphic" for s in ctx.steps)


def test_manual_only_uses_picked_kinds_and_notes_missing_text(tmp_path):
    ctx = _run(tmp_path, {"listicles": {"mode": "manual", "kinds": ["checklist", "tier_list"]},
                          "charts": {"mode": "off"}, "cards": {"mode": "manual", "kinds": ["product"]},
                          "overlays": {"mode": "manual", "kinds": ["name_tag", "callout"]}})
    assert "Checklist" in _placed(ctx) and "Numbered Stack" not in _placed(ctx)
    assert any("not built yet" in n and "Circle & Arrow Callout" in n for n in ctx.notes)
    assert any(n.startswith("Product card: no product") for n in ctx.notes)
    assert any(n.startswith("Name tag: no name") for n in ctx.notes)


def test_no_more_than_two_overlays_at_once(tmp_path):
    ctx = _run(tmp_path, {g: {"mode": "off"} for g in ("listicles", "charts", "cards")} | {
        "overlays": {"mode": "manual", "kinds": ["hook_banner", "sound_on", "name_tag", "location_tag",
                                                 "follow_cta", "save_prompt"]},
        "overlay_text": {"name_tag": {"name": "Sam Lee", "role": "Agent"}, "location_tag": {"place": "Austin"}}})
    spans = []
    for s in ctx.steps:
        e = s["args"].get("element") if s["op"] == "add_graphic" else None
        if e and e["type"] == "group" or (e and e.get("reason", "").startswith("lower-third")):
            spans.append((e["start"], e["end"]))
    for t in [x / 10 for x in range(0, int(ctx.end * 10))]:
        assert sum(1 for a, b in spans if a <= t < b) <= 3     # two overlays + (at most) the lower third's parts


def test_checked_ids_are_built():
    assert gp.GRAPHICS_CHECKED - {"looks"} <= gp.BUILT


def test_catalog_lists_only_checked_ids(monkeypatch):
    monkeypatch.setattr(gp, "GRAPHICS_CHECKED", set())
    assert catalog_section() == {}
    monkeypatch.setattr(gp, "GRAPHICS_CHECKED", {"numbered_stack", "follow_cta", "callout", "looks"})
    sec = catalog_section()
    assert [i["id"] for i in sec["listicles"]] == ["numbered_stack"] and [i["id"] for i in sec["overlays"]] == ["follow_cta"]   # callout not built
    assert [l["id"] for l in sec["looks"]] == ["pp_default", "pp_data", "pp_premium", "pp_hype"]
    assert any(f["id"] == "bebas" for f in sec["fonts"])


def test_every_icon_exists_in_the_renderer():
    """Render check 2026-12-13: 'map-pin' crashed Remotion ("unknown icon")."""
    import re
    from pathlib import Path
    src = Path(gp.__file__).read_text(encoding="utf-8")
    tsx = (Path(gp.__file__).parents[2] / "remotion" / "src" / "elements" / "Graphics.tsx").read_text(encoding="utf-8")
    block = tsx[tsx.index("const ICONS"):tsx.index("export const ICON_NAMES")]
    have = set(re.findall(r"(?:^|,)\s*(\w+):\s*'", block, re.M))
    used = set(re.findall(r'icon="([\w-]+)"', src)) | set(re.findall(r'"name": "([\w-]+)"', src)) | {
        "person", "calendar"}
    assert used and used <= have, used - have


def test_layout_rules_from_the_render_check(tmp_path):
    """Render check 2026-12-13: the list covered the face, the follow CTA sat on the list, a long hook banner
    overflowed its pill, the notification card collided with the top band."""
    from p1m.recipes import kit
    ctx = _run(tmp_path, {"listicles": {"mode": "auto"}, "cards": {"mode": "auto"}, "charts": {"mode": "off"},
                          "overlays": {"mode": "manual", "kinds": ["hook_banner", "follow_cta"]},
                          "overlay_text": {"hook_banner": {"text": "x" * 60}}})
    groups = {s["args"]["element"]["reason"]: s["args"]["element"] for s in ctx.steps
              if s["op"] == "add_graphic" and s["args"]["element"]["type"] == "group"}
    lst = next(e for r, e in groups.items() if r.startswith("numbered stack"))
    h = ctx.head_mean(lst["start"], lst["end"])
    assert lst["y"] - lst["height"] / 2 > h.face_y + h.face_r * ctx.width / ctx.height     # below the chin
    cta = next(e for r, e in groups.items() if r.startswith("follow CTA"))
    assert cta["start"] >= lst["end"] - 1e-6
    banner = next(e for r, e in groups.items() if r.startswith("hook banner"))
    assert banner["width"] <= 0.8
    for e in groups.values():
        if e["reason"].startswith(("pro tip", "notification")):
            assert e["y"] > 0.4                                                  # never in the top band


BATCH2 = ("How do you sell a home fast in this market. Step one, fix the roof. Step two, price it right. "
          "Step three, stage the living room. Number three is light. Number two is space. Number one is price. "
          "Our sales went from 40 to 120 homes. We sold 30 homes and the average agent sold 8 homes. "
          "Leads are up 25 percent this year. Join us this Saturday from 2 to 4 at the open house.")


def test_batch2_readers_find_what_is_said(tmp_path):
    ctx, _ = _ctx(tmp_path, BATCH2)
    steps = [l for l in find_lists(ctx) if all(m["kind"] == "step" for m in l)]
    assert len(steps) == 1 and [m["n"] for m in steps[0]] == [1, 2, 3]
    assert " ".join(ctx.words[i]["text"] for i in steps[0][0]["item"]).startswith("fix")
    cds = gp.find_countdowns(ctx)
    assert len(cds) == 1 and [m["n"] for m in cds[0]] == [3, 2, 1]
    ba = gp.find_before_after(ctx)
    assert [(d["from"], d["to"], d["unit"]) for d in ba] == [(40, 120, "homes")]
    nums = find_numbers(ctx)
    comps = gp.find_comparisons(ctx, [n for n in nums if n["value"] in (30, 8)])
    assert comps and (comps[0][0]["value"], comps[0][1]["value"]) == (30, 8)
    grow = gp.find_growth(ctx, nums)
    assert any(n["value"] == 25 and n["dir"] == "up" for n in grow)
    ev = gp.find_dates(ctx)
    assert ev and " ".join(ctx.words[i]["text"] for i in ev[0]["words"]).lower().startswith("this saturday")
    q = gp.find_question(ctx)
    assert q and ctx.words[q["words"][0]]["text"] == "How"


def test_batch2_builds_from_the_script(tmp_path):
    ctx = _run(tmp_path, {g: {"mode": "auto"} for g in gp.GROUPS} | {"overlays": {"mode": "off"}}, BATCH2)
    note = _placed(ctx)
    for label in ("Step Progress", "Countdown Hero", "Before → After Stat", "Search Bar", "Date / Event Card"):
        assert label in note, (label, note)


def test_speaker_id_uses_the_clients_name_once(tmp_path):
    ctx = _run(tmp_path, {"cards": {"mode": "manual", "kinds": ["speaker_id"]}, "overlays": {"mode": "auto"},
                          "listicles": {"mode": "off"}, "charts": {"mode": "off"},
                          "overlay_text": {"name_tag": {"name": "Sam Lee", "role": "Agent"}}})
    note = _placed(ctx)
    assert "Speaker ID Card" in note and "Lower-Third Name Tag" not in note


BATCH3 = ("It's not about the price, it's about the timing. Don't list in December. Instead list in early spring. "
          "Nine out of 10 buyers start online. One in five people move every year. 40 percent of buyers are first "
          "timers. My client said this was the easiest sale ever. Part one the prep work. Part two the launch week.")


def test_batch3_readers_find_what_is_said(tmp_path):
    ctx, _ = _ctx(tmp_path, BATCH3)
    say = lambda idx: " ".join(ctx.words[i]["text"] for i in idx).lower()
    st = gp.find_strikes(ctx)
    assert st and say(st[0]["wrong"]).startswith("the price") and say(st[0]["right"]).startswith("the timing")
    dd = gp.find_do_donts(ctx)
    assert dd and say(dd[0]["dont"]).startswith("list in december") and say(dd[0]["do"]).startswith("list in early")
    rt = {(r["kind"], r["value"], r["of"]) for r in gp.find_ratings(ctx)}
    assert ("pictogram", 9, 10) in rt or ("gauge", 9, 10) in rt
    assert ("pictogram", 1, 5) in rt
    sh = gp.find_shares(find_numbers(ctx), ctx)
    assert sh and sh[0]["value"] == 40 and say(sh[0]["of_words"]) == "buyers"
    q = gp.find_quotes(ctx)
    assert q and say(q[0]["who"]) == "my client" and say(q[0]["words"]).startswith("this was")
    parts = gp.find_parts(ctx)
    assert [x["n"] for x in parts] == [1, 2]


def test_batch3_builds_from_the_script(tmp_path):
    ctx = _run(tmp_path, {"listicles": {"mode": "auto"}, "charts": {"mode": "auto"}, "cards": {"mode": "auto"},
                          "overlays": {"mode": "manual", "kinds": ["chapter_card"]}}, BATCH3)
    note = _placed(ctx)
    for label in ("Strike-Through List", "Do / Don't", "Quote Card", "Chapter Title Card"):
        assert label in note, (label, note)
    assert ("Pictogram" in note) or ("Gauge" in note) or ("Donut" in note)


def test_running_captions_step_aside_under_a_card(tmp_path):
    """Render check 2026-12-13 (mid shot): a caption word peeked out behind the gauge / donut card."""
    ctx, tl = _ctx(tmp_path, BATCH3)
    ctx.steps.append({"op": "add_graphic", "args": {"element": {
        "id": "w1", "type": "text", "start": 7.0, "end": 8.0, "layer": "foreground", "x": 0.5, "y": 0.6,
        "reason": "caption: 'buyers' on its onset", "props": {"spans": [{"text": "buyers", "size": 0.08}]}}}})
    gp._group(ctx, 6.9, 9.0, 0.5, 0.58, 0.6, 0.12, "gauge: demo", [])
    assert not any(s["args"].get("element", {}).get("id") == "w1" for s in ctx.steps if s["op"] == "add_graphic")
    assert any("step aside" in n for n in ctx.notes)


BATCH4 = ("Zillow is S tier. Open houses are B tier. In 2019 I got my license. In 2021 I hired my first agent. "
          "In 2024 we opened our second office. If you're a buyer get preapproved first. If you're a seller fix the "
          "small stuff. We sold 12 homes then 20 homes then 31 homes. 60 percent were buyers and 40 percent were "
          "sellers. Someone posted that agents are overpaid. A viewer commented how do you price a home. "
          "A client texted me can we see it tonight and I said yes at 7.")


def test_batch4_readers_and_builds(tmp_path):
    ctx, _ = _ctx(tmp_path, BATCH4)
    say = lambda idx: " ".join(ctx.words[i]["text"] for i in idx).lower().rstrip(".")
    tiers = gp.find_tiers(ctx)[0]
    assert [t["tier"] for t in tiers] == ["S", "B"] and say(tiers[0]["item"]) == "zillow"
    tl = gp.find_timeline(ctx)[0]
    assert [m["year"] for m in tl] == ["2019", "2021", "2024"]
    tabs = gp.find_tabs(ctx)[0]
    assert [say(t["label"]) for t in tabs] == ["buyer", "seller"]
    nums = find_numbers(ctx)
    ser = gp.find_series(ctx, nums)
    assert ser and [n["value"] for n in ser[0]] == [12, 20, 31]
    assert [n["value"] for n in gp.find_splits(nums)[0]] == [60, 40]
    assert say(gp.find_posts(ctx)[0]["words"]).startswith("agents are overpaid")
    assert say(gp.find_comments(ctx)[0]["words"]).startswith("how do you price")
    chat = gp.find_chats(ctx)[0]
    assert say(chat["words"]).startswith("can we see it") and chat["reply"] and say(chat["reply"]["words"]) == "yes at 7"
    ctx = _run(tmp_path, {g: {"mode": "auto"} for g in gp.GROUPS} | {"overlays": {"mode": "off"}}, BATCH4)
    note = _placed(ctx)
    for label in ("Tier List", "Vertical Timeline", "Tabbed Categories", "Growth Line", "Social Post Card",
                  "Comment Reply", "Chat Thread"):
        assert label in note, (label, note)


def test_logo_bug_needs_the_clients_logo(tmp_path):
    ctx = _run(tmp_path, {g: {"mode": "off"} for g in ("listicles", "charts", "cards")} |
               {"overlays": {"mode": "manual", "kinds": ["logo_bug"]}})
    assert any(n.startswith("Logo bug: no logo") for n in ctx.notes)
    logo = tmp_path / "logo.png"
    logo.write_bytes(b"PNG")
    ctx = _run(tmp_path, {g: {"mode": "off"} for g in ("listicles", "charts", "cards")} |
               {"overlays": {"mode": "manual", "kinds": ["logo_bug"]}, "logo": str(logo)})
    assert "Logo Bug" in _placed(ctx)


def test_client_given_product_and_reviews(tmp_path):
    """Product card and star reviews only show what the client gave (photo, name, real reviews)."""
    text = ("We just listed the Lakeview condo and it has a view of the whole lake from every room. Our clients "
            "keep telling us the same thing and the reviews have been amazing this year so far. Call us today.")
    g = {g: {"mode": "off"} for g in ("listicles", "charts", "overlays")} | {
        "cards": {"mode": "manual", "kinds": ["product", "star_review"]},
        "card_inputs": {"product": {"name": "Lakeview condo", "detail": "$1.2M", "image_path": "u/d/p.jpg"},
                        "reviews": [{"text": "Sold in a week!", "name": "Sarah K.", "stars": 5},
                                    {"text": "", "name": "empty", "stars": 3}]}}
    ctx = _run(tmp_path, g, text)
    note = _placed(ctx)
    assert "Product Card" in note and note.count("Star Review") == 1          # the empty review is dropped
    els = [s["args"]["element"] for s in ctx.steps if s["op"] == "add_graphic"]
    prod = next(e for e in els if e["reason"].startswith("product card"))
    assert prod["start"] == pytest.approx(ctx.T(4), abs=0.01)                # when "Lakeview" is said
    texts = [k["props"]["spans"][0]["text"] for e in els for k in e.get("children", []) if k["type"] == "text"]
    assert "Lakeview condo" in texts and "“Sold in a week!”" in texts
    o = gp.GraphicsOptions.from_dict({"card_inputs": {"product": {"name": "x", "image": "C:/p.jpg"},
                                                       "reviews": [{"text": "ok", "stars": 9}]}})
    assert o.cards["reviews"][0]["stars"] == 5 and o.cards["product"]["image"] == "C:/p.jpg"
