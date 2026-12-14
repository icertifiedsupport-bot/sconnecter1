# Registers S.Connector Laptop Agent to auto-start silently on Windows logon
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$VbsPath = Join-Path $ScriptDir "autostart_windows.vbs"
$TaskName = "SConnectorLaptopAgent"

if (-not (Test-Path $VbsPath)) {
    Write-Error "Could not find $VbsPath"
}

$Action = New-ScheduledTaskAction -Execute "wscript.exe" -Argument "`"$VbsPath`""
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 0)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Starts S.Connector Laptop Agent silently at user logon" `
    -Force | Out-Null

Write-Host "Registered Task Scheduler job '$TaskName'. It will run silently on next logon."
