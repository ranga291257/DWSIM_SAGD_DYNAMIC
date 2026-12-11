# Keeps Windows from sleeping while background simulation work runs.
# Uses SetThreadExecutionState (a per-process request; no power settings are changed).
# Ends when: out\STOP_KEEP_AWAKE exists, or MaxHours have passed, or this process is stopped.
param([double]$MaxHours = 10)
Add-Type -Namespace Win32 -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
$ES_CONTINUOUS = [uint32]2147483648; $ES_SYSTEM = [uint32]1
$stop = Join-Path (Split-Path $PSScriptRoot -Parent) 'out\STOP_KEEP_AWAKE'
$end = (Get-Date).AddHours($MaxHours)
[void][Win32.Power]::SetThreadExecutionState($ES_CONTINUOUS -bor $ES_SYSTEM)
while ((Get-Date) -lt $end -and -not (Test-Path $stop)) { Start-Sleep -Seconds 30; [void][Win32.Power]::SetThreadExecutionState($ES_CONTINUOUS -bor $ES_SYSTEM) }
[void][Win32.Power]::SetThreadExecutionState($ES_CONTINUOUS)
