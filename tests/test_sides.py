"""Runnable check for tapping along, a wedding's two sides and a guest's card of the night, no browser:

    python -m tests.test_sides [LIBRARY]      (default test_library)
"""
import concurrent.futures
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np


def main(library="test_library"):
    library = Path(library).resolve()
    os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{Path(tempfile.mkdtemp()) / 'a.db'}"
    os.environ.update(LIBRARY_DIR=str(library), MC_TTS="none", HUB_TICK_S="0.1")
    os.environ.pop("STORAGE_URL", None)
    from fastapi.testclient import TestClient

    from algo_rhythm import accounts, importer, library as lib_mod, party, report, server

    importer.main([str(library), "--database-url", os.environ["DATABASE_URL"]])
    lib_mod.reset()
    accounts.create("host", "host@example.com", "host-password", active=True)
    c = TestClient(server.create_app())
    c.post("/api/auth/login", json={"username": "host", "password": "host-password"})
    A, B, C = "guest-a-0001", "guest-b-0002", "guest-c-0003"

    # a house party has no sides, and cannot get them; its taps still add up
    d = c.post("/api/parties", json={"level": "medium"}).json()
    home, H = d["code"], {"X-Host-Key": d["host_key"]}
    assert c.get(f"/api/p/{home}/state").json()["cheer"] == {"names": None, "members": None, "taps": [0], "share": None}
    assert c.post(f"/api/p/{home}/sides", json={"names": ["X", "Y"]}, headers=H).status_code == 409
    assert c.post(f"/api/p/{home}/side", json={"guest": A, "side": 0}).status_code == 409

    # a wedding: named sides, which only the host renames
    for bad in (["Ladkewale"], ["Same", "same"], ["", "B"], "AB"):
        assert c.post("/api/parties", json={"sides": bad}).status_code == 400, bad
    d = c.post("/api/parties", json={"level": "medium", "sides": ["Ladkewale", "Ladkiwale"]}).json()
    code, H = d["code"], {"X-Host-Key": d["host_key"]}
    p = f"/api/p/{code}"
    assert c.post(p + "/sides", json={"names": ["Kapoors", "Sharmas"]}).status_code == 403
    assert c.post(p + "/sides", json={"names": ["Kapoors", "Sharmas"]}, headers=H).json()["cheer"]["names"] == ["Kapoors", "Sharmas"]
    for bad in ({"guest": "x", "side": 0}, {"guest": A, "side": 2}, {"guest": A, "side": True}):
        assert c.post(p + "/side", json=bad).status_code == 400, bad
    for g, side in ((A, 0), (B, 1), (C, 1)):
        r = c.post(p + "/side", json={"guest": g, "name": "Priya", "side": side})
    assert r.json()["cheer"]["members"] == [1, 2] and r.json()["cheer"]["share"] == 0.5

    # taps count only while music plays, are capped, and the energy is per person: one guest can outdo two
    party.add_taps(code, {A: 5})
    assert c.get(p + "/state").json()["cheer"]["taps"] == [0, 0]
    c.post(p + "/transport", json={"action": "play"}, headers=H)
    party.add_taps(code, {A: 999, B: 5, C: 5})
    v = c.get(p + "/state").json()["cheer"]
    assert v["taps"] == [party.TAPS_PER_SAVE, 10] and v["share"] == round(24 / 29, 3), v
    with c.websocket_connect(f"/ws/p/{code}?role=guest&g={B}") as ws, c.websocket_connect(f"/ws/p/{code}?role=screen") as screen:
        screen.send_json({"type": "tap", "n": 9})      # not a guest: ignored
        ws.send_json({"type": "tap", "n": "9"})        # not a number: ignored
        ws.send_json({"type": "tap", "n": 10})
        end = time.time() + 5
        while (got := c.get(p + "/state").json()["cheer"]["taps"]) != [24, 20]:
            assert time.time() < end, got
            time.sleep(0.05)
    c.post(p + "/side", json={"guest": C, "name": "Priya", "side": 0})
    assert c.get(p + "/state").json()["cheer"]["taps"] == [29, 15], "a guest who moves takes their taps along"

    # the card: only once the night is over, only about the guest who asks
    assert c.get(p + f"/card?guest={A}").status_code == 409
    assert c.post(p + "/end", json={}, headers=H).status_code == 200
    assert c.post(p + "/side", json={"guest": C, "side": 1}).status_code == 409, "the winner stands"
    built, build = [], report.build
    report.build = lambda *a, **k: built.append(a) or build(*a, **k)
    with concurrent.futures.ThreadPoolExecutor(20) as pool:   # the whole room asks at once: the figures are worked out once
        assert {r.status_code for r in pool.map(lambda i: c.get(p + f"/card?guest=guest-many-{i:04d}"), range(60))} == {200}
    report.build = build
    k = c.get(p + f"/card?guest={A}").json()
    assert len(built) == 1, len(built)
    assert (k["side"], k["taps"], k["names"], k["songs"], k["guests"]) == (0, 24, ["Kapoors", "Sharmas"], 1, 3), k
    assert k["winner"] == 1, k                          # 29 / 2 a head against 15
    stranger = c.get(p + "/card?guest=guest-z-0009").json()
    assert stranger["side"] is None and stranger["taps"] == 0 and "Priya" not in str(stranger)
    assert c.get(p + "/report", headers=H).json()["sides"]["winner"] == 1

    # a saved party whose song was analysed again: the window keeps its times and gets the new beat numbers
    song = {"beats": np.arange(400) * 0.6}
    e = {"window": {"start_beat": 64, "end_beat": 128, "start_s": 30.0, "end_s": 60.0}}
    w = party._window_in(e, song)["window"]
    assert (w["start_beat"], w["end_beat"], w["start_s"]) == (50, 100, 30.0), w
    fits = {"window": {"start_beat": 50, "end_beat": 100, "start_s": 30.0, "end_s": 60.0}}
    assert party._window_in(fits, song) is fits
    print("SIDES PASS")


if __name__ == "__main__":
    main(*sys.argv[1:])
