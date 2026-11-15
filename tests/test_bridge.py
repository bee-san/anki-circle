"""The Anki add-on's bridge, on a scratch collection with Anki's own backend.

Run with Anki's packages on the path; see the README.
"""
import importlib.util
import json
import pathlib
import sqlite3
import sys
import tempfile
import time
import unittest

import anki.collection  # first: it settles anki's own import order
from anki.collection import Collection
from anki.scheduler_pb2 import CardAnswer

ROOT = pathlib.Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "anki" / "anki_circle"

# The package without its __init__, which needs Anki's window.
_spec = importlib.util.spec_from_file_location(
    "anki_circle", PACKAGE / "__init__.py", submodule_search_locations=[str(PACKAGE)]
)
sys.modules["anki_circle"] = importlib.util.module_from_spec(_spec)
from anki_circle import bridge, text  # noqa: E402

FIELDS = [
    "Expression", "ExpressionReading", "ExpressionAudio", "MainDefinition", "Glossary", "Sentence",
    "SentenceFurigana", "SentenceTranslation", "Hint", "PitchPosition", "Frequency", "AcceptedReadings",
]


class Text(unittest.TestCase):
    """The same cases as Tidepool's crates/core/src/card.rs and check.rs."""

    def test_html_becomes_plain_text_with_line_breaks(self):
        html = "To investigate.<br>調=tune, tone<div>key&nbsp;(music)</div>&lt;b&gt; &#12354;&#x3044;"
        self.assertEqual(text.text_from_html(html), "To investigate.\n調=tune, tone\nkey (music)\n<b> あい")
        self.assertEqual(text.text_from_html("<b>しらべる</b>[sound:a.ogg]"), "しらべる")
        self.assertEqual(text.text_from_html("a < b"), "a < b")

    def test_sound_files(self):
        self.assertEqual(text.sound_files("[sound:local_audio_4c4f.ogg][sound: second.mp3 ]"),
                         ["local_audio_4c4f.ogg", "second.mp3"])

    def test_furigana(self):
        self.assertEqual(text.kana_of_furigana("日本語[にほんご]を 読[よ]む"), "にほんごをよむ")
        self.assertEqual(text.base_of_furigana("日本語[にほんご]を 読[よ]む"), "日本語を読む")

    def test_normalises_kana_spacing_and_markup(self):
        self.assertEqual(text.normalise_reading("シラベル"), "しらべる")
        self.assertEqual(text.normalise_reading("ｼﾗﾍﾞﾙ"), "しらべる")
        self.assertEqual(text.normalise_reading(" しら べる "), "しらべる")
        self.assertEqual(text.normalise_reading("<b>しらべる</b>"), "しらべる")
        self.assertEqual(text.normalise_reading("漢字[かんじ]"), "かんじ")
        self.assertEqual(text.normalise_reading("コーヒー"), "こーひー")

    def test_collects_every_accepted_reading_once(self):
        self.assertEqual(text.accepted_readings("しらべる", "しらべる"), ["しらべる"])
        self.assertEqual(text.accepted_readings("ひとびと/にんにん", "ひとびと、じんじん"), ["ひとびと", "にんにん", "じんじん"])

    def test_lua_strings_are_escaped(self):
        self.assertEqual(text.to_lua('a"b\\c\nd\x01'), '"a\\"b\\\\c\\nd\\001"')
        self.assertEqual(text.to_lua({"id": "1", "again": None, "list": ["x"]}), '{\n  id = "1",\n  list = { "x" },\n}')


