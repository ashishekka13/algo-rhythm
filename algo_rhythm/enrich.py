"""Ask Gemini how each song FEELS (dance-floor energy, occasion, familiarity, lyric mood) and what it is called
(clean title, film, singers). Text only: song names and tempo go out, no audio. Results are cached in
LIBRARY/enrich/<key>.json and the planner blends the energy with the measured one (dj.finalize). Songs without a
file keep their measured energy. Songs that already have the other details only get the name fields asked for
(about 45 songs per request); a song whose audio is a copy of another is asked about once.

    export GEMINI_API_KEY=...        (or put the key alone in ~/.config/song-matcher/gemini_key, chmod 600)
    .venv/bin/python -m algo_rhythm.enrich LIBRARY [--force] [--model gemini-3.5-flash-lite]
    DATABASE_URL=... .venv/bin/python -m algo_rhythm.enrich         the songs in the database (song_ai), no files
"""
import argparse
import json
import random
import sys
from pathlib import Path

from algo_rhythm import genai
from algo_rhythm.genai import QuotaError

MODEL = genai.model_name()
BATCH = 40  # the free tier allows only ~20 requests a day per model
PROMPT_VERSION = "enrich-v4"  # v4: rows numbered, answers carry the number (match)
NAME_BATCH = 45

PROMPT = """You are an experienced Bollywood DJ. For each song, judge how it feels on a dance floor.
energy (integer 1-4):
 1 = low: soft, sad or romantic listening songs, nobody dances.
 2 = medium: warm groove, light swaying or sing-along.
 3 = high: party song, most people dance (e.g. a popular dance number).
 4 = max: peak-hour banger that lifts the whole room (wedding sangeet or club peak, e.g. London Thumakda, Badtameez Dil, Malhari).
Judge from what you know about the actual song, not the tempo alone; tempo is given only as a hint.
familiarity (1-5): how widely known it is among Indian listeners. occasion: up to 3 short words (wedding, road trip, club, late night...).
lyric_mood: one or two words. confidence (0-1): how sure you are you know this exact song; use under 0.5 if unsure.
{names}For mixing, also give (pick exactly one value from each list):
 style: ballad | sufi | punjabi | dance_pop | club_edm | item_number | folk | qawwali | rock | hiphop | indie_acoustic
 rhythm: straight (4/4 even eighths) | triplet (6/8, 12/8, dadra or swung shuffle) | dhol (bhangra chaal) | garba | free (no steady beat)
 sound: acoustic | orchestral | electronic | mixed
 language: hindi | punjabi | english | mixed | other
 voice: male | female | duet | group
 year: release year (integer, best guess)
 moment: warmup | groove | peak | singalong | slow_dance | closing  (where a DJ would play it in a night)
Songs, numbered (name is "Song - Movie"; file names may be long YouTube titles). Give each answer the song's number as
id, and its name exactly as given:
"""
NAMES = """Also name each song the way fans know it:
 title: the song title only, in normal capitalisation (no film, "From ...", "Official Video", "Lyrical", YouTube id).
 film: the film or album it is from; "" for a non-film single. singers: the main singers (list of names).
If you do not know the song, take the title from the file name and use "" and [].
"""
PROMPT = PROMPT.replace("{names}", NAMES)
NAMES_PROMPT = ("You are an experienced Bollywood DJ. For each song file below give id (its number), name (exactly as "
                "given), title, film and singers.\n" + NAMES + "Songs, numbered (file names; they may be long YouTube titles):\n")

STYLES = ["ballad", "sufi", "punjabi", "dance_pop", "club_edm", "item_number", "folk", "qawwali", "rock", "hiphop",
          "indie_acoustic"]
RHYTHMS = ["straight", "triplet", "dhol", "garba", "free"]
MOMENTS = ["warmup", "groove", "peak", "singalong", "slow_dance", "closing"]
FIELDS = ["style", "rhythm", "sound", "language", "voice", "year", "moment"]  # schema 2 answers; older files lack them
NAME_FIELDS = ["title", "film", "singers"]  # enrich-v3
NAME_PROPS = {"title": {"type": "STRING"}, "film": {"type": "STRING"}, "singers": {"type": "ARRAY", "items": {"type": "STRING"}}}
NAMES_SCHEMA = {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["id", "name"] + NAME_FIELDS,
                                           "properties": {"id": {"type": "INTEGER"}, "name": {"type": "STRING"}, **NAME_PROPS}}}
