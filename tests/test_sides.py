"""Runnable check for tapping along, a wedding's two sides and a guest's card of the night, no browser:

    python -m tests.test_sides [LIBRARY]      (default test_library)
"""
import os
import sys
import tempfile
import time
from pathlib import Path


def main(library="test_library"):
    library = Path(library).resolve()
    os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{Path(tempfile.mkdtemp()) / 'a.db'}"
    os.environ.update(LIBRARY_DIR=str(library), MC_TTS="none", HUB_TICK_S="0.1")
    os.environ.pop("STORAGE_URL", None)
    from fastapi.testclient import TestClient

    from algo_rhythm import accounts, importer, library as lib_mod, party, server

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
    assert v["taps"] == [party.TAPS_PER_S, 10] and v["share"] == round(12 / 17, 3), v
    with c.websocket_connect(f"/ws/p/{code}?role=guest&g={B}") as ws, c.websocket_connect(f"/ws/p/{code}?role=screen") as screen:
        screen.send_json({"type": "tap", "n": 9})      # not a guest: ignored
        ws.send_json({"type": "tap", "n": "9"})        # not a number: ignored
        ws.send_json({"type": "tap", "n": 7})
        end = time.time() + 5
        while (got := c.get(p + "/state").json()["cheer"]["taps"]) != [12, 17]:
            assert time.time() < end, got
            time.sleep(0.05)
    c.post(p + "/side", json={"guest": C, "name": "Priya", "side": 0})
    assert c.get(p + "/state").json()["cheer"]["taps"] == [17, 12], "a guest who moves takes their taps along"

    # the card: only once the night is over, only about the guest who asks
    assert c.get(p + f"/card?guest={A}").status_code == 409
    assert c.post(p + "/end", json={}, headers=H).status_code == 200
    k = c.get(p + f"/card?guest={A}").json()
    assert (k["side"], k["taps"], k["names"], k["songs"], k["guests"]) == (0, 12, ["Kapoors", "Sharmas"], 1, 3), k
    assert k["winner"] == 1, k                          # 17 / 2 a head against 12
    stranger = c.get(p + "/card?guest=guest-z-0009").json()
    assert stranger["side"] is None and stranger["taps"] == 0 and "Priya" not in str(stranger)
    assert c.get(p + "/report", headers=H).json()["sides"]["winner"] == 1
    print("SIDES PASS")


if __name__ == "__main__":
    main(*sys.argv[1:])
