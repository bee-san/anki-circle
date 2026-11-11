-- A stand-in for the parts of WoW's API that UI.lua uses: enough to run the
-- addon outside the game, never to judge how it looks. Methods it doesn't
-- know do nothing.
Mock = { frames = {}, sounds = {}, timers = {}, now = 1000, server = 1794400000 }

local Region = {}
local function stub() end
local mt = {
  __index = function(_, key)
    local method = Region[key]
    if method ~= nil then return method end
    return stub
  end,
}

local function new(template)
  local region = setmetatable({ scripts = {}, shown = true, events = {}, template = template }, mt)
  Mock.frames[#Mock.frames + 1] = region
  if template == "ButtonFrameTemplate" then region.Inset = new() end
  if template == "UIPanelButtonTemplate" then region.fontString = new() end
  return region
end

function Region:SetText(text)
  self.text = text
  if self.scripts.OnTextChanged then self.scripts.OnTextChanged(self, false) end
end
function Region:GetText() return self.text or "" end
function Region:Show()
  local was = self.shown
  self.shown = true
  if not was and self.scripts.OnShow then self.scripts.OnShow(self) end
end
function Region:Hide()
  local was = self.shown
  self.shown = false
  if was and self.scripts.OnHide then self.scripts.OnHide(self) end
end
function Region:IsShown() return self.shown end
function Region:SetShown(shown) if shown then self:Show() else self:Hide() end end
function Region:SetScript(name, fn) self.scripts[name] = fn end
function Region:RegisterEvent(event) self.events[event] = true end
function Region:CreateTexture() return new() end
function Region:CreateFontString() return new() end
function Region:GetStringHeight() return 20 end
function Region:GetPoint() return "TOPLEFT", UIParent, "TOPLEFT", 100, -200 end
function Region:GetFontString() return self.fontString end
function Region:SetFocus() Mock.focus = self end
function Region:ClearFocus() if Mock.focus == self then Mock.focus = nil end end
function Region:SetTextColor(r, g, b) self.color = { r, g, b } end

function CreateFrame(_, name, _, template)
  local frame = new(template)
  if name then _G[name] = frame end
  return frame
end

UIParent = new()
GameTooltip = new()
UISpecialFrames = {}
SlashCmdList = {}
tinsert = table.insert
function GetTime() return Mock.now end
function GetServerTime() return Mock.server end
function PlaySoundFile(path)
  Mock.sounds[#Mock.sounds + 1] = path
  return true, #Mock.sounds
end
function StopSound() end
C_Timer = { After = function(seconds, fn) Mock.timers[#Mock.timers + 1] = { seconds = seconds, fn = fn } end }

-- Sends an event to every frame registered for it.
function Mock.fire(event, ...)
  for _, frame in ipairs(Mock.frames) do
    if frame.events[event] then frame.scripts.OnEvent(frame, event, ...) end
  end
end

-- Typing into an edit box, as WoW reports it.
function Mock.type(box, text)
  box.text = text
  box.scripts.OnTextChanged(box, true)
end
