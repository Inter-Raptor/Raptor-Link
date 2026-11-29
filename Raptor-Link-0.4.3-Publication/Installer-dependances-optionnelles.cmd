@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv-raptor\Scripts\python.exe" (
  py -3.13 -m venv ".venv-raptor"
  if errorlevel 1 goto failed
)
".venv-raptor\Scripts\python.exe" -m pip install PySide6==6.8.3 paho-mqtt==2.1.0
if errorlevel 1 goto failed
".venv-raptor\Scripts\python.exe" -c "from PySide6.QtRemoteObjects import QRemoteObjectNode; import paho.mqtt.client; print('Dependances Raptor Link OK')"
if errorlevel 1 goto failed
echo Installation isolee terminee. Aucun paquet Python global modifie.
pause
exit /b 0
:failed
echo Installation incomplete. Verifiez Python 3.13 et la connexion internet.
pause
exit /b 1
