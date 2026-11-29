$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$payload = Join-Path $PSScriptRoot 'payload'
$nsis = Join-Path ${env:ProgramFiles(x86)} 'NSIS\makensis.exe'
if (!(Test-Path $nsis)) { throw 'NSIS non installe sur la machine de compilation' }
# Only the build machine needs Python/pip and Internet. The installer is offline.
# Never leave an old installer at the expected output path after a failed build.
$output = Join-Path (Split-Path $PSScriptRoot) 'Raptor-Link-Setup-0.4.3-RC.exe'
if (Test-Path $output) { Remove-Item $output -Force }
if (Test-Path $payload) { Remove-Item $payload -Recurse -Force }
Copy-Item '..\RaptorLink' $payload -Recurse
try {
    py -3.13 -m pip --isolated install --only-binary=:all: --platform win_amd64 --implementation cp --python-version 3.13 --abi cp313 --target "$payload\runtime\Lib" PySide6==6.8.3 paho-mqtt==2.1.0
    if ($LASTEXITCODE -ne 0) { throw 'Echec de la preparation des dependances' }
    & "$payload\runtime\python.exe" "$payload\verify_dependencies.py"
    if ($LASTEXITCODE -ne 0) { throw 'Dependances embarquees invalides' }
    & $nsis '/DAPPDIR=payload' '/DOUTPUT=..\Raptor-Link-Setup-0.4.3-RC.exe' 'installer.nsi'
    if ($LASTEXITCODE -ne 0 -or !(Test-Path $output)) { throw 'Compilation NSIS echouee' }
    Get-FileHash $output -Algorithm SHA256
} finally {
    if (Test-Path $payload) { Remove-Item $payload -Recurse -Force }
}
