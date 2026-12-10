"""Aviso de existencias: cuando una refacción llega al stock mínimo (3 piezas para todas) o se agota, la aplicación muestra una
ventana emergente que dice que hay que comprar más de ese producto.

El aviso lo deja pendiente la base de datos (disparador trg_notificar_stock en db/sprint4_5.sql) cada vez que cambia la existencia,
así que aparece sin importar desde qué pantalla se vendió, se usó en una orden, se surtió o se ajustó el inventario. Aquí solo se
consultan los pendientes y se marcan como vistos al pulsar «Entendido». Un aviso se resuelve solo cuando la existencia se recupera.
No es un módulo aparte: no tiene pantalla propia ni menú.
"""


def pendientes(cur):
    """Avisos sin ver, con los agotados primero. Cada uno trae lo necesario para el texto de la ventana."""
    cur.execute("""SELECT n.id_notificacion AS id, p.codigo, p.nombre, p.stock_actual AS existencia, p.stock_minimo AS minimo,
                          (p.stock_actual = 0) AS agotado
                     FROM notificacion n JOIN producto p ON p.id_producto = n.id_producto
                    WHERE NOT n.resuelta AND NOT n.leida
                    ORDER BY (p.stock_actual = 0) DESC, p.stock_actual, p.nombre""")
    return cur.fetchall()


def enterado(conn, ids):
    """Marca como vistos los avisos indicados (los que la persona tuvo en pantalla). Devuelve cuántos."""
    ids = [int(i) for i in ids if str(i).isdigit()]
    if not ids:
        return 0
    cur = conn.cursor()
    cur.execute("UPDATE notificacion SET leida = TRUE WHERE id_notificacion IN (%s)" % ",".join(["%s"] * len(ids)), tuple(ids))
    n = cur.rowcount
    conn.commit()
    return n
