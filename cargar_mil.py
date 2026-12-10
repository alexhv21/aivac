"""Carga 1,000 registros FICTICIOS para probar el sistema con volumen (paginación, filtros, ventana de existencias, tablero).

Uso:   python cargar_mil.py            carga los datos
       python cargar_mil.py --quitar   borra solo lo que cargó este programa (los datos reales y los demo no se tocan)

Genera 250 refacciones, 250 clientes, 250 vehículos y 250 ventas (con sus partidas y movimientos de inventario):
  - Refacciones con código MIL-0001…; todas con el stock mínimo único (3). Unas están agotadas y otras exactamente en el
    mínimo, para que se vea la ventana de "hay que comprar más" y el aviso del tablero.
  - Clientes con correo @datos-prueba.mx y SIN aceptar notificaciones (así el envío automático de recordatorios nunca les escribe).
  - Vehículos con placas MIL-001…; ventas de los últimos 90 días hasta ayer (hoy queda sin ventas: el corte de caja de hoy sigue vacío).
Es idempotente: si ya se cargaron, no hace nada. Es determinista (misma semilla = mismos datos). Todos los nombres, teléfonos,
placas y precios son inventados; NO use este programa en la base de datos real de la tienda.
"""
import random
import sys
from datetime import datetime, timedelta
from decimal import Decimal

import catalogo
import db
import validar

DOMINIO = "@datos-prueba.mx"
PREFIJO_PRODUCTO = "MIL-"
PREFIJO_PLACAS = "MIL-"
N = 250                                     # registros de cada tipo (4 tipos = 1,000)

NOMBRES = ["Juan", "María", "José", "Ana", "Luis", "Carmen", "Carlos", "Laura", "Miguel", "Rosa", "Jorge", "Elena", "Pedro", "Sofía",
           "Daniel", "Lucía", "Ricardo", "Patricia", "Fernando", "Gabriela", "Alberto", "Verónica", "Héctor", "Diana", "Raúl", "Claudia",
           "Sergio", "Mónica", "Arturo", "Silvia", "Manuel", "Teresa", "Óscar", "Adriana", "Iván", "Marisol", "Rafael", "Alejandra"]
APELLIDOS = ["Hernández", "García", "Martínez", "López", "González", "Pérez", "Rodríguez", "Sánchez", "Ramírez", "Cruz", "Flores", "Gómez",
             "Morales", "Vázquez", "Jiménez", "Reyes", "Díaz", "Torres", "Gutiérrez", "Ruiz", "Mendoza", "Aguilar", "Ortiz", "Castillo",
             "Santiago", "Ramos", "Vargas", "Castro", "Romero", "Álvarez", "Salinas", "Luna", "Herrera", "Medina", "Rojas", "Chávez"]
EMPRESAS = ["Transportes", "Distribuidora", "Abarrotes", "Paquetería", "Refrigerados", "Materiales", "Ferretería", "Autotransportes"]
LUGARES = ["del Valle", "Monte Albán", "Oaxaca Norte", "La Esperanza", "El Parque", "San Felipe", "Las Flores", "Cinco Señores", "Del Centro", "Xoxocotlán"]

MODELOS = {"Nissan": ["Versa", "Sentra", "Tsuru", "March", "NP300", "Kicks"], "Chevrolet": ["Aveo", "Spark", "Chevy", "Silverado", "Beat"],
           "Volkswagen": ["Jetta", "Vento", "Polo", "Gol", "Tiguan"], "Ford": ["Fiesta", "Focus", "Ranger", "Figo", "Lobo"],
           "Toyota": ["Corolla", "Yaris", "Hilux", "Camry", "RAV4"], "Honda": ["Civic", "City", "CR-V", "Fit"],
           "Hyundai": ["Grand i10", "Accent", "Elantra"], "Kia": ["Rio", "Forte", "Sportage"], "Mazda": ["Mazda 3", "Mazda 2", "CX-5"],
           "Dodge": ["Attitude", "Neon", "Ram"], "Renault": ["Kwid", "Logan", "Duster"], "SEAT": ["Ibiza", "León"], "Suzuki": ["Swift", "Ertiga"]}

