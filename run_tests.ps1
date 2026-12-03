# Runs every tests\Test*.py in its own process, since ok-script's singleton cannot be initialised twice in one process.
$env:PYTHONIOENCODING = 'UTF-8'

$modules = @(Get-ChildItem -LiteralPath tests -Filter "Test*.py" | Sort-Object Name | ForEach-Object { "tests.$($_.BaseName)" })
Write-Host "Running $($modules.Count) modules"
$failed = @()
foreach ($module in $modules) {
    python -u -m unittest -v $module
    if ($LASTEXITCODE -ne 0) { $failed += $module }
}
if ($failed.Count -gt 0) { Write-Host "FAILED: $($failed -join ', ')"; exit 1 }
Write-Host "All tests passed"
