"""What the screens' visuals follow: the beats, big moments and sung stretches of the next few seconds, in music time.

It only reads the planned timeline and the songs' stored analysis; it changes nothing about the mix. A song's body plays at
normal speed, so its beats are the stored ones moved to where the body starts. Through a blend the tempo glides from
one song's to the other's, as transition.overlap_slots lays it out.
"""
import numpy as np

AHEAD_S, BEHIND_S = 12.0, 1.0
NEAR_S = 0.3   # two moments this close are one: the bigger is kept
RANK = {"drop": 0, "hook": 1, "phrase": 2}


def overlap_beats(start, length, period_a, period_b, kind="blend"):
    """Beat times of the overlap at music time `start`, its end not included."""
    if kind == "echo":
        return start + np.arange(0, length - 1e-3, period_a)   # the outgoing song keeps its own tempo while it echoes out
    if period_a / period_b > 1.5:       # one song at double the other's tempo: the overlap runs at the slower beat
        period_b *= 2
    elif period_b / period_a > 1.5:
        period_a *= 2
    a, b = 60 / period_a, 60 / period_b
    n = max(1, round(length * (a + b) / 120))
    steps = 60 / np.linspace(a, b, n)
    return start + np.concatenate([[0.0], np.cumsum(steps)[:-1]]) * (length / steps.sum())


def window(timeline, songs, now):
    """{server_s, bpm, beats, downbeats, drops: [{t, kind}], sung: [[start, end]] or None} around music time `now`."""
    lo, hi = now - BEHIND_S, now + AHEAD_S
    beats, down, events, sung, bpm, known, before = [], [], [], [], None, True, None
    for i, t in enumerate(timeline):
        item, song = t.get("item"), songs[t["entry"]["song"]]
        if not item or item["start_s"] > hi:
            break
        nxt = timeline[i + 1].get("item") if i + 1 < len(timeline) else None
        end = nxt["start_s"] if nxt else item["body"]["end"]
        b = np.asarray(song["beats"], dtype=float)
        period = float(np.diff(b).mean())
        start, length = item["start_s"], item["overlap_s"]
        if end > lo:
            if start <= now:
                bpm = 60 / period
            at, src = item["body"]["src"][0]
            m = b + (at - src)                                  # song time to music time
            fade = (item["join"] or {}).get("fade_s", 0.0)       # an echo-out: the old song's last beats, then the new one's own
            on = (m >= (start + fade if fade else at) - 0.06) & (m < end - 0.06)  # its first beat may sit a hair before the hand-over
            first = song["phrases"]["start_beats"][0] if song["phrases"]["start_beats"] else 0
            if length:
                o = overlap_beats(start, fade or length, before or period, period, item["join"]["type"])
                o = o[o < (m[on][0] if on.any() else end) - 0.2]
                beats += list(o)
                down += list(o[::4])
                events.append((start + length, "drop"))         # the incoming song has the floor
            beats += list(m[on])
            down += list(m[on & ((np.arange(len(m)) - first) % 4 == 0)])
            events += [(m[k], "phrase") for k in song["phrases"]["start_beats"] if on[k]]
            events += [(h["start_s"] + at - src, "hook") for h in song.get("hooks") or [] if at <= h["start_s"] + at - src < end]
            if song.get("segs") is None:
                known = False
            else:
                sung += [(max(x + at - src, at), min(y + at - src, end)) for x, y in song["segs"]]
        before = period
    kept = []
    for t, kind in sorted(events, key=lambda e: RANK[e[1]]):
        if lo <= t <= hi and all(abs(t - k["t"]) > NEAR_S for k in kept):
            kept.append({"t": round(float(t), 3), "kind": kind})
    near = lambda ts: [round(float(x), 3) for x in ts if lo <= x <= hi]
    return {"server_s": round(now, 3), "bpm": round(bpm, 2) if bpm else None, "beats": near(beats), "downbeats": near(down),
            "drops": sorted(kept, key=lambda k: k["t"]),
            "sung": [[round(float(x), 2), round(float(y), 2)] for x, y in sung if y > max(x, lo) and x < hi] if known else None}
