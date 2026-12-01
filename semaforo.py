"""Semáforo de desgaste de componentes (RF-19 a RF-22).

El cálculo base se hace con reglas (vista v_semaforo_desgaste): el desgaste es el mayor entre
km recorridos / intervalo en km y días transcurridos / intervalo en días. La IA no interviene aquí.
"""
from datetime import date, datetime
from decimal import Decimal

import buscar
import validar


class SemaforoError(Exception):
    """Error de validación o de regla de negocio del semáforo."""


UNIDADES = ("mm", "psi", "%", "V")
ETIQUETA = {"verde": "Verde", "amarillo": "Amarillo", "rojo": "Rojo"}


def componentes(cur):
    cur.execute("SELECT * FROM componente ORDER BY nombre")
    return cur.fetchall()


def guardar_componente(conn, datos, id_componente=None):
    E = SemaforoError
    nombre = validar.texto(datos.get("nombre"), "El nombre del componente", E, obligatorio=True, minimo=3, maximo=50)
    km = validar.entero(datos.get("intervalo_km"), "El intervalo en kilómetros", E, 100, 1000000)
    dias = validar.entero(datos.get("intervalo_dias"), "El intervalo en días", E, 7, 5000)
    amarillo = validar.entero(datos.get("umbral_amarillo"), "El umbral amarillo", E, 1, 99)
    rojo = validar.entero(datos.get("umbral_rojo"), "El umbral rojo", E, 2, 100)
    if amarillo >= rojo:
        raise E("El umbral amarillo debe ser menor que el rojo.")
    cur = conn.cursor()
    try:
        cur.execute("SELECT id_componente FROM componente WHERE lower(nombre) = lower(%s)", (nombre,))
        otro = cur.fetchone()
        if otro and otro["id_componente"] != id_componente:
            raise E("Ya existe un componente con ese nombre.")
        if id_componente is None:
            cur.execute("""INSERT INTO componente (nombre, intervalo_km, intervalo_dias, umbral_amarillo, umbral_rojo)
                           VALUES (%s,%s,%s,%s,%s) RETURNING id_componente""", (nombre, km, dias, amarillo, rojo))
            id_componente = cur.fetchone()["id_componente"]
        else:
            cur.execute("""UPDATE componente SET nombre=%s, intervalo_km=%s, intervalo_dias=%s, umbral_amarillo=%s, umbral_rojo=%s
                            WHERE id_componente=%s""", (nombre, km, dias, amarillo, rojo, id_componente))
            if cur.rowcount == 0:
                raise E("El componente no existe.")
        conn.commit()
        return id_componente
    except Exception:
        conn.rollback()
        raise


_SELECT = """SELECT s.id_seguimiento, v.id_vehiculo, v.placas, v.marca, v.modelo, v.kilometraje_actual,
                    cl.id_cliente, cl.nombre AS cliente, c.id_componente, c.nombre AS componente,
                    s.km_ultimo_servicio, s.fecha_ultimo_servicio,
                    v.kilometraje_actual - s.km_ultimo_servicio AS km_recorridos,
                    CURRENT_DATE - s.fecha_ultimo_servicio AS dias_transcurridos,
                    c.intervalo_km, c.intervalo_dias, sem.desgaste_pct, sem.estado
               FROM seguimiento_componente s
               JOIN vehiculo v ON v.id_vehiculo = s.id_vehiculo
               JOIN cliente cl ON cl.id_cliente = v.id_cliente
               JOIN componente c ON c.id_componente = s.id_componente
               JOIN v_semaforo_desgaste sem ON sem.id_vehiculo = s.id_vehiculo AND sem.componente = c.nombre"""


def resumen(cur, estado=None, texto=""):
    """Todos los componentes en seguimiento, del más desgastado al menos."""
    def consulta(q):
        cond, params = buscar.condicion(["v.placas", "v.marca", "v.modelo", "cl.nombre", "c.nombre"], q)
        cur.execute(_SELECT + " WHERE " + cond + " AND (%s::text IS NULL OR sem.estado = %s::text) ORDER BY sem.desgaste_pct DESC, v.placas",
                    params + (estado, estado))
        return cur.fetchall()
    return buscar.con_respaldo(consulta, texto, ["placas", "marca", "modelo", "cliente", "componente"])


def de_vehiculo(cur, id_vehiculo):
    cur.execute(_SELECT + " WHERE s.id_vehiculo = %s ORDER BY sem.desgaste_pct DESC", (id_vehiculo,))
    return cur.fetchall()


