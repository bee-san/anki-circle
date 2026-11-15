# Anki Circle

A circle on the WoW screen that opens your `kiku_typed` cards, the way Tidepool's block page does: type the reading (romaji turns into kana), check it, and the answer goes to Anki.

Built for WoW Forever (`_forever_`, interface 16001) and Anki 26.9.

## How it works

WoW's addons can't reach anything outside the game, so the game and Anki swap files:

1. **Anki → WoW.** The Anki add-on (`anki/anki_circle`) writes Anki's queue for Tidepool's decks to the addon's `Cards.lua`, with the cards' audio in `Audio`. It's the queue Anki's reviewer would show, in Anki's order. WoW reads it when the addon loads: when you log in, or type `/reload`.
2. **WoW → Anki.** Answers are kept in the addon's SavedVariables, which WoW writes when you log out or type `/reload`. The Anki add-on sees the file change within 3 s and gives each answer to Anki's scheduler, timed when you answered it. It then writes a new `Cards.lua`, which WoW reads at the next login or `/reload`.

Details:

- **Decks** come from Tidepool's settings (`default_decks` in `%LOCALAPPDATA%\Tidepool\tidepool.db`, read-only).
- **Untyped decks** come from the Typed add-on's settings (`untyped_decks`). Their cards have no reading box: you turn them over and grade them yourself.
- **A card reviewed somewhere else** after it went to WoW (in Anki, on your phone, at Tidepool's block page) keeps that review, and the WoW answer is left out. Anki says so in a tooltip.
- **Again** brings a card back in WoW after its learning step, as Anki would.
- **Undo** in Anki is untouched. Reading the queue selects each deck in turn, and those steps are merged into your last one.
- **Anki's window**: the queue isn't rebuilt while you're reviewing there.
- **If WoW crashes**, the answers since the last logout or `/reload` are lost, because WoW only writes SavedVariables then.

## The card

- **Front:** the expression in Hina Mincho, the hint, and the reading box.
- **Typing:** romaji turns into hiragana as you type, with Tidepool's converter. A Japanese IME works too.
- **Keys:** Enter checks the answer and moves to the next card. After the reveal, 1 and 2 also move on, and 4 makes a right answer Easy. Esc closes the window.
- **Grades:** right is Good and wrong is Again. Hard and Easy change a right answer until you move on. **Don't know** counts as wrong.
- **Reveal:** what you typed against the closest accepted reading, the reading, pitch, audio (it plays at once, and ♪ plays it again), definition, sentence with the word highlighted, translation and frequency.
- **A card from an untyped deck:** Enter or Space turns it over, then 1 to 4 grade it (Again, Hard, Good, Easy) and move on, and Enter or Space is Good, as in Anki. Closed before a grade, it's there again next time.
- **The circle** shows how many cards are left. Hover for new, learning and review counts, drag to move it, click it or type `/anki` to open the cards.

## Install

```powershell
.\install.ps1
```

Then restart Anki and log in to WoW. The Anki add-on's only setting is the WoW folder (**Tools → Add-ons → Anki Circle → Config**).

## Tests

The tests need Python 3.13 (Anki's version), Anki's own packages on the path and `lupa`, which runs the addon's Lua on Lua 5.1, WoW's version:

```powershell
pip install lupa
$env:PYTHONPATH = "$env:LOCALAPPDATA\Programs\Anki\app_packages"
python -m unittest discover tests
```

GitHub runs them on every pull request (`.github/workflows/tests.yml`), with the packages of the newest [JSchoreels Anki](https://github.com/JSchoreels/anki) release.

`test_bridge.py` uses a scratch collection. `test_lua.py` runs the addon against a small stand-in for WoW's frames (`tests/wow_mock.lua`), which checks behaviour but not looks.

## Fonts

Hina Mincho and M PLUS 1p, from Google Fonts, under the SIL Open Font License (`wow/AnkiCircle/Fonts`).