class Bridge(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        root = pathlib.Path(self.folder.name)
        self.col = Collection(str(root / "collection.anki2"))
        self.addon = root / "Interface" / "AddOns" / "AnkiCircle"
        self.addon.mkdir(parents=True)
        self.tidepool = root / "tidepool.db"
        connection = sqlite3.connect(self.tidepool)
        connection.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT)")
        connection.execute("INSERT INTO settings VALUES ('default_decks', ?)", (json.dumps(["Type::Clannad"]),))
        connection.commit()
        connection.close()

        models = self.col.models
        model = models.new("kiku_typed")
        for name in FIELDS:
            models.add_field(model, models.new_field(name))
        template = models.new_template("Typed reading")
        template["qfmt"], template["afmt"] = "{{Expression}}", "{{ExpressionReading}}"
        models.add_template(model, template)
        models.add(model)
        self.deck = self.col.decks.id("Type::Clannad")
        self.col.media.write_data("a.ogg", b"OggS")
        self.cards = [
            self.add(Expression="調べる", ExpressionReading="しらべる", ExpressionAudio="[sound:a.ogg]",
                     MainDefinition="<ol><li>to examine</li></ol>", Sentence="図書館で<b>調べる</b>。",
                     Frequency="<ul><li>Jiten: 673</li></ul>", PitchPosition="3"),
            self.add(Expression="人々", ExpressionReading="ひとびと", AcceptedReadings="にんにん、じんじん",
                     Glossary="people"),
        ]
        basic = self.col.new_note(models.by_name("Basic"))
        basic["Front"] = "not typed"
        self.col.add_note(basic, self.deck)

    def tearDown(self):
        self.col.close()
        self.folder.cleanup()

    def add(self, **fields):
        note = self.col.new_note(self.col.models.by_name("kiku_typed"))
        for name, value in fields.items():
            note[name] = value
        self.col.add_note(note, self.deck)
        return note.cards()[0].id

    def exported(self, ack=0, decks=None, untyped=()):
        import lupa.lua51 as lupa

        decks = decks or bridge.tidepool_decks(self.tidepool)
        count = bridge.export(self.col, decks, self.addon, ack, untyped=untyped)
        lua = lupa.LuaRuntime(unpack_returned_tuples=True)
        lua.execute((self.addon / "Cards.lua").read_text(encoding="utf-8"))
        return count, lua.globals().AnkiCircleData

    def answer_in_anki(self, card_id, rating):
        card = self.col.get_card(card_id)
        card.timer_started = time.time()
        states = self.col.sched.get_scheduling_states(card_id)
        self.col.sched.answer_card(self.col.sched.build_answer(card=card, states=states, rating=rating))

    def saved(self, *answers):
        # As WoW writes SavedVariables.
        lines = "".join(f'"{answer}", -- [{i}]\n' for i, answer in enumerate(answers, 1))
        path = pathlib.Path(self.folder.name) / "AnkiCircle.lua"
        path.write_text('\nAnkiCircleDB = {\n["answers"] = {\n' + lines + '},\n["lastAt"] = "1",\n}\n', encoding="utf-8")
        return bridge.read_answers(path)

    def test_writes_the_typed_cards_anki_would_show(self):
        count, data = self.exported(ack=1794400000000)
        self.assertEqual(count, 2, "the Basic card is left out")
        self.assertEqual(data.ack, "1794400000000")
        self.assertIsNone(data.problem)
        first = data.cards[1]
        self.assertEqual((first.id, first.kind, first.last), (str(self.cards[0]), "new", "0"))
        self.assertEqual((first.expression, first.reading, first.pitch), ("調べる", "しらべる", "3"))
        self.assertEqual(first.definition, "to examine")
        self.assertEqual(first.sentence, "図書館で\x01調べる\x02。")
        self.assertEqual(first.frequency, "Jiten: 673")
        self.assertEqual(first.again, 60, "Anki's first learning step")
        self.assertEqual(first.audio, "a.ogg")
        self.assertEqual((self.addon / "Audio" / "a.ogg").read_bytes(), b"OggS")
        second = data.cards[2]
        self.assertEqual([second.accepted[i] for i in (1, 2, 3)], ["ひとびと", "にんにん", "じんじん"])
        self.assertEqual(second.definition, "people")
        self.assertIsNone(second.audio)

    def test_marks_the_cards_of_untyped_decks(self):
        note = self.col.new_note(self.col.models.by_name("kiku_typed"))
        note["Expression"], note["ExpressionReading"] = "結果", "けっか"
        self.col.add_note(note, self.col.decks.id("Type::Student"))
        _, data = self.exported(decks=["Type::Clannad", "Type::Student"], untyped=("Type::Student",))
        cards = [data.cards[i] for i in (1, 2, 3)]
        self.assertEqual([(card.expression, card.untyped) for card in cards],
                         [("調べる", None), ("人々", None), ("結果", True)])

    def test_leaves_undo_and_the_current_deck_as_they_were(self):
        other = self.col.decks.id("Other")
        self.col.decks.select(other)
        self.answer_in_anki(self.cards[1], CardAnswer.GOOD)
        before = self.col.undo_status()
        self.exported()
        after = self.col.undo_status()
        self.assertEqual((after.undo, after.last_step), (before.undo, before.last_step))
        self.assertEqual(self.col.decks.get_current_id(), other)

    def test_names_a_deck_anki_doesnt_have(self):
        bridge.export(self.col, ["Clannad"], self.addon, 0)
        body = (self.addon / "Cards.lua").read_text(encoding="utf-8")
        self.assertIn("Clannad isn’t in Anki.", body)

    def test_gives_answers_to_anki_at_the_time_they_were_made(self):
        at = int(time.time() * 1000) - 600_000
        answers = self.saved(f"{self.cards[0]}:3:{at}:4200:0", f"{self.cards[1]}:1:{at + 1}:900000:0")
        ours = {}
        through, changes, applied, skipped = bridge.apply(self.col, answers, 0, ours)
        self.assertEqual((through, applied, skipped), (at + 1, 2, 0))
        self.assertIsNotNone(changes)
        reviews = self.col.db.all("SELECT cid, id, ease, time FROM revlog ORDER BY id")
        self.assertEqual(reviews, [[self.cards[0], at, 3, 4200], [self.cards[1], at + 1, 1, 60000]],
                         "the time taken is capped as Anki caps it")
        self.assertEqual(ours, {str(self.cards[0]): at, str(self.cards[1]): at + 1})

        again = bridge.apply(self.col, answers, through, ours)
        self.assertEqual(again[2:], (0, 0), "answers already given aren't given twice")

    def test_skips_a_card_reviewed_somewhere_else_first(self):
        self.answer_in_anki(self.cards[0], CardAnswer.GOOD)
        answers = self.saved(f"{self.cards[0]}:1:{int(time.time() * 1000)}:3000:0")
        _, _, applied, skipped = bridge.apply(self.col, answers, 0, {})
        self.assertEqual((applied, skipped), (0, 1))
        self.assertEqual(self.col.db.scalar("SELECT count() FROM revlog"), 1)

    def test_a_later_answer_follows_its_own_earlier_one(self):
        # Again, saved at a /reload, then Good on the same card from the same export.
        now = int(time.time() * 1000)
        ours = {}
        through, *_ = bridge.apply(self.col, self.saved(f"{self.cards[0]}:1:{now - 2000}:3000:0"), 0, ours)
        answers = self.saved(f"{self.cards[0]}:1:{now - 2000}:3000:0", f"{self.cards[0]}:3:{now - 1000}:3000:0")
        _, _, applied, skipped = bridge.apply(self.col, answers, through, ours)
        self.assertEqual((applied, skipped), (1, 0))
        self.assertEqual(self.col.db.list("SELECT ease FROM revlog ORDER BY id"), [1, 3])


if __name__ == "__main__":
    unittest.main()
