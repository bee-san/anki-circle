"""Between Anki and the WoW addon.

WoW's addons can't reach anything outside the game, so the two sides swap
files. Anki writes the queue to the addon's Cards.lua, which WoW reads when
the addon loads (logging in, or /reload). WoW writes the answers to the
addon's SavedVariables when you log out or /reload, and Anki gives them to its
own scheduler. Nothing here imports aqt, so tests can run it on a scratch
collection.
"""
import json
import os
import re
import sqlite3
import time
from collections import namedtuple
from pathlib import Path

from anki.errors import NotFoundError
from anki.scheduler_pb2 import CardAnswer

from . import text

NOTE_TYPE = "kiku_typed"
CARD_TYPE = "Typed reading"
SOUND_TYPES = (".ogg", ".mp3")  # what WoW can play
KINDS = {0: "new", 1: "learning", 2: "review"}  # QueuedCard.queue
RATINGS = {1: CardAnswer.AGAIN, 2: CardAnswer.HARD, 3: CardAnswer.GOOD, 4: CardAnswer.EASY}

# One answer as the addon saves it: "card:ease:answered at (ms):time taken (ms):
# the card's newest review id when it was exported".
Answer = namedtuple("Answer", "card ease at taken last")
_ANSWER = re.compile(r'"(\d+):([1-4]):(\d+):(\d+):(\d+)"')


def tidepool_decks(database):
    """The decks Tidepool's block page uses (Settings → default decks)."""
    uri = Path(database).resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    try:
        row = connection.execute("SELECT value FROM settings WHERE key = 'default_decks'").fetchone()
    finally:
        connection.close()
    return json.loads(row[0]) if row else []


def _queue(col, deck_ids):
    """What Anki's reviewer would show next in each deck, in its order.

    Anki builds the queue for the current deck only, so each deck is selected
    in turn and the current deck put back. Selecting is an undoable step, so
    those steps are merged into the last one: Undo in Anki still undoes what
    you last did there.
    """
    if not deck_ids:
        return []
    target = col.undo_status().last_step
    current = col.decks.get_current_id()
    queued = []
    try:
        for deck_id in deck_ids:
            col.decks.select(deck_id)
            target = target or col.undo_status().last_step
            counts = col.sched.get_queued_cards(fetch_limit=1)
            total = counts.new_count + counts.learning_count + counts.review_count
            if total:
                queued.extend(col.sched.get_queued_cards(fetch_limit=total).cards)
    finally:
        col.decks.select(current)
        col.merge_undo_entries(target)
    return queued


def _again_seconds(states):
    """How long until Again brings the card back, when it's a learning step."""
    state = states.again
    if state.WhichOneof("kind") == "filtered":
        rescheduling = state.filtered
        if rescheduling.WhichOneof("kind") != "rescheduling":
            return None
        state = rescheduling.rescheduling.original_state
    else:
        state = state.normal
    kind = state.WhichOneof("kind")
    if kind == "learning":
        return state.learning.scheduled_secs
    if kind == "relearning":
        return state.relearning.learning.scheduled_secs
    return None


def _newest_review(col, card_id):
    return col.db.scalar("SELECT coalesce(max(id), 0) FROM revlog WHERE cid = ?", card_id)


def _shown(field):
    # "|" starts an escape sequence in WoW's text.
    return field.replace("|", "||")


def _card(col, queued, media, untyped):
    card = col.get_card(queued.card.id)
    note = card.note()
    if note.note_type()["name"] != NOTE_TYPE or card.template()["name"] != CARD_TYPE:
        return None, None

    def field(name):
        return note[name] if name in note else ""

    definition = text.text_from_html(field("MainDefinition")) or text.text_from_html(field("Glossary"))
    sentence = text.marked_text(field("Sentence")) or text.marked_text(field("SentenceFurigana"))
    audio = next(
        (
            name
            for name in text.sound_files(field("ExpressionAudio"))
            if name.lower().endswith(SOUND_TYPES)
            and os.path.basename(name) == name
            and (media / name).is_file()
        ),
        None,
    )
    return {
        "id": str(card.id),
        "last": str(_newest_review(col, card.id)),
        "kind": KINDS.get(queued.queue, "review"),
        "expression": _shown(text.text_from_html(field("Expression"))),
        "hint": _shown(text.text_from_html(field("Hint"))),
        "reading": _shown(text.kana_of_furigana(text.text_from_html(field("ExpressionReading")))),
        "accepted": text.accepted_readings(field("ExpressionReading"), field("AcceptedReadings")),
        "definition": _shown(definition),
        "sentence": _shown(text.base_of_furigana(sentence)),
        "translation": _shown(text.text_from_html(field("SentenceTranslation"))),
        "pitch": _shown(text.text_from_html(field("PitchPosition"))),
        "frequency": _shown(text.text_from_html(field("Frequency"))),
        "audio": audio,
        "again": _again_seconds(queued.states),
        "untyped": col.decks.name(card.odid or card.did) in untyped or None,
    }, audio


