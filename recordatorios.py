"""Recordatorios preventivos por correo (RF-23, RF-24, RF-25).

- Solo se generan para clientes que aceptan notificaciones y tienen correo registrado.
- El semáforo (verde/amarillo/rojo) siempre se calcula con reglas (semaforo.py). La IA es OPCIONAL y solo ayuda
  a redactar el texto a partir del historial; no cambia el estado ni sustituye la revisión del mecánico.
- El sistema envía el correo por sí mismo (SMTP) y deja el resultado en el historial (enviado o fallido, con el motivo).
- Los componentes en ROJO se avisan automáticamente (hilo de fondo cada AIVAC_INTERVALO_MIN minutos y al abrir las pantallas
  principales); los componentes en AMARILLO los envía el personal de forma manual desde la pantalla de recordatorios.
"""
import json
import os
import urllib.request

import buscar
import envios
import semaforo
import validar


class RecordatorioError(Exception):
    """Error de validación o de regla de negocio de recordatorios."""


MEDIOS = ("correo",)


def pendientes_de_aviso(cur, texto="", reintento=False, estados=("amarillo", "rojo")):
    """Componentes en amarillo o rojo (o solo los estados indicados) de clientes que aceptan notificaciones y aún no tienen
    recordatorio reciente."""
    estados = tuple(e for e in estados if e in ("amarillo", "rojo")) or ("rojo",)
    cur.execute("""SELECT s.id_seguimiento, v.placas, v.marca, v.modelo, cl.nombre AS cliente, cl.telefono, cl.correo,
                          c.nombre AS componente, sem.desgaste_pct, sem.estado
                     FROM seguimiento_componente s
                     JOIN vehiculo v ON v.id_vehiculo = s.id_vehiculo JOIN cliente cl ON cl.id_cliente = v.id_cliente
                     JOIN componente c ON c.id_componente = s.id_componente
                     JOIN v_semaforo_desgaste sem ON sem.id_vehiculo = s.id_vehiculo AND sem.componente = c.nombre
                    WHERE sem.estado IN (@ESTADOS@) AND cl.acepta_notificaciones
                      AND NOT EXISTS (SELECT 1 FROM recordatorio r WHERE r.id_seguimiento = s.id_seguimiento
                                       AND ((r.estatus IN ('pendiente', 'enviado') AND r.creado > now() - interval '30 days')
                                        OR (%s AND r.estatus = 'fallido' AND r.creado > now() - interval '1 day')))
                    ORDER BY sem.desgaste_pct DESC""".replace("@ESTADOS@", ", ".join("'%s'" % e for e in estados)), (not reintento,))
    filas = cur.fetchall()
    if texto.strip():
        t = buscar.normalizar(texto)
        filas = [f for f in filas if t in buscar.normalizar(" ".join(str(f[k]) for k in ("placas", "marca", "modelo", "cliente", "componente")))]
    return filas


def redactar_plantilla(s):
    """Mensaje estándar (reglas, sin IA)."""
    urgencia = "ya está en nivel crítico" if s["estado"] == "rojo" else "se acerca a su límite de servicio"
    return ("Hola %s, le saludamos del Taller de Alineación y Balanceo Castellanos. Revisamos el historial de su %s %s (placas %s): "
            "el servicio de %s %s (%s%% de su intervalo). Le recomendamos agendar una revisión. Gracias por su confianza."
            % (s["cliente"].split()[0], s["marca"] or "vehículo", s["modelo"] or "", s["placas"], s["componente"].lower(), urgencia,
               int(s["desgaste_pct"]))).replace("  ", " ")


def ia_activa():
    return os.environ.get("AIVAC_IA") == "1" and bool(os.environ.get("ANTHROPIC_API_KEY"))


def redactar_con_ia(cur, s):
    """Redacta con la API de Claude si está configurada; ante cualquier falla devuelve None (se usa la plantilla).
    Recibe el historial del vehículo, pero el estado del semáforo ya viene calculado por reglas."""
    if not ia_activa():
        return None
    try:
        hist = semaforo.de_vehiculo(cur, s["id_vehiculo"])
        resumen = "; ".join("%s: %s%% (%s)" % (h["componente"], int(h["desgaste_pct"]), h["estado"]) for h in hist)
        peticion = {"model": os.environ.get("AIVAC_IA_MODELO", "claude-sonnet-5-5"), "max_tokens": 300,
                    "messages": [{"role": "user", "content":
                        "Redacta un recordatorio breve (máximo 60 palabras), amable y en español de México para un cliente de un taller. "
                        "Cliente: %s. Vehículo: %s %s placas %s. Componente a revisar: %s (%s%% de su intervalo). "
                        "Resumen del historial: %s. No inventes precios ni promociones, no prometas diagnósticos; invita a agendar una revisión. "
                        "Devuelve solo el mensaje." % (s["cliente"], s["marca"], s["modelo"], s["placas"], s["componente"], int(s["desgaste_pct"]), resumen)}]}
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(peticion).encode(), method="POST",
                                     headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                                              "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as r:
            texto = json.load(r)["content"][0]["text"].strip()
        return texto if 10 < len(texto) <= 600 else None
    except Exception:
        return None



