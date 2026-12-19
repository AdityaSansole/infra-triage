# Run from a normal user PowerShell. Installation is explicit and per-user.
param(
    [ValidateSet("Install","Start","Stop","Status","Remove")]
    [string]$Action = "Status",
    [switch]$FullStack,
    [switch]$Docker,
    [switch]$Logs,
    [switch]$Notify,
    [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,99}$')]
    [string[]]$Linux
)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent()
$jobs = @("monitor")
if ($FullStack) { $jobs += @("api","dashboard") }
foreach ($job in $jobs) {
    $name = "InfraTriage-" + $user.User.Value
    if ($job -ne "monitor") { $name += "-" + $job }
    if ($Action -eq "Install") {
        if ($Logs -and !$Docker) {throw "Use -Logs with -Docker"}
        $exe = Join-Path (Split-Path (Get-Command python.exe).Source) "pythonw.exe"
        if (!(Test-Path -LiteralPath $exe)) { throw "Activate a Python installation with pythonw.exe" }
        $options = @("-m","copilot")
        if ($Docker) { $options += "--docker" }
        if ($Logs) { $options += "--logs" }
        if ($Notify) { $options += "--notify" }
        foreach ($server in $Linux) { $options += @("--linux",$server) }
        if ($job -ne "monitor") { $options = @("-m","infrastructure.windowless",$job) }
        $task = New-ScheduledTaskAction -Execute $exe -Argument ($options -join " ") -WorkingDirectory $root
        $when = New-ScheduledTaskTrigger -AtLogOn -User $user.Name
        $who = New-ScheduledTaskPrincipal -UserId $user.Name -LogonType Interactive -RunLevel Limited
        $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
        Register-ScheduledTask -TaskName $name -Action $task -Trigger $when -Principal $who -Settings $settings
        Start-ScheduledTask -TaskName $name
    } elseif ($Action -eq "Start") {
        Start-ScheduledTask -TaskName $name
    } elseif ($Action -eq "Stop") {
        Stop-ScheduledTask -TaskName $name
    } elseif ($Action -eq "Remove") {
        Stop-ScheduledTask -TaskName $name
        Unregister-ScheduledTask -TaskName $name -Confirm:$false
    } else {
        Get-ScheduledTask -TaskName $name | Select-Object TaskName,State
    }
}