def obtener(cur, id_seguimiento):
    cur.execute(_SELECT + " WHERE s.id_seguimiento = %s", (id_seguimiento,))
    return cur.fetchone()


def registrar_servicio(conn, id_vehiculo, id_componente, km, fecha):
    """Anota el último servicio de un componente (RF-22). Si el km capturado supera al del vehículo, éste se actualiza (RF-18)."""
    E = SemaforoError
    id_vehiculo = validar.entero(id_vehiculo, "El vehículo", E, 1, 2147483647)
    id_componente = validar.entero(id_componente, "El componente", E, 1, 2147483647)
    km = validar.entero(km, "El kilometraje del servicio", E, 0, 2000000)
    try:
        f = datetime.strptime((fecha or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        raise E("Capture la fecha del servicio con el formato aaaa-mm-dd.")
    if f > date.today():
        raise E("La fecha del servicio no puede ser futura.")
    if f.year < 2000:
        raise E("La fecha del servicio es demasiado antigua.")
    cur = conn.cursor()
    try:
        cur.execute("SELECT kilometraje_actual FROM vehiculo WHERE id_vehiculo = %s FOR UPDATE", (id_vehiculo,))
        v = cur.fetchone()
        if v is None:
            raise E("El vehículo no existe.")
        cur.execute("SELECT 1 FROM componente WHERE id_componente = %s", (id_componente,))
        if cur.fetchone() is None:
            raise E("El componente no existe.")
        if km > v["kilometraje_actual"]:
            cur.execute("UPDATE vehiculo SET kilometraje_actual = %s WHERE id_vehiculo = %s", (km, id_vehiculo))
        cur.execute("""INSERT INTO seguimiento_componente (id_vehiculo, id_componente, km_ultimo_servicio, fecha_ultimo_servicio)
                       VALUES (%s,%s,%s,%s)
                       ON CONFLICT (id_vehiculo, id_componente)
                       DO UPDATE SET km_ultimo_servicio = EXCLUDED.km_ultimo_servicio, fecha_ultimo_servicio = EXCLUDED.fecha_ultimo_servicio
                       RETURNING id_seguimiento""", (id_vehiculo, id_componente, km, f))
        ids = cur.fetchone()["id_seguimiento"]
        conn.commit()
        return ids
    except Exception:
        conn.rollback()
        raise


def registrar_medicion(conn, id_usuario, id_vehiculo, id_componente, valor, unidad, nota=""):
    """Medición capturada por el mecánico (por ejemplo, espesor de balata en mm)."""
    E = SemaforoError
    id_vehiculo = validar.entero(id_vehiculo, "El vehículo", E, 1, 2147483647)
    id_componente = validar.entero(id_componente, "El componente", E, 1, 2147483647)
    v = validar.importe(valor, "El valor medido", E, maximo=Decimal("99999.99"))
    if unidad not in UNIDADES:
        raise E("Seleccione una unidad válida (%s)." % ", ".join(UNIDADES))
    nota = validar.libre(nota, "La nota", E, 200)
    cur = conn.cursor()
    try:
        cur.execute("SELECT 1 FROM vehiculo WHERE id_vehiculo = %s", (id_vehiculo,))
        if cur.fetchone() is None:
            raise E("El vehículo no existe.")
        cur.execute("SELECT 1 FROM componente WHERE id_componente = %s", (id_componente,))
        if cur.fetchone() is None:
            raise E("El componente no existe.")
        cur.execute("""INSERT INTO medicion_desgaste (id_vehiculo, id_componente, id_usuario, valor, unidad, nota)
                       VALUES (%s,%s,%s,%s,%s,%s) RETURNING id_medicion""", (id_vehiculo, id_componente, id_usuario, v, unidad, nota))
        idm = cur.fetchone()["id_medicion"]
        conn.commit()
        return idm
    except Exception:
        conn.rollback()
        raise


def mediciones(cur, id_vehiculo):
    cur.execute("""SELECT m.fecha, c.nombre AS componente, m.valor, m.unidad, m.nota, u.nombre_completo AS mecanico
                     FROM medicion_desgaste m JOIN componente c ON c.id_componente = m.id_componente
                     JOIN usuario u ON u.id_usuario = m.id_usuario WHERE m.id_vehiculo = %s ORDER BY m.fecha DESC, m.id_medicion DESC LIMIT 30""",
                (id_vehiculo,))
    return cur.fetchall()
