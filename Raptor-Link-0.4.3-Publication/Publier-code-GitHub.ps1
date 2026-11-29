$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$branch = 'release/0.4.3-mqtt'
$repo = 'https://github.com/Inter-Raptor/Raptor-Link.git'
if (!(Get-Command git -ErrorAction SilentlyContinue)) { throw 'Git for Windows requis : https://git-scm.com/download/win' }
function Invoke-Git { & git @args; if ($LASTEXITCODE -ne 0) { throw "Git a echoue : $args" } }
$work = Join-Path $env:TEMP ('RaptorLink-publication-' + [guid]::NewGuid().ToString('N'))
Write-Host 'Ce script transfere uniquement le candidat sur la branche de test. Il ne publie pas de release et ne modifie pas main.'
if ((Read-Host 'Ecrire OUI pour poursuivre') -cne 'OUI') { return }
Invoke-Git clone --single-branch --branch $branch $repo $work
try {
    Push-Location $work
    $project = Join-Path $work 'Raptor-Link-0.3.4-Projet'
    if (!(Test-Path '.github/workflows/build-043-release.yml')) { throw 'Workflow de compilation absent : arret.' }
    foreach ($folder in @('RaptorLink','raptor-build')) {
        $dest = Join-Path $project $folder
        if (!(Test-Path $dest)) { throw "Dossier absent : $dest" }
        Copy-Item (Join-Path $PSScriptRoot "$folder\*") $dest -Recurse -Force
    }
    foreach ($relative in @('RaptorLink/Configuration-Vivien.json','RaptorLink/PREVIEW-043','RaptorLink/demo-data','raptor-build/payload')) {
        $p = Join-Path $project $relative
        if (Test-Path $p) { Remove-Item -LiteralPath $p -Force -Recurse }
    }
    Get-ChildItem (Join-Path $project 'RaptorLink'),(Join-Path $project 'raptor-build') -Directory -Recurse -Filter '__pycache__' | Remove-Item -Recurse -Force
    Copy-Item (Join-Path $PSScriptRoot 'NOTES-0.4.3.md') (Join-Path $work 'NOTES-0.4.3.md') -Force
    Invoke-Git add -- Raptor-Link-0.3.4-Projet/RaptorLink Raptor-Link-0.3.4-Projet/raptor-build NOTES-0.4.3.md
    Invoke-Git diff --cached --stat
    if ((Read-Host 'Verifier les fichiers ci-dessus. Ecrire OUI pour envoyer a GitHub') -cne 'OUI') { return }
    & git diff --cached --quiet
    if ($LASTEXITCODE -eq 1) { Invoke-Git commit -m 'Prepare Raptor Link 0.4.3 release candidate' }
    elseif ($LASTEXITCODE -ne 0) { throw 'Impossible de verifier les modifications' }
    Invoke-Git push origin "HEAD:refs/heads/$branch"
    Write-Host 'Source transferee. Consulter GitHub Actions pour la compilation Windows.'
    Start-Process 'https://github.com/Inter-Raptor/Raptor-Link/actions'
} finally { Pop-Location; Write-Host "Copie de travail conservee : $work" }
