# Registers 3 daily Windows tasks that upload the next video from queue/ (local PC time).
# Run once:  powershell -ExecutionPolicy Bypass -File schedule_posts.ps1
# Remove:    Unregister-ScheduledTask -TaskName "TechPop Post*" -Confirm:$false
$root = $PSScriptRoot
$python = (Get-Command python).Source
$times = "08:37", "13:37", "20:07"
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1)
$i = 1
foreach ($t in $times) {
    $action = New-ScheduledTaskAction -Execute $python -Argument "-m src.reelqueue post" -WorkingDirectory $root
    $trigger = New-ScheduledTaskTrigger -Daily -At $t
    Register-ScheduledTask -TaskName "TechPop Post $i" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
    Write-Host "Registered TechPop Post $i at $t"
    $i++
}
