# Build a Windows application package. No local Python environment or installer SDK needed.
[CmdletBinding()]
param(
    [string]$OutputDir
)
$ErrorActionPreference = 'Stop'
$repo = (Get-Item -LiteralPath "$PSScriptRoot\..").FullName
if (-not $OutputDir) { $OutputDir = Join-Path $repo 'dist' }
. "$PSScriptRoot\Dependencies.ps1"
$tools = Initialize-AppDependencies -Root "$repo\build\setup-cache" -ForcePortable
$output = [IO.Directory]::CreateDirectory($OutputDir).FullName
$compiler = "$env:SystemRoot\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not [IO.File]::Exists($compiler)) { throw 'Building Setup.exe requires .NET Framework 4.x.' }
& $tools.Python -IB "$PSScriptRoot\package_setup.py" $tools.NodeDir $output $compiler
if ($LASTEXITCODE) { throw 'Could not build Setup.exe.' }
