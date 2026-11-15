"""The WoW addon's Lua, run on Lua 5.1 (WoW's version) through lupa."""
import pathlib
import unittest

import lupa.lua51 as lupa

ROOT = pathlib.Path(__file__).resolve().parents[1]
ADDON = ROOT / "wow" / "AnkiCircle"
LOGIC = ["Kana.lua", "Reading.lua", "Session.lua"]


def load(files, mock=False):
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    if mock:
        lua.execute(f"assert(loadfile([[{ROOT / 'tests' / 'wow_mock.lua'}]]))()")
    ns = lua.table()
    for name in files:
        lua.eval(f"assert(loadfile([[{ADDON / name}]]))")("AnkiCircle", ns)
    return lua, ns


def listed(table):
    return [table[i] for i in range(1, len(table) + 1)]


class Kana(unittest.TestCase):
    """The same cases as Tidepool's packages/ui/src/kana.test.ts."""

    @classmethod
    def setUpClass(cls):
        cls.lua, ns = load(["Kana.lua"])
        cls.to_kana = ns.Kana.toKana

    def final(self, romaji):
        return self.to_kana(romaji, True)

    def test_plain_syllables(self):
        for romaji, kana in [("shiraberu", "しらべる"), ("tsukue", "つくえ"), ("jitensha", "じてんしゃ"),
                             ("kyou", "きょう"), ("fujisan", "ふじさん")]:
            self.assertEqual(self.final(romaji), kana)

    def test_small_tsu_from_doubled_consonants(self):
        self.assertEqual(self.final("gakkou"), "がっこう")
        self.assertEqual(self.final("chotto"), "ちょっと")
        self.assertEqual(self.final("matcha"), "まっちゃ")

    def test_n_like_the_kiku_typed_template(self):
        for romaji, kana in [("konnichiha", "こんにちは"), ("konnnichiha", "こんにちは"), ("zanne", "ざんね"),
                             ("onna", "おんな"), ("sanpo", "さんぽ"), ("sannpo", "さんぽ"), ("kan'i", "かんい"),
                             ("kinnyuu", "きんにゅう"), ("hon", "ほん"), ("honn", "ほん")]:
            self.assertEqual(self.final(romaji), kana, romaji)

    def test_unfinished_chunks_wait_while_typing(self):
        self.assertEqual(self.to_kana("hon"), "ほn")
        self.assertEqual(self.to_kana("zann"), "ざnn")
        self.assertEqual(self.to_kana("ky"), "ky")
        self.assertEqual(self.to_kana("shirab"), "しらb")

    def test_converting_partly_kana_carries_on(self):
        self.assertEqual(self.to_kana("ざnne"), "ざんね")
        self.assertEqual(self.to_kana("しらbe"), "しらべ")

    def test_katakana_become_hiragana_and_kana_pass_through(self):
        self.assertEqual(self.final("シラベル"), "しらべる")
        self.assertEqual(self.final("らーめん"), "らーめん")
        self.assertEqual(self.final("ra-men"), "らーめん")
        self.assertEqual(self.final("SHIRABERU"), "しらべる")

    def test_small_kana(self):
        self.assertEqual(self.final("xtu"), "っ")
        self.assertEqual(self.final("fa"), "ふぁ")
        self.assertEqual(self.final("vu"), "ゔ")


