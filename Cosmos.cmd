@echo off
rem Ouvre le lanceur du cosmos. La premiere fois, il prend Python sur python.org et le range ici (cosmos\lanceur\demarrer.ps1).
rem -E et -s : une variable PYTHONPATH, ou un paquet installe a cote par un autre logiciel, remplacerait des morceaux de Python.
rem Un dossier python deja la est pris tel quel, sans comparaison : ne prends Cosmos que sur son depot.
setlocal DisableDelayedExpansion
cd /d "%~dp0"
set "NoDefaultCurrentDirectoryInExePath=1"
set "PRET="
if exist "%~dp0python\pythonw.exe" if exist "%~dp0python\python3.dll" if exist "%~dp0python\python3*.zip" set "PRET=1"
if not defined PRET goto premier
start "" "%~dp0python\pythonw.exe" -E -s -B "%~dp0cosmos\lanceur\lanceur.py" %*
exit /b
:premier
if exist "%~dp0cosmos\lanceur\demarrer.ps1" goto python
echo.
echo   Il manque le reste du cosmos. Tu l'as ouvert depuis un ZIP ?
echo   Clic droit sur le ZIP, "Extraire tout", puis recommence dans le dossier extrait.
echo.
echo   The rest of the cosmos is missing. Did you open this from inside a ZIP?
echo   Right-click the ZIP, choose "Extract All", then start again in the new folder.
echo.
if not defined COSMOS_SANS_QUESTION pause
exit /b 1
:python
rem Ouvert depuis PowerShell 7, celui de Windows chercherait ses commandes dans les dossiers de l'autre.
set "PSModulePath="
rem Une variable de ce nom, si quelqu'un en a pose une, cacherait le vrai code de sortie.
set "ERRORLEVEL="
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0cosmos\lanceur\demarrer.ps1" %*
set "CODE=%errorlevel%"
if "%CODE%"=="0" exit /b 0
rem 3 : demarrer.ps1 a deja dit pourquoi, et attendu. Le reste vient de Windows, et la fenetre se fermerait avant qu'on puisse lire.
if "%CODE%"=="3" exit /b 1
echo.
echo   Windows n'a pas permis ce premier lancement. Un autre chemin : installe Python
echo   (python.org), puis lance dans ce dossier :  python cosmos\lanceur\lanceur.py
echo.
echo   Windows did not allow this first start. Another way: install Python
echo   (python.org), then run this in this folder:  python cosmos\lanceur\lanceur.py
echo.
if not defined COSMOS_SANS_QUESTION pause
exit /b 1