SCHEMA = {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["id", "name", "energy", "familiarity", "occasion",
          "lyric_mood", "confidence"] + FIELDS + NAME_FIELDS, "properties": {
    **NAME_PROPS, "id": {"type": "INTEGER"}, "name": {"type": "STRING"}, "energy": {"type": "INTEGER"}, "familiarity": {"type": "INTEGER"},
    "occasion": {"type": "ARRAY", "items": {"type": "STRING"}}, "lyric_mood": {"type": "STRING"},
    "confidence": {"type": "NUMBER"},
    "style": {"type": "STRING", "enum": STYLES}, "rhythm": {"type": "STRING", "enum": RHYTHMS},
    "sound": {"type": "STRING", "enum": ["acoustic", "orchestral", "electronic", "mixed"]},
    "language": {"type": "STRING", "enum": ["hindi", "punjabi", "english", "mixed", "other"]},
    "voice": {"type": "STRING", "enum": ["male", "female", "duet", "group"]}, "year": {"type": "INTEGER"},
    "moment": {"type": "STRING", "enum": MOMENTS}}}}


# How well a song fits each vibe (live_plan.VIBES; peak is what Ask the DJ's highest level plays). Kept apart from PROMPT so songs that already have
# the other details are only asked this.
VIBE_VERSION = "vibes-v2"
VIBES = ["chill", "sad", "romantic", "groove", "party", "peak"]
VIBE_PROMPT = """You are an experienced Bollywood DJ. Score how well each song fits each vibe, 0.0 to 1.0. A song can fit several.
Judge the actual recording: its beat, tempo and delivery, not only its lyrics.
 chill: easy, light, feel-good; background listening, nobody dances
 sad: heartbreak, longing, loss, regret; what people play when they are low
 romantic: love song, tender or warm
 groove: mid-energy, head-nodding, light dancing
 party: most people are dancing
 peak: the biggest bangers; the whole room jumps
Rules:
 - 0.6 or more means a DJ would play it when that vibe is picked. Use the whole range.
 - peak 0.6 or more is only for songs saved for the high point of the night; an ordinary dance hit is party.
 - A slow song of longing or heartbreak is sad (0.6 or more) even when it is also romantic or calm.
 - A happy or playful soft song is chill, NOT party.
 - A love song with a strong dance beat is groove or party first, romantic second.
 - A sad lyric over a dance beat is not sad.
 - If you do not know this exact song, set confidence below 0.5. Do not guess.
energy (integer 0-100): how much the recording moves a room, absolute, not relative to this list: 0-25 nobody dances,
 25-50 swaying or light dancing, 50-75 most people dance, 75-100 peak hour.
confidence (0-1): how sure you are you know this exact song.
Each song has its file name, then what we know of it, then what we measured from the audio (energy and danceability are
0-1 and rough: trust your knowledge of the song over them). Give each answer the song's number as id, and its file name
exactly as given in name:
"""
VIBE_SCHEMA = {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["id", "name", "energy", "confidence"] + VIBES, "properties": {
    "id": {"type": "INTEGER"}, "name": {"type": "STRING"}, "energy": {"type": "INTEGER"}, "confidence": {"type": "NUMBER"},
    **{v: {"type": "NUMBER"} for v in VIBES}}}}


def ask(model, rows):
    return genai.generate("enrich", PROMPT_VERSION,
                          [{"text": PROMPT + "\n".join(f"{k}. {r['name']} ({r['bpm']:.0f} BPM)" for k, r in enumerate(rows, 1))}], SCHEMA,
                          timeout=300, model=model)


def ask_names(model, rows):
    return genai.generate("enrich-names", PROMPT_VERSION, [{"text": NAMES_PROMPT + "\n".join(f"{k}. {r['name']}" for k, r in enumerate(rows, 1))}],
                          NAMES_SCHEMA, timeout=300, model=model)


def vibe_row(k, r):
    old, tag = r["old"], r["tag"]
    known = " - ".join(x for x in (old.get("title"), old.get("film")) if x)
    singers = ", ".join(old.get("singers") or [])
    dance = (tag.get("vibe") or {}).get("danceability")
    return (f"{k}. {r['name']} | {known}{f' by {singers}' if singers else ''} | {tag['tempo']['bpm']:.0f} BPM, "
            f"energy {tag['energy']['score']:.2f}" + (f", danceability {dance:.2f}" if dance is not None else ""))


