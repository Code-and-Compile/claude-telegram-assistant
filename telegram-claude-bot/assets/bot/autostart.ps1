# Starts the bot when you sign in to Windows.  Turn it off again with:  .\autostart.ps1 -Off
param([string]$Name = "Telegram assistant", [switch]$Off)
$link = Join-Path ([Environment]::GetFolderPath("Startup")) "$Name.lnk"
if ($Off) {
    if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link }
    "Automatic start is OFF."
    return
}
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
$s.TargetPath = Join-Path $PSScriptRoot "start-bot.bat"
$s.WorkingDirectory = $PSScriptRoot
$s.WindowStyle = 7  # minimised
$s.Description = "Starts the Telegram assistant"
$s.Save()
$check = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
if ((Test-Path -LiteralPath $link) -and (Test-Path -LiteralPath $check.TargetPath)) { "Automatic start is ON: $link" } else { "Something went wrong." }
