-- Romaji to hiragana for the reading box, typed the way the kiku_typed template
-- converts it (a port of Tidepool's packages/ui/src/kana.ts): kana and katakana
-- pass through (katakana become hiragana), and an unfinished chunk like "k",
-- "ky" or "n" waits for the next letter until the answer is final.
local _, ns = ...
ns = ns or {}
local Kana = {}
ns.Kana = Kana

-- UTF-8 text as a list of characters.
function Kana.chars(text)
  local out = {}
  for c in text:gmatch("[%z\1-\127\194-\244][\128-\191]*") do
    out[#out + 1] = c
  end
  return out
end

local function codepoint(c)
  local b1, b2, b3 = c:byte(1, 3)
  if b1 < 0x80 then return b1 end
  if b1 < 0xE0 then return (b1 - 0xC0) * 0x40 + (b2 - 0x80) end
  if b1 < 0xF0 then return ((b1 - 0xE0) * 0x40 + (b2 - 0x80)) * 0x40 + (b3 - 0x80) end
  return nil
end

local function utf8(code)
  -- Only the three-byte range is needed: kana.
  return string.char(0xE0 + math.floor(code / 0x1000), 0x80 + math.floor(code / 0x40) % 0x40, 0x80 + code % 0x40)
end

-- Katakana ァ–ヶ as hiragana; anything else as it is.
function Kana.hiragana(c)
  local code = codepoint(c)
  if code and code >= 0x30A1 and code <= 0x30F6 then return utf8(code - 0x60) end
  return c
end

local TABLE = {
  a = "あ", i = "い", u = "う", e = "え", o = "お",
  ka = "か", ki = "き", ku = "く", ke = "け", ko = "こ",
  ga = "が", gi = "ぎ", gu = "ぐ", ge = "げ", go = "ご",
  sa = "さ", si = "し", shi = "し", su = "す", se = "せ", so = "そ",
  za = "ざ", zi = "じ", ji = "じ", zu = "ず", ze = "ぜ", zo = "ぞ",
  ta = "た", ti = "ち", chi = "ち", tu = "つ", tsu = "つ", te = "て", to = "と",
  da = "だ", di = "ぢ", du = "づ", de = "で", ["do"] = "ど",
  na = "な", ni = "に", nu = "ぬ", ne = "ね", no = "の",
  ha = "は", hi = "ひ", hu = "ふ", fu = "ふ", he = "へ", ho = "ほ",
  ba = "ば", bi = "び", bu = "ぶ", be = "べ", bo = "ぼ",
  pa = "ぱ", pi = "ぴ", pu = "ぷ", pe = "ぺ", po = "ぽ",
  ma = "ま", mi = "み", mu = "む", me = "め", mo = "も",
  ya = "や", yu = "ゆ", yo = "よ", ye = "いぇ",
  ra = "ら", ri = "り", ru = "る", re = "れ", ro = "ろ",
  wa = "わ", wi = "うぃ", we = "うぇ", wo = "を",
  fa = "ふぁ", fi = "ふぃ", fe = "ふぇ", fo = "ふぉ",
  va = "ゔぁ", vi = "ゔぃ", vu = "ゔ", ve = "ゔぇ", vo = "ゔぉ",
  she = "しぇ", che = "ちぇ", je = "じぇ", thi = "てぃ", dhi = "でぃ",
  xa = "ぁ", xi = "ぃ", xu = "ぅ", xe = "ぇ", xo = "ぉ",
  la = "ぁ", li = "ぃ", lu = "ぅ", le = "ぇ", lo = "ぉ",
  xya = "ゃ", xyu = "ゅ", xyo = "ょ", lya = "ゃ", lyu = "ゅ", lyo = "ょ",
  xtu = "っ", xtsu = "っ", ltu = "っ", ltsu = "っ", xwa = "ゎ", lwa = "ゎ",
  ["-"] = "ー",
}

-- Contracted sounds: kya → きゃ, sho → しょ, ja → じゃ …
local YOON = {
  ky = "き", gy = "ぎ", sh = "し", sy = "し", ch = "ち", cy = "ち", ty = "ち", ny = "に", hy = "ひ",
  my = "み", ry = "り", by = "び", py = "ぴ", j = "じ", jy = "じ", zy = "じ", dy = "ぢ",
}
for start, kana in pairs(YOON) do
  TABLE[start .. "a"] = kana .. "ゃ"
  TABLE[start .. "u"] = kana .. "ゅ"
  TABLE[start .. "o"] = kana .. "ょ"
end

local PREFIXES, LONGEST = {}, 0
for key in pairs(TABLE) do
  for length = 1, #key - 1 do PREFIXES[key:sub(1, length)] = true end
  if #key > LONGEST then LONGEST = #key end
end

local function isLetter(c) return c >= "a" and c <= "z" and #c == 1 end
local function isVowel(c) return c ~= "" and ("aiueo"):find(c, 1, true) ~= nil and #c == 1 end

-- Converts romaji in text to hiragana. Unless final, a trailing chunk that could
-- still become kana (such as "k", "ky" or "n") is left as it is, so typing can
-- carry on.
function Kana.toKana(text, final)
  local s = Kana.chars(text:lower())
  local out = {}
  local i, n = 1, #s
  local function at(k) return s[k] or "" end
  local function slice(from, length) return table.concat(s, "", from, from + length - 1) end
  while i <= n do
    local c = s[i]
    local hira = Kana.hiragana(c)
    if hira ~= c then
      out[#out + 1] = hira
      i = i + 1
    elseif not isLetter(c) and c ~= "-" and c ~= "'" then
      out[#out + 1] = c
      i = i + 1
    else
      local nextc = at(i + 1)
      local handled = false
      if c == "n" then
        handled = true
        if nextc == "" then
          out[#out + 1] = final and "ん" or "n"
          i = i + 1
        elseif nextc == "'" then
          out[#out + 1] = "ん"
          i = i + 2
        elseif nextc == "n" then
          local after = at(i + 2)
          if after == "" then
            -- "zann" could still become ざんね.
            out[#out + 1] = final and "ん" or "nn"
            i = i + 2
          elseif isVowel(after) or after == "y" then
            -- ん, and the second n starts the next sound: zanne → ざんね.
            out[#out + 1] = "ん"
            i = i + 1
          else
            out[#out + 1] = "ん"
            i = i + 2
          end
        elseif not isVowel(nextc) and nextc ~= "y" then
          out[#out + 1] = "ん"
          i = i + 1
        else
          handled = false
        end
      end
      if not handled then
        -- A doubled consonant is a small っ: gakkou → がっこう, matcha → まっちゃ.
        if isLetter(c) and not isVowel(c) and c ~= "n" and (nextc == c or (c == "t" and nextc == "c")) then
          out[#out + 1] = "っ"
          i = i + 1
        else
          local matched = false
          for length = math.min(LONGEST, n - i + 1), 1, -1 do
            local kana = TABLE[slice(i, length)]
            if kana then
              out[#out + 1] = kana
              i = i + length
              matched = true
              break
            end
          end
          if not matched then
            local rest = table.concat(s, "", i)
            if not final and PREFIXES[rest] then
              out[#out + 1] = rest
              break
            end
            if c ~= "'" then out[#out + 1] = c end
            i = i + 1
          end
        end
      end
    end
  end
  return table.concat(out)
end

return Kana
