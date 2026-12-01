@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist configuracion.bat (
  copy /y configuracion.ejemplo.bat configuracion.bat >nul
  echo Se creo el archivo configuracion.bat. Se abrira para que escriba la contrasena de PostgreSQL en BD_CLAVE.
  echo Guarde el archivo, cierre el Bloc de notas y vuelva a ejecutar este programa.
  notepad configuracion.bat
  pause
  exit /b 1
)
call configuracion.bat
%PY% -m pip install -q -r requirements.txt
echo Cargando datos de ejemplo (si la base ya tiene datos, no hace nada)...
%PY% migrar.py
%PY% seed_demo.py
pause
