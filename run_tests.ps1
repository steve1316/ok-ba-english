# Runs every tests\Test*.py in its own process, since ok-script's singleton cannot be initialised twice in one process.
# Several run at once. A busy PC can push a timing test past its wait, so a module that fails is run once more on its own.
param([ValidateRange(1, 32)][int]$Jobs = 3)

$env:PYTHONIOENCODING = 'UTF-8'
$logs = 'logs\tests'
New-Item -ItemType Directory -Force $logs | Out-Null

# Starts one module's tests in the background, with its output kept in $logs.
function Start-Module([string]$module) {
    $run = Start-Process python -ArgumentList '-u', '-m', 'unittest', '-v', $module -NoNewWindow -PassThru `
        -RedirectStandardOutput "$logs\$module.out.log" -RedirectStandardError "$logs\$module.log"
    $null = $run.Handle  # Without this, Windows PowerShell loses the exit code.
    return $run
}

# Waits for a started module, prints its logs and says whether it passed.
function Complete-Module([string]$module, $run) {
    $run.WaitForExit()
    Get-Content "$logs\$module.out.log", "$logs\$module.log" -Encoding UTF8 | Write-Host
    return $run.ExitCode -eq 0
}

# TestPages is by far the slowest, so it starts first rather than running on alone at the end.
$modules = @(Get-ChildItem -LiteralPath tests -Filter "Test*.py" | Sort-Object { $_.BaseName -ne 'TestPages' }, Name | ForEach-Object { "tests.$($_.BaseName)" })
Write-Host "Running $($modules.Count) modules, $Jobs at a time"
$queue = [System.Collections.Generic.Queue[string]]::new([string[]]$modules)
$running = @{}
$failed = @()
while ($queue.Count -gt 0 -or $running.Count -gt 0) {
    while ($queue.Count -gt 0 -and $running.Count -lt $Jobs) {
        $module = $queue.Dequeue()
        $running[$module] = Start-Module $module
    }
    Start-Sleep -Milliseconds 200
    foreach ($module in @($running.Keys | Where-Object { $running[$_].HasExited })) {
        if (-not (Complete-Module $module $running[$module])) { $failed += $module }
        $running.Remove($module)
    }
}

$stillFailed = @()
foreach ($module in $failed) {
    Write-Host "Running $module again on its own"
    if (-not (Complete-Module $module (Start-Module $module))) { $stillFailed += $module }
}
if ($stillFailed.Count -gt 0) { Write-Host "FAILED: $($stillFailed -join ', ')"; exit 1 }
if ($failed.Count -gt 0) { Write-Host "Passed only when run alone: $($failed -join ', ')" }
Write-Host "All tests passed"
