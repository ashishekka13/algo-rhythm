"""Runnable check for the beats, moments and sung stretches the visuals follow (algo_rhythm.pulse), against real joins:

    python -m tests.test_pulse [LIBRARY]      (default test_library)
"""
import json
import sys
from pathlib import Path

import numpy as np

from algo_rhythm import dj, joins, live_plan, pulse, recipe, transition
from tests.test_recipe import pair


def main(library="test_library"):
    library = Path(library).resolve()
    songs, _ = dj.load_library(library)
    planner = live_plan.Planner(songs, 80)
    blends = 0
    for a_name, b_name, kind in (("Synth 03", "Synth 06", "blend"), ("Synth 15", "Synth 12", "blend"), ("Synth 05", "Synth 14", "echo")):
        a, j, eb = pair(library, songs, planner, a_name, b_name, kind)
        start = recipe.start_item(a)
        J = recipe.next_join_at(start, 0, len(j.before))
        item = json.loads(json.dumps(recipe.join_item(a, j, J)))
        i = next(k for k, s in enumerate(songs) if a_name in s["file"])
        timeline = [{"item": start, "entry": {"song": i}}, {"item": item, "entry": {"song": eb["song"]}}]
        end = J + item["overlap_s"]

        got = pulse.window(timeline, songs, J - 2)
        json.dumps(got)                                                       # plain numbers only
        assert got["beats"] == sorted(got["beats"]) and np.diff(got["beats"]).min() > 0.2, f"{kind}: a doubled beat"
        assert set(got["downbeats"]) <= set(got["beats"])
        assert min(abs(b - J) for b in got["beats"]) < 0.03, f"{kind}: no beat where the join starts"
        every = sorted({b for t in np.arange(0, end + 20, 5) for b in pulse.window(timeline, songs, float(t))["beats"]})
        gaps = np.diff([b for b in every if J - 5 < b < end + 5])
        most = 1.6 if item["join"]["type"] == "blend" else 2.1                # an echo-out hands over off the old song's beat
        assert gaps.max() < most * np.median(gaps), f"{kind}: a missing beat, gap {gaps.max():.2f} s"
        assert any(d["kind"] == "drop" and abs(d["t"] - end) < 0.01 for d in pulse.window(timeline, songs, end - 6)["drops"])
        assert pulse.window(timeline, songs, end + 3)["bpm"] == round(60 / np.diff(songs[eb["song"]]["beats"]).mean(), 2)
        if item["join"]["type"] == "blend":                                                   # the very slots the mixer stretches to
            inside = [b for b in every if J - 1e-2 <= b < end - 1e-2]
            print(f"{a_name} to {b_name}: {len(inside)} beats in a {item['overlap_s']:.2f} s blend, mixer says {j.info['overlap_beats']}")
            assert len(inside) == j.info["overlap_beats"]
            blends += 1
    assert blends, "no pair blended: the tempo ramp went unchecked"
    slots, *_ = transition.overlap_slots(np.arange(33) * 0.5, np.arange(33) * 0.48)
    assert np.abs(pulse.overlap_beats(0, slots[-1], 0.5, 0.48) - slots[:-1]).max() < 1e-6, "not the mixer's tempo ramp"
    s = {**songs[0], "segs": [[10.0, 14.0], [30.0, 31.0]]}
    one = [{"item": {"start_s": 0.0, "overlap_s": 0.0, "join": None, "body": {"at": 0.0, "end": 60.0, "src": [[0.0, 5.0]]}}, "entry": {"song": 0}}]
    assert pulse.window(one, [s], 4.0)["sung"] == [[5.0, 9.0]]                # song time 10 plays at music time 5
    assert pulse.window(one, [{**s, "segs": None}], 4.0)["sung"] is None
    assert pulse.window([], songs, 4.0)["beats"] == []
    print("PULSE PASS")


if __name__ == "__main__":
    main(*sys.argv[1:])