class Reading(unittest.TestCase):
    """The same cases as Tidepool's crates/core/src/check.rs."""

    @classmethod
    def setUpClass(cls):
        cls.lua, ns = load(["Kana.lua", "Reading.lua"])
        cls.check = ns.Reading.check

    def run_check(self, typed, accepted):
        return self.check(typed, self.lua.table_from(accepted))

    def parts(self, table):
        return [(part.text, part.same) for part in listed(table)]

    def test_accepts_any_listed_reading(self):
        self.assertTrue(self.run_check("しらべる", ["しらべる"]).correct)
        self.assertTrue(self.run_check("シラベル", ["しらべる"]).correct)
        self.assertTrue(self.run_check(" しら・べる ", ["しらべる"]).correct)
        self.assertEqual(self.run_check("にほん", ["にっぽん", "にほん"]).expected, "にほん")

    def test_wrong_answers_show_what_differs(self):
        checked = self.run_check("ちょうべる", ["しらべる"])
        self.assertFalse(checked.correct)
        self.assertEqual(checked.expected, "しらべる")
        self.assertEqual(self.parts(checked.typedParts), [("ちょう", False), ("べる", True)])
        self.assertEqual(self.parts(checked.expectedParts), [("しら", False), ("べる", True)])

    def test_picks_the_closest_reading_to_compare_with(self):
        self.assertEqual(self.run_check("にんい", ["ひとびと", "にんにん"]).expected, "にんにん")

    def test_empty_answers_are_wrong(self):
        checked = self.run_check("", ["しらべる"])
        self.assertFalse(checked.correct)
        self.assertEqual(self.parts(checked.expectedParts), [("しらべる", False)])
        self.assertFalse(self.run_check("", []).correct)


CARDS = """
AnkiCircleData = {
  ack = "1794399000000", dayEnds = 1794450000,
  cards = {
    { id = "101", last = "0", kind = "review", expression = "調べる", reading = "しらべる",
      accepted = { "しらべる" }, definition = "to examine", sentence = "図書館で\\1調べる\\2。",
      audio = "a.ogg" },
    { id = "102", last = "55", kind = "learning", expression = "近づく", reading = "ちかづく",
      accepted = { "ちかづく" }, again = 90 },
    { id = "103", last = "0", kind = "new", expression = "人", reading = "ひと", accepted = { "ひと" } },
  },
}
"""


UNTYPED = """
AnkiCircleData = {
  ack = "0", dayEnds = 1794450000,
  cards = {
    { id = "201", last = "0", kind = "review", untyped = true, expression = "結果", reading = "けっか",
      accepted = { "けっか" }, definition = "result", audio = "b.ogg" },
    { id = "202", last = "0", kind = "learning", untyped = true, expression = "結局", reading = "けっきょく",
      accepted = { "けっきょく" }, again = 90 },
    { id = "203", last = "0", kind = "new", expression = "人", reading = "ひと", accepted = { "ひと" } },
  },
}
"""


