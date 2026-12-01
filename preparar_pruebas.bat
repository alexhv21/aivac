@echo off
cd /d "%~dp0"
if not exist configuracion.bat (
  echo Falta configuracion.bat. Ejecute primero iniciar.bat.
  pause
  exit /b 1
)
call configuracion.bat
set /p PLACAS=Placas del vehiculo de prueba (ejemplo AJS-123-12): 
%PY% preparar_pruebas.py %PLACAS%
pause