def ask_vibes(model, rows):
    return genai.generate("enrich-vibes", VIBE_VERSION, [{"text": VIBE_PROMPT + "\n".join(vibe_row(k, r) for k, r in enumerate(rows, 1))}],
                          VIBE_SCHEMA, timeout=300, model=model)


def clean_vibes(a):
    unit = lambda x: round(min(1.0, max(0.0, float(x))), 2)
    return {"vibes": {v: unit(a[v]) for v in VIBES}, "vibe_energy": unit(a["energy"] / 100), "vibe_confidence": unit(a["confidence"])}



def vibe_fixes():
    """Scores set by ear (vibe_fixes.json: file name without folder and extension -> scores); they win over Gemini's."""
    return json.loads((Path(__file__).parent / "vibe_fixes.json").read_text())


def run_vibes(model=MODEL, force=False, save=True):
    """Database mode: the vibe scores of every active song that has details but no scores yet, added to its answer
    (song_ai). save=False: only ask. Returns ({file: scores}, asked)."""
    from sqlalchemy import select
    from algo_rhythm import db, repository
    with repository.session() as s:
        rows = [{"id": song.id, "file": song.file, "name": Path(song.file).stem, "tag": tag, "old": ai.answer}
                for song, tag, ai in s.execute(select(db.Song, db.SongAnalysis.tag, db.SongAI).join(db.SongAnalysis)
                                               .join(db.SongAI, db.SongAI.song_id == db.Song.id).where(db.Song.status == "active"))]
    fixes = vibe_fixes()
    fixed = [r for r in rows if r["name"] in fixes]
    found = {r["file"]: fixes[r["name"]] for r in fixed}
    if save:
        with repository.session() as s:
            for r in fixed:
                ai = s.get(db.SongAI, r["id"])
                ai.answer = {**ai.answer, **fixes[r["name"]]}
            s.commit()
    todo = [r for r in rows if r["name"] not in fixes and (force or "vibes" not in r["old"])]
    for i in range(0, len(todo), BATCH):
        part = todo[i:i + BATCH]
        try:
            answers = match(part, ask_vibes(model, part))
        except QuotaError as e:
            print(str(e), file=sys.stderr)
            break
        except Exception as e:  # keep what is already saved; a rerun continues
            print(f"vibes {i}-{i + len(part)} failed: {type(e).__name__}: {e}", file=sys.stderr)
            continue
        got = {r["id"]: (r["file"], clean_vibes(answers[r["name"].strip().lower()])) for r in part if r["name"].strip().lower() in answers}
        found.update(got.values())
        if save:
            with repository.session() as s:
                for sid, (_, v) in got.items():
                    ai = s.get(db.SongAI, sid)
                    ai.answer = {**ai.answer, **v}
                s.commit()
    return found, len(todo) + len(fixed)


def clean_names(a):
    return {"title": str(a["title"]).strip()[:80], "film": str(a["film"]).strip()[:80],
            "singers": [str(x).strip()[:40] for x in a["singers"] if str(x).strip()][:4]}


def clean(a):
    return {"energy": min(4, max(1, int(a["energy"]))), "familiarity": min(5, max(1, int(a["familiarity"]))),
            "occasion": [str(o)[:30] for o in a["occasion"]][:3], "lyric_mood": str(a["lyric_mood"])[:30],
            "confidence": min(1.0, max(0.0, float(a["confidence"]))),
            **{k: a[k] for k in FIELDS if k in a}, **clean_names(a)}


def match(rows, raw):
    """Answers keyed by the lowercased name we sent, found by the number each answer carries (the prompt numbers the
    rows: the model may reword a long file name and reorder its reply, so neither the name nor the position is a
    safe key). Dropped: an answer whose number is missing, out of range or given twice, and one whose name is
    exactly another row's name (it was given the wrong number). A dropped song is asked about again next run."""
    names = [r["name"].strip().lower() for r in rows]
    by_id = {}
    for a in raw:
        k = a.get("id")
        if not isinstance(k, int) or isinstance(k, bool) or not 1 <= k <= len(rows):
            continue
        by_id.setdefault(k, []).append(a)
    answers = {}
    for k, found in by_id.items():
        if len(found) != 1:
            continue
        said = str(found[0].get("name", "")).strip().lower()
        if said != names[k - 1] and said in names:
            continue
        answers[names[k - 1]] = found[0]
    return answers