class Session(unittest.TestCase):
    def setUp(self):
        self.lua, ns = load(LOGIC)
        self.lua.execute(CARDS)
        self.Session = ns.Session

    def session(self, answers=()):
        self.db = self.lua.table_from({"answers": self.lua.table_from(list(answers))})
        return self.Session.new(self.lua.globals().AnkiCircleData, self.db)

    def test_forgets_answers_anki_took_and_leaves_out_cards_still_waiting(self):
        session = self.session([
            "101:3:1794398000000:2000:0",  # Anki has it (before ack)
            "102:1:1794399500000:2000:55",  # not yet
        ])
        self.assertEqual(listed(self.db.answers), ["102:1:1794399500000:2000:55"])
        self.assertEqual(session.left(session), 2)
        card = session.next(session, 0)
        self.assertEqual(card.id, "101")
        self.assertEqual(session.next(session, 0).id, "103", "102 waits for Anki")

    def test_keeps_each_answer_for_anki(self):
        session = self.session()
        session.show(session, session.next(session, 10), 10)
        session.check(session, "しらべる", 14.5, 1794400000)
        session.setGrade(session, 4)
        session.commit(session, 15, 1794400003)
        session.show(session, session.next(session, 15), 15)
        session.check(session, "", 16, 1794400000)  # same second: still a later answer
        session.setGrade(session, 4)  # only a right answer can be Easy
        session.commit(session, 16, 1794400004)
        self.assertEqual(listed(self.db.answers), [
            "101:4:1794400000000:4500:0",
            "102:1:1794400000001:1000:55",
        ])
        self.assertEqual(self.db.lastAt, "1794400000001")

    def test_again_brings_a_learning_card_back_after_its_step(self):
        session = self.session()
        session.next(session, 0)  # 101, left unanswered
        session.show(session, session.next(session, 0), 0)  # 102, again = 90
        session.check(session, "ちがう", 5, 1794400000)
        session.commit(session, 5, 1794400000)
        counts = session.counts(session)
        self.assertEqual((counts.new, counts.learning, counts.review), (1, 1, 0))
        self.assertEqual(session.next(session, 6).id, "103")
        card, wait = session.next(session, 6)
        self.assertIsNone(card)
        self.assertEqual(wait, 89)
        self.assertEqual(session.next(session, 95).id, "102")

    def test_again_after_the_day_ends_waits_for_anki(self):
        session = self.session()
        session.next(session, 0)
        session.show(session, session.next(session, 0), 0)
        session.check(session, "", 5, 1794449950)  # 90 s would cross dayEnds
        session.commit(session, 5, 1794449950)
        self.assertEqual(session.left(session), 1)

    def test_an_untyped_card_is_turned_over_and_graded_by_hand(self):
        self.lua.execute(UNTYPED)
        session = self.session()
        session.show(session, session.next(session, 10), 10)
        session.turn(session, 13, 1794400000)
        session.commit(session, 14, 1794400001)
        self.assertEqual(listed(self.db.answers), [], "turned over but not graded: no answer yet")
        self.assertEqual(session.card.id, "201")
        session.setGrade(session, 2)
        session.commit(session, 15, 1794400002)
        self.assertEqual(listed(self.db.answers), ["201:2:1794400000000:3000:0"])


