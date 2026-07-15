<#
.SYNOPSIS
  Baut ein reproduzierbares STAGING-Verzeichnis (backend/.deploy/) mit dem exakten
  wwwroot-Layout fuer "func azure functionapp publish". Publish erfolgt danach AUS
  dem Staging (NICHT mehr aus backend/).

.WHY (der frueher gebrochene Punkt)
  Beim Publish AUS backend/ legte die Functions-Toolchain die Backend-Module FLACH
  ins wwwroot-Root. backend/app.py nutzt aber paket-relative Importe
  (from .config import ...) -> die brechen flach im Root ("attempted relative
  import with no known parent package"). Folge: Function-Indexing-Fehler, Host
  startet nicht (Restart-Loop, kein Python-Traceback).

  Loesung: Staging mit ECHTEN Paket-Unterordnern. Im Staging-Root liegen NUR
  function_app.py, host.json, requirements.txt, .funcignore. backend/ und engine/
  bleiben echte Pakete als Unterordner -> relative UND absolute Importe loesen auf,
  KEIN sys.modules-Shim noetig.

.STAGING-LAYOUT (backend/.deploy/)
    function_app.py        (Entry-Point, from backend.app import app)
    host.json
    requirements.txt
    .funcignore
    local.settings.json    (FUNCTIONS_WORKER_RUNTIME=python, KEINE Secrets;
                            nur lokale Sprach-Erkennung -> kein "--python";
                            per .funcignore vom Upload ausgeschlossen)
    backend/  __init__.py app.py auth.py config.py errors.py knowledge.py schemas.py notifications.py graph_client.py queue_client.py settings_store.py
    engine/   __init__.py draft.py summary.py categorize.py tasks.py llm.py rag.py _util.py

.NOTES
  Aendert NICHTS an der App-Logik. Kein Azure-Login noetig (reines Datei-Kopieren).
  Single source of truth bleiben backend/ und ../engine; .deploy/ ist ein
  regenerierbares Build-Artefakt (per backend/.gitignore ignoriert).
#>
[CmdletBinding()]
param()
$ErrorActionPreference = "Stop"

$BackendDir = $PSScriptRoot
$RepoRoot   = Split-Path -Parent $BackendDir
$EngineSrc  = Join-Path $RepoRoot "engine"
$Staging    = Join-Path $BackendDir ".deploy"
$StagedBackend = Join-Path $Staging "backend"
$StagedEngine  = Join-Path $Staging "engine"

if (-not (Test-Path $EngineSrc)) {
    throw "engine/-Quelle nicht gefunden: $EngineSrc"
}

Write-Host "[build_deploy] Staging neu aufbauen -> $Staging" -ForegroundColor Cyan

# 1) Staging sauber neu anlegen (kein verwaister Altstand).
if (Test-Path $Staging) { Remove-Item -Recurse -Force $Staging }
New-Item -ItemType Directory -Path $Staging        | Out-Null
New-Item -ItemType Directory -Path $StagedBackend  | Out-Null

# 2) Root-Dateien ins Staging-Root (NUR diese duerfen flach liegen).
$rootFiles = @("function_app.py", "host.json", "requirements.txt", ".funcignore")
foreach ($f in $rootFiles) {
    $src = Join-Path $BackendDir $f
    if (-not (Test-Path $src)) { throw "Root-Datei fehlt: $src" }
    Copy-Item $src (Join-Path $Staging $f) -Force
}

# 2b) local.settings.json ins Staging-Root. Damit erkennt
#     "func azure functionapp publish" die Sprache (FUNCTIONS_WORKER_RUNTIME=python)
#     LOKAL -> KEIN "--python"-Flag mehr noetig. KEINE Secrets: AzureWebJobsStorage
#     bleibt leer. Die Datei dient NUR der lokalen Sprach-Erkennung und wird per
#     .funcignore vom Upload ausgeschlossen (landet NICHT im wwwroot).
#     ASCII-only, UTF-8 ohne BOM (keine Stolperfallen).
$localSettings = '{"IsEncrypted":false,"Values":{"FUNCTIONS_WORKER_RUNTIME":"python","AzureWebJobsStorage":""}}'
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText((Join-Path $Staging "local.settings.json"), $localSettings, $utf8NoBom)
Write-Host "[build_deploy] local.settings.json (FUNCTIONS_WORKER_RUNTIME=python, keine Secrets) -> Staging-Root" -ForegroundColor Cyan

# 2c) Wissensbasis ins Staging-Root (T13): der Default-Pfad der App zeigt auf
#     tests/spike_b/ -- das existiert im Deploy nicht. config.py faellt auf
#     <root>/wissensbasis.txt zurueck. Ohne diese Datei liefe /draft LEER
#     (keine Faktenquelle fuer die Zeitzusagen-/Preis-Guardrails).
#     PILOT: Datei durch die echte Firmen-KB ersetzen ODER KNOWLEDGE_PATH setzen.
$kbSrc = Join-Path $RepoRoot "tests\spike_b\wissensbasis_sample.txt"
if (-not (Test-Path $kbSrc)) { throw "Wissensbasis-Quelle fehlt: $kbSrc" }
Copy-Item $kbSrc (Join-Path $Staging "wissensbasis.txt") -Force
Write-Host "[build_deploy] wissensbasis.txt (Muster-KB) -> Staging-Root  [PILOT: echte KB einsetzen!]" -ForegroundColor Yellow

# 3) backend/-Paket als Unterordner (NUR die Paket-Module -- explizit, deterministisch).
#    function_app.py liegt bewusst NUR im Root, NICHT im Paket. tests/, build_deploy.ps1,
#    README, local.settings, __pycache__ etc. gehoeren NICHT ins Deploy.
$pkgModules = @("__init__.py","app.py","auth.py","config.py","errors.py","knowledge.py","schemas.py","notifications.py","graph_client.py","queue_client.py","settings_store.py")
foreach ($m in $pkgModules) {
    $src = Join-Path $BackendDir $m
    if (-not (Test-Path $src)) { throw "Backend-Modul fehlt: $src" }
    Copy-Item $src (Join-Path $StagedBackend $m) -Force
}

# 4) engine/ als Unterordner vendoren (gesamtes Paket; Muell + Dev-/Proof-Skripte raus).
#    robocopy in leeres Ziel; /NJH /NJS = ruhig. ExitCode < 8 = ok (1 = 'kopiert').
$null = robocopy $EngineSrc $StagedEngine /E `
    /XD "__pycache__" `
    /XF "*.pyc" "*.pyo" "_ws1_demo.py" "_ws3_1_proof.py" `
    /NFL /NDL /NJH /NJS
if ($LASTEXITCODE -ge 8) { throw "robocopy (engine) fehlgeschlagen (ExitCode $LASTEXITCODE)" }

# 5) Plausibilitaet: erwartete Module muessen da sein, und NICHTS Flaches ausser
#    den Root-Dateien + den zwei Paket-Ordnern.
$reqEngine = @("__init__.py","draft.py","summary.py","categorize.py","tasks.py","llm.py","rag.py","_util.py")
$missEngine = $reqEngine | Where-Object { -not (Test-Path (Join-Path $StagedEngine $_)) }
if ($missEngine) { throw "Engine-Vendoring unvollstaendig, fehlen: $($missEngine -join ', ')" }

$missPkg = $pkgModules | Where-Object { -not (Test-Path (Join-Path $StagedBackend $_)) }
if ($missPkg) { throw "Backend-Paket unvollstaendig, fehlen: $($missPkg -join ', ')" }

# Root-Hygiene: nur erlaubte Eintraege im Staging-Root.
# local.settings.json gehoert dazu (lokale Sprach-Erkennung; .funcignore haelt sie
# vom Upload fern) -- sonst wuerde die Stray-Pruefung sie faelschlich verwerfen.
$allowedRoot = @("function_app.py","host.json","requirements.txt",".funcignore","local.settings.json","wissensbasis.txt","backend","engine")
$strayRoot = Get-ChildItem -Force $Staging | Where-Object { $allowedRoot -notcontains $_.Name }
if ($strayRoot) {
    throw "Unerwartete Eintraege im Staging-Root (muessen Pakete bleiben): $($strayRoot.Name -join ', ')"
}

$nB = (Get-ChildItem $StagedBackend -Filter *.py | Measure-Object).Count
$nE = (Get-ChildItem $StagedEngine  -Filter *.py | Measure-Object).Count
Write-Host "[build_deploy] OK -- Staging-Root: function_app.py, host.json, requirements.txt, .funcignore, local.settings.json" -ForegroundColor Green
Write-Host "[build_deploy]      backend/ ($nB Module) + engine/ ($nE Module) als echte Pakete" -ForegroundColor Green
Write-Host ""
Write-Host "Naechste Schritte (User-Aktion, echtes Azure-Login noetig):" -ForegroundColor Yellow
Write-Host "  cd `"$Staging`""
Write-Host "  func azure functionapp publish `"emailassist-dev-func-etadaf`"   # KEIN --python noetig"
Write-Host "  # Smoke:  curl https://<host>/api/health"

# robocopy setzt $LASTEXITCODE auf 1 (= 'Dateien kopiert'); das ist KEIN Fehler.
# Skript-Exitcode explizit normalisieren, damit Aufrufer nicht faelschlich scheitern.
$global:LASTEXITCODE = 0
exit 0