# (categoría, pieza, precio de compra base, ¿lleva vehículo?)
PIEZAS = [("Frenos", "Balatas delanteras", 260, True), ("Frenos", "Balatas traseras", 230, True), ("Frenos", "Disco de freno", 480, True),
          ("Frenos", "Líquido de frenos", 70, False), ("Lubricantes", "Aceite sintético 5W-30 (litro)", 110, False),
          ("Lubricantes", "Aceite 20W-50 (litro)", 80, False), ("Lubricantes", "Aceite para transmisión (litro)", 120, False),
          ("Encendido", "Bujías (juego)", 190, True), ("Encendido", "Cables de bujía", 240, True), ("Encendido", "Bobina de encendido", 520, True),
          ("Suspensión", "Amortiguador delantero", 590, True), ("Suspensión", "Amortiguador trasero", 470, True), ("Suspensión", "Rótula inferior", 260, True),
          ("Suspensión", "Terminal de dirección", 210, True), ("Llantas", "Llanta 185/65 R14", 880, False), ("Llantas", "Llanta 195/55 R15", 1050, False),
          ("Bandas y mangueras", "Banda de accesorios", 150, True), ("Bandas y mangueras", "Manguera superior de radiador", 130, True),
          ("Filtros", "Filtro de aceite", 60, True), ("Filtros", "Filtro de aire", 95, True), ("Filtros", "Filtro de gasolina", 110, True),
          ("Eléctrico", "Batería 12V", 1150, False), ("Eléctrico", "Marcha reconstruida", 1400, True), ("Eléctrico", "Foco H4", 55, False),
          ("Dirección", "Bomba de dirección hidráulica", 1300, True), ("Dirección", "Cremallera reconstruida", 2100, True),
          ("Refrigeración", "Radiador", 1250, True), ("Refrigeración", "Termostato", 120, True), ("Refrigeración", "Anticongelante (galón)", 140, False),
          ("Transmisión", "Kit de clutch", 1450, True), ("Transmisión", "Flecha homocinética", 780, True),
          ("Accesorios", "Tapetes universales (juego)", 210, False), ("Accesorios", "Limpiaparabrisas (par)", 140, False)]
MARCAS_PIEZA = ["Bosch", "Monroe", "Moog", "Gonher", "Valvoline", "Castrol", "NGK", "Denso", "Fram", "ACDelco", "KYB", "Mobil", "Gates", "Hella"]
UBICACION = "Estante %s-%d"


def _nombre(r):
    return "%s %s %s" % (r.choice(NOMBRES), r.choice(APELLIDOS), r.choice(APELLIDOS))


def _cargado(cur):
    cur.execute("SELECT 1 FROM cliente WHERE correo LIKE %s LIMIT 1", ("%" + DOMINIO,))
    return cur.fetchone() is not None


