@echo off
echo Removendo chaves do registro...

:: Remover menu base
reg delete "HKCU\Software\Classes\Framey.Menu" /f >nul 2>&1

:: Remover globais antigas
reg delete "HKCU\Software\Classes\*\shell\GetFramesQuick" /f >nul 2>&1
reg delete "HKCU\Software\Classes\*\shell\GetFramesUI" /f >nul 2>&1
reg delete "HKCU\Software\Classes\*\shell\Extrair Frames" /f >nul 2>&1

:: Remover das extensoes especificas
set "EXTS=.mp4 .mkv .avi .mov .wmv .flv .webm .m4v .gif"
for %%E in (%EXTS%) do (
    reg delete "HKCU\Software\Classes\SystemFileAssociations\%%E\shell\Framey" /f >nul 2>&1
    reg delete "HKCU\Software\Classes\SystemFileAssociations\%%E\shell\GetFramesQuick" /f >nul 2>&1
    reg delete "HKCU\Software\Classes\SystemFileAssociations\%%E\shell\GetFramesUI" /f >nul 2>&1
)

echo.
echo Opcoes removidas com sucesso!
pause