def _deck_problem(missing, chosen):
    if not chosen:
        return "No decks are picked in Tidepool. Pick them in Tidepool’s settings."
    if not missing:
        return None
    if len(missing) == 1:
        return f"{missing[0]} isn’t in Anki. Pick its new name in Tidepool’s settings."
    names = ", ".join(missing[:-1]) + " and " + missing[-1]
    return f"{names} aren’t in Anki. Pick their new names in Tidepool’s settings."


def export(col, deck_names, addon_folder, ack, problem=None, untyped=()):
    """Writes the queue of deck_names to Cards.lua in the WoW addon, with the
    sound files it plays. ack is the newest answer already given to Anki,
    which the addon then forgets. A card whose deck is in untyped is turned
    over and graded by hand, not typed. Returns the number of cards written."""
    addon_folder = Path(addon_folder)
    audio_folder = addon_folder / "Audio"
    media = Path(col.media.dir())
    deck_ids, missing = [], []
    for name in deck_names:
        deck_id = col.decks.id_for_name(name)
        if deck_id is None:
            missing.append(name)
        elif deck_id not in deck_ids:
            deck_ids.append(deck_id)
    problem = problem or _deck_problem(missing, deck_names)

    cards, sounds = [], set()
    for queued in _queue(col, deck_ids):
        card, audio = _card(col, queued, media, untyped)
        if card:
            cards.append(card)
        if audio:
            sounds.add(audio)

    audio_folder.mkdir(exist_ok=True)
    for name in sounds:
        target = audio_folder / name
        if not target.exists():
            target.write_bytes((media / name).read_bytes())
    for old in audio_folder.iterdir():
        if old.name not in sounds:
            old.unlink()

    data = {
        "made": int(time.time()),
        "ack": str(ack),
        "dayEnds": col.sched.day_cutoff,
        "problem": problem,
        "cards": cards,
    }
    body = "-- Written by the Anki Circle add-on in Anki. Changes are lost.\nAnkiCircleData = " + text.to_lua(data) + "\n"
    written = addon_folder / "Cards.lua"
    temporary = written.with_suffix(".tmp")
    temporary.write_text(body, encoding="utf-8", newline="\n")
    os.replace(temporary, written)
    return len(cards)


def read_answers(saved_variables):
    """The answers in the addon's SavedVariables file, oldest first."""
    found = _ANSWER.findall(Path(saved_variables).read_text(encoding="utf-8", errors="replace"))
    answers = [Answer(int(c), int(e), int(a), int(t), int(l)) for c, e, a, t, l in found]
    return sorted(answers, key=lambda answer: answer.at)


def apply(col, answers, applied_through, ours):
    """Gives Anki's scheduler each answer newer than applied_through.

    An answer is skipped when the card was reviewed somewhere else after it
    went to WoW (in Anki, on a phone, at Tidepool's block page), so no card
    is answered twice. ours maps a card to the newest review this add-on
    made for it, and is updated. Returns the new applied_through, the last
    OpChanges (or None) and how many answers were applied and skipped."""
    now = int(time.time() * 1000)
    changes, applied, skipped = None, 0, 0
    for answer in answers:
        if answer.at <= applied_through:
            continue
        applied_through = answer.at
        try:
            card = col.get_card(answer.card)
        except NotFoundError:
            skipped += 1
            continue
        newest = _newest_review(col, card.id)
        if newest not in (answer.last, ours.get(str(card.id))):
            skipped += 1
            continue
        card.timer_started = time.time()
        states = col.sched.get_scheduling_states(card.id)
        built = col.sched.build_answer(card=card, states=states, rating=RATINGS[answer.ease])
        built.answered_at_millis = min(answer.at, now)
        built.milliseconds_taken = min(answer.taken, card.time_limit())
        changes = col.sched.answer_card(built)
        ours[str(card.id)] = _newest_review(col, card.id)
        applied += 1
    return applied_through, changes, applied, skipped


def saved_variables(wow_folder):
    """Every account's SavedVariables file for the addon."""
    return sorted(Path(wow_folder).glob("WTF/Account/*/SavedVariables/AnkiCircle.lua"))