def cargar(conn, semilla=2026, ahora=None):
    """Carga los 1,000 registros. Devuelve un diccionario con las cantidades, o None si ya estaban cargados."""
    cur = conn.cursor()
    if _cargado(cur):
        return None
    cur.execute("SELECT id_usuario FROM usuario WHERE nombre_usuario = 'gerente.admin'")
    u = cur.fetchone()
    if not u:
        raise SystemExit("Falta el usuario gerente.admin: ejecute primero cargar_datos.bat (migrar.py y seed_demo.py).")
    id_usuario = u["id_usuario"]
    cur.execute("SELECT id_proveedor FROM proveedor ORDER BY id_proveedor")
    proveedores = [x["id_proveedor"] for x in cur.fetchall()] or [None]
    cur.execute("SELECT nombre, id_categoria FROM categoria")
    categorias = {x["nombre"]: x["id_categoria"] for x in cur.fetchall()}
    r = random.Random(semilla)
    ahora = ahora or datetime.now()
    estandar = catalogo.STOCK_MINIMO_ESTANDAR

    # ---- refacciones -------------------------------------------------------------------------------------------------
    productos = []                                         # dicts con lo necesario para vender
    combinaciones = [(p, m) for p in PIEZAS for m in (list(MODELOS) if p[3] else [None])]
    r.shuffle(combinaciones)
    for i in range(N):
        (cat, pieza, base, con_veh), marca_veh = combinaciones[i % len(combinaciones)]
        modelo = r.choice(MODELOS[marca_veh]) if marca_veh else None
        nombre = "%s %s %s" % (pieza, marca_veh, modelo) if marca_veh else pieza
        compra = Decimal(base * r.uniform(0.85, 1.2)).quantize(Decimal("0.01"))
        venta = (compra * Decimal(r.choice(["1.25", "1.3", "1.35", "1.4"]))).quantize(Decimal("0.01"))
        suerte = r.random()
        if suerte < 0.08:
            final = 0                                          # agotado
        elif suerte < 0.20:
            final = estandar                                   # justo en el mínimo
        else:
            final = estandar + r.randint(1, 55)
        productos.append({"codigo": "%s%04d" % (PREFIJO_PRODUCTO, i + 1), "nombre": nombre[:100], "categoria": cat, "compra": compra, "venta": venta,
                          "final": final, "vendido": 0, "marca": r.choice(MARCAS_PIEZA), "veh": ("%s %s" % (marca_veh, modelo)) if marca_veh else None,
                          "ubicacion": UBICACION % (r.choice("ABCDEFGH"), r.randint(1, 9))})

    # ---- clientes y vehículos ----------------------------------------------------------------------------------------
    clientes = []
    for i in range(N):
        t = r.random()
        tipo = "particular" if t < 0.85 else "flotilla" if t < 0.95 else "taller"
        nombre = ("%s %s" % (r.choice(EMPRESAS), r.choice(LUGARES))) if tipo == "flotilla" else \
                 ("Taller %s" % r.choice(APELLIDOS)) if tipo == "taller" else _nombre(r)
        clientes.append({"nombre": nombre[:100], "tipo": tipo, "tel": "951555%04d" % i, "correo": "cliente%04d%s" % (i + 1, DOMINIO)})
    marcas = [m for m in MODELOS if m in validar.MARCAS]
    vehiculos = []
    for i in range(N):
        marca = r.choice(marcas)
        vehiculos.append({"cliente": i, "placas": "%s%03d" % (PREFIJO_PLACAS, i + 1), "marca": marca,
                          "modelo": r.choice(MODELOS[marca]), "anio": r.randint(2005, 2025), "uso": "reparto" if r.random() < 0.15 else "particular",
                          "km": r.randint(5000, 220000)})
    r.shuffle(vehiculos)
    for i, v in enumerate(vehiculos):
        v["cliente"] = i                                      # cada cliente con un vehículo y orden de placas mezclado

    # ---- ventas (se planean antes para que el stock final cuadre) ------------------------------------------------------
    ventas = []
    for _ in range(N):
        dias, minutos = r.randint(1, 90), r.randint(9 * 60, 19 * 60)
        fecha = (ahora - timedelta(days=dias)).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=minutos)
        partidas, usados = [], set()
        for _ in range(r.choice([1, 1, 1, 2, 2, 3])):
            k = r.randrange(N)
            if k in usados:
                continue
            usados.add(k)
            cant = r.choice([1, 1, 1, 2, 2, 3, 4])
            partidas.append((k, cant))
            productos[k]["vendido"] += cant
        total = sum(productos[k]["venta"] * c for k, c in partidas)
        pago = r.choices(["efectivo", "tarjeta", "transferencia", "credito"], [55, 25, 15, 5])[0]
        recibido = cambio = None
        if pago == "efectivo":
            recibido = Decimal(-(-int(total) // 50) * 50 + (50 if r.random() < 0.4 else 0))
            if recibido < total:
                recibido += 50
            cambio = recibido - total
        ventas.append({"fecha": fecha, "cliente": r.randrange(N), "pago": pago, "partidas": partidas, "recibido": recibido, "cambio": cambio})

    # ---- inserciones -------------------------------------------------------------------------------------------------
    for p in productos:
        cur.execute("""INSERT INTO producto (id_categoria, id_proveedor, codigo, nombre, precio_compra, precio_venta, stock_actual, stock_minimo,
                                              marca, descripcion, compatibilidad, ubicacion)
                       VALUES (%s,%s,%s,%s,%s,%s,0,%s,%s,%s,%s,%s) RETURNING id_producto""",
                    (categorias[p["categoria"]], r.choice(proveedores), p["codigo"], p["nombre"], p["compra"], p["venta"], estandar, p["marca"],
                     "Dato de prueba (ficticio).", p["veh"], p["ubicacion"]))
        p["id"] = cur.fetchone()["id_producto"]
        if p["final"] + p["vendido"] > 0:                      # un producto agotado y sin ventas nunca tuvo entrada
            cur.execute("""INSERT INTO movimiento_inventario (id_producto, id_usuario, tipo, cantidad, fecha, referencia)
                           VALUES (%s,%s,'entrada',%s,%s,'Carga de datos de prueba')""", (p["id"], id_usuario, p["final"] + p["vendido"], ahora - timedelta(days=95)))
    for c in clientes:
        cur.execute("""INSERT INTO cliente (nombre, tipo_cliente, telefono, correo, acepta_notificaciones) VALUES (%s,%s,%s,%s,FALSE) RETURNING id_cliente""",
                    (c["nombre"], c["tipo"], c["tel"], c["correo"]))
        c["id"] = cur.fetchone()["id_cliente"]
    for v in vehiculos:
        cur.execute("""INSERT INTO vehiculo (id_cliente, placas, marca, modelo, anio, tipo_uso, kilometraje_actual) VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                    (clientes[v["cliente"]]["id"], v["placas"], v["marca"], v["modelo"], v["anio"], v["uso"], v["km"]))
    for v in sorted(ventas, key=lambda x: x["fecha"]):
        cur.execute("""INSERT INTO venta (id_cliente, id_usuario, fecha, forma_pago, monto_recibido, cambio) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id_venta""",
                    (clientes[v["cliente"]]["id"], id_usuario, v["fecha"], v["pago"], v["recibido"], v["cambio"]))
        idv = cur.fetchone()["id_venta"]
        for k, cant in v["partidas"]:
            p = productos[k]
            cur.execute("INSERT INTO detalle_venta (id_venta, id_producto, cantidad, precio_unitario) VALUES (%s,%s,%s,%s)", (idv, p["id"], cant, p["venta"]))
            cur.execute("""INSERT INTO movimiento_inventario (id_producto, id_usuario, tipo, cantidad, fecha, referencia)
                           VALUES (%s,%s,'salida',%s,%s,%s)""", (p["id"], id_usuario, cant, v["fecha"], "V-%05d" % idv))
    conn.commit()
    return {"refacciones": len(productos), "clientes": len(clientes), "vehiculos": len(vehiculos), "ventas": len(ventas),
            "agotadas": sum(1 for p in productos if p["final"] == 0), "en_minimo": sum(1 for p in productos if p["final"] == estandar)}


def quitar(conn):
    """Borra solo los registros que creó cargar(). Devuelve cuántos de cada tipo se eliminaron."""
    cur = conn.cursor()
    mios = "(SELECT id_cliente FROM cliente WHERE correo LIKE %s)"
    patron = "%" + DOMINIO
    out = {}
    cur.execute("DELETE FROM venta WHERE id_cliente IN " + mios, (patron,)); out["ventas"] = cur.rowcount
    cur.execute("DELETE FROM vehiculo WHERE placas LIKE %s AND id_cliente IN " + mios, (PREFIJO_PLACAS + "%", patron)); out["vehiculos"] = cur.rowcount
    cur.execute("DELETE FROM movimiento_inventario WHERE id_producto IN (SELECT id_producto FROM producto WHERE codigo LIKE %s)", (PREFIJO_PRODUCTO + "%",))
    cur.execute("DELETE FROM producto WHERE codigo LIKE %s", (PREFIJO_PRODUCTO + "%",)); out["refacciones"] = cur.rowcount
    cur.execute("DELETE FROM cliente WHERE correo LIKE %s", (patron,)); out["clientes"] = cur.rowcount
    conn.commit()
    return out


if __name__ == "__main__":
    c = db.conectar()
    if "--quitar" in sys.argv:
        print("Se borraron los datos de prueba: %s" % ", ".join("%d %s" % (n, k) for k, n in quitar(c).items()))
    else:
        res = cargar(c)
        if res is None:
            print("Los 1,000 datos de prueba ya estaban cargados. No se hizo ningún cambio (use --quitar para borrarlos).")
        else:
            print("Listo: %(refacciones)d refacciones, %(clientes)d clientes, %(vehiculos)d vehículos y %(ventas)d ventas (1,000 registros).\n"
                  "Hay %(agotadas)d refacciones agotadas y %(en_minimo)d en el stock mínimo: revise Notificaciones y el Tablero." % res)
    c.close()
