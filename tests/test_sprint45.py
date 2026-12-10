"""Pruebas de los Sprints 4 y 5: tablero, corte de caja, compras, semáforo, cotizaciones, entregas, recordatorios, usuarios y ticket."""
import unittest
from datetime import date, timedelta
from decimal import Decimal

import soporte
import caja
import compras
import cotizaciones
import entregas
import letras
import recordatorios
import semaforo
import usuarios
import ventas
from app import crear_app

CLAVE = "Demo2026!"


def setUpModule():
    soporte.guardar_stock_inicial()


class Base(unittest.TestCase):
    def setUp(self):
        soporte.restaurar()
        self.conn = soporte.conn()
        self.cur = self.conn.cursor()
        self.cli = crear_app().test_client()

    def tearDown(self):
        self.conn.close()

    def uid(self, usuario):
        self.cur.execute("SELECT id_usuario FROM usuario WHERE nombre_usuario = %s", (usuario,))
        return self.cur.fetchone()["id_usuario"]

    def entrar(self, usuario):
        return self.cli.post("/login", data={"usuario": usuario, "contrasena": CLAVE})

    def producto(self, codigo="BAL-001"):
        self.cur.execute("SELECT id_producto, stock_actual, precio_venta FROM producto WHERE codigo = %s", (codigo,))
        return self.cur.fetchone()

    def vender(self, cantidad=1, pago="tarjeta", codigo="BAL-001"):
        p = self.producto(codigo)
        return ventas.registrar_venta(self.conn, self.uid("gerente.admin"), None, pago, [{"tipo": "producto", "id": p["id_producto"], "cantidad": cantidad}],
                                      "5000" if pago == "efectivo" else None)


class PruebasTicket(Base):
    def test_importe_en_letras(self):
        self.assertEqual(letras.importe_en_letras(1234.5), "MIL DOSCIENTOS TREINTA Y CUATRO PESOS 50/100 M.N.")
        self.assertEqual(letras.importe_en_letras(1), "UN PESO 00/100 M.N.")
        self.assertEqual(letras.importe_en_letras(21000), "VEINTIÚN MIL PESOS 00/100 M.N.")
        self.assertEqual(letras.importe_en_letras(2000000), "DOS MILLONES DE PESOS 00/100 M.N.")
        self.assertEqual(letras.importe_en_letras(100), "CIEN PESOS 00/100 M.N.")

    def test_ticket_muestra_formato_de_tienda(self):
        idv = self.vender(2, "efectivo")
        self.entrar("gerente.admin")
        r = self.cli.get("/ventas/%d/comprobante" % idv)
        t = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 200)
        for esperado in ("GRACIAS POR SU COMPRA", "SON:", "Su devolución", "V-%05d" % idv, "No es factura", "Artículos"):
            self.assertIn(esperado, t)


class PruebasCaja(Base):
    def test_corte_por_forma_de_pago_y_diferencia(self):
        self.vender(1, "efectivo"); self.vender(1, "tarjeta")
        c = caja.corte(self.cur, date.today())
        pr = self.producto()["precio_venta"]
        self.assertEqual(c["total"], pr * 2)
        self.assertEqual(c["efectivo"], pr)
        self.assertEqual(c["ventas"], 2)
        caja.registrar_corte(self.conn, self.uid("gerente.admin"), date.today(), str(pr - 10), "faltante")
        self.assertEqual(caja.corte(self.cur, date.today())["cortes"][0]["diferencia"], Decimal("-10.00"))

    def test_validaciones_del_corte(self):
        with self.assertRaises(caja.CajaError):
            caja.fecha_valida((date.today() + timedelta(days=1)).isoformat())
        with self.assertRaises(caja.CajaError):
            caja.fecha_valida("31/12/2026")
        with self.assertRaises(caja.CajaError):
            caja.registrar_corte(self.conn, self.uid("gerente.admin"), date.today(), "abc")
        with self.assertRaises(caja.CajaError):
            caja.registrar_corte(self.conn, self.uid("gerente.admin"), date.today(), "-5")

    def test_tablero_cuenta_ventas_del_dia(self):
        self.vender(1)
        t = caja.tablero(self.cur)
        self.assertEqual(t["ventas_hoy"]["n"], 1)
        self.assertEqual(len(t["semana"]), 7)

    def test_tablero_con_ordenes_entregadas(self):
        self.cur.execute("SELECT id_vehiculo FROM vehiculo LIMIT 1"); veh = self.cur.fetchone()["id_vehiculo"]
        self.cur.execute("""INSERT INTO orden_trabajo (id_vehiculo, id_mecanico, fecha_ingreso, fecha_entrega, kilometraje_ingreso, estatus)
                            VALUES (%s,%s, now() - interval '3 days', now(), 100, 'entregada')""", (veh, self.uid("mecanico1")))
        self.conn.commit()
        t = caja.tablero(self.cur)
        self.assertAlmostEqual(t["entrega_horas"], 72, delta=1)
        self.entrar("gerente.principal")
        self.assertIn("3.0 días", self.cli.get("/tablero").get_data(as_text=True))

    def test_pantallas_de_caja_y_tablero_por_rol(self):
        self.entrar("gerente.admin")
        for url in ("/tablero", "/caja", "/caja?fecha=%s" % date.today().isoformat()):
            self.assertEqual(self.cli.get(url).status_code, 200, url)
        self.assertEqual(self.cli.get("/caja?fecha=2099-01-01").status_code, 200)
        self.cli.get("/logout"); self.entrar("mecanico1")
        self.assertEqual(self.cli.get("/tablero").status_code, 403)
        self.assertEqual(self.cli.get("/caja").status_code, 403)


