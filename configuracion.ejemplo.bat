@echo off
rem ============================================================
rem  CONFIGURACION DE AIVAC  -  edite solo estas lineas
rem  Evite los caracteres % ^ & ! en la contrasena dentro de este archivo.
rem ============================================================
set "BD_NOMBRE=aivac"
set "BD_USUARIO=postgres"
set "BD_CLAVE=CAMBIE_ESTA_CLAVE"
set "BD_HOST=localhost"
set "BD_PUERTO=5432"
rem Clave que protege las sesiones del navegador (cualquier texto largo)
set "AIVAC_SECRET=aivac-clave-2026"

rem Datos que salen impresos en el ticket (deje vacio lo que no quiera mostrar)
set "AIVAC_NEGOCIO=Taller de Alineacion y Balanceo Castellanos"
set "AIVAC_DIRECCION=Oaxaca, Oax."
set "AIVAC_TELEFONO="
set "AIVAC_RFC="
set "AIVAC_MENSAJE_TICKET=Vuelva pronto. Su carro en buenas manos."

rem Envio automatico de recordatorios (deje vacio lo que no use; sin esto se envian a mano con el enlace)
rem  Correo (SMTP). Gmail: host smtp.gmail.com, puerto 587 y una "contrasena de aplicacion"
set "AIVAC_SMTP_HOST="
set "AIVAC_SMTP_PUERTO=587"
set "AIVAC_SMTP_USUARIO="
set "AIVAC_SMTP_CLAVE="
rem  Envio automatico de los recordatorios en ROJO (1 = si, 0 = no). Los AMARILLOS siempre los envia el personal a mano.
rem  La aplicacion revisa cada AIVAC_INTERVALO_MIN minutos. Para enviar hace falta llenar los datos SMTP de arriba.
rem  Con los clientes de ejemplo (correos ficticios) deje 0 si ya configuro el correo.
set "AIVAC_AUTO_RECORDATORIOS=1"
set "AIVAC_INTERVALO_MIN=15"

set "AIVAC_DSN=dbname=%BD_NOMBRE% user=%BD_USUARIO% password=%BD_CLAVE% host=%BD_HOST% port=%BD_PUERTO%"

rem Busca Python: primero el lanzador "py", si no existe usa "python"
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py") else (set "PY=python")
