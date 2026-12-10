# AIVAC – Aplicación Integral de Ventas y Almacén Castellanos

Proyecto integrador del **Equipo 1**, Gestión de Proyectos de Software (8SB), Instituto Tecnológico de Oaxaca.
Aplicación web (Flask + PostgreSQL) para el Taller de Alineación y Balanceo Castellanos: ventas, cotizaciones, inventario, compras, clientes, vehículos, órdenes de trabajo, semáforo de desgaste, recordatorios, entregas y administración de usuarios, con acceso por rol.

> Los datos de ejemplo son **ficticios**. Antes de usar el sistema con datos reales, cambien las contraseñas de los usuarios de ejemplo.

## Requisitos
- Python 3.10 o superior
- PostgreSQL 14 o superior (con pgAdmin)

## Puesta en marcha (Windows)
1. En pgAdmin cree la base `aivac` y ejecute `db/aivac_schema.sql` (clic derecho en la base → Query Tool → abrir archivo → Play).
2. **Copie** `configuracion.ejemplo.bat` como `configuracion.bat` y escriba su contraseña de PostgreSQL en `BD_CLAVE`. Ese archivo está en `.gitignore`: **no se sube a GitHub**, así cada integrante usa su propia contraseña.
3. Doble clic en `cargar_datos.bat` (una sola vez) para cargar datos de ejemplo.
4. Doble clic en `iniciar.bat` → se abre en http://127.0.0.1:5000

Usuarios de ejemplo (contraseña `Demo2026!`): `gerente.admin`, `refacciones`, `gerente.principal`, `mecanico1`, `mecanico2`, `mecanico3`, `repartidor`.

Más detalles (importar el catálogo real, pruebas) en `LEEME.txt`.

## Pruebas automáticas
Usen una base aparte (por ejemplo `aivac_test`); las pruebas borran ventas, órdenes y movimientos.
```
set "AIVAC_DSN=dbname=aivac_test user=postgres password=SU_CLAVE host=localhost port=5432"
py -m unittest discover -s tests -p "test_*.py"
```

## Validaciones, paginación y búsqueda
- **Validación campo por campo** (`static/validacion.js`): mientras se escribe se bloquean los caracteres no permitidos (por ejemplo, letras en un teléfono), y no se puede avanzar a otro campo mientras uno obligatorio esté vacío o inválido; el aviso aparece debajo del campo. Al guardar se revisa todo otra vez.
- **El servidor repite las mismas reglas** (`validar.py`), así que no se puede saltar la validación desde el navegador.
- **Paginación** de 15 filas en clientes, vehículos, órdenes, refacciones, inventario y ventas (`paginacion.py`).
- **Búsqueda flexible** (`buscar.py`): por palabras sueltas, sin importar acentos, mayúsculas ni orden, y con tolerancia a errores de captura («balatas chebrolet» encuentra «Balatas … Chevrolet»).

## Módulos de los Sprints 4 y 5
| Módulo | Ruta | Quién | Requisito |
|---|---|---|---|
| Tablero (ventas del día, órdenes abiertas, tiempo de entrega, alerta de existencia —agotados y en el mínimo de 3 piezas—, semáforo) | `/tablero` | Gerencias y Jefe de Refaccionaria | RF-26 |
| Corte de caja diario por forma de pago, con efectivo contado y diferencia (el botón de guardar el corte se habilita solo si hay ventas del día) | `/caja` | igual | RF-06 |
| Proveedores y compras (cada compra da entrada al inventario) | `/proveedores`, `/compras` | igual | RF-07, RF-10 |
| Cotizaciones (precios congelados, vigencia, conversión a venta) | `/cotizaciones` | ventas | RF-05 |
| Semáforo de desgaste, último servicio y mediciones; catálogo de componentes configurable | `/semaforo`, `/componentes` | todos menos Repartidor (catálogo: gerencias) | RF-19 a RF-22 |
| Recordatorios preventivos (plantilla; IA opcional) | `/recordatorios` | clientes | RF-23 a RF-25 |
| Entregas de refacciones a domicilio (asignación y confirmación por el repartidor) | `/entregas` | asigna: gerencias/jefe; confirma: repartidor | RF-29, RF-18 |
| Usuarios y roles | `/usuarios` | solo Gerente Principal | RF-28 |

**Ticket de venta:** formato de punto de venta (folio, fecha, cajero, partidas, total en letras, pago y devolución, agradecimiento). Es un comprobante interno **sin valor fiscal**. Los datos del negocio se editan en `configuracion.bat` (`AIVAC_NEGOCIO`, `AIVAC_DIRECCION`, `AIVAC_TELEFONO`, `AIVAC_RFC`, `AIVAC_MENSAJE_TICKET`).

**Recordatorios e IA:** el semáforo siempre se calcula con reglas. Por defecto el mensaje sale de una plantilla. Si se definen `AIVAC_IA=1` y `ANTHROPIC_API_KEY`, la redacción se pide a la API de Claude (y si falla se usa la plantilla). *Esa conexión no se ha probado con una clave real.* **Recordatorios por correo:** en la pantalla Recordatorios se ve la lista de componentes en amarillo o rojo de clientes que aceptan notificaciones y tienen correo; se marcan las casillas (o el botón «Enviar» de cada fila) para elegir a quién se le manda. El sistema redacta el mensaje (plantilla, o IA si está configurada) y lo envía por SMTP (en Gmail, con «contraseña de aplicación»; prueba los puertos 587 y 465); el historial guarda enviado o fallido con el motivo. Cada componente se avisa una vez cada 30 días. Los componentes en **rojo** se avisan **automáticamente** (hilo de fondo cada 15 minutos, `AIVAC_INTERVALO_MIN`, y al abrir el tablero o registrar órdenes y mediciones); los **amarillos** los envía el personal a mano. Se apaga con `AIVAC_AUTO_RECORDATORIOS=0`; sin datos SMTP no se envía nada. WhatsApp y SMS no se incluyen. *El envío se probó con un servidor simulado.*

**Semáforo automático:** al entregar una orden de trabajo, cada servicio renueva sus componentes (tabla `servicio_componente`: aceite → aceite de motor, balatas, bujías, bandas, amortiguadores y llantas) con el kilometraje y la fecha de esa orden; no hay que capturar nada. Así cualquier cliente con correo o teléfono y «acepta notificaciones» recibe sus avisos solo.

**Probar los recordatorios:** `preparar_pruebas.bat` pide las placas de un vehículo registrado, marca a su cliente como «acepta notificaciones» y le pone aceite y bujías en rojo y balatas en amarillo.

**Base de datos:** las tablas nuevas están en `db/sprint4_5.sql` (ya incluidas en `db/aivac_schema.sql`); `migrar.py` las crea en bases existentes sin borrar nada.

## Trabajo en equipo con Git
```
git clone <URL-del-repositorio>
git checkout -b mi-cambio      # trabajar en una rama
git add . && git commit -m "Descripción del cambio"
git push -u origin mi-cambio   # y abrir un Pull Request en GitHub
```