class PruebasCompras(Base):
    def test_compra_da_entrada_al_inventario_y_actualiza_costo(self):
        p = self.producto()
        self.cur.execute("SELECT id_proveedor FROM proveedor LIMIT 1")
        prov = self.cur.fetchone()["id_proveedor"]
        idc = compras.registrar_compra(self.conn, self.uid("refacciones"), prov, [{"id_producto": p["id_producto"], "cantidad": 10, "costo": "55.50"}], "F-123", "prueba")
        self.assertEqual(self.producto()["stock_actual"], p["stock_actual"] + 10)
        cab, filas, total = compras.obtener_compra(self.cur, idc)
        self.assertEqual(total, Decimal("555.00"))
        self.cur.execute("SELECT precio_compra FROM producto WHERE id_producto = %s", (p["id_producto"],))
        self.assertEqual(self.cur.fetchone()["precio_compra"], Decimal("55.50"))
        self.cur.execute("SELECT COUNT(*) AS n FROM movimiento_inventario WHERE referencia = %s", ("COMPRA-%d" % idc,))
        self.assertEqual(self.cur.fetchone()["n"], 1)

    def test_compra_invalida_no_deja_datos_a_medias(self):
        p = self.producto()
        self.cur.execute("SELECT id_proveedor FROM proveedor LIMIT 1")
        prov = self.cur.fetchone()["id_proveedor"]
        malas = [[], [{"id_producto": p["id_producto"], "cantidad": 0, "costo": "10"}],
                 [{"id_producto": p["id_producto"], "cantidad": 1, "costo": "abc"}],
                 [{"id_producto": p["id_producto"], "cantidad": 1, "costo": "1"}, {"id_producto": p["id_producto"], "cantidad": 1, "costo": "1"}],
                 [{"id_producto": 999999, "cantidad": 1, "costo": "1"}]]
        for partidas in malas:
            with self.assertRaises(compras.CompraError):
                compras.registrar_compra(self.conn, self.uid("refacciones"), prov, partidas)
        with self.assertRaises(compras.CompraError):
            compras.registrar_compra(self.conn, self.uid("refacciones"), 999999, [{"id_producto": p["id_producto"], "cantidad": 1, "costo": "1"}])
        self.cur.execute("SELECT COUNT(*) AS n FROM compra"); self.assertEqual(self.cur.fetchone()["n"], 0)
        self.assertEqual(self.producto()["stock_actual"], p["stock_actual"])

    def test_proveedor_valida_nombre_telefono_y_duplicado(self):
        compras.guardar_proveedor(self.conn, {"nombre": "TEST Proveedor Uno", "telefono": "9511234567"})
        with self.assertRaises(compras.CompraError):
            compras.guardar_proveedor(self.conn, {"nombre": "test proveedor uno"})
        with self.assertRaises(compras.CompraError):
            compras.guardar_proveedor(self.conn, {"nombre": "TEST Otro", "telefono": "123"})
        with self.assertRaises(compras.CompraError):
            compras.guardar_proveedor(self.conn, {"nombre": "ab"})

    def test_ruta_de_compra_json(self):
        self.entrar("refacciones")
        p = self.producto(); self.cur.execute("SELECT id_proveedor FROM proveedor LIMIT 1"); prov = self.cur.fetchone()["id_proveedor"]
        r = self.cli.post("/compras", json={"id_proveedor": prov, "partidas": [{"id_producto": p["id_producto"], "cantidad": 3, "costo": "10"}]})
        self.assertTrue(r.get_json()["ok"])
        r = self.cli.post("/compras", json={"id_proveedor": prov, "partidas": []})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.cli.get("/compras").status_code, 200)
        self.assertEqual(self.cli.get("/compras/nueva").status_code, 200)
        self.assertEqual(self.cli.get("/proveedores?q=refac").status_code, 200)
        self.cli.get("/logout"); self.entrar("mecanico1")
        self.assertEqual(self.cli.get("/compras").status_code, 403)


