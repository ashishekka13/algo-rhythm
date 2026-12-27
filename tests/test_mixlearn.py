"""What rough and smooth votes on mixes change. Run: python -m tests.test_mixlearn"""
import os
import tempfile


def song(name, bpm=100, key="8A"):
    return {"file": name, "tempo": {"bpm": bpm}, "key": {"camelot": key}}


def main():
    os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/x.db"
    os.environ.pop("STORAGE_URL", None)
    from algo_rhythm import db, genai, mixlearn, repository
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

    # in general: blends across a big gap keep going rough at 32 beats, so an untried far pair gets 16; if 16 is no
    # better it goes back; echo-outs that are always rough cost the most
    v = mixlearn.Votes()
    for k in range(8):
        v.add(song(f"x{k}"), song(f"y{k}", 109), blend, 1.0, False)
        v.add(song(f"p{k}"), song(f"q{k}"), blend, 1.0, True)
        v.add(song(f"r{k}"), song(f"s{k}"), echo, 1.0, False)
    assert v.beats(a, far) == 16 and v.beats(a, b) == 32
    assert v.cost(a, b, "blend") == 0 < v.cost(a, far, "blend") and v.cost(a, far, "echo") > 0.5
    for k in range(8):
        v.add(song(f"x{k}"), song(f"y{k}", 109), {**blend, "overlap_beats": 16}, 1.0, False, ["beats"])
    assert v.beats(a, far) == 32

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

    def down(*a, **k):
        raise genai.QuotaError("cap")
    assert mixlearn.note_reasons("x", down) == []
    print("MIXLEARN PASS")


if __name__ == "__main__":
    main()
