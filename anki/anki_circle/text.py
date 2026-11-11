"""Plain text from Anki fields, and readings made comparable.

Ported from Tidepool (crates/core/src/card.rs and check.rs), so the circle in
WoW reads a kiku_typed card and accepts a reading exactly as the block page
does. Nothing here imports Anki.
"""
import html
import re
import unicodedata

# The highlighted word of a sentence (<b> in the field) is kept between these
# two characters; the WoW addon colours what's between them.
MARK_START = "\x01"
MARK_END = "\x02"

_SOUND = re.compile(r"\[sound:([^\]]*)\]")
_TAG = re.compile(r"<\s*(/?)\s*([a-zA-Z][a-zA-Z0-9]*)[^>]*>")
_BOLD = re.compile(r"<\s*(/?)\s*(?:b|strong)\b[^>]*>", re.IGNORECASE)
_BLOCK = {"div", "p", "li", "tr", "ul", "ol"}
# Anki's furigana: "日本語[にほんご]を 読[よ]む".
_FURIGANA = re.compile(r" ?([^ >\[\]]+?)\[([^\]]+)\]")
_SEPARATORS = re.compile(r"[/／、,]")
_DROPPED = {"・", "･", "·"}


def text_from_html(field):
    """Plain text: tags dropped, <br> and the ends of block elements as line
    breaks, entities decoded, [sound:…] tags removed."""
    field = _SOUND.sub("", field)
    out = ""
    position = 0
    for tag in _TAG.finditer(field):
        out += html.unescape(field[position:tag.start()])
        name = tag.group(2).lower()
        if name == "br" or (name in _BLOCK and out and not out.endswith("\n")):
            out += "\n"
        position = tag.end()
    out += html.unescape(field[position:])
    lines = [line.strip() for line in out.replace("\xa0", " ").split("\n")]
    text = "\n".join(lines)
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")
    return text.strip()


def marked_text(field):
    """Like text_from_html, keeping bold as MARK_START … MARK_END."""
    marked = _BOLD.sub(lambda tag: MARK_END if tag.group(1) else MARK_START, field)
    return text_from_html(marked)


def sound_files(field):
    """File names from [sound:…] tags, in order."""
    return [name.strip() for name in _SOUND.findall(field) if name.strip()]


def base_of_furigana(text):
    """The written text of furigana: 日本語[にほんご]を → 日本語を."""
    return _FURIGANA.sub(r"\1", text)


def kana_of_furigana(text):
    """The reading of furigana: 漢字[かんじ] → かんじ."""
    return _FURIGANA.sub(r"\2", text)


def _to_hiragana(c):
    return chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c


def normalise_reading(raw):
    """A reading made comparable: HTML and furigana brackets removed, NFKC (so
    half-width kana become full-width), katakana as hiragana, and spaces and
    middle dots dropped."""
    text = unicodedata.normalize("NFKC", kana_of_furigana(text_from_html(raw)))
    return "".join(
        _to_hiragana(c) for c in text if not c.isspace() and c not in _DROPPED
    )


def accepted_readings(main, extra):
    """Every reading a card accepts, each field split on / and commas, as the
    kiku_typed template does."""
    out = []
    for field in (main, extra):
        for part in _SEPARATORS.split(field):
            reading = normalise_reading(part)
            if reading and reading not in out:
                out.append(reading)
    return out


def to_lua(value, indent=""):
    """A Lua literal for strings, numbers, booleans, lists and dicts."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return _lua_string(value)
    inner = indent + "  "
    if isinstance(value, list):
        if not value:
            return "{}"
        if all(not isinstance(item, (list, dict)) for item in value):
            return "{ " + ", ".join(to_lua(item) for item in value) + " }"
        items = ",\n".join(inner + to_lua(item, inner) for item in value)
        return "{\n" + items + ",\n" + indent + "}"
    if isinstance(value, dict):
        entries = [
            f"{inner}{_lua_key(key)} = {to_lua(item, inner)}"
            for key, item in value.items()
            if item is not None
        ]
        return "{\n" + ",\n".join(entries) + ",\n" + indent + "}" if entries else "{}"
    raise TypeError(f"no Lua literal for {type(value).__name__}")


def _lua_key(key):
    return key if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) else f"[{_lua_string(key)}]"


def _lua_string(text):
    out = []
    for c in text:
        if c == "\\":
            out.append("\\\\")
        elif c == '"':
            out.append('\\"')
        elif c == "\n":
            out.append("\\n")
        elif ord(c) < 0x20 or ord(c) == 0x7F:
            out.append(f"\\{ord(c):03d}")
        else:
            out.append(c)
    return '"' + "".join(out) + '"'
