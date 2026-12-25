@echo off
rem Refait Cosmos.exe avec le compilateur C# livre avec Windows. Rien a installer, rien de telecharge.
rem   construire.cmd FICHIER    ecrit FICHIER, a ranger hors de ce depot (par exemple C:\ailleurs\Cosmos.exe)
setlocal DisableDelayedExpansion
if "%~1"=="" (echo Il faut dire ou ecrire le programme :  construire.cmd C:\ailleurs\Cosmos.exe & exit /b 1)
set "SORTIE=%~f1"
cd /d "%~dp0"
set "CSC=%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" set "CSC=%SystemRoot%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
if not exist "%CSC%" (echo Le compilateur C# de Windows est introuvable. & exit /b 1)
"%CSC%" /nologo /target:winexe /platform:anycpu /optimize+ /debug- /warn:4 /codepage:65001 /win32manifest:Cosmos.manifest /win32icon:..\lanceur\cosmos.ico /resource:..\..\INSTALLER.md,INSTALLER.md /reference:System.dll /reference:System.Core.dll /reference:System.Drawing.dll /reference:System.Windows.Forms.dll /out:"%SORTIE%" Cosmos.cs
if errorlevel 1 exit /b 1
certutil -hashfile "%SORTIE%" SHA256
