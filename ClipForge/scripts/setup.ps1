param([switch]$NoBrowser)
$root = Split-Path -Parent $PSScriptRoot
$options = @()
if ($NoBrowser) { $options += '--no-browser' }
& (Join-Path $root "REPAIR-CLIPPER.bat") @options
exit $LASTEXITCODE
