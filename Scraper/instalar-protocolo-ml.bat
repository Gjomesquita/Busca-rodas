@echo off
rem Registra o protocolo mlsessao:// (botao "Renovar sessao" do app) para o seu usuario.
rem Use --remover para desfazer:  instalar-protocolo-ml.bat --remover
cd /d "%~dp0"
python instalar_protocolo_ml.py %*
echo.
pause
