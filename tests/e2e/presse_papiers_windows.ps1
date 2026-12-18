# Sauvegarde / restauration / écriture / lecture du presse-papiers Windows pour les tests (texte UTF-8 ou image).
# Usage : powershell -STA -File presse_papiers_windows.ps1 sauver|restaurer|texte|image|lire <dossier> [valeur]
param([string]$Action, [string]$Dossier, [string]$Valeur)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$C = [System.Windows.Forms.Clipboard]
switch ($Action) {
    'sauver' {
        Remove-Item "$Dossier\pp_sauve.*" -ErrorAction SilentlyContinue
        if ($C::ContainsImage()) { $C::GetImage().Save("$Dossier\pp_sauve.png", [System.Drawing.Imaging.ImageFormat]::Png); 'image' }
        elseif ($C::ContainsText()) { [IO.File]::WriteAllText("$Dossier\pp_sauve.txt", $C::GetText(), [Text.Encoding]::UTF8); 'texte' }
        else {
            $formats = @($C::GetDataObject().GetFormats())
            if ($formats.Count) { 'NON SAUVEGARDABLE : ' + ($formats -join ', ') } else { 'vide' }   # fichiers, Office… : test refusé
        }
    }
    'restaurer' {
        if (Test-Path "$Dossier\pp_sauve.png") { $C::SetImage([System.Drawing.Image]::FromFile("$Dossier\pp_sauve.png")); 'image restaurée' }
        elseif (Test-Path "$Dossier\pp_sauve.txt") { $C::SetText([IO.File]::ReadAllText("$Dossier\pp_sauve.txt", [Text.Encoding]::UTF8)); 'texte restauré' }
        else { 'non modifié (aucun contenu lisible sauvegardé : on ne vide jamais le presse-papiers)' }
    }
    'texte' { $C::SetText([IO.File]::ReadAllText($Valeur, [Text.Encoding]::UTF8)); 'ok' }
    'image' { $C::SetImage([System.Drawing.Image]::FromFile($Valeur)); 'ok' }
    'lire' {
        $o = @{ texte = $(if ($C::ContainsText()) { $C::GetText() } else { $null }); image = $C::ContainsImage();
                html = $(if ($C::ContainsText([System.Windows.Forms.TextDataFormat]::Html)) { $C::GetText([System.Windows.Forms.TextDataFormat]::Html) } else { $null }) }
        [IO.File]::WriteAllText("$Dossier\pp_lu.json", ($o | ConvertTo-Json -Compress), [Text.Encoding]::UTF8); 'ok'
    }
}
