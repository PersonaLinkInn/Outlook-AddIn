<#
.SYNOPSIS
  Spiegelt dieses Repo in den Obsidian-Vault (EINWEG: Repo = Quelle der Wahrheit).

.BESCHREIBUNG
  "Parallel gespeichert" (Goal 2026-07-02): der Obsidian-Vault ist eine fortlaufend
  aktualisierte KOPIE des Projekts. Bearbeitet wird im Repo, NICHT im Vault -- ein
  erneuter Lauf ueberschreibt abweichende Vault-Dateien (robocopy /MIR).

  Ausgeschlossen (bewusst, nicht "reparieren"):
    - node_modules, Build-/Cache-Artefakte (dist, .webpack, .pytest_cache, __pycache__, .deploy)
    - Secrets: local.settings.json, *.pem, *.key, *.env / .env  (NIE in den Vault)
    - Mail-Daten: tests/spike_b/results/ (auch synthetisch: bleibt aus dem Vault)
    - Die Vault-Config .obsidian wird via /XD geschuetzt, damit /MIR sie NICHT loescht.

.HINWEIS
  Wird zusaetzlich per PostToolUse-Hook (.claude/settings.json) nach jedem Write/Edit
  automatisch aufgerufen. Manuell:  powershell -File scripts\sync-obsidian.ps1
#>
$ErrorActionPreference = "Stop"

$Source = "C:\Users\miche\OneDrive\Desktop\Outlook-Add-In EmailAssistant"
$Dest   = "C:\Users\miche\Obsidian\EmailAssistant"

$excludeDirs = @(
  "node_modules", ".git", ".pytest_cache", "__pycache__", ".deploy",
  "dist", ".webpack", "coverage", "results", ".obsidian"
)
$excludeFiles = @(
  "local.settings.json", "*.pem", "*.key", "*.env", ".env", "*.pyc", "*.log"
)

if (-not (Test-Path $Dest)) { New-Item -ItemType Directory -Force $Dest | Out-Null }

$xd = @(); foreach ($d in $excludeDirs)  { $xd += "/XD"; $xd += $d }
$xf = @(); foreach ($f in $excludeFiles) { $xf += "/XF"; $xf += $f }

# /MIR = spiegeln inkl. Loeschungen; /XD .obsidian schuetzt die Vault-Konfiguration.
# /R:1 /W:1 = kaum Retries; /N*-Flags = ruhige Ausgabe.
& robocopy $Source $Dest /MIR /R:1 /W:1 /NFL /NDL /NJH /NJS /NP @xd @xf | Out-Null

# robocopy: ExitCode 0-7 = Erfolg (1 = kopiert, 3 = kopiert+extra geloescht ...), >=8 = Fehler.
if ($LASTEXITCODE -ge 8) { throw "robocopy fehlgeschlagen (ExitCode $LASTEXITCODE)" }
$global:LASTEXITCODE = 0
Write-Host "[sync-obsidian] Repo -> Vault gespiegelt: $Dest"
