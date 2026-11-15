"""Anki Circle, the Anki add-on.

Keeps the WoW addon's Cards.lua up to date with Tidepool's decks, and gives
Anki the answers WoW saves. Every few seconds it looks at WoW's
SavedVariables and at the collection; see bridge.py for the files. The decks
the Typed add-on shows untyped are untyped in WoW too.
"""
import json
import os
from pathlib import Path

from aqt import gui_hooks, mw
from aqt.operations import CollectionOp
from aqt.qt import QTimer
from aqt.utils import tooltip

from anki.collection import OpChanges

from . import bridge

POLL_MS = 3000
STATE = Path(__file__).parent / "user_files" / "state.json"


def _tidepool_database():
    return Path(os.environ.get("LOCALAPPDATA", "")) / "Tidepool" / "tidepool.db"


def _untyped_decks():
    """The decks the Typed add-on shows without the type box. None without that add-on."""
    config = mw.addonManager.getConfig("typed") or {}
    return tuple(config.get("untyped_decks", ()))


class Circle:
    def __init__(self):
        self.timer = None
        self.busy = False
        self.exported = None  # what the last Cards.lua was made from
        self.seen = {}  # SavedVariables file → modified time last read
        self.state = {"applied": {}, "ours": {}}
        if STATE.exists():
            self.state.update(json.loads(STATE.read_text(encoding="utf-8")))

    def start(self):
        self.stop()
        self.exported = None
        self.timer = QTimer(mw)
        self.timer.timeout.connect(self.tick)
        self.timer.start(POLL_MS)
        self.tick()

    def stop(self):
        if self.timer:
            self.timer.stop()
            self.timer = None

    def save_state(self):
        STATE.parent.mkdir(exist_ok=True)
        STATE.write_text(json.dumps(self.state), encoding="utf-8")

    def wow_folder(self):
        return Path(mw.addonManager.getConfig(__name__)["wow_folder"])

    def ack(self):
        return max(self.state["applied"].values(), default=0)

    def tick(self):
        if self.busy or mw.col is None:
            return
        wow = self.wow_folder()
        if not (wow / "Interface" / "AddOns" / "AnkiCircle").is_dir():
            return
        changed = [
            path for path in bridge.saved_variables(wow)
            if self.seen.get(str(path)) != path.stat().st_mtime
        ]
        if changed:
            self.give_answers(changed)
        else:
            self.export_if_changed(wow)

    def give_answers(self, paths):
        self.busy = True
        found = {str(path): (path.stat().st_mtime, bridge.read_answers(path)) for path in paths}

        def op(col):
            changes = OpChanges()
            for path, (_, answers) in found.items():
                through = self.state["applied"].get(path, 0)
                through, last, applied, skipped = bridge.apply(col, answers, through, self.state["ours"])
                self.state["applied"][path] = through
                self.counts[0] += applied
                self.counts[1] += skipped
                changes = last or changes
            return changes

        def done(_changes):
            for path, (mtime, _) in found.items():
                self.seen[path] = mtime
            self.save_state()
            applied, skipped = self.counts
            lines = []
            if applied:
                lines.append(f"{applied} {'answer' if applied == 1 else 'answers'} from WoW")
            if skipped:
                lines.append(
                    f"{skipped} WoW {'answer was' if skipped == 1 else 'answers were'} left out: "
                    "reviewed somewhere else first"
                )
            if lines:
                tooltip("<br>".join(lines))
            self.busy = False
            self.export_if_changed(self.wow_folder(), force=True)

        def failed(error):
            self.busy = False
            raise error

        self.counts = [0, 0]
        CollectionOp(parent=mw, op=op).success(done).failure(failed).run_in_background()

    def export_if_changed(self, wow, force=False):
        problem = None
        try:
            decks = bridge.tidepool_decks(_tidepool_database())
        except Exception as error:  # Tidepool missing, or its database busy
            decks, problem = [], f"Tidepool’s decks couldn’t be read ({error}). Open Tidepool once, then /reload."
        addon = wow / "Interface" / "AddOns" / "AnkiCircle"
        untyped = _untyped_decks()
        made_from = (mw.col.mod, mw.col.sched.today, tuple(decks), problem, self.ack(), untyped)
        if not force and made_from == self.exported and (addon / "Cards.lua").exists():
            return
        # Building the queue selects each deck, which would reset a review in progress.
        if not force and mw.state == "review":
            return
        bridge.export(mw.col, decks, addon, self.ack(), problem, untyped)
        self.exported = (mw.col.mod, mw.col.sched.today, tuple(decks), problem, self.ack(), untyped)


circle = Circle()
gui_hooks.profile_did_open.append(circle.start)
gui_hooks.profile_will_close.append(circle.stop)
