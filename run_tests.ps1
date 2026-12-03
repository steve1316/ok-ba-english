# Runs every tests\Test*.py in one process. The release workflow will call this script rather than repeat the loop.
$env:PYTHONIOENCODING = 'UTF-8'

$modules = @(Get-ChildItem -LiteralPath tests -Filter "Test*.py" | Sort-Object Name | ForEach-Object { "tests.$($_.BaseName)" })
Write-Host "Running $($modules.Count) modules"
python -u -m unittest -v $modules
if ($LASTEXITCODE -ne 0) { Write-Host "FAILED"; exit 1 }
Write-Host "All tests passed"