class PruebasSemaforo(Base):
    def vehiculo(self):
        self.cur.execute("SELECT id_vehiculo, kilometraje_actual FROM vehiculo WHERE placas = 'OAX-123'")
        return self.cur.fetchone()

    def comp(self, nombre="Aceite de motor"):
        self.cur.execute("SELECT id_componente FROM componente WHERE nombre = %s", (nombre,))
        return self.cur.fetchone()["id_componente"]

    def test_servicio_reciente_deja_en_verde_y_actualiza_km(self):
        v = self.vehiculo()
        semaforo.registrar_servicio(self.conn, v["id_vehiculo"], self.comp(), v["kilometraje_actual"] + 100, date.today().isoformat())
        f = [x for x in semaforo.de_vehiculo(self.cur, v["id_vehiculo"]) if x["componente"] == "Aceite de motor"][0]
        self.assertEqual(f["estado"], "verde")
        self.cur.execute("SELECT kilometraje_actual FROM vehiculo WHERE id_vehiculo = %s", (v["id_vehiculo"],))
        self.assertEqual(self.cur.fetchone()["kilometraje_actual"], v["kilometraje_actual"] + 100)

    def test_servicio_viejo_da_rojo(self):
        v = self.vehiculo()
        semaforo.registrar_servicio(self.conn, v["id_vehiculo"], self.comp(), 0, (date.today() - timedelta(days=400)).isoformat())
        f = [x for x in semaforo.de_vehiculo(self.cur, v["id_vehiculo"]) if x["componente"] == "Aceite de motor"][0]
        self.assertEqual(f["estado"], "rojo")

    def test_validaciones_de_servicio_y_medicion(self):
        v = self.vehiculo()
        for kw in ({"km": "abc", "fecha": "2026-01-01"}, {"km": "100", "fecha": "01/01/2026"},
                   {"km": "100", "fecha": (date.today() + timedelta(days=2)).isoformat()}, {"km": "-1", "fecha": "2026-01-01"}):
            with self.assertRaises(semaforo.SemaforoError):
                semaforo.registrar_servicio(self.conn, v["id_vehiculo"], self.comp(), kw["km"], kw["fecha"])
        with self.assertRaises(semaforo.SemaforoError):
            semaforo.registrar_medicion(self.conn, self.uid("mecanico1"), v["id_vehiculo"], self.comp("Balatas"), "x", "mm")
        with self.assertRaises(semaforo.SemaforoError):
            semaforo.registrar_medicion(self.conn, self.uid("mecanico1"), v["id_vehiculo"], self.comp("Balatas"), "3.5", "kg")
        semaforo.registrar_medicion(self.conn, self.uid("mecanico1"), v["id_vehiculo"], self.comp("Balatas"), "3.5", "mm", "delantera")
        self.assertEqual(len(semaforo.mediciones(self.cur, v["id_vehiculo"])), 1)

    def test_catalogo_de_componentes_valida_umbrales(self):
        base = {"nombre": "TEST Rotulas", "intervalo_km": "30000", "intervalo_dias": "700", "umbral_amarillo": "60", "umbral_rojo": "85"}
        idc = semaforo.guardar_componente(self.conn, base)
        self.assertTrue(idc)
        with self.assertRaises(semaforo.SemaforoError):
            semaforo.guardar_componente(self.conn, {**base, "nombre": "TEST Otro", "umbral_amarillo": "90", "umbral_rojo": "80"})
        with self.assertRaises(semaforo.SemaforoError):
            semaforo.guardar_componente(self.conn, {**base, "intervalo_km": "0"})
        with self.assertRaises(semaforo.SemaforoError):
            semaforo.guardar_componente(self.conn, base)    # nombre repetido

    def test_pantallas_y_permisos(self):
        v = self.vehiculo()
        self.entrar("mecanico1")
        self.assertEqual(self.cli.get("/semaforo").status_code, 200)
        self.assertEqual(self.cli.get("/semaforo?estado=rojo&q=oax").status_code, 200)
        self.assertEqual(self.cli.get("/semaforo/vehiculo/%d" % v["id_vehiculo"]).status_code, 200)
        r = self.cli.post("/semaforo/vehiculo/%d" % v["id_vehiculo"], data={"accion": "medicion", "id_componente": self.comp("Balatas"), "valor": "4", "unidad": "mm"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.cli.get("/componentes").status_code, 403)
        self.cli.get("/logout"); self.entrar("gerente.admin")
        self.assertEqual(self.cli.get("/componentes").status_code, 200)


class PruebasCotizaciones(Base):
    def partidas(self, n=2):
        p = self.producto()
        return [{"tipo": "producto", "id": p["id_producto"], "cantidad": n}]

    def test_cotizacion_congela_precio_y_no_mueve_inventario(self):
        p = self.producto()
        idq = cotizaciones.crear(self.conn, self.uid("gerente.admin"), None, self.partidas(2), 10, "prueba")
        cab, filas, total = cotizaciones.obtener(self.cur, idq)
        self.assertEqual(total, p["precio_venta"] * 2)
        self.assertEqual(self.producto()["stock_actual"], p["stock_actual"])
        self.assertEqual(cab["estatus"], "vigente")

    def test_convertir_en_venta_descuenta_existencia_y_marca_convertida(self):
        p = self.producto()
        idq = cotizaciones.crear(self.conn, self.uid("gerente.admin"), None, self.partidas(2))
        idv = cotizaciones.convertir_en_venta(self.conn, self.uid("gerente.admin"), idq, "tarjeta")
        self.assertEqual(self.producto()["stock_actual"], p["stock_actual"] - 2)
        cab, _, _ = cotizaciones.obtener(self.cur, idq)
        self.assertEqual((cab["estatus"], cab["id_venta"]), ("convertida", idv))
        with self.assertRaises(cotizaciones.CotizacionError):
            cotizaciones.convertir_en_venta(self.conn, self.uid("gerente.admin"), idq, "tarjeta")

    def test_conversion_fallida_no_marca_convertida(self):
        p = self.producto()
        idq = cotizaciones.crear(self.conn, self.uid("gerente.admin"), None, [{"tipo": "producto", "id": p["id_producto"], "cantidad": p["stock_actual"] + 5}])
        with self.assertRaises(cotizaciones.CotizacionError):
            cotizaciones.convertir_en_venta(self.conn, self.uid("gerente.admin"), idq, "tarjeta")
        self.assertEqual(cotizaciones.obtener(self.cur, idq)[0]["estatus"], "vigente")
        with self.assertRaises(cotizaciones.CotizacionError):
            cotizaciones.convertir_en_venta(self.conn, self.uid("gerente.admin"), idq, "efectivo")   # falta el efectivo recibido

    def test_vencida_no_se_puede_cobrar_y_cancelar(self):
        idq = cotizaciones.crear(self.conn, self.uid("gerente.admin"), None, self.partidas(1), 5)
        self.cur.execute("UPDATE cotizacion SET fecha = now() - interval '10 days' WHERE id_cotizacion = %s", (idq,)); self.conn.commit()
        with self.assertRaises(cotizaciones.CotizacionError):
            cotizaciones.convertir_en_venta(self.conn, self.uid("gerente.admin"), idq, "tarjeta")
        idq2 = cotizaciones.crear(self.conn, self.uid("gerente.admin"), None, self.partidas(1))
        cotizaciones.cancelar(self.conn, idq2)
        with self.assertRaises(cotizaciones.CotizacionError):
            cotizaciones.cancelar(self.conn, idq2)

    def test_validaciones(self):
        for kw in ({"partidas": []}, {"partidas": self.partidas(0)}, {"partidas": self.partidas(1), "vigencia_dias": "0"},
                   {"partidas": self.partidas(1), "vigencia_dias": "200"}, {"partidas": self.partidas(1), "observaciones": "<script>"}):
            with self.assertRaises(cotizaciones.CotizacionError):
                cotizaciones.crear(self.conn, self.uid("gerente.admin"), None, kw["partidas"], kw.get("vigencia_dias", 15), kw.get("observaciones", ""))

    def test_rutas_y_roles(self):
        self.entrar("refacciones")
        r = self.cli.post("/cotizaciones", json={"partidas": self.partidas(1), "vigencia_dias": 7})
        self.assertTrue(r.get_json()["ok"])
        url = r.get_json()["url"]
        t = self.cli.get(url).get_data(as_text=True)
        self.assertIn("COTIZACIÓN", t)
        self.assertEqual(self.cli.get("/cotizaciones").status_code, 200)
        self.assertEqual(self.cli.get("/cotizaciones/nueva").status_code, 200)
        r = self.cli.post(url + "/vender", data={"forma_pago": "tarjeta"})
        self.assertEqual(r.status_code, 302)
        self.assertIn("/comprobante", r.headers["Location"])
        self.cli.get("/logout"); self.entrar("mecanico1")
        self.assertEqual(self.cli.get("/cotizaciones").status_code, 403)


class PruebasEntregas(Base):
    def reparto(self):
        self.cur.execute("SELECT id_vehiculo, kilometraje_actual FROM vehiculo WHERE tipo_uso = 'reparto' LIMIT 1")
        return self.cur.fetchone()

    def test_ciclo_completo_actualiza_km(self):
        idv = self.vender()
        rep = self.uid("repartidor"); veh = self.reparto()
        ide = entregas.asignar(self.conn, idv, rep, "Calle Reforma 123, Oaxaca", veh["id_vehiculo"])
        with self.assertRaises(entregas.EntregaError):
            entregas.asignar(self.conn, idv, rep, "Otra calle 456")           # ya tiene entrega
        with self.assertRaises(entregas.EntregaError):
            entregas.confirmar(self.conn, rep, True, ide, "entregada", "abc")   # km inválido
        with self.assertRaises(entregas.EntregaError):
            entregas.confirmar(self.conn, rep, True, ide, "entregada", str(veh["kilometraje_actual"] - 1))
        entregas.confirmar(self.conn, rep, True, ide, "entregada", str(veh["kilometraje_actual"] + 12))
        self.cur.execute("SELECT kilometraje_actual FROM vehiculo WHERE id_vehiculo = %s", (veh["id_vehiculo"],))
        self.assertEqual(self.cur.fetchone()["kilometraje_actual"], veh["kilometraje_actual"] + 12)
        with self.assertRaises(entregas.EntregaError):
            entregas.confirmar(self.conn, rep, True, ide, "entregada", str(veh["kilometraje_actual"] + 20))   # ya cerrada

    def test_solo_repartidor_activo_y_destino_valido(self):
        idv = self.vender()
        with self.assertRaises(entregas.EntregaError):
            entregas.asignar(self.conn, idv, self.uid("mecanico1"), "Calle Reforma 123")
        with self.assertRaises(entregas.EntregaError):
            entregas.asignar(self.conn, idv, self.uid("repartidor"), "ab")
        with self.assertRaises(entregas.EntregaError):
            entregas.asignar(self.conn, 999999, self.uid("repartidor"), "Calle Reforma 123")

    def test_repartidor_no_confirma_entrega_ajena_y_ve_solo_las_suyas(self):
        idv = self.vender()
        ide = entregas.asignar(self.conn, idv, self.uid("repartidor"), "Calle Reforma 123")
        self.entrar("repartidor")
        self.assertEqual(self.cli.get("/entregas").status_code, 200)
        self.assertEqual(self.cli.get("/entregas/nueva").status_code, 403)
        self.assertEqual(self.cli.get("/ventas/nueva").status_code, 403)
        r = self.cli.post("/entregas/%d/confirmar" % ide, data={"resultado": "entregada", "kilometraje": "100"}, follow_redirects=True)
        self.assertIn("Entrega actualizada", r.get_data(as_text=True))
        self.assertEqual(entregas.listar(self.cur, self.uid("repartidor"))[0]["estatus"], "entregada")
        self.assertEqual(entregas.listar(self.cur, self.uid("mecanico1")), [])

    def test_no_entregada_exige_motivo(self):
        idv = self.vender()
        rep = self.uid("repartidor")
        ide = entregas.asignar(self.conn, idv, rep, "Calle Reforma 123")
        with self.assertRaises(entregas.EntregaError):
            entregas.confirmar(self.conn, rep, True, ide, "no_entregada", "", "")
        entregas.confirmar(self.conn, rep, True, ide, "no_entregada", "", "Cliente ausente")
        entregas.asignar(self.conn, idv, rep, "Calle Reforma 123")      # puede reasignarse tras una entrega fallida



class PruebasRecordatorios(Base):
    def seg_rojo(self, acepta=True, tel="9511112222", correo="a@b.com"):
        self.cur.execute("SELECT v.id_vehiculo, v.id_cliente FROM vehiculo v WHERE placas = 'OAX-123'")
        v = self.cur.fetchone()
        self.cur.execute("UPDATE cliente SET acepta_notificaciones = %s, telefono = %s, correo = %s WHERE id_cliente = %s", (acepta, tel, correo, v["id_cliente"]))
        self.cur.execute("SELECT id_componente FROM componente WHERE nombre = 'Aceite de motor'")
        comp = self.cur.fetchone()["id_componente"]
        self.conn.commit()
        return semaforo.registrar_servicio(self.conn, v["id_vehiculo"], comp, 0, (date.today() - timedelta(days=400)).isoformat())

    def test_genera_con_plantilla_y_no_duplica(self):
        ids = self.seg_rojo()
        self.assertEqual(recordatorios.ia_activa(), False)
        recordatorios.generar(self.conn, ids, "correo")
        r = recordatorios.listar(self.cur)[0]
        self.assertEqual((r["estatus"], r["redactado_con"]), ("pendiente", "plantilla"))
        self.assertIn("aceite", r["mensaje"].lower())
        with self.assertRaises(recordatorios.RecordatorioError):
            recordatorios.generar(self.conn, ids, "correo")

    def test_respeta_aceptacion_y_correo(self):
        ids = self.seg_rojo(acepta=False)
        with self.assertRaises(recordatorios.RecordatorioError):
            recordatorios.generar(self.conn, ids, "correo")
        self.assertNotIn(ids, [c["id_seguimiento"] for c in recordatorios.pendientes_de_aviso(self.cur)])
        ids = self.seg_rojo(acepta=True, correo=None)
        with self.assertRaises(recordatorios.RecordatorioError):
            recordatorios.generar(self.conn, ids, "correo")
        with self.assertRaises(recordatorios.RecordatorioError):
            recordatorios.generar(self.conn, ids, "paloma")

    def test_verde_no_genera(self):
        ids = self.seg_rojo()
        self.cur.execute("SELECT id_vehiculo, id_componente FROM seguimiento_componente WHERE id_seguimiento = %s", (ids,))
        s = self.cur.fetchone()
        self.cur.execute("SELECT kilometraje_actual FROM vehiculo WHERE id_vehiculo = %s", (s["id_vehiculo"],))
        semaforo.registrar_servicio(self.conn, s["id_vehiculo"], s["id_componente"], self.cur.fetchone()["kilometraje_actual"], date.today().isoformat())
        with self.assertRaises(recordatorios.RecordatorioError):
            recordatorios.generar(self.conn, ids, "correo")

    def test_pantalla_sin_correo_configurado_avisa(self):
        self.seg_rojo()
        self.entrar("gerente.admin")
        t = self.cli.get("/recordatorios?q=oax").get_data(as_text=True)
        self.assertIn("correo no está configurado", t)
        r = self.cli.post("/recordatorios/enviar/1", follow_redirects=True)
        self.assertIn("ningún medio", r.get_data(as_text=True))


class PruebasSemaforoAutomatico(Base):
    def test_entregar_orden_renueva_componentes_del_servicio(self):
        import taller
        self.cur.execute("SELECT id_vehiculo FROM vehiculo WHERE placas = 'OAX-123'"); veh = self.cur.fetchone()["id_vehiculo"]
        ido = taller.crear_orden(self.conn, veh, self.uid("mecanico1"), 150000, "")
        self.cur.execute("SELECT id_servicio FROM servicio WHERE nombre = 'Cambio de aceite'"); serv = self.cur.fetchone()["id_servicio"]
        taller.agregar_servicio(self.conn, ido, serv)
        for est in ("en_proceso", "terminada", "entregada"):
            taller.cambiar_estatus(self.conn, self.uid("gerente.admin"), ido, est)
        f = [x for x in semaforo.de_vehiculo(self.cur, veh) if x["componente"] == "Aceite de motor"][0]
        self.assertEqual((f["km_ultimo_servicio"], f["estado"]), (150000, "verde"))
        self.assertEqual(f["fecha_ultimo_servicio"], date.today())



class PruebasUsuarios(Base):
    def test_solo_gerente_principal_administra(self):
        self.entrar("gerente.admin")
        self.assertEqual(self.cli.get("/usuarios").status_code, 403)
        self.cli.get("/logout"); self.entrar("gerente.principal")
        self.assertEqual(self.cli.get("/usuarios").status_code, 200)
        self.assertEqual(self.cli.get("/usuarios/nuevo").status_code, 200)

    def test_crear_usuario_y_validaciones(self):
        yo = self.uid("gerente.principal")
        self.cur.execute("SELECT id_rol FROM rol WHERE nombre = 'Mecánico'"); rol = self.cur.fetchone()["id_rol"]
        base = {"nombre_completo": "TEST Nuevo Mecánico", "nombre_usuario": "test.nuevo", "id_rol": rol, "contrasena": "Segura2026!"}
        idu = usuarios.guardar(self.conn, yo, base)
        self.cur.execute("SELECT contrasena_hash FROM usuario WHERE id_usuario = %s", (idu,))
        self.assertNotIn("Segura2026!", self.cur.fetchone()["contrasena_hash"])
        for cambio in ({"contrasena": "corta1"}, {"contrasena": "sololetrasss"}, {"contrasena": "Segura2026"}, {"contrasena": "con espacio 1"}, {"nombre_usuario": "a b"},
                       {"nombre_usuario": "gerente.admin"}, {"id_rol": 9999}, {"nombre_completo": "x"}):
            with self.assertRaises(usuarios.UsuarioError, msg=str(cambio)):
                usuarios.guardar(self.conn, yo, {**base, "nombre_usuario": "test.otro", **cambio})
        self.cli.post("/login", data={"usuario": "test.nuevo", "contrasena": "Segura2026!"})
        self.assertEqual(self.cli.get("/ordenes").status_code, 200)

    def test_no_puede_desactivarse_ni_quitar_al_ultimo_gerente_principal(self):
        yo = self.uid("gerente.principal")
        u = usuarios.obtener(self.cur, yo)
        with self.assertRaises(usuarios.UsuarioError):
            usuarios.guardar(self.conn, yo, {**u, "activo": False}, yo)
        otro = self.uid("gerente.admin")
        with self.assertRaises(usuarios.UsuarioError):
            usuarios.guardar(self.conn, otro, {**u, "activo": False}, yo)     # sería el último gerente principal activo

    def test_cambiar_contrasena_y_desactivar(self):
        yo = self.uid("gerente.principal")
        self.cur.execute("SELECT id_rol FROM rol WHERE nombre = 'Mecánico'"); rol = self.cur.fetchone()["id_rol"]
        idu = usuarios.guardar(self.conn, yo, {"nombre_completo": "TEST Temporal", "nombre_usuario": "test.temp", "id_rol": rol, "contrasena": "Segura2026!"})
        usuarios.guardar(self.conn, yo, {"nombre_completo": "TEST Temporal", "nombre_usuario": "test.temp", "id_rol": rol, "contrasena": "Nueva2026x!", "activo": False}, idu)
        r = self.cli.post("/login", data={"usuario": "test.temp", "contrasena": "Nueva2026x!"})
        self.assertEqual(r.status_code, 200)           # inactivo: no entra
        self.assertEqual(self.cli.get("/ordenes").status_code, 302)    # sin sesión: lo manda a /login





class PruebasEnvioReal(Base):
    """Envío por correo con el servidor SMTP simulado (no se contacta a nadie)."""
    def seg_rojo(self, correo="a@b.com"):
        return PruebasRecordatorios.seg_rojo(self, correo=correo)

    def setUp(self):
        super().setUp()
        import os
        import envios
        self._env = dict(os.environ)
        self.envios = envios
        self.llamadas = []
        self._orig = envios._enviar_correo
        envios._enviar_correo = lambda d, m: self.llamadas.append((d, m))
        os.environ.update(AIVAC_SMTP_HOST="smtp.x", AIVAC_SMTP_USUARIO="u", AIVAC_SMTP_CLAVE="c")

    def tearDown(self):
        import os
        self.envios._enviar_correo = self._orig
        os.environ.clear(); os.environ.update(self._env)
        super().tearDown()

    def test_sin_configuracion_no_envia_ni_cambia_estatus(self):
        import os
        idr = recordatorios.generar(self.conn, self.seg_rojo(), "correo")
        os.environ.pop("AIVAC_SMTP_HOST")
        with self.assertRaises(recordatorios.RecordatorioError):
            recordatorios.enviar(self.conn, idr)
        self.assertEqual(recordatorios.listar(self.cur)[0]["estatus"], "pendiente")

    def test_envia_y_marca_enviado_sin_reenviar(self):
        idr = recordatorios.generar(self.conn, self.seg_rojo(), "correo")
        self.assertEqual(recordatorios.enviar(self.conn, idr), ("enviado", None))
        self.assertEqual(self.llamadas[0][0], "a@b.com")
        with self.assertRaises(recordatorios.RecordatorioError):
            recordatorios.enviar(self.conn, idr)

    def test_falla_del_servidor_queda_fallido_con_motivo(self):
        idr = recordatorios.generar(self.conn, self.seg_rojo(), "correo")
        def falla(d, m): raise self.envios.EnvioError("Correo no enviado: rechazado")
        self.envios._enviar_correo = falla
        est, det = recordatorios.enviar(self.conn, idr)
        self.assertEqual(est, "fallido"); self.assertIn("rechazado", det)
        self.assertEqual(recordatorios.listar(self.cur)[0]["detalle_envio"], det)

    def test_envio_a_clientes_elegidos(self):
        ids = self.seg_rojo()
        self.cur.execute("SELECT id_seguimiento FROM seguimiento_componente WHERE id_seguimiento <> %s LIMIT 1", (ids,))
        otro = self.cur.fetchone()["id_seguimiento"]
        self.assertEqual(recordatorios.enviar_a(self.conn, [ids])[:2], (1, 0))
        self.assertEqual(len(self.llamadas), 1)
        self.cur.execute("SELECT id_seguimiento FROM recordatorio")
        self.assertNotIn(otro, [r["id_seguimiento"] for r in self.cur.fetchall()])
        with self.assertRaises(recordatorios.RecordatorioError):
            recordatorios.enviar_a(self.conn, [ids])

    def test_ciclo_automatico_envia_y_no_repite(self):
        import os
        self.seg_rojo()
        saved = os.environ.pop("AIVAC_SMTP_HOST")
        self.assertEqual(recordatorios.ciclo_automatico(self.conn), (0, 0, 0))
        os.environ["AIVAC_SMTP_HOST"] = saved
        gen, ok, mal = recordatorios.ciclo_automatico(self.conn)
        self.assertEqual((ok, mal), (gen, 0)); self.assertGreaterEqual(ok, 1)
        self.assertEqual(recordatorios.ciclo_automatico(self.conn), (0, 0, 0))

    def test_boton_individual_y_casillas(self):
        ids = self.seg_rojo()
        self.entrar("gerente.admin")
        t = self.cli.get("/recordatorios").get_data(as_text=True)
        self.assertIn("Enviar a los seleccionados", t)
        self.assertNotIn("WhatsApp", t)
        r = self.cli.post("/recordatorios/enviar", data={}, follow_redirects=True)
        self.assertIn("Marque al menos un cliente", r.get_data(as_text=True))
        r = self.cli.post("/recordatorios/enviar/%d" % ids, follow_redirects=True)
        self.assertIn("Enviados: 1", r.get_data(as_text=True))

    def test_smtp_prueba_el_otro_puerto(self):
        import smtplib
        self.envios._enviar_correo = self._orig
        usados = []
        class Falso:
            def __init__(s, host, puerto, **kw): usados.append(puerto)
            def __enter__(s): return s
            def __exit__(s, *a): return False
            def starttls(s, **kw): raise smtplib.SMTPServerDisconnected("Connection unexpectedly closed")
            def login(s, *a): pass
            def send_message(s, m): pass
        orig = (smtplib.SMTP, smtplib.SMTP_SSL); smtplib.SMTP = smtplib.SMTP_SSL = Falso
        try:
            self.envios._enviar_correo("a@b.com", "hola")
        finally:
            smtplib.SMTP, smtplib.SMTP_SSL = orig
        self.assertEqual(usados, [587, 465])


if __name__ == "__main__":
    unittest.main()