class Interface(unittest.TestCase):
    """UI.lua against a stand-in for WoW: it runs, and the keys and buttons do what they say."""

    def setUp(self):
        self.start(CARDS)

    def start(self, cards):
        self.lua, _ = load([], mock=True)
        self.lua.execute(cards)
        ns = self.lua.table()
        for name in LOGIC + ["UI.lua"]:
            self.lua.eval(f"assert(loadfile([[{ADDON / name}]]))")("AnkiCircle", ns)
        self.g = self.lua.globals()
        self.g.Mock.fire("ADDON_LOADED", "AnkiCircle")
        self.window = self.g.AnkiCircleWindow
        self.box = self.window.box

    def click(self, button):
        button.scripts.OnClick(button)

    def test_studies_a_card_from_the_circle(self):
        circle = self.g.AnkiCircleButton
        self.assertEqual(circle.count.text, 3)
        self.click(circle)
        self.assertTrue(self.window.shown)
        self.assertEqual(self.window.expression.text, "調べる")
        self.assertTrue(self.lua.eval("Mock.focus == AnkiCircleWindow.box"), "the reading box has the keyboard")

        self.g.Mock.type(self.box, "shirab")
        self.assertEqual(self.box.text, "しらb")
        self.g.Mock.type(self.box, "しらberu")
        self.assertEqual(self.box.text, "しらべる")
        self.box.scripts.OnEnterPressed(self.box)
        self.assertIn("Correct", self.window.result.text)
        self.assertIn("Good", self.window.result.text)
        self.assertTrue(self.window.easy.shown)
        self.assertEqual(listed(self.g.Mock.sounds), ["Interface\\AddOns\\AnkiCircle\\Audio\\a.ogg"])
        self.assertIn("|cffffd100調べる|r", self.window.sentence.text)

        self.box.scripts.OnChar(self.box, "4")
        self.assertIn("Easy", self.window.result.text)
        self.box.scripts.OnEnterPressed(self.box)
        self.assertEqual(self.window.expression.text, "近づく")
        self.assertTrue(listed(self.g.AnkiCircleDB.answers)[0].startswith("101:4:"))

        self.click(self.window.dontKnow)
        self.assertIn("Wrong", self.window.result.text)
        self.assertFalse(self.window.easy.shown)
        self.assertTrue(self.window.diffBox.shown)
        self.box.scripts.OnChar(self.box, "1")
        self.assertEqual(self.window.expression.text, "人")

        self.g.Mock.type(self.box, "hito")
        self.box.scripts.OnEnterPressed(self.box)
        self.box.scripts.OnEnterPressed(self.box)
        self.assertEqual(self.window.message.text, "Next card in 2 minutes")
        self.assertEqual(circle.count.text, 1)

        self.g.Mock.now = self.g.Mock.now + 91
        timers = listed(self.g.Mock.timers)
        timers[-1].fn()
        self.assertEqual(self.window.expression.text, "近づく")

    def test_closing_keeps_a_revealed_answer(self):
        self.click(self.g.AnkiCircleButton)
        self.g.Mock.type(self.box, "shiraberu")
        self.box.scripts.OnEnterPressed(self.box)
        self.box.scripts.OnEscapePressed(self.box)
        self.assertFalse(self.window.shown)
        self.assertEqual(len(listed(self.g.AnkiCircleDB.answers)), 1)
        self.assertEqual(self.g.AnkiCircleButton.count.text, 2)

    def test_an_untyped_card_is_turned_over_and_graded_by_hand(self):
        self.start(UNTYPED)
        self.click(self.g.AnkiCircleButton)
        self.assertEqual(self.window.expression.text, "結果")
        self.assertTrue(self.window.show.shown)
        self.assertFalse(self.window.check.shown)
        self.assertFalse(self.window.row.shown, "the reading waits")
        self.assertTrue(self.lua.eval("Mock.focus == AnkiCircleWindow.box"), "the unseen box has the keyboard")
        self.g.Mock.type(self.box, "ka")
        self.assertEqual(self.box.text, "ka", "nothing is typed here, so nothing turns into kana")

        self.box.scripts.OnChar(self.box, " ")
        self.assertEqual(self.window.reading.text, "けっか")
        self.assertEqual(self.window.result.text, "")
        self.assertFalse(self.window.diffBox.shown)
        self.assertFalse(self.window.next.shown)
        self.assertTrue(self.window.grades[2].shown)
        self.assertEqual(listed(self.g.Mock.sounds), ["Interface\\AddOns\\AnkiCircle\\Audio\\b.ogg"])

        # Closed before a grade: nothing goes to Anki, and the card is there on opening again.
        self.box.scripts.OnEscapePressed(self.box)
        self.assertEqual(listed(self.g.AnkiCircleDB.answers), [])
        self.click(self.g.AnkiCircleButton)
        self.assertEqual(self.window.reading.text, "けっか")
        self.box.scripts.OnChar(self.box, "2")
        self.assertTrue(listed(self.g.AnkiCircleDB.answers)[0].startswith("201:2:"))
        self.assertEqual(self.window.expression.text, "結局")

        self.box.scripts.OnEnterPressed(self.box)
        self.click(self.window.grades[1])
        self.assertTrue(listed(self.g.AnkiCircleDB.answers)[1].startswith("202:1:"))
        self.assertEqual(self.window.expression.text, "人")
        self.assertTrue(self.window.check.shown, "a card from a typed deck still has its box")
        self.assertFalse(self.window.show.shown)

    def test_says_what_to_do_without_cards(self):
        lua, _ = load([], mock=True)
        ns = lua.table()
        for name in LOGIC + ["UI.lua"]:
            lua.eval(f"assert(loadfile([[{ADDON / name}]]))")("AnkiCircle", ns)
        lua.globals().Mock.fire("ADDON_LOADED", "AnkiCircle")
        window = lua.globals().AnkiCircleWindow
        lua.globals().AnkiCircleButton.scripts.OnClick(lua.globals().AnkiCircleButton)
        self.assertEqual(window.message.text, "No cards from Anki yet.\nOpen Anki, then type /reload.")


if __name__ == "__main__":
    unittest.main()
