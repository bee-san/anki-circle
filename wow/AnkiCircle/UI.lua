-- The circle on the screen and the card window it opens, built from the game's
-- own templates so they look like part of WoW: the minimap button's ring,
-- ButtonFrameTemplate (a portrait window), InputBoxTemplate and
-- UIPanelButtonTemplate.
local ADDON, ns = ...
local Kana, Session = ns.Kana, ns.Session

local FOLDER = "Interface\\AddOns\\" .. ADDON .. "\\"
local MINCHO = FOLDER .. "Fonts\\HinaMincho-Regular.ttf"
local GOTHIC = FOLDER .. "Fonts\\MPLUS1p-Regular.ttf"
local PORTRAIT = "Interface\\Icons\\INV_Misc_Book_09"

local WIDTH, HEIGHT = 392, 480
-- The text column: centred in the 382 px inset, with 28 px on the right for the
-- scroll bar, so (382 - CONTENT) / 2 + CONTENT + 28 = 382.
local CONTENT = 326

local GOLD = "|cffffd100"
local RIGHT = "|cff33e05a"
local WRONG = "|cffff4a3d"
local DIM = "|cff9a9a9a"
local COUNT = { new = "|cff6cb6ff", learning = "|cffff7a6b", review = "|cff5fd47a" }
local GRADES = { [1] = "Again", [2] = "Hard", [3] = "Good", [4] = "Easy" }

local session, circle, window
local soundHandle

local function setFont(fontString, path, size, r, g, b)
  fontString:SetFont(path, size, "")
  fontString:SetShadowOffset(1, -1)
  fontString:SetShadowColor(0, 0, 0, 1)
  if r then fontString:SetTextColor(r, g, b) end
end

local function text(parent, path, size, r, g, b)
  local fontString = parent:CreateFontString(nil, "ARTWORK")
  setFont(fontString, path, size, r, g, b)
  return fontString
end

local function plural(count, one, many)
  return count .. " " .. (count == 1 and one or many)
end

-- Typed text can hold "|", which starts an escape sequence in WoW's text.
local function escaped(s)
  return (s:gsub("|", "||"))
end

