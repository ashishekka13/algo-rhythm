"""Runnable check for the tempos checked by ear (algo_rhythm/tempo_fixes.json), no library needed:

    python -m tests.test_tempo
"""
import numpy as np


def main():
    from algo_rhythm import dj, tagger

    fixes = tagger.tempo_fixes()
    assert fixes and set(fixes.values()) <= {"ok", "kick"}, fixes

    # "kick": the beats follow the tempo asked for and sit on the hits, never half a beat away
    sr, period = tagger.SR, 0.6
    y = np.random.default_rng(1).normal(0, 1e-4, int(60 * sr))
    hits = np.arange(0.5, 59, period)
    thump = np.sin(2 * np.pi * 60 * np.arange(2000) / sr) * np.exp(-np.arange(2000) / 500)
    for t in hits:
        y[int(t * sr):int(t * sr) + len(thump)] += thump
    y = y.astype(np.float32)
    beats, tempo = tagger.tempo_tags(y, tagger.librosa.onset.onset_strength(y=y, sr=sr, hop_length=tagger.HOP), 100.0)
    assert abs(tempo["bpm"] - 100) < 0.5, tempo
    off = np.abs(beats[:, None] - hits[None]).min(1)
    assert np.median(off) < 0.05 and abs(tempo["grid_shift_ms"]) <= 60, (np.median(off), tempo)

    # a flagged song is trusted again only when its fix is in: "kick" waits for the new beats
    ok, kick = (next(n for n, v in fixes.items() if v == want) for want in ("ok", "kick"))

    def song(stem, **tempo):
        return {"file": f"phase1-chill/{stem}.mp3", "energy": {"score": 0.5}, "quality": {"flags": ["tempo_disagreement"]},
                "tempo": {"bpm": 100.0, **tempo}, "title": stem, "artist": None, "llm": None, "vibe": None,
                "vectors": {"mfcc_mean": [0, 1], "mfcc_std": [1, 1], "spectral_contrast": [1]}}
    songs = [song(ok), song(kick), song(kick, fix="kick"), song("Some Other Song")]
    dj.finalize(songs)
    assert [s["tempo_uncertain"] for s in songs] == [False, True, False, True], [s["tempo_uncertain"] for s in songs]
    print("TEMPO PASS")


if __name__ == "__main__":
    main()
