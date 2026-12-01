"""Deja un vehículo con componentes desgastados para probar los recordatorios automáticos.

Uso:  python preparar_pruebas.py PLACAS
Ejemplo: python preparar_pruebas.py AJS-123-12

- Marca al cliente del vehículo como «acepta notificaciones».
- Registra servicios viejos: aceite y bujías en ROJO, balatas en AMARILLO (neumáticos quedan en verde).
Solo cambia el seguimiento de ese vehículo; es seguro repetirlo.
"""
import sys
from datetime import date, timedelta

import db

AVANCE = {"Aceite de motor": 1.10, "Bujías": 0.95, "Balatas": 0.80, "Neumáticos": 0.30}


def preparar(conn, placas):
    cur = conn.cursor()
    cur.execute("""SELECT v.id_vehiculo, v.kilometraje_actual, c.id_cliente, c.nombre, c.telefono, c.correo
                     FROM vehiculo v JOIN cliente c ON c.id_cliente = v.id_cliente WHERE v.placas = %s""", (placas.strip().upper(),))
    v = cur.fetchone()
    if v is None:
        raise SystemExit("No existe un vehículo con las placas %s. Regístrelo primero en el sistema." % placas)
    cur.execute("UPDATE cliente SET acepta_notificaciones = TRUE WHERE id_cliente = %s", (v["id_cliente"],))
    for nombre, pct in AVANCE.items():
        cur.execute("SELECT id_componente, intervalo_km, intervalo_dias FROM componente WHERE nombre = %s", (nombre,))
        c = cur.fetchone()
        if c is None:
            continue
        km = max(0, int(v["kilometraje_actual"] - c["intervalo_km"] * pct))
        fecha = date.today() - timedelta(days=int(c["intervalo_dias"] * pct))
        cur.execute("""INSERT INTO seguimiento_componente (id_vehiculo, id_componente, km_ultimo_servicio, fecha_ultimo_servicio)
                       VALUES (%s,%s,%s,%s) ON CONFLICT (id_vehiculo, id_componente)
                       DO UPDATE SET km_ultimo_servicio = EXCLUDED.km_ultimo_servicio, fecha_ultimo_servicio = EXCLUDED.fecha_ultimo_servicio""",
                    (v["id_vehiculo"], c["id_componente"], km, fecha))
    conn.commit()
    cur.execute("SELECT componente, desgaste_pct, estado FROM v_semaforo_desgaste WHERE id_vehiculo = %s ORDER BY desgaste_pct DESC", (v["id_vehiculo"],))
    return v, cur.fetchall()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    c = db.conectar()
    v, filas = preparar(c, sys.argv[1])
    c.close()
    print("Cliente: %s  (tel. %s, correo %s) - acepta notificaciones: sí" % (v["nombre"], v["telefono"], v["correo"]))
    for f in filas:
        print("  %-18s %5.0f%%  %s" % (f["componente"], f["desgaste_pct"], f["estado"].upper()))
    print("Listo. Entre a Recordatorios y pulse «Revisar y enviar ahora» (o espere a la revisión automática).")