def generar(conn, id_seguimiento, medio):
    E = RecordatorioError
    id_seguimiento = validar.entero(id_seguimiento, "El seguimiento", E, 1, 2147483647)
    if medio not in MEDIOS:
        raise E("El único medio de envío disponible es el correo.")
    cur = conn.cursor()
    try:
        s = semaforo.obtener(cur, id_seguimiento)
        if s is None:
            raise E("El seguimiento no existe.")
        cur.execute("SELECT acepta_notificaciones, telefono, correo FROM cliente WHERE id_cliente = %s", (s["id_cliente"],))
        cl = cur.fetchone()
        if not cl["acepta_notificaciones"]:
            raise E("El cliente no aceptó recibir notificaciones.")
        if medio == "correo" and not cl["correo"]:
            raise E("El cliente no tiene correo registrado.")
        if s["estado"] == "verde":
            raise E("El componente está en verde: no requiere recordatorio.")
        cur.execute("""SELECT 1 FROM recordatorio WHERE id_seguimiento = %s AND estatus IN ('pendiente','enviado')
                          AND creado > now() - interval '30 days'""", (id_seguimiento,))
        if cur.fetchone():
            raise E("Ya existe un recordatorio reciente para este componente.")
        mensaje = redactar_con_ia(cur, s)
        origen = "ia" if mensaje else "plantilla"
        mensaje = mensaje or redactar_plantilla(s)
        cur.execute("""INSERT INTO recordatorio (id_seguimiento, medio, mensaje, estatus, redactado_con)
                       VALUES (%s,%s,%s,'pendiente',%s) RETURNING id_recordatorio""", (id_seguimiento, medio, mensaje, origen))
        idr = cur.fetchone()["id_recordatorio"]
        conn.commit()
        return idr
    except Exception:
        conn.rollback()
        raise


def listar(cur, estatus=None):
    cur.execute("""SELECT r.*, v.placas, v.marca, v.modelo, cl.nombre AS cliente, cl.telefono, cl.correo, c.nombre AS componente
                     FROM recordatorio r JOIN seguimiento_componente s ON s.id_seguimiento = r.id_seguimiento
                     JOIN vehiculo v ON v.id_vehiculo = s.id_vehiculo JOIN cliente cl ON cl.id_cliente = v.id_cliente
                     JOIN componente c ON c.id_componente = s.id_componente
                    WHERE (%s::text IS NULL OR r.estatus = %s::text) ORDER BY (r.estatus = 'pendiente') DESC, r.creado DESC""", (estatus, estatus))
    return cur.fetchall()


def enviar(conn, id_recordatorio):
    """Envía un recordatorio pendiente por su medio y deja el resultado (enviado o fallido, con el motivo).
    Si el medio no está configurado no cambia nada: el personal puede enviarlo a mano con el enlace."""
    cur = conn.cursor()
    cur.execute("""SELECT r.id_recordatorio, r.estatus, r.medio, r.mensaje, cl.telefono, cl.correo, cl.acepta_notificaciones
                     FROM recordatorio r JOIN seguimiento_componente s ON s.id_seguimiento = r.id_seguimiento
                     JOIN vehiculo v ON v.id_vehiculo = s.id_vehiculo JOIN cliente cl ON cl.id_cliente = v.id_cliente
                    WHERE r.id_recordatorio = %s""", (id_recordatorio,))
    r = cur.fetchone()
    if r is None:
        raise RecordatorioError("El recordatorio no existe.")
    if r["estatus"] != "pendiente":
        raise RecordatorioError("Ese recordatorio ya fue marcado como %s." % r["estatus"])
    if not r["acepta_notificaciones"]:
        raise RecordatorioError("El cliente ya no acepta notificaciones.")
    if not envios.configurado(r["medio"]):
        raise RecordatorioError("El envío por %s no está configurado; use «Abrir para enviar» y marque el resultado." % r["medio"])
    try:
        envios.enviar(r["medio"], r["telefono"], r["correo"], r["mensaje"])
        estatus, detalle = "enviado", None
    except envios.EnvioError as e:
        estatus, detalle = "fallido", str(e)[:300]
    cur.execute("UPDATE recordatorio SET estatus = %s, fecha_envio = now(), detalle_envio = %s WHERE id_recordatorio = %s",
                (estatus, detalle, id_recordatorio))
    conn.commit()
    return estatus, detalle


