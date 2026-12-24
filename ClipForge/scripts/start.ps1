param([switch]$NoBrowser)
$root = Split-Path -Parent $PSScriptRoot
$options = @()
if ($NoBrowser) { $options += '--no-browser' }
& (Join-Path $root "START-CLIPPER.bat") @options
exit $LASTEXITCODE
