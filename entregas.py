"""Entregas del repartidor (RF-29, HU-20, HU-21): asignación, confirmación y kilometraje."""
import buscar
import validar


class EntregaError(Exception):
    """Error de validación o de regla de negocio de entregas."""


def repartidores(cur):
    cur.execute("""SELECT u.id_usuario, u.nombre_completo FROM usuario u JOIN rol r ON r.id_rol = u.id_rol
                    WHERE r.nombre = 'Repartidor' AND u.activo ORDER BY u.nombre_completo""")
    return cur.fetchall()


def vehiculos_reparto(cur):
    cur.execute("SELECT id_vehiculo, placas, marca, modelo, kilometraje_actual FROM vehiculo WHERE tipo_uso = 'reparto' ORDER BY placas")
    return cur.fetchall()


def ventas_sin_entrega(cur, limite=40):
    cur.execute("""SELECT t.id_venta, t.fecha, t.total, COALESCE(c.nombre, 'Venta de mostrador') AS cliente
                     FROM v_venta_total t LEFT JOIN cliente c ON c.id_cliente = t.id_cliente
                    WHERE NOT EXISTS (SELECT 1 FROM entrega e WHERE e.id_venta = t.id_venta AND e.estatus <> 'no_entregada')
                    ORDER BY t.fecha DESC LIMIT %s""", (limite,))
    return cur.fetchall()


def asignar(conn, id_venta, id_repartidor, destino, id_vehiculo=None):
    E = EntregaError
    id_venta = validar.entero(id_venta, "La venta", E, 1, 2147483647)
    id_repartidor = validar.entero(id_repartidor, "El repartidor", E, 1, 2147483647)
    destino = validar.texto(destino, "El destino", E, obligatorio=True, minimo=5, maximo=150)
    id_vehiculo = validar.entero(id_vehiculo, "El vehículo de reparto", E, 1, 2147483647, obligatorio=False)
    cur = conn.cursor()
    try:
        cur.execute("SELECT 1 FROM venta WHERE id_venta = %s", (id_venta,))
        if cur.fetchone() is None:
            raise E("La venta no existe.")
        cur.execute("""SELECT 1 FROM usuario u JOIN rol r ON r.id_rol = u.id_rol
                        WHERE u.id_usuario = %s AND r.nombre = 'Repartidor' AND u.activo""", (id_repartidor,))
        if cur.fetchone() is None:
            raise E("El usuario seleccionado no es un repartidor activo.")
        if id_vehiculo:
            cur.execute("SELECT 1 FROM vehiculo WHERE id_vehiculo = %s AND tipo_uso = 'reparto'", (id_vehiculo,))
            if cur.fetchone() is None:
                raise E("El vehículo seleccionado no es de reparto.")
        cur.execute("SELECT 1 FROM entrega WHERE id_venta = %s AND estatus <> 'no_entregada'", (id_venta,))
        if cur.fetchone():
            raise E("Esa venta ya tiene una entrega asignada.")
        cur.execute("""INSERT INTO entrega (id_venta, id_repartidor, id_vehiculo, destino) VALUES (%s,%s,%s,%s) RETURNING id_entrega""",
                    (id_venta, id_repartidor, id_vehiculo, destino))
        ide = cur.fetchone()["id_entrega"]
        conn.commit()
        return ide
    except Exception:
        conn.rollback()
        raise


def listar(cur, id_repartidor=None, estatus=None, texto=""):
    def consulta(q):
        cond, params = buscar.condicion(["e.destino", "COALESCE(c.nombre, 'mostrador')", "u.nombre_completo",
                                         "'v-' || lpad(e.id_venta::text, 5, '0')"], q)
        cur.execute("""SELECT e.*, 'v-' || lpad(e.id_venta::text, 5, '0') AS folio, u.nombre_completo AS repartidor,
                              COALESCE(c.nombre, 'Venta de mostrador') AS cliente, vh.placas
                         FROM entrega e JOIN usuario u ON u.id_usuario = e.id_repartidor
                         JOIN venta v ON v.id_venta = e.id_venta LEFT JOIN cliente c ON c.id_cliente = v.id_cliente
                         LEFT JOIN vehiculo vh ON vh.id_vehiculo = e.id_vehiculo
                        WHERE """ + cond + """ AND (%s::int IS NULL OR e.id_repartidor = %s::int) AND (%s::text IS NULL OR e.estatus = %s::text)
                        ORDER BY (e.estatus = 'pendiente') DESC, e.fecha_asignacion DESC""",
                    params + (id_repartidor, id_repartidor, estatus, estatus))
        return cur.fetchall()
    return buscar.con_respaldo(consulta, texto, ["destino", "cliente", "repartidor", "folio"])


def confirmar(conn, id_usuario, es_repartidor, id_entrega, resultado, kilometraje, observaciones=""):
    """El repartidor confirma una entrega propia (o la marca como no entregada). El kilometraje es opcional: solo aplica si la entrega se hizo con una unidad registrada."""
    E = EntregaError
    if resultado not in ("entregada", "no_entregada"):
        raise E("Resultado no válido.")
    obs = validar.libre(observaciones, "Las observaciones", E, 300, obligatorio=(resultado == "no_entregada"))
    km = validar.entero(kilometraje, "El kilometraje", E, 0, 2000000, obligatorio=False)
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM entrega WHERE id_entrega = %s FOR UPDATE", (id_entrega,))
        e = cur.fetchone()
        if e is None or (es_repartidor and e["id_repartidor"] != id_usuario):
            raise E("La entrega no existe o no es suya.")
        if e["estatus"] != "pendiente":
            raise E("Esa entrega ya fue cerrada.")
        if e["id_vehiculo"] and km is not None:
            cur.execute("SELECT kilometraje_actual FROM vehiculo WHERE id_vehiculo = %s FOR UPDATE", (e["id_vehiculo"],))
            actual = cur.fetchone()["kilometraje_actual"]
            if km < actual:
                raise E("El kilometraje (%s) no puede ser menor al registrado del vehículo (%s)." % (format(km, ","), format(actual, ",")))
            cur.execute("UPDATE vehiculo SET kilometraje_actual = %s WHERE id_vehiculo = %s", (km, e["id_vehiculo"]))   # RF-18
        cur.execute("""UPDATE entrega SET estatus = %s, fecha_entrega = now(), kilometraje = %s, observaciones = %s WHERE id_entrega = %s""",
                    (resultado, km, obs, id_entrega))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
