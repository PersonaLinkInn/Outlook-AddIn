<#
  deploy-frontend.ps1 -- Add-in-Frontend auf den EU-Static-Host ($web) hochladen.

  Baut addin/dist mit gesetztem ADDIN_HOST und laedt den KOMPLETTEN Ordner
  keyless (Entra-Login, kein Kontoschluessel) in den $web-Container.

  ASCII-ONLY: keine Umlaute im Skript. Grund: PowerShell 5.1 liest Dateien ohne
  BOM als ANSI -- im Projekt hat genau das schon Deploy-Skripte zerlegt
  (Cleanup-Backlog "mojibake .ps1"). Bitte so lassen.

  Voraussetzungen:
    * Azure CLI installiert  (az --version)
    * az login  mit einem Konto, das auf dem Storage-Konto die Rolle
      "Storage Blob Data Contributor" hat (keyless, kein Schluessel noetig)
    * Node/npm fuer den Build

  Aufruf:
    cd "<repo>\addin"
    .\scripts\deploy-frontend.ps1
    .\scripts\deploy-frontend.ps1 -SkipBuild        # nur hochladen
    .\scripts\deploy-frontend.ps1 -WhatIfOnly       # nur zeigen, nichts tun
#>
[CmdletBinding()]
param(
  [string] $AddinHost   = 'emailassistdevwebetadaf.z1.web.core.windows.net',
  [string] $AccountName = 'emailassistdevwebetadaf',
  [string] $BackendUrl  = 'https://emailassist-dev-func-etadaf.azurewebsites.net/api',
  [string] $BackendAppId = '7a7936e4-a82c-4798-9cf4-47c81b0cc3dd',
  [switch] $SkipBuild,
  [switch] $WhatIfOnly
)

$ErrorActionPreference = 'Stop'

function Step($n, $t) { Write-Host ""; Write-Host "[$n] $t" -ForegroundColor Cyan }
function Ok($t)       { Write-Host "  OK   $t" -ForegroundColor Green }
function Info($t)     { Write-Host "       $t" -ForegroundColor DarkGray }
function Fail($t)     { Write-Host "  FEHLER $t" -ForegroundColor Red; exit 1 }

# Immer aus dem addin/-Ordner arbeiten, egal von wo aufgerufen.
$addinDir = Split-Path -Parent $PSScriptRoot
Set-Location $addinDir
$distDir = Join-Path $addinDir 'dist'

Write-Host "Add-in-Frontend Deploy" -ForegroundColor White
Info "Host    : $AddinHost"
Info "Konto   : $AccountName"
Info "Quelle  : $distDir"
if ($WhatIfOnly) { Info "MODUS   : WhatIfOnly - es wird NICHTS hochgeladen" }

# --------------------------------------------------------------------------- #
Step 1 "Voraussetzungen pruefen"
if (-not (Get-Command az -ErrorAction SilentlyContinue)) {
  Fail "Azure CLI (az) nicht gefunden. Installieren: https://aka.ms/installazurecliwindows"
}
Ok "az gefunden"

$acct = az account show 2>$null | ConvertFrom-Json
if (-not $acct) { Fail "Nicht angemeldet. Bitte zuerst ausfuehren:  az login" }
Ok "angemeldet als $($acct.user.name)  (Subscription: $($acct.name))"

# --------------------------------------------------------------------------- #
Step 2 "Build mit ADDIN_HOST"
if ($SkipBuild) {
  Info "uebersprungen (-SkipBuild)"
} else {
  # ADDIN_HOST steuert die Manifest-Substitution (__ADDIN_HOST__).
  # OHNE diese Variable zeigen die Manifeste auf localhost:3000.
  $env:ADDIN_HOST     = $AddinHost
  $env:BACKEND_URL    = $BackendUrl
  $env:BACKEND_APP_ID = $BackendAppId
  Info "ADDIN_HOST=$env:ADDIN_HOST"
  if ($WhatIfOnly) {
    Info "wuerde ausfuehren: npm run build"
  } else {
    npm run build
    if ($LASTEXITCODE -ne 0) { Fail "Build fehlgeschlagen" }
    Ok "Build erzeugt"
  }
}