def enviar_pendientes(conn):
    """Envía todos los pendientes cuyo medio esté configurado. Devuelve (enviados, fallidos, omitidos)."""
    cur = conn.cursor()
    cur.execute("SELECT id_recordatorio FROM recordatorio WHERE estatus = 'pendiente' ORDER BY id_recordatorio")
    ids = [x["id_recordatorio"] for x in cur.fetchall()]
    ok = mal = omit = 0
    for i in ids:
        try:
            est, _ = enviar(conn, i)
            ok += est == "enviado"
            mal += est == "fallido"
        except RecordatorioError:
            omit += 1
    return ok, mal, omit


ORDEN_MEDIOS = ("correo",)


def avisar(conn, c, medios):
    """Avisa por un componente probando los medios en orden hasta que uno funcione. Devuelve (generados, enviados, fallidos)."""
    gen = ok = mal = 0
    for medio in medios:
        if not c["correo"]:
            continue
        try:
            idr = generar(conn, c["id_seguimiento"], medio)
        except RecordatorioError:
            break
        gen += 1
        estatus, _ = enviar(conn, idr)
        if estatus == "enviado":
            return gen, ok + 1, mal
        mal += 1
    return gen, ok, mal


def enviar_a(conn, ids_seguimiento):
    """Envío manual a los componentes elegidos por el personal. Devuelve (enviados, fallidos, motivos)."""
    medios = [m for m in ORDEN_MEDIOS if envios.configurado(m)]
    if not medios:
        raise RecordatorioError("No hay ningún medio de envío configurado (vea configuracion.bat).")
    cur = conn.cursor()
    pedidos = {int(i) for i in ids_seguimiento if str(i).isdigit()}
    ok = mal = 0
    motivos = []
    for c in pendientes_de_aviso(cur, reintento=True):
        if c["id_seguimiento"] in pedidos:
            g, o, m = avisar(conn, c, medios)
            ok += o; mal += m
            if not o:
                motivos.append("%s: %s" % (c["cliente"], "sin dato de contacto para los medios activos" if not g else "no se pudo enviar (vea el historial)"))
    if not ok and not mal and not motivos:
        raise RecordatorioError("No se encontró ningún componente pendiente de aviso entre los elegidos.")
    return ok, mal, motivos


def ciclo_automatico(conn):
    """Genera y envía los recordatorios de los componentes en ROJO, sin intervención de nadie.

    Para cada componente en rojo de un cliente que acepta notificaciones prueba los medios configurados (hoy solo correo).
    Los amarillos no se envían aquí: los manda el personal desde la pantalla de recordatorios.
    Devuelve (generados, enviados, fallidos)."""
    medios = [m for m in ORDEN_MEDIOS if envios.configurado(m)]
    if not medios:
        return 0, 0, 0
    cur = conn.cursor()
    cur.execute("SELECT pg_try_advisory_lock(45010) AS ok")      # evita que dos procesos hagan el ciclo a la vez
    if not cur.fetchone()["ok"]:
        return 0, 0, 0
    gen = ok = mal = 0
    try:
        for c in pendientes_de_aviso(cur, estados=("rojo",)):
            g, o, m = avisar(conn, c, medios)
            gen += g; ok += o; mal += m
    finally:
        conn.cursor().execute("SELECT pg_advisory_unlock(45010)")
        conn.commit()
    return gen, ok, mal


_ultimo = [0.0]


def disparar_automatico(minimo_segundos=60):
    """Revisa los componentes en rojo en un hilo aparte (nunca hace esperar a quien usa la pantalla) y a lo más una vez por minuto.
    Se llama al abrir el tablero y los recordatorios, y al registrar órdenes y mediciones, que son los momentos en que un
    componente puede pasar a rojo."""
    import threading
    import time

    import db

    if os.environ.get("AIVAC_AUTO_RECORDATORIOS", "1") != "1" or os.environ.get("AIVAC_PRUEBAS") == "1":
        return False
    if time.time() - _ultimo[0] < minimo_segundos:
        return False
    _ultimo[0] = time.time()

    def trabajo():
        try:
            c = db.conectar()
            try:
                ciclo_automatico(c)
            finally:
                c.close()
        except Exception:
            pass
    threading.Thread(target=trabajo, name="recordatorios-rojos", daemon=True).start()
    return True


def iniciar_programador(minutos=15):
    """Hilo de fondo: revisa y envía recordatorios cada cierto tiempo mientras el sistema esté encendido."""
    import threading
    import time

    import db

    def bucle():
        time.sleep(20)
        while True:
            try:
                c = db.conectar()
                try:
                    ciclo_automatico(c)
                finally:
                    c.close()
            except Exception:
                pass          # un fallo (por ejemplo, la base apagada) no debe tumbar el sistema; se reintenta en el siguiente ciclo
            time.sleep(max(1, minutos) * 60)
    t = threading.Thread(target=bucle, name="recordatorios-auto", daemon=True)
    t.start()
    return t
