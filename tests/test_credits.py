"""Exercise request attribution and host moderation without an audio library."""
import unittest

from algo_rhythm import credits


class Session:
    songs = [{"name": "Same title", "file": "a"}, {"name": "Same title", "file": "b"}]
    by_file = {"a": 0, "b": 1}

    def __init__(self):
        self.requests, self.timeline, self.queue = [], [], []

    def request(self, file):
        if self.by_file[file] not in self.requests:
            self.requests.append(self.by_file[file])

    def playhead(self):
        return 0

    def _now_index(self, ph):
        return max((i for i, p in enumerate(self.timeline) if p["start_s"] <= ph), default=None)


class CreditsTest(unittest.TestCase):
    def setUp(self):
        self.session = Session()
        self.state = {"status": "playing"}
        self.item = {"name": "Same title", "request": True}

    def test_duplicate_swap_hide_and_repeat(self):
        sess, state = self.session, self.state
        credits.queue(sess, state, "a", by="Priya", memory="Our train ride")
        credits.queue(sess, state, "a", by="Other")
        with self.assertRaises(ValueError):
            credits.queue(sess, state, "a", by="Other", memory="Overwrite")
        note = next(credits.memories(sess, state, None))
        self.assertEqual(note["by"], "Priya")
        self.assertFalse(note["approved"])
        sess.queue = [{"song": 0}]
        v = {"now": None, "next": [self.item.copy()]}
        credits.decorate(sess, state, v, 0)
        self.assertEqual(v["next"][0]["by"], "Priya")
        self.assertNotIn("memory", v["next"][0])
        with self.assertRaises(ValueError):
            credits.review(sess, state, note["id"], "true")
        credits.review(sess, state, note["id"], True)
        sess.queue.clear()
        sess.timeline.append({"start_s": 10, "entry": {"song": 0, "request": True}, "credit": {"by": "Old"}})
        credits.bind(sess, state)
        credits.decorate(sess, state, v, 0)
        self.assertNotIn("memory", v["next"][0])
        self.assertNotIn("credit", sess.timeline[0]["entry"])
        v = {"now": self.item.copy(), "next": []}
        credits.decorate(sess, state, v, 11)
        self.assertEqual(v["now"]["memory"], "Our train ride")
        credits.review(sess, state, note["id"], False)
        v = {"now": self.item.copy(), "next": []}
        credits.decorate(sess, state, v, 11)
        self.assertNotIn("memory", v["now"])
        sess.timeline.append({"start_s": 20, "entry": {"song": 0, "request": False}})
        v = {"now": dict(self.item, request=False), "next": []}
        credits.decorate(sess, state, v, 21)
        self.assertEqual(v["now"]["pick"], "dj")
        self.assertNotIn("by", v["now"])
        self.assertEqual(list(credits.memories(sess, state, 1)), [])
        credits.clear(sess, state)
        self.assertNotIn("credit", sess.timeline[0])

    def test_host_and_guest_with_same_song_title(self):
        sess, state = self.session, self.state
        credits.queue(sess, state, "a", host=True, by="Fake", memory="Discard")
        credits.queue(sess, state, "b")
        sess.queue = [{"song": 0}, {"song": 1}]
        v = {"now": None, "next": [self.item.copy(), self.item.copy()]}
        credits.decorate(sess, state, v, 0)
        self.assertEqual([item["pick"] for item in v["next"]], ["host", "guest"])
        self.assertFalse(any("by" in item for item in v["next"]))
        self.assertFalse(list(credits.memories(sess, state, None)))


if __name__ == "__main__":
    unittest.main()
