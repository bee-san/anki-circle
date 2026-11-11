# Copies the WoW addon and the Anki add-on into place. Run it again after a change.
# Cards.lua, the addon's Audio folder and the add-on's user_files are left as they are.
param(
  [string]$Wow = "C:\Program Files (x86)\World of Warcraft\_forever_",
  [string]$Anki = "$env:APPDATA\Anki2\addons21"
)
$ErrorActionPreference = "Stop"

robocopy "$PSScriptRoot\wow\AnkiCircle" "$Wow\Interface\AddOns\AnkiCircle" /E /XF Cards.lua /XD Audio /NFL /NDL /NJH /NJS | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Couldn't copy the WoW addon to $Wow (robocopy $LASTEXITCODE)." }
robocopy "$PSScriptRoot\anki\anki_circle" "$Anki\anki_circle" /E /XD __pycache__ user_files /NFL /NDL /NJH /NJS | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Couldn't copy the Anki add-on to $Anki (robocopy $LASTEXITCODE)." }
$global:LASTEXITCODE = 0

Write-Output "Installed. Restart Anki, then log in to WoW or type /reload."
