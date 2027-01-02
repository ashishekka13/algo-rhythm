"""What rough and smooth votes on mixes change. Run: python -m tests.test_mixlearn"""
import os
import tempfile
import types

import numpy as np


def song(name, bpm=100, key="8A"):
    return {"file": name, "tempo": {"bpm": bpm}, "key": {"camelot": key}}


def main():
    os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/x.db"
    os.environ.pop("STORAGE_URL", None)
    from algo_rhythm import db, dj, genai, live, live_plan, mixlearn, repository, transition
    a, b, far, other = song("a"), song("b", 102), song("far", 109), song("other", 101)
    blend, echo = {"type": "blend", "overlap_beats": 32}, {"type": "echo-out"}
    assert [mixlearn.pair_class(a, x, "blend") for x in (b, far, song("k", 100, "2A"))] == ["good", "weak", "weak"]

    v = mixlearn.Votes()
    assert v.beats(a, b) == v.beats(a, far) == 32 and v.cost(a, b, "blend") == 0 and v.avoid(a, b) == ()
    # rough without a reason: half to the mix (another length, another part), half to the pair
    v.add(a, b, blend, 40.0, False)
    assert v.beats(a, b) == 16 and v.avoid(a, b) == (40.0,) and v.pairs["a", "b"] == 0.5
    # the shorter one was smooth: keep it
    v.add(a, b, {**blend, "overlap_beats": 16}, 60.0, True)
    assert v.beats(a, b) == 16 and v.pairs["a", "b"] < 0.5

    # only the songs were wrong: the mix is left as it is, the pair costs more
    v = mixlearn.Votes()
    v.add(a, b, blend, 40.0, False, ["songs", "mood"])
    assert v.avoid(a, b) == () and v.pairs["a", "b"] == 1 and ("a", "b") not in v.last
    assert v.cost(a, b, "blend") > v.cost(a, other, "blend")
    # only the mix was wrong: the pair is not held back
    v = mixlearn.Votes()
    v.add(a, b, blend, 40.0, False, ["sudden"])
    assert v.beats(a, b) == 32 and v.pairs["a", "b"] == 0
    v.add(a, b, blend, 40.0, False, ["long"])
    assert v.beats(a, b) == 16

    # in general: rough votes on other pairs make their kind cost more, but never change an unrated pair's length;
    # echo-outs that are always rough cost the most
    v = mixlearn.Votes()
    for k in range(8):
        v.add(song(f"x{k}"), song(f"y{k}", 109), blend, 1.0, False)
        v.add(song(f"p{k}"), song(f"q{k}"), blend, 1.0, True)
        v.add(song(f"r{k}"), song(f"s{k}"), echo, 1.0, False)
    assert v.beats(a, far) == v.beats(a, b) == 32
    assert v.cost(a, b, "blend") == 0 < v.cost(a, far, "blend") and v.cost(a, far, "echo") > 0.5

    # play time: more or less of a song is learned for that song only, and blames neither the mix nor the pair
    v = mixlearn.Votes()
    v.add(a, b, blend, 40.0, False, ["more_from"])
    assert v.seconds(a) == mixlearn.PLAY_STEP_S and v.seconds(b) == 0 and not v.pairs and not v.last and v.avoid(a, b) == ()
    v.add(a, b, blend, 40.0, False, ["less_into", "cut"])
    assert v.seconds(b) == -mixlearn.PLAY_STEP_S and v.avoid(a, b) == (40.0,), "the cut still counts against the mix"
    for _ in range(9):
        v.add(a, b, blend, 40.0, False, ["more_from"])
    assert v.seconds(a) == mixlearn.PLAY_MOST_S
    known = lambda pull, sure=1.0: {**a, "llm": {"pull": pull, "pull_confidence": sure}}
    want = lambda s, votes=None: live_plan.play_s(s, 80, votes)
    assert want(a) == 80 and want(known(1.0)) == 120 and want(known(0.2)) == 80 and want(known(1.0, 0.0)) == 80
    assert want(known(0.7)) < want(known(0.7), v) <= dj.FLEX_MAX_S

    part = lambda n: {"start_s": 10.0, "end_s": 10.0 + n}
    fit = lambda n, votes=None: live_plan.length_fit(part(n), known(1.0), 80, votes)
    assert fit(60) < fit(100) < fit(120) == fit(140) == 1, "too short costs, longer does not"
    tired = mixlearn.Votes()
    tired.add(a, b, blend, 40.0, False, ["less_from"])
    assert fit(140, tired) < fit(110, tired) == 1, "until a room says it went on too long"

    # the singer's hand-over: early or late, whichever went smoother
    v = mixlearn.Votes()
    v.add(a, b, {**blend, "vocal_in_at_s": 0.0}, 1.0, False)
    assert v.late()
    for _ in range(3):
        v.add(a, b, {**blend, "vocal_in_at_s": 6.0}, 1.0, False)
    assert not v.late()

    # two songs that sing 2 s lines with 1 s gaps through a 16 s overlap: early cuts the old voice at once, late near LATE_AT
    sr = 8000
    t = np.arange(16 * sr) / sr
    voice = np.repeat((0.3 * np.sin(2 * np.pi * 440 * t) * ((t + 0.5) % 3 < 2))[:, None], 2, axis=1)
    when = lambda late: transition.line_swap_gains(voice, np.roll(voice, sr, axis=0), sr, late=late)[2]
    early, later = when(False), when(True)
    assert early["vocal_out_at_s"] < 2 and abs(later["vocal_in_at_s"] - transition.LATE_AT * 16) < 2, (early, later)
    assert early["vocal_out_at_s"] < later["vocal_out_at_s"] <= later["vocal_in_at_s"] and not later["out_midline"], later

    # one verse that ends at 5 s, the next begins at 8: the old singer leaves at the verse's end, not after a line of the next
    verse = np.where((t % 1.5 < 1.2) & ((t < 5) | (t > 8)), 0.3 * np.sin(2 * np.pi * 440 * t), 0)[:, None].repeat(2, axis=1)
    out_at = transition.line_swap_gains(verse, verse * 0, sr, late=True)[2]["vocal_out_at_s"]
    assert 4 < out_at < 8, out_at
    parts = transition.passages([(0, 2), (2.5, 5), (8, 40)])
    left = lambda lo, hi: transition.singing_left(parts, lo, hi)
    assert parts == [(0, 5), (8, 40)] and left(4, 9) == left(6, 7) == 0 and left(10, 15) == 25, parts
    assert dj.finish({"left_s": 25}) == 0 and dj.finish({"left_s": 9}) == dj.finish({}) == 1
    assert dj.finish({"line_end": False}) < dj.finish({"left_s": 20, "line_end": True}) < dj.finish({"line_end": True}) == 1
    # a song just played costs the most, then less and less; one never played costs nothing, one from another night a little
    night = types.SimpleNamespace(songs=[{"file": str(i)} for i in range(200)], played=[0, *range(2, 100), 0], history={"150": 1},
                                  counts={str(i): 1 for i in (0, *range(2, 100))})
    pen = live.Session._penalties(night)
    assert pen[0] > pen[99] > pen[60] > pen[5] == pen[150] > 0 and 1 not in pen, pen
    # the same drums match, drums that hit between them do not
    hits = lambda off: (0.5 * np.random.default_rng(1).standard_normal(len(t)) * ((t + off) % 0.5 < 0.05))[:, None].repeat(2, axis=1)
    assert transition.groove_match(hits(0), hits(0), sr) > 0.9 > 0.4 > transition.groove_match(hits(0), hits(0.25), sr)

    # a voice already mid-line at 0 is not cut there, nor let in there
    swap = lambda **k: transition.line_swap_gains(voice, voice, sr, **k)[2]
    assert swap()["vocal_out_at_s"] == swap()["vocal_in_at_s"] == 0, swap()
    assert swap(a_open=True)["vocal_out_at_s"] > 1 and not swap(a_open=True)["out_midline"], swap(a_open=True)
    assert swap(b_open=True)["vocal_in_at_s"] > 2, swap(b_open=True)

    # from the database: the majority decides each mix once, a tie teaches nothing, an unknown song is left out
    with repository.session() as s:
        s.add(db.Party(id=1, level="high", code="ABCDEF"))
        for i, f in enumerate(("a", "b", "far", "gone"), 1):
            s.add(db.Song(id=i, file=f, sha256=f, name=f, duration_s=200))
        s.flush()
        for pos, sid in enumerate((1, 2, 3, 4), 1):
            s.add(db.Play(party_id=1, position=pos, song_id=sid, start_s=10.0 * pos, end_s=90, transition=blend))
        for g, pos, val, why in (("g1", 2, "down", ["cut"]), ("g2", 2, "down", None), ("g3", 2, "up", None),
                                 ("g1", 3, "up", None), ("g2", 3, "down", ["songs"]), ("g1", 4, "down", None)):
            s.add(db.Feedback(party_id=1, position=pos, guest=g, target="transition", value=val, reasons=why))
        s.commit()
    v = mixlearn.load({x["file"]: x for x in (a, b, far)})
    assert list(v.last) == [("a", "b")] and v.avoid(a, b) == (20.0,) and v.last["a", "b"][2] == {"cut"}, dict(v.last)

    # a note in their own words becomes reasons; without Gemini the vote stays, without a reason
    assert mixlearn.note_reasons("beat hil gaya", lambda *a, **k: {"reasons": ["beats", "beats"]}) == ["beats"]
    from algo_rhythm import enrich
    said = enrich.clean_pull([{"pull": 90, "confidence": 0.9}, {"pull": 30, "confidence": 0.1}])
    assert said == {"pull": 0.84, "pull_confidence": 0.5}, said

    def down(*a, **k):
        raise genai.QuotaError("cap")
    assert mixlearn.note_reasons("x", down) == []
    print("MIXLEARN PASS")


if __name__ == "__main__":
    main()
