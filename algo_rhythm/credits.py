"""Presentation metadata only. Never put guest text in a planner entry or player item."""
import uuid


def queue(sess, state, file, *, host=False, by="", memory=""):
    song = sess.by_file.get(file)
    duplicate = song in sess.requests
    sess.request(file)
    if duplicate or song not in sess.requests:
        if memory:
            raise ValueError("Already requested or about to play. Choose another song for your memory.")
        return
    credit = {"pick": "host" if host else "guest", "name": sess.songs[song]["name"]}
    if not host:
        if by:
            credit["by"] = by
        if memory and state.get("status") != "ended":
            credit.update(id=uuid.uuid4().hex, text=memory, approved=False)
    state.setdefault("credits", {})[file] = credit


def bind(sess, state):
    """Move a pending credit to the newly locked play, including an early swap."""
    play = sess.timeline[-1]
    play.pop("credit", None)
    entry = play["entry"]
    if entry.get("request"):
        file = sess.songs[entry["song"]]["file"]
        play["credit"] = state.get("credits", {}).pop(file, {})


def clear(sess, state):
    state.pop("credits", None)
    state["requesters"] = {}
    for play in sess.timeline:
        play.pop("credit", None)


def memories(sess, state, index):
    for play in sess.timeline[index or 0:]:
        credit = play.get("credit")
        if credit and credit.get("text"):
            yield credit
    for credit in state.get("credits", {}).values():
        if credit.get("text"):
            yield credit


def review(sess, state, key, approved):
    if not isinstance(approved, bool):
        raise ValueError("Choose approve or hide")
    for credit in memories(sess, state, sess._now_index(sess.playhead())):
        if credit["id"] == key:
            credit["approved"] = approved
            return
    raise ValueError("Memory no longer available")


def decorate(sess, state, view, ph):
    """Mirror Session.view's playhead cut. Only the current approved note is public."""
    index = sess._now_index(ph)

    def apply(item, credit, current=False):
        if not item.get("request"):
            item["pick"] = "dj"
            return
        item["pick"] = credit.get("pick", "guest")
        by = credit.get("by") if credit else state.get("requesters", {}).get(item["name"])
        if by:
            item["by"] = by
        if current and credit.get("approved") and state.get("status") != "ended":
            item["memory"] = credit["text"]

    if index is not None:
        view["now"]["track_number"] = index + 1
        apply(view["now"], sess.timeline[index].get("credit", {}), True)
    future = sess.timeline[index + 1:] if index is not None else sess.timeline
    upcoming = [p.get("credit", {}) for p in future if p["start_s"] > ph]
    pending = state.get("credits", {})
    upcoming.extend(pending.get(sess.songs[e["song"]]["file"], {}) for e in sess.queue)
    for item, credit in zip(view["next"], upcoming):
        apply(item, credit)
    return index