def merged(old, a, names_only, model):
    """One answer on top of what a song already has (save(), without the file)."""
    if names_only:
        return {**old, **clean_names(a)}
    new = {**clean(a), "model": model}
    if old.get("source") == "tracklist":  # the DJ list's phase wins
        new.update(energy=old["energy"], confidence=old["confidence"], source="tracklist")
    return new


# How long the room wants a song to go on (live_plan.play_s). Kept apart from the other prompts for the same reason as vibes.
PULL_VERSION = "pull-v1"
PULL_PROMPT = """You are an experienced Bollywood DJ playing for Indian guests aged 20 to 45. For each song judge how long the room wants it to
keep playing once it starts.
pull (integer 0-100), absolute, not relative to this list:
 90-100 = anthem: the room sings or dances to the verses as well as the hook, and groans when it is cut short
 70-89 = big hit: everybody knows the hook and most know the verses
 50-69 = known for its hook only: after one verse and the hook the room is ready for the next song
 25-49 = pleasant, few know it well
 0-24 = hardly anybody knows it
Being famous is not enough: a famous song carried by one hook line is 50-69. Use the whole range; tie as few songs as you can.
confidence (0-1): how sure you are you know this exact song; under 0.5 if unsure. Do not guess.
Songs, numbered. Give each answer the song's number as id, and its name exactly as given:
"""
PULL_SCHEMA = {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["id", "name", "pull", "confidence"], "properties": {
    "id": {"type": "INTEGER"}, "name": {"type": "STRING"}, "pull": {"type": "INTEGER"}, "confidence": {"type": "NUMBER"}}}}


def ask_pull(model, rows):
    return genai.generate("enrich-pull", PULL_VERSION, [{"text": PULL_PROMPT + "\n".join(f"{k}. {r['name']}" for k, r in enumerate(rows, 1))}],
                          PULL_SCHEMA, timeout=300, model=model)


def clean_pull(answers):
    """One score from several answers about a song: their mean, the surer ones counting more."""
    unit = lambda x: min(1.0, max(0.0, float(x)))
    conf = [unit(a["confidence"]) for a in answers]
    pull = sum(c * unit(a["pull"] / 100) for c, a in zip(conf, answers)) / (sum(conf) or 1.0)
    return {"pull": round(pull, 2), "pull_confidence": round(sum(conf) / len(conf), 2)}


def run_pull(model=MODEL):
    """Database mode: the pull of every active song that has details but no pull yet, added to its answer (song_ai).
    Each song is asked about twice, in two orders: a score leans on the songs around it. Returns (saved, asked)."""
    from sqlalchemy import select
    from algo_rhythm import db, repository
    with repository.session() as s:
        todo = [{"id": song.id, "name": Path(song.file).stem} for song, ai in s.execute(
            select(db.Song, db.SongAI).join(db.SongAI, db.SongAI.song_id == db.Song.id).where(db.Song.status == "active"))
            if "pull" not in ai.answer]
    said = {}
    for turn in (1, 2):
        rows = random.Random(turn).sample(todo, len(todo))
        for i in range(0, len(rows), BATCH):
            part = rows[i:i + BATCH]
            try:
                answers = match(part, ask_pull(model, part))
            except Exception as e:  # the other turn may still answer; a rerun asks about the songs left out
                print(f"pull {turn}, {i}-{i + len(part)} failed: {type(e).__name__}: {e}", file=sys.stderr)
                continue
            for r in part:
                if r["name"].strip().lower() in answers:
                    said.setdefault(r["id"], []).append(answers[r["name"].strip().lower()])
    with repository.session() as s:
        for sid, found in said.items():
            ai = s.get(db.SongAI, sid)
            ai.answer = {**ai.answer, **clean_pull(found)}
        s.commit()
    return len(said), len(todo)