local function parts(list, same, different)
  local out = {}
  for _, part in ipairs(list) do
    out[#out + 1] = (part.same and same or different) .. escaped(part.text) .. "|r"
  end
  return table.concat(out)
end

local function countsLine()
  local counts = session:counts()
  return string.format("%s%d|r new  ·  %s%d|r learning  ·  %s%d|r review",
    COUNT.new, counts.new, COUNT.learning, counts.learning, COUNT.review, counts.review)
end

-- The circle -----------------------------------------------------------------

local function refreshCircle()
  local left = session:left()
  circle.count:SetText(left)
  if left > 0 then
    circle.count:SetTextColor(1, 0.82, 0)
  else
    circle.count:SetTextColor(0.55, 0.55, 0.55)
  end
end

local function circleTooltip(self)
  GameTooltip:SetOwner(self, "ANCHOR_LEFT")
  GameTooltip:AddLine("Anki")
  local data = AnkiCircleData
  if not data then
    GameTooltip:AddLine("No cards from Anki yet. Open Anki, then type /reload.", 1, 1, 1, true)
  elseif data.problem then
    GameTooltip:AddLine(data.problem, 1, 1, 1, true)
  elseif session:left() == 0 then
    GameTooltip:AddLine("Nothing due", 1, 1, 1)
  else
    GameTooltip:AddLine(countsLine(), 1, 1, 1)
  end
  GameTooltip:AddLine("Drag to move", 0.6, 0.6, 0.6)
  GameTooltip:Show()
end

local function buildCircle(db)
  local button = CreateFrame("Button", "AnkiCircleButton", UIParent)
  button:SetSize(31, 31)
  button:SetScale(1.7)
  button:SetFrameStrata("MEDIUM")
  button:SetClampedToScreen(true)
  button:SetMovable(true)
  button:RegisterForClicks("LeftButtonUp")
  button:RegisterForDrag("LeftButton")
  button:SetHighlightTexture("Interface\\Minimap\\UI-Minimap-ZoomButton-Highlight")

  local background = button:CreateTexture(nil, "BACKGROUND")
  background:SetTexture("Interface\\Minimap\\UI-Minimap-Background")
  background:SetSize(20, 20)
  background:SetPoint("TOPLEFT", 7, -5)

  local border = button:CreateTexture(nil, "OVERLAY")
  border:SetTexture("Interface\\Minimap\\MiniMap-TrackingBorder")
  border:SetSize(53, 53)
  border:SetPoint("TOPLEFT")

  button.count = button:CreateFontString(nil, "ARTWORK", "GameFontNormal")
  button.count:SetPoint("CENTER", background, "CENTER", 0, 0)

  local point = db.point
  if point then
    button:SetPoint(point[1], UIParent, point[2], point[3], point[4])
  else
    button:SetPoint("RIGHT", UIParent, "RIGHT", -40, 120)
  end
  button:SetScript("OnDragStart", function(self)
    GameTooltip:Hide()
    self:StartMoving()
  end)
  button:SetScript("OnDragStop", function(self)
    self:StopMovingOrSizing()
    local p, _, relative, x, y = self:GetPoint()
    db.point = { p, relative, x, y }
  end)
  button:SetScript("OnClick", function() ns.toggle() end)
  button:SetScript("OnEnter", circleTooltip)
  button:SetScript("OnLeave", function() GameTooltip:Hide() end)
  return button
end

-- The card window ------------------------------------------------------------

local function button(parent, label, width)
  local b = CreateFrame("Button", nil, parent, "UIPanelButtonTemplate")
  b:SetSize(width or 96, 22)
  b:SetText(label)
  return b
end

local function buildWindow()
  local f = CreateFrame("Frame", "AnkiCircleWindow", UIParent, "ButtonFrameTemplate")
  f:SetSize(WIDTH, HEIGHT)
  f:SetPoint("CENTER")
  f:SetFrameStrata("DIALOG")
  f:SetToplevel(true)
  f:SetClampedToScreen(true)
  f:SetMovable(true)
  f:EnableMouse(true)
  f:RegisterForDrag("LeftButton")
  f:SetScript("OnDragStart", f.StartMoving)
  f:SetScript("OnDragStop", f.StopMovingOrSizing)
  f:Hide()
  if f.SetTitle then f:SetTitle("Anki") end
  if f.SetPortraitToAsset then f:SetPortraitToAsset(PORTRAIT) end
  tinsert(UISpecialFrames, "AnkiCircleWindow")

  local inset = f.Inset
  inset:ClearAllPoints()
  inset:SetPoint("TOPLEFT", 4, -60)
  inset:SetPoint("BOTTOMRIGHT", -6, 26)

  -- The strip above the inset: how the answer went, and what's left.
  f.result = text(f, GOTHIC, 14, 1, 1, 1)
  f.result:SetPoint("TOPLEFT", 70, -38)
  f.counts = text(f, GOTHIC, 13, 1, 1, 1)
  f.counts:SetPoint("TOPRIGHT", -14, -38)

  f.expression = text(inset, MINCHO, 44, 1, 0.965, 0.878)
  f.expression:SetWidth(CONTENT + 30)
  f.expression:SetMaxLines(2)

  f.hint = text(inset, GOTHIC, 13, 0.6, 0.6, 0.6)
  f.hint:SetPoint("TOP", f.expression, "BOTTOM", 0, -6)
  f.hint:SetWidth(CONTENT)

  -- The reading box. It keeps the keyboard after the reveal, unseen, so Enter,
  -- 1, 2 and 4 still work there.
  local box = CreateFrame("EditBox", nil, inset, "InputBoxTemplate")
  box:SetSize(240, 32)
  box:SetAutoFocus(false)
  box:SetFont(GOTHIC, 20, "")
  box:SetJustifyH("CENTER")
  box:SetTextInsets(6, 6, 0, 0)
  f.placeholder = text(box, GOTHIC, 14, 0.44, 0.44, 0.44)
  f.placeholder:SetPoint("CENTER")
  f.placeholder:SetText("Reading")
  f.box = box

  -- The reveal: one centred column under the expression.
  local row = CreateFrame("Frame", nil, inset)
  row:SetSize(CONTENT, 30)
  row:SetPoint("TOP", f.expression, "BOTTOM", 0, -6)
  f.row = row
  f.reading = text(row, GOTHIC, 22, 1, 0.82, 0)
  f.reading:SetPoint("CENTER")
  f.pitch = text(row, GOTHIC, 13, 0.6, 0.6, 0.6)
  f.pitch:SetPoint("LEFT", f.reading, "RIGHT", 8, 0)
  local play = CreateFrame("Button", nil, row, "UIPanelButtonTemplate")
  play:SetSize(26, 22)
  play:SetText("♪")
  play:GetFontString():SetFont(GOTHIC, 13, "")
  play:SetScript("OnEnter", function(self)
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    GameTooltip:AddLine("Play audio")
    GameTooltip:Show()
  end)
  play:SetScript("OnLeave", function() GameTooltip:Hide() end)
  f.play = play

  local diffBox = CreateFrame("Frame", nil, inset)
  diffBox:SetSize(CONTENT, 52)
  local diffBackground = diffBox:CreateTexture(nil, "BACKGROUND")
  diffBackground:SetAllPoints()
  diffBackground:SetColorTexture(0.08, 0.08, 0.094, 1)
  local typedLabel = text(diffBox, GOTHIC, 12, 0.6, 0.6, 0.6)
  typedLabel:SetPoint("TOPLEFT", 12, -8)
  typedLabel:SetText("Typed")
  local answerLabel = text(diffBox, GOTHIC, 12, 0.6, 0.6, 0.6)
  answerLabel:SetPoint("TOPLEFT", 12, -30)
  answerLabel:SetText("Answer")
  f.typed = text(diffBox, GOTHIC, 17, 0.91, 0.91, 0.91)
  f.typed:SetPoint("LEFT", typedLabel, "LEFT", 64, 0)
  f.expected = text(diffBox, GOTHIC, 17, 0.6, 0.6, 0.6)
  f.expected:SetPoint("LEFT", answerLabel, "LEFT", 64, 0)
  f.diffBox = diffBox

  f.divider = inset:CreateTexture(nil, "ARTWORK")
  f.divider:SetColorTexture(0.43, 0.34, 0.07, 1)
  f.divider:SetSize(CONTENT, 1)

  local scroll = CreateFrame("ScrollFrame", nil, inset, "UIPanelScrollFrameTemplate")
  local child = CreateFrame("Frame", nil, scroll)
  child:SetSize(CONTENT, 10)
  scroll:SetScrollChild(child)
  f.scroll, f.child = scroll, child
  local function block(size, r, g, b)
    local fontString = text(child, GOTHIC, size, r, g, b)
    fontString:SetWidth(CONTENT)
    fontString:SetJustifyH("LEFT")
    fontString:SetSpacing(3)
    return fontString
  end
  f.definition = block(14, 0.914, 0.886, 0.812)
  f.sentence = block(16, 0.914, 0.886, 0.812)
  f.translation = block(13, 0.6, 0.6, 0.6)
  f.frequency = block(12, 0.6, 0.6, 0.6)

  -- Shown when there's no card.
  f.message = text(inset, GOTHIC, 14, 0.6, 0.6, 0.6)
  f.message:SetPoint("CENTER")
  f.message:SetWidth(CONTENT)

  -- The button bar.
  f.dontKnow = button(f, "Don’t know")
  f.dontKnow:SetPoint("BOTTOMLEFT", 6, 3)
  f.check = button(f, "Check")
  f.check:SetPoint("BOTTOMRIGHT", -8, 3)
  f.hard = button(f, "Hard", 72)
  f.hard:SetPoint("BOTTOMLEFT", 6, 3)
  f.easy = button(f, "Easy", 72)
  f.easy:SetPoint("LEFT", f.hard, "RIGHT", 4, 0)
  f.next = button(f, "Next")
  f.next:SetPoint("BOTTOMRIGHT", -8, 3)
  -- For a card from an untyped deck: turn it over, then grade it.
  f.show = button(f, "Show answer", 110)
  f.show:SetPoint("BOTTOMRIGHT", -8, 3)
  f.grades = {}
  for ease, label in ipairs(GRADES) do
    local grade = button(f, label, 90)
    if ease == 1 then
      grade:SetPoint("BOTTOMLEFT", 6, 3)
    else
      grade:SetPoint("LEFT", f.grades[ease - 1], "RIGHT", 4, 0)
    end
    f.grades[ease] = grade
  end
  return f
end

-- Laying out each state --------------------------------------------------------

local function hideAll(f)
  for _, region in ipairs({ f.expression, f.hint, f.box, f.row, f.pitch, f.play, f.diffBox, f.divider,
    f.scroll, f.message, f.dontKnow, f.check, f.hard, f.easy, f.next, f.show }) do
    region:Hide()
  end
  for _, grade in ipairs(f.grades) do grade:Hide() end
  f.result:SetText("")
end

-- The box keeps the keyboard, unseen, so its keys still work.
local function keysOnly(f)
  f.box:SetText("")
  f.box:SetAlpha(0)
  f.box:EnableMouse(false)
  f.box:Show()
  f.box:SetFocus()
end

local function showMessage(f, message)
  hideAll(f)
  f.message:SetText(message)
  f.message:Show()
  f.box:ClearFocus()
end

local function showFront(f, card)
  hideAll(f)
  f.counts:SetText(countsLine())
  f.expression:ClearAllPoints()
  f.expression:SetPoint("CENTER", f.Inset, "CENTER", 0, 50)
  f.expression:SetText(card.expression)
  f.expression:Show()
  if card.hint and card.hint ~= "" then
    f.hint:SetText(card.hint)
    f.hint:Show()
  end
  f.box:ClearAllPoints()
  f.box:SetPoint("CENTER", f.Inset, "CENTER", 0, -50)
  if card.untyped then
    keysOnly(f)
    f.show:Show()
    return
  end
  f.box:SetAlpha(1)
  f.box:EnableMouse(true)
  f.box:SetText("")
  f.placeholder:Show()
  f.box:Show()
  f.box:SetFocus()
  f.dontKnow:Show()
  f.check:Show()
end

local function playAudio(card)
  if soundHandle then StopSound(soundHandle) end
  soundHandle = nil
  if card.audio then
    local willPlay, handle = PlaySoundFile(FOLDER .. "Audio\\" .. card.audio, "Master")
    if willPlay then soundHandle = handle end
  end
end

local function fillScroll(f, card)
  local y = 0
  for _, entry in ipairs({
    { f.definition, card.definition },
    { f.sentence, (card.sentence or ""):gsub("\1", GOLD):gsub("\2", "|r") },
    { f.translation, card.translation },
    { f.frequency, card.frequency },
  }) do
    local fontString, value = entry[1], entry[2]
    if value and value ~= "" then
      fontString:ClearAllPoints()
      fontString:SetPoint("TOPLEFT", 0, -y)
      fontString:SetText(value)
      fontString:Show()
      y = y + fontString:GetStringHeight() + 12
    else
      fontString:Hide()
    end
  end
  f.child:SetHeight(math.max(y, 1))
  f.scroll:SetVerticalScroll(0)
  f.scroll:Show()
end

local function showGrade(f)
  local result = session.result
  if result.correct then
    f.result:SetText(RIGHT .. "Correct|r" .. DIM .. "  ·  " .. GRADES[session.grade] .. "|r")
  else
    f.result:SetText(WRONG .. "Wrong|r" .. DIM .. "  ·  Again|r")
  end
end

local function showBack(f, card)
  local result = session.result
  hideAll(f)
  if not result.untyped then showGrade(f) end
  f.counts:SetText(countsLine())
  f.expression:ClearAllPoints()
  f.expression:SetPoint("TOP", f.Inset, "TOP", 0, -14)
  f.expression:SetText(card.expression)
  f.expression:Show()

  f.reading:SetText(card.reading ~= "" and card.reading or escaped(result.expected))
  f.row:Show()
  local after = f.reading
  if card.pitch and card.pitch ~= "" then
    f.pitch:SetText("[" .. card.pitch .. "]")
    f.pitch:Show()
    after = f.pitch
  end
  if card.audio then
    f.play:ClearAllPoints()
    f.play:SetPoint("LEFT", after, "RIGHT", 8, 0)
    f.play:SetScript("OnClick", function() playAudio(card) end)
    f.play:Show()
  end

  local above = f.row
  if not (result.correct or result.untyped) then
    f.typed:SetText(result.typed == "" and DIM .. "—|r" or parts(result.typedParts, "|cffe8e8e8", WRONG))
    f.expected:SetText(parts(result.expectedParts, DIM, GOLD))
    f.diffBox:ClearAllPoints()
    f.diffBox:SetPoint("TOP", f.row, "BOTTOM", 0, -8)
    f.diffBox:Show()
    above = f.diffBox
  end
  f.divider:ClearAllPoints()
  f.divider:SetPoint("TOP", above, "BOTTOM", 0, -12)
  f.divider:Show()
  f.scroll:ClearAllPoints()
  f.scroll:SetPoint("TOPLEFT", f.divider, "BOTTOMLEFT", 0, -10)
  f.scroll:SetPoint("BOTTOMRIGHT", f.Inset, "BOTTOMRIGHT", -28, 8)
  fillScroll(f, card)

  keysOnly(f)
  if result.untyped then
    for _, grade in ipairs(f.grades) do grade:Show() end
  else
    if result.correct then
      f.hard:Show()
      f.easy:Show()
    end
    f.next:Show()
  end
  playAudio(card)
end

-- Moving through the cards -----------------------------------------------------

local function nextCard()
  local f = window
  session:commit(GetTime(), GetServerTime())
  local card, wait = session:next(GetTime())
  refreshCircle()
  if card then
    session:show(card, GetTime())
    showFront(f, card)
    return
  end
  f.counts:SetText(countsLine())
  local data = AnkiCircleData
  if not data then
    showMessage(f, "No cards from Anki yet.\nOpen Anki, then type /reload.")
  elseif data.problem then
    showMessage(f, data.problem)
  elseif wait then
    showMessage(f, wait < 60 and "Next card in under a minute"
      or "Next card in " .. plural(math.ceil(wait / 60), "minute", "minutes"))
    C_Timer.After(wait + 0.5, function()
      if f:IsShown() and not session.card then nextCard() end
    end)
  else
    showMessage(f, "Nothing due\n\n" .. DIM .. "Answers go to Anki when you log out or /reload.|r")
  end
end

local function check(dontKnow)
  if not session.card or session.result then return end
  local typed = dontKnow and "" or Kana.toKana(window.box:GetText(), true)
  session:check(typed, GetTime(), GetServerTime())
  showBack(window, session.card)
end

local function setGrade(ease)
  session:setGrade(ease)
  if session.result then showGrade(window) end
end

-- A card from an untyped deck: Enter or Space turns it over, then 1 to 4 grade
-- it and move on, and Enter or Space is Good, as in Anki.
local function turn()
  if not session.card or session.result then return end
  session:turn(GetTime(), GetServerTime())
  showBack(window, session.card)
end

local function grade(ease)
  session:setGrade(ease)
  nextCard()
end

local function wire(f)
  local box = f.box
  box:SetScript("OnTextChanged", function(self, userInput)
    local current = self:GetText()
    local typing = not session.result and not (session.card and session.card.untyped)
    f.placeholder:SetShown(current == "" and typing)
    if userInput and typing then
      local converted = Kana.toKana(current, false)
      if converted ~= current then self:SetText(converted) end
    end
  end)
  box:SetScript("OnEnterPressed", function()
    local result = session.result
    if not result then
      if session.card and session.card.untyped then turn() else check(false) end
    elseif result.untyped then
      grade(3)
    else
      nextCard()
    end
  end)
  box:SetScript("OnChar", function(self, char)
    local result = session.result
    if not (result or (session.card and session.card.untyped)) then return end
    self:SetText("")
    if not result then
      if char == " " then turn() end
    elseif result.untyped then
      local ease = char == " " and 3 or tonumber(char)
      if GRADES[ease] then grade(ease) end
    elseif char == "1" or char == "2" then
      nextCard()
    elseif char == "4" then
      setGrade(4)
    end
  end)
  box:SetScript("OnEscapePressed", function() f:Hide() end)
  f:SetScript("OnMouseDown", function() if session.card then box:SetFocus() end end)
  f.check:SetScript("OnClick", function() check(false) end)
  f.dontKnow:SetScript("OnClick", function() check(true) end)
  f.hard:SetScript("OnClick", function() setGrade(2) end)
  f.easy:SetScript("OnClick", function() setGrade(4) end)
  f.next:SetScript("OnClick", nextCard)
  f.show:SetScript("OnClick", turn)
  for ease, gradeButton in ipairs(f.grades) do
    gradeButton:SetScript("OnClick", function() grade(ease) end)
  end
  f:SetScript("OnShow", function()
    if session.card and session.result then
      showBack(f, session.card)
    elseif session.card then
      showFront(f, session.card)
    else
      nextCard()
    end
  end)
  f:SetScript("OnHide", function()
    -- A revealed card's answer is kept; one not yet checked waits for next time.
    if session.result then session:commit(GetTime(), GetServerTime()) end
    if soundHandle then StopSound(soundHandle) end
    box:ClearFocus()
    refreshCircle()
  end)
end

function ns.toggle()
  if window:IsShown() then window:Hide() else window:Show() end
end

-- Starting up ------------------------------------------------------------------

local events = CreateFrame("Frame")
events:RegisterEvent("ADDON_LOADED")
events:RegisterEvent("PLAYER_LOGOUT")
events:SetScript("OnEvent", function(_, event, name)
  if event == "ADDON_LOADED" and name == ADDON then
    AnkiCircleDB = AnkiCircleDB or {}
    session = Session.new(AnkiCircleData, AnkiCircleDB)
    circle = buildCircle(AnkiCircleDB)
    window = buildWindow()
    wire(window)
    refreshCircle()
  elseif event == "PLAYER_LOGOUT" and session and session.result then
    session:commit(GetTime(), GetServerTime())
  end
end)

SLASH_ANKICIRCLE1 = "/anki"
SlashCmdList.ANKICIRCLE = function() ns.toggle() end
