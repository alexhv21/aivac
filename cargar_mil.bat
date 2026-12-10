@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist configuracion.bat (
  echo Primero ejecute iniciar.bat o cargar_datos.bat para crear configuracion.bat.
  pause
  exit /b 1
)
call configuracion.bat
echo ESTE PROGRAMA CARGA 1,000 DATOS FICTICIOS DE PRUEBA. No lo use en la base de datos real de la tienda.
echo   [S] Cargar los datos     [Q] Quitar los datos de prueba     [N] Cancelar
choice /c SQN /n /m "Elija una opcion: "
if errorlevel 3 exit /b 0
if errorlevel 2 (
  %PY% cargar_mil.py --quitar
  pause
  exit /b 0
)
%PY% migrar.py
%PY% cargar_mil.py
pause