def run_db(model=MODEL, force=False):
    """Database mode: ask about every active song without an answer (song_ai) and store the answers there, with each
    song's display name. Returns (saved, asked)."""
    from sqlalchemy import select
    from algo_rhythm import db, dj, repository
    with repository.session() as s:
        rows = s.execute(select(db.Song.id, db.Song.file, db.SongAnalysis.tag).join(db.SongAnalysis)
                         .where(db.Song.status == "active")).all()
        ai = {a.song_id: a.answer for a in s.scalars(select(db.SongAI))}
    todo, names = [], []
    for sid, file, tag in rows:
        old = ai.get(sid) or {}
        row = {"id": sid, "name": Path(file).stem, "bpm": tag["tempo"]["bpm"], "tag": tag, "old": old}
        if force or "rhythm" not in old:
            todo.append(row)
        elif "title" not in old:
            names.append(row)
    if not todo and not names:
        print("nothing to do: every song already has an answer")
        return 0, 0
    genai.auth_headers()
    done = 0
    jobs = [(todo[i:i + BATCH], ask) for i in range(0, len(todo), BATCH)]
    jobs += [(names[i:i + NAME_BATCH], ask_names) for i in range(0, len(names), NAME_BATCH)]
    for n, (part, fn) in enumerate(jobs, 1):
        try:
            answers = match(part, fn(model, part))
        except QuotaError as e:
            print(str(e), file=sys.stderr)
            break
        except Exception as e:  # keep what is already saved; rerun continues
            print(f"batch {n} failed: {type(e).__name__}: {e}", file=sys.stderr)
            continue
        with repository.session() as s:
            for r in part:
                a = answers.get(r["name"].strip().lower())
                if a is None:
                    print(f"no answer for {r['name']}", file=sys.stderr)
                    continue
                new = merged(r["old"], a, fn is ask_names, model)
                s.merge(db.SongAI(song_id=r["id"], model=model, prompt_version=PROMPT_VERSION, answer=new))
                song = s.get(db.Song, r["id"])
                song.name = dj.display_name(r["tag"], new)
                done += 1
                print(f"{r['name']}  ->  {song.name}")
            s.commit()
    return done, len(todo) + len(names)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("library", type=Path, nargs="?", help="a library folder; without one, the database (DATABASE_URL)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--model", default=MODEL)
    args = ap.parse_args(argv)
    if args.library is None:
        done, total = run_db(args.model, args.force)
        print(f"\n{done}/{total} saved to the database")
        return 0 if done == total else 1
    lib, out = args.library.resolve(), args.library.resolve() / "enrich"
    out.mkdir(exist_ok=True)
    todo, names, copies = [], [], {}  # copies: sha256 -> keys of every tag with that audio
    for f in sorted((lib / "tags").glob("*.json")):
        if f.name.startswith("_"):
            continue
        t = json.loads(f.read_text())
        first = t["sha256"] not in copies
        copies.setdefault(t["sha256"], []).append(f.stem)
        if not first:
            continue
        row = {"key": f.stem, "name": Path(t["file"]).stem, "bpm": t["tempo"]["bpm"], "sha": t["sha256"]}
        old = json.loads((out / f.name).read_text()) if (out / f.name).exists() else {}
        if args.force or "rhythm" not in old:
            todo.append(row)
        elif "title" not in old:
            names.append(row)
    if not todo and not names:
        print("nothing to do: every song already has an answer")
        return 0
    try:
        genai.auth_headers()
    except genai.GenAIError as e:
        sys.exit(str(e))
    done = 0
    jobs = [(todo[i:i + BATCH], ask) for i in range(0, len(todo), BATCH)]
    jobs += [(names[i:i + NAME_BATCH], ask_names) for i in range(0, len(names), NAME_BATCH)]
    for n, (rows, fn) in enumerate(jobs, 1):
        try:
            answers = match(rows, fn(args.model, rows))
        except QuotaError as e:
            print(str(e), file=sys.stderr)
            break
        except Exception as e:  # keep what is already saved; rerun continues
            print(f"batch {n} failed: {type(e).__name__}: {e}", file=sys.stderr)
            continue
        for r in rows:
            a = answers.get(r["name"].strip().lower())
            if a is None:
                print(f"no answer for {r['name']}", file=sys.stderr)
                continue
            for key in copies[r["sha"]]:
                save(out / f"{key}.json", a, fn is ask_names, args.model)
            done += 1
            print(f"{r['name']}  ->  {a['title']} | {a['film']} | {', '.join(a['singers'])}")
    total = len(todo) + len(names)
    print(f"\n{done}/{total} saved to {out}")
    return 0 if done == total else 1


def save(path, a, names_only, model):
    """Write one answer, keeping what the file already has: name fields are added; a full answer replaces the
    rest, except that the DJ tracklist's energy wins."""
    old = json.loads(path.read_text()) if path.exists() else {}
    path.write_text(json.dumps(merged(old, a, names_only, model), indent=1))


if __name__ == "__main__":
    sys.exit(main())
