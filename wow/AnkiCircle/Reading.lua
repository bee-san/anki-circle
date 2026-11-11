-- Checking a typed reading against the readings a card accepts (a port of
-- Tidepool's crates/core/src/check.rs). Anki Circle in Anki has already
-- normalised the accepted readings; here only what was typed needs it.
local _, ns = ...
local Kana = ns.Kana
local Reading = {}
ns.Reading = Reading

local DROPPED = { [" "] = true, ["\t"] = true, ["\n"] = true, ["　"] = true, ["・"] = true, ["･"] = true, ["·"] = true }

-- What was typed, as characters: katakana as hiragana, spaces and middle dots dropped.
local function normalise(typed)
  local out = {}
  for _, c in ipairs(Kana.chars(typed)) do
    if not DROPPED[c] then out[#out + 1] = Kana.hiragana(c) end
  end
  return out
end

local function editDistance(a, b)
  local row = {}
  for j = 0, #b do row[j] = j end
  for i = 1, #a do
    local diagonal = row[0]
    row[0] = i
    for j = 1, #b do
      local above = row[j]
      if a[i] == b[j] then
        row[j] = diagonal
      else
        row[j] = 1 + math.min(diagonal, above, row[j - 1])
      end
      diagonal = above
    end
  end
  return row[#b]
end

local function group(chars)
  local parts = {}
  for _, pair in ipairs(chars) do
    local last = parts[#parts]
    if last and last.same == pair[2] then
      last.text = last.text .. pair[1]
    else
      parts[#parts + 1] = { text = pair[1], same = pair[2] }
    end
  end
  return parts
end

-- Marks the characters each side shares, using their longest common subsequence.
local function diff(a, b)
  local lcs = {}
  for i = #a + 1, 1, -1 do
    lcs[i] = {}
    for j = #b + 1, 1, -1 do
      if i > #a or j > #b then
        lcs[i][j] = 0
      elseif a[i] == b[j] then
        lcs[i][j] = lcs[i + 1][j + 1] + 1
      else
        lcs[i][j] = math.max(lcs[i + 1][j], lcs[i][j + 1])
      end
    end
  end
  local left, right = {}, {}
  local i, j = 1, 1
  while i <= #a and j <= #b do
    if a[i] == b[j] then
      left[#left + 1] = { a[i], true }
      right[#right + 1] = { b[j], true }
      i, j = i + 1, j + 1
    elseif lcs[i + 1][j] >= lcs[i][j + 1] then
      left[#left + 1] = { a[i], false }
      i = i + 1
    else
      right[#right + 1] = { b[j], false }
      j = j + 1
    end
  end
  for k = i, #a do left[#left + 1] = { a[k], false } end
  for k = j, #b do right[#right + 1] = { b[k], false } end
  return group(left), group(right)
end

-- Checks typed (already converted to kana) against accepted, a list of readings.
-- Returns { correct, typed, expected, typedParts, expectedParts }, where the
-- parts are { text, same } runs for showing what differs.
function Reading.check(typed, accepted)
  local chars = normalise(typed)
  local text = table.concat(chars)
  if text ~= "" then
    for _, reading in ipairs(accepted) do
      if reading == text then
        local all = { { text = text, same = true } }
        return { correct = true, typed = text, expected = reading, typedParts = all, expectedParts = all }
      end
    end
  end
  local expected, best = "", nil
  for _, reading in ipairs(accepted) do
    local distance = editDistance(chars, Kana.chars(reading))
    if not best or distance < best then
      expected, best = reading, distance
    end
  end
  local typedParts, expectedParts = diff(chars, Kana.chars(expected))
  return { correct = false, typed = text, expected = expected, typedParts = typedParts, expectedParts = expectedParts }
end

return Reading
