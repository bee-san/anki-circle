-- The cards to study and the answers to keep, without any UI.
--
-- AnkiCircleData (Cards.lua) is Anki's queue when the addon loaded. Answers go
-- to AnkiCircleDB.answers, which WoW saves on logout or /reload; Anki Circle in
-- Anki then gives them to Anki and writes the newest one it took as `ack`.
-- Answers up to `ack` are forgotten here, and cards with an answer still
-- waiting for Anki are left out, since Anki hasn't rescheduled them yet.
local _, ns = ...
local Reading = ns.Reading
local Session = {}
Session.__index = Session
ns.Session = Session

local GOOD, AGAIN = 3, 1

local function answerParts(answer)
  local card, ease, at = answer:match("^(%d+):(%d):(%d+):")
  return card, tonumber(ease), tonumber(at)
end

-- data: AnkiCircleData or nil; db: AnkiCircleDB (changed in place).
function Session.new(data, db)
  db.answers = db.answers or {}
  local self = setmetatable({ data = data, db = db, queue = {}, waiting = {} }, Session)
  local ack = data and tonumber(data.ack) or 0
  local kept, pending = {}, {}
  for _, answer in ipairs(db.answers) do
    local card, _, at = answerParts(answer)
    if at and at > ack then
      kept[#kept + 1] = answer
      pending[card] = true
    end
  end
  db.answers = kept
  for _, card in ipairs(data and data.cards or {}) do
    if not pending[card.id] then self.queue[#self.queue + 1] = card end
  end
  return self
end

-- How many cards are left, by kind. A card waiting on a learning step counts as learning.
function Session:counts()
  local counts = { new = 0, learning = #self.waiting, review = 0 }
  for _, card in ipairs(self.queue) do
    counts[card.kind] = (counts[card.kind] or 0) + 1
  end
  return counts
end

function Session:left()
  return #self.queue + #self.waiting
end

-- The next card: a learning card that's due again first, as in Anki. Returns
-- nil and the seconds until the next waiting card when only those are left.
function Session:next(now)
  local soonest
  for index, entry in ipairs(self.waiting) do
    if entry.due <= now then
      table.remove(self.waiting, index)
      return entry.card
    end
    soonest = math.min(soonest or entry.due, entry.due)
  end
  if self.queue[1] then return table.remove(self.queue, 1) end
  return nil, soonest and (soonest - now) or nil
end

function Session:show(card, now)
  self.card, self.shownAt, self.result, self.grade = card, now, nil, nil
end

-- Checks what was typed. Right is Good and wrong is Again until the next card.
function Session:check(typed, now, serverTime)
  self.result = Reading.check(typed, self.card.accepted or {})
  self.grade = self.result.correct and GOOD or AGAIN
  self.taken = now - self.shownAt
  self.answeredAt = serverTime
  return self.result
end

-- Turns over a card from an untyped deck. Nothing is typed: setGrade gives its grade.
function Session:turn(now, serverTime)
  self.result = { untyped = true, expected = (self.card.accepted or {})[1] or "" }
  self.taken = now - self.shownAt
  self.answeredAt = serverTime
end

-- Hard (2) or Easy (4) instead of Good, for a right answer. Any grade for a
-- card that was turned over.
function Session:setGrade(ease)
  if self.result and (self.result.correct or self.result.untyped) then self.grade = ease end
end

-- Keeps the answer for Anki. Again brings a card back after its learning step,
-- if that's before Anki's day ends. A card turned over and not yet graded has
-- no answer to keep.
function Session:commit(now, serverTime)
  if not (self.card and self.result and self.grade) then return end
  local card = self.card
  local lastAt = tonumber(self.db.lastAt) or 0
  local at = math.max(lastAt + 1, self.answeredAt * 1000)
  self.db.lastAt = string.format("%.0f", at)
  self.db.answers[#self.db.answers + 1] =
    string.format("%s:%d:%.0f:%.0f:%s", card.id, self.grade, at, self.taken * 1000, card.last or "0")
  if self.grade == AGAIN and card.again and serverTime + card.again < (self.data.dayEnds or 0) then
    self.waiting[#self.waiting + 1] = { card = card, due = now + card.again }
  end
  self.card, self.result, self.grade = nil, nil, nil
end

return Session
