@echo off
set "SCRIPT_DIR=%~dp0"
set "PYTHON_SCRIPT=%SCRIPT_DIR%extractor.py"

:: Check Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo Python nao encontrado no PATH.
    pause
    exit /b
)

echo Instalando o menu Framey...

:: Registrar as opcoes no submenu (Framey.Menu)
:: Opcao 1: Extrair frames aqui (PNG)
reg add "HKCU\Software\Classes\Framey.Menu\shell\01ExtractPNG" /ve /d "Extrair todos frames aqui (PNG)" /f >nul
reg add "HKCU\Software\Classes\Framey.Menu\shell\01ExtractPNG" /v "Icon" /d "imageres.dll,-11" /f >nul
reg add "HKCU\Software\Classes\Framey.Menu\shell\01ExtractPNG\command" /ve /d "pythonw \"%PYTHON_SCRIPT%\" \"%%1\" --quick --format .png" /f >nul

:: Opcao 2: Extrair frames aqui (JPG)
reg add "HKCU\Software\Classes\Framey.Menu\shell\02ExtractJPG" /ve /d "Extrair todos frames aqui (JPG)" /f >nul
reg add "HKCU\Software\Classes\Framey.Menu\shell\02ExtractJPG" /v "Icon" /d "imageres.dll,-11" /f >nul
reg add "HKCU\Software\Classes\Framey.Menu\shell\02ExtractJPG\command" /ve /d "pythonw \"%PYTHON_SCRIPT%\" \"%%1\" --quick --format .jpg" /f >nul

:: Opcao 3: Abrir com Framey (Interface Grafica)
reg add "HKCU\Software\Classes\Framey.Menu\shell\03OpenUI" /ve /d "Abrir com Framey" /f >nul
reg add "HKCU\Software\Classes\Framey.Menu\shell\03OpenUI" /v "Icon" /d "imageres.dll,-194" /f >nul
reg add "HKCU\Software\Classes\Framey.Menu\shell\03OpenUI\command" /ve /d "pythonw \"%PYTHON_SCRIPT%\" \"%%1\" --ui" /f >nul

:: Limpar registros antigos soltos
reg delete "HKCU\Software\Classes\*\shell\GetFramesQuick" /f >nul 2>&1
reg delete "HKCU\Software\Classes\*\shell\GetFramesUI" /f >nul 2>&1
reg delete "HKCU\Software\Classes\*\shell\Extrair Frames" /f >nul 2>&1

:: Adicionar para extensoes de video e gif
set "EXTS=.mp4 .mkv .avi .mov .wmv .flv .webm .m4v .gif"
for %%E in (%EXTS%) do (
    :: Limpar a chave antiga
    reg delete "HKCU\Software\Classes\SystemFileAssociations\%%E\shell\GetFramesQuick" /f >nul 2>&1
    reg delete "HKCU\Software\Classes\SystemFileAssociations\%%E\shell\GetFramesUI" /f >nul 2>&1

    :: Criar o menu em cascata
    reg add "HKCU\Software\Classes\SystemFileAssociations\%%E\shell\Framey" /v "MUIVerb" /d "Framey" /f >nul
    reg add "HKCU\Software\Classes\SystemFileAssociations\%%E\shell\Framey" /v "Icon" /d "imageres.dll,-194" /f >nul
    reg add "HKCU\Software\Classes\SystemFileAssociations\%%E\shell\Framey" /v "ExtendedSubCommandsKey" /d "Framey.Menu" /f >nul
)

echo.
echo ========================================================
echo Sucesso! Menu 'Framey' adicionado.
echo ========================================================
pause
