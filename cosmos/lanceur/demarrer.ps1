# Le premier démarrage sous Windows : le lanceur n'a besoin que de Python. Celui de python.org est pris une fois, comparé à l'empreinte écrite
# ci-dessous, et rangé dans ce dossier. Rien n'est installé, rien n'est écrit ailleurs. Ensuite, Cosmos.cmd ou le raccourci ouvrent le lanceur.
$ErrorActionPreference = 'Stop'
$ici = Split-Path (Split-Path $PSScriptRoot)
$python = Join-Path $ici 'python'
$fenetre = Join-Path $python 'pythonw.exe'
$lanceur = 'cosmos\lanceur\lanceur.py'                    # à partir d'ici : un dossier déplacé garde un raccourci qui marche
$muet = [bool]$env:COSMOS_SANS_QUESTION

$version = '3.14.11'
$paquets = @{
  AMD64 = @('amd64', '52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964')
  ARM64 = @('arm64', 'e3468b4af2bec7dd6390a271f347213b1a18658b0bf33a9d2b73554a2fba536e')
}

function Stop-Ici($texte, $anglais) {                          # les deux langues, toujours : ici, on ne connaît pas encore celle de la personne
  Write-Host "`n  $texte`n`n  $anglais`n"
  if (-not $muet) { Read-Host '  Entrée pour fermer / Press Enter to close' | Out-Null }
  exit 3                                                       # Cosmos.cmd n'a rien à ajouter
}

try {
  $la = [IO.Directory]::Exists($python)
  if (-not ($la -and [IO.File]::Exists($fenetre) -and [IO.File]::Exists((Join-Path $python 'python3.dll')) -and [IO.Directory]::GetFiles($python, 'python3*.zip'))) {
    if ($la) {                                                 # vide, ou à moitié rempli : un antivirus, une copie coupée. Rien n'est effacé
      $cote = 'python.incomplet-' + [Guid]::NewGuid().ToString('N').Substring(0, 8)
      try { [IO.Directory]::Move($python, (Join-Path $ici $cote)) }
      catch { Stop-Ici "Le dossier « python », à côté de Cosmos.cmd, est incomplet et je ne peux pas le déplacer. Ferme ce qui s'en sert, efface-le, puis recommence." "The python folder, next to Cosmos.cmd, is incomplete and I cannot move it. Close whatever is using it, delete it, then start again." }
      Write-Host "`n  Le dossier « python » était incomplet. Je l'ai mis de côté : $cote. Tu peux l'effacer.`n  The python folder was incomplete. I set it aside: $cote. You can delete it."
    }
    $genre = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }      # la première : ouvert par un programme 32 bits, sur un Windows 64 bits
    $paquet = $paquets[$genre]
    if (-not $paquet) { Stop-Ici 'Il faut un Windows 64 bits.' 'It takes a 64-bit Windows.' }
    Write-Host "`n  COSMOS`n`n  Il manque Python : 13 Mo, pris sur python.org, rangés dans ce dossier.`n  Python is missing: 13 MB, from python.org, kept in this folder.`n"
    if (-not $muet) { Read-Host '  Entrée pour continuer / Press Enter to continue' | Out-Null }
    $neuf = Join-Path $ici ('python.neuf-' + [Guid]::NewGuid().ToString('N').Substring(0, 8))
    try { [void][IO.Directory]::CreateDirectory($neuf) }
    catch { Stop-Ici "Je n'ai pas le droit d'écrire dans ce dossier. Déplace-le dans tes Documents, puis recommence." "I am not allowed to write to this folder. Move it to your Documents, then start again." }
    try {
      $zip = Join-Path $neuf 'python.zip'
      if ($env:COSMOS_PYTHON_ZIP) { [IO.File]::Copy($env:COSMOS_PYTHON_ZIP, $zip) }        # déjà pris ailleurs, pour un ordinateur sans réseau : même empreinte exigée
      else {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $client = New-Object Net.WebClient
        $client.Proxy.Credentials = [Net.CredentialCache]::DefaultNetworkCredentials
        try { $client.DownloadFile("https://www.python.org/ftp/python/$version/python-$version-embed-$($paquet[0]).zip", $zip) }
        catch { Stop-Ici "Je n'ai pas pu prendre Python. Vérifie ta connexion et l'heure de l'ordinateur ; sur un wifi public, ouvre d'abord une page web. Puis recommence." "I could not get Python. Check your connection and this computer's clock; on a public wifi, open a web page first. Then start again.`n  ($($_.Exception.GetBaseException().Message))" }
      }
      if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $paquet[1]) { Stop-Ici "Ce n'est pas le fichier attendu. Je ne l'ai pas ouvert. Réessaie plus tard." "This is not the file I expected. I did not open it. Try again later." }
      Add-Type -AssemblyName System.IO.Compression.FileSystem
      $ouvert = Join-Path $neuf 'python'
      [IO.Compression.ZipFile]::ExtractToDirectory($zip, $ouvert)
      # python*._pth enferme Python dans ses propres dossiers : les outils du wiki ne marcheraient pas
      foreach ($f in [IO.Directory]::GetFiles($ouvert, 'python*._pth')) { [IO.File]::Delete($f) }
      for ($i = 1; ; $i++) {                                   # un antivirus tient souvent un programme qui vient d'arriver, le temps de le lire
        try { [IO.Directory]::Move($ouvert, $python); break }
        catch { if ($i -ge 20) { Stop-Ici "Un autre programme, sans doute l'antivirus, tient les fichiers de Python. Attends une minute, puis recommence." "Another program, probably the antivirus, is holding the Python files. Wait a minute, then start again." }; Start-Sleep -Milliseconds 500 }
      }
    } finally {
      try { [IO.Directory]::Delete($neuf, $true) } catch { }   # ce dossier vient d'être fait ici, avec un nom à lui ; s'il est tenu, il reste, et la vraie raison est déjà dite
    }
  }
  try {                                                        # le raccourci porte l'icône et n'ouvre pas de fenêtre noire ; sans lui, Cosmos.cmd suffit
    $r = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $ici 'Cosmos.lnk'))
    $r.TargetPath = $fenetre
    $r.Arguments = "-E -s -B $lanceur"
    $r.WorkingDirectory = $ici
    $r.IconLocation = Join-Path $PSScriptRoot 'cosmos.ico'
    $r.Save()
  } catch { }
  $p = New-Object Diagnostics.ProcessStartInfo $fenetre
  $p.Arguments = (@('-E', '-s', '-B', $lanceur) + $args | ForEach-Object { '"' + $_ + '"' }) -join ' '
  $p.WorkingDirectory = $ici
  $p.UseShellExecute = $false
  [void][Diagnostics.Process]::Start($p)
} catch {
  Stop-Ici "Ça n'a pas marché : $($_.Exception.GetBaseException().Message)" 'It did not work, for the reason above.'
}
