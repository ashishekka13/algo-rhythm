"""Crowd mood: a dance song is followed by dance, a sad one by sad/romantic. Run: python -m tests.test_mood"""
from algo_rhythm import dj, live_plan


def song(style, moment, lyric):
    return {"llm": {"style": style, "moment": moment, "lyric_mood": lyric}}


def main():
    dance = song("dance_pop", "groove", "peppy")
    party = song("punjabi", "peak", "swag")
    banger = song("folk", "peak", "devotional")  # Jai Jai Shivshankar: devotional lyrics, peak-hour song
    sad = song("ballad", "slow_dance", "heartbroken")
    romantic = song("ballad", "warmup", "romantic")
    assert dj.mood_family(banger["llm"]) == "party"
    assert dj.mood_family(song("ballad", "warmup", "devotion")["llm"]) == "romantic"  # devoted in love
    assert dj.mood_family(song("sufi", "warmup", "devotional")["llm"]) == "devotional"
    assert dj.mood_family(song("ballad", "warmup", "devoted")["llm"]) == "romantic"
    assert dj.mood_family(song("indie_acoustic", "warmup", "xyz")["llm"]) == "chill"  # unknown lyric -> style
    assert dj.mood_fit(dance, party) >= 0.9
    assert dj.mood_fit(dance, sad) < dj.MIN_MOOD and dj.mood_fit(sad, dance) < dj.MIN_MOOD
    assert dj.mood_fit(sad, romantic) >= dj.MIN_MOOD
    assert dj.mood_fit({"llm": None}, dance) == 0.6  # no Gemini answer: neutral, never gated out
    assert all(t[3] == dj.MIN_MOOD for t in live_plan.TIERS[:-1]) and live_plan.TIERS[-1][3] == 0.0
    assert "mood" in dj.PAIR_KEYS
    # vibe scores win over the words: a soft happy song is chill, not party; a song belongs to every vibe it scores on
    soft = song("dance_pop", "groove", "joyful")
    assert dj.mood_family(soft["llm"]) == "party"
    soft["llm"]["vibes"] = {"chill": 0.9, "sad": 0.0, "romantic": 0.6, "groove": 0.3, "party": 0.1, "peak": 0.0}
    assert dj.mood_family(soft["llm"]) == "chill"
    assert dj.in_vibe(soft["llm"], "chill", 0.125) and dj.in_vibe(soft["llm"], "romantic", 0.375)
    assert not dj.in_vibe(soft["llm"], "party", 0.375)
    dance["llm"]["vibes"] = {"chill": 0.1, "sad": 0.0, "romantic": 0.2, "groove": 0.8, "party": 0.5, "peak": 0.1}
    assert dj.in_vibe(dance["llm"], "party", 0.375) and not dj.in_vibe(dance["llm"], "party", 0.875)  # groove, not peak
    assert dj.in_vibe(party["llm"], "party", 0.875) and not dj.in_vibe(sad["llm"], "romantic", 0.375)  # no scores: as before
    assert not dj.in_vibe(None, "party", 0.375)
    banger["llm"]["vibes"] = {"chill": 0.0, "sad": 0.0, "romantic": 0.0, "groove": 0.8, "party": 0.9, "peak": 0.9}
    assert not dj.in_vibe(banger["llm"], "party", 0.375) and dj.in_vibe(banger["llm"], "party", 0.875)
    # the score decides, not the energy band: a chill song at 0.48 still plays on Chill, and the planner aims at it
    soft["energy_pct"], sad["energy_pct"] = 0.48, 0.48
    assert live_plan.on_button(soft, "chill", 0.125) and not live_plan.on_button(sad, "romantic", 0.125)
    p = live_plan.Planner.__new__(live_plan.Planner)
    p.songs, p.mood = [soft, sad], "chill"
    assert p.target(0.125) == 0.48
    p.mood = None
    assert p.target(0.125) == 0.125
    # breezy: chill 0.8 with groove 0.8 keeps the chill mood, and plays on both buttons
    soft["llm"]["vibes"].update(chill=0.8, groove=0.8, party=0.5)
    assert dj.mood_family(soft["llm"]) == "chill" and dj.in_vibe(soft["llm"], "party", 0.375)
    from algo_rhythm import enrich
    for name, fix in enrich.vibe_fixes().items():
        assert set(fix["vibes"]) == set(enrich.VIBES) and all(0 <= x <= 1 for x in [*fix["vibes"].values(), fix["vibe_energy"]]), name
    print("PASS")


if __name__ == "__main__":
    main()
