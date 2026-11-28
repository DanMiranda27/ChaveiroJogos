@echo off
setlocal
cd /d "%~dp0"
title SNES NFC - Inicializador

echo ========================================
echo        SNES NFC - Biblioteca Retro
echo ========================================
echo.

where py >nul 2>nul
if %errorlevel%==0 (
    set "PYTHON_CMD=py -3"
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        echo ERRO: Python 3 nao foi encontrado.
        echo Instale o Python 3 e marque a opcao "Add Python to PATH".
        pause
        exit /b 1
    )
    set "PYTHON_CMD=python"
)

if not exist ".venv\Scripts\python.exe" (
    echo Criando ambiente virtual...
    %PYTHON_CMD% -m venv .venv
    if errorlevel 1 goto erro
)

call ".venv\Scripts\activate.bat"

python -c "import streamlit" >nul 2>nul
if errorlevel 1 (
    echo Instalando dependencias...
    python -m pip install --upgrade pip
    if errorlevel 1 goto erro
    python -m pip install -r requirements.txt
    if errorlevel 1 goto erro
)

echo.
echo Iniciando o SNES NFC...
echo O navegador sera aberto automaticamente.
echo Para encerrar, feche esta janela ou pressione CTRL+C.
echo.
python -m streamlit run app.py
if errorlevel 1 goto erro
exit /b 0

:erro
echo.
echo Ocorreu um erro ao preparar ou iniciar o aplicativo.
pause
exit /b 1
