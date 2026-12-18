# Tests navigateur de l'atelier (Edge + Playwright pour Python) sur le vrai serveur Trame de ce dépôt.
# Démarre le serveur (port 7031) sur un dossier de données de TEST, exécute les scripts donnés, arrête le serveur.
# Usage : powershell -ExecutionPolicy Bypass -File tests\e2e\lancer_tests.ps1 -Donnees <dossier> e2e_patch1.py e2e_patch2.py ...
#   <dossier>\data    : copie de travail du dossier data de Trame (les tests y enregistrent)
#   <dossier>\intact  : copie intacte de data\projets (les tests y reprennent l'état d'origine)
param([Parameter(Mandatory = $true)][string]$Donnees, [Parameter(ValueFromRemainingArguments = $true)][string[]]$Tests)
$ici = $PSScriptRoot
$depot = (Resolve-Path "$ici\..\..").Path
$py = "$env:LOCALAPPDATA\Microsoft\WindowsApps\python.exe"
$env:PYTHONIOENCODING = 'utf-8'
$env:TRAME_DATA_DIR = "$Donnees\data"
$env:TRAME_PORT = '7031'
$serveur = Start-Process -FilePath $py -ArgumentList 'trame_api.py' -WorkingDirectory $depot -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput "$Donnees\serveur.log" -RedirectStandardError "$Donnees\serveur.err.log"
$code = 0
try {
    for ($i = 0; $i -lt 40; $i++) {
        try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:7031/api/health -TimeoutSec 2 | Out-Null; break } catch { Start-Sleep -Milliseconds 500 }
    }
    foreach ($test in $Tests) {
        Write-Output "===== $test"
        if ($test -in @('e2e_mots.py', 'e2e_pivote.py')) { & $py "$ici\$test" "$ici\e2e_patch1.py" 2>&1 | ForEach-Object { "$_" } }
        elseif ($test -eq 'e2e_geometrie.py' -or $test -notlike 'e2e_*') { & $py "$ici\$test" 2>&1 | ForEach-Object { "$_" } }
        else { & $py "$ici\$test" "$Donnees\data" "$Donnees\intact" 2>&1 | ForEach-Object { "$_" } }   # e2e_patch*, e2e_task*, e2e_t05*…
        if ($LASTEXITCODE -ne 0) { $code = 1 }
    }
} finally {
    Stop-Process -Id $serveur.Id -Force -ErrorAction SilentlyContinue
}
exit $code