if (-not (Test-Path $distDir)) { Fail "dist/ fehlt - bitte ohne -SkipBuild starten" }

# Kontrolle: kein localhost mehr in den Manifesten (haeufigster Deploy-Fehler).
$mx = Join-Path $distDir 'manifest.xml'
if ((Test-Path $mx) -and (Select-String -Path $mx -Pattern 'localhost:3000' -Quiet)) {
  Fail "dist/manifest.xml zeigt noch auf localhost:3000 - Build ohne ADDIN_HOST gelaufen"
}
Ok "Manifeste zeigen auf den Host"

# Kontrolle: die beiden Stylesheets MUESSEN mit hoch. Fehlen sie, laedt die
# Task-Pane ohne jedes Styling (seit dem Design-Umbau 2026-09-05 externes CSS).
foreach ($f in @('pl-tokens.css','pl-components.css','taskpane.html','taskpane.js')) {
  if (-not (Test-Path (Join-Path $distDir $f))) { Fail "dist/$f fehlt" }
}
Ok "taskpane.html/js + pl-tokens.css + pl-components.css vorhanden"

# --------------------------------------------------------------------------- #
Step 3 "Upload nach `$web (keyless)"
# ACHTUNG PowerShell: '$web' MUSS einfach gequotet werden, sonst expandiert die
# Shell es zur (leeren) Variable $web und der Upload landet im Nirgendwo.
$dest = '$web'
$uploadArgs = @(
  'storage','blob','upload-batch',
  '--account-name', $AccountName,
  '--auth-mode','login',
  '--source', $distDir,
  '--destination', $dest,
  '--overwrite',
  # Outlook/WebView2 haelt die alte Pane sonst hartnaeckig fest.
  '--content-cache-control','no-cache'
)
if ($WhatIfOnly) {
  Info ("wuerde ausfuehren: az " + ($uploadArgs -join ' '))
} else {
  az @uploadArgs | Out-Null
  if ($LASTEXITCODE -ne 0) {
    Fail "Upload fehlgeschlagen. Haeufigste Ursache: Rolle 'Storage Blob Data Contributor' fehlt auf dem Konto $AccountName"
  }
  Ok "dist/ vollstaendig hochgeladen (Cache-Control: no-cache)"
}

# --------------------------------------------------------------------------- #
Step 4 "Smoke-Test gegen den Host"
if ($WhatIfOnly) {
  Info "uebersprungen (WhatIfOnly)"
} else {
  foreach ($f in @('taskpane.html','pl-tokens.css','pl-components.css','taskpane.js')) {
    $url = "https://$AddinHost/$f"
    try {
      $r = Invoke-WebRequest -Uri $url -Method Head -UseBasicParsing -TimeoutSec 20
      Ok "$f -> HTTP $($r.StatusCode)"
    } catch {
      Fail "$f nicht erreichbar ($url)"
    }
  }
  # Inhaltlicher Beleg, dass wirklich die NEUE Fassung liegt.
  $html = (Invoke-WebRequest -Uri "https://$AddinHost/taskpane.html" -UseBasicParsing -TimeoutSec 20).Content
  if ($html -match 'pl-tokens\.css') { Ok "neue Fassung aktiv (verlinkt pl-tokens.css)" }
  else { Fail "Host liefert noch die ALTE taskpane.html (kein pl-tokens.css verlinkt)" }
}

Write-Host ""
Write-Host "Fertig. Naechster Schritt: Outlook komplett schliessen und neu oeffnen." -ForegroundColor White
Write-Host "Das Manifest wurde NICHT geaendert - keine Neu-Bereitstellung im M365-Admin-Center noetig." -ForegroundColor DarkGray
