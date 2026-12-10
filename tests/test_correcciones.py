"""Pruebas de las correcciones de diciembre: corte de caja, devolución, aviso emergente de existencias, stock mínimo único de 3,
marca del vehículo, etiqueta Abierta, registros por página, recordatorios automáticos en rojo y tablero de existencias."""
import unittest
from datetime import date, timedelta
from unittest import mock

import soporte
import caja
import cargar_mil
import catalogo
import alerta_stock
import paginacion
import recordatorios
import semaforo
import taller
import validar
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
        soporte.restaurar()                      # no dejar existencias ni mínimos alterados para las demás pruebas

    def uid(self, usuario):
        self.cur.execute("SELECT id_usuario FROM usuario WHERE nombre_usuario = %s", (usuario,))
        return self.cur.fetchone()["id_usuario"]

    def entrar(self, usuario="gerente.admin"):
        return self.cli.post("/login", data={"usuario": usuario, "contrasena": CLAVE})

    def producto(self, codigo="BAL-001"):
        self.cur.execute("SELECT * FROM producto WHERE codigo = %s", (codigo,))
        return self.cur.fetchone()

    def poner_stock(self, codigo, existencia, minimo=None):
        if minimo is None:
            self.cur.execute("UPDATE producto SET stock_actual = %s WHERE codigo = %s", (existencia, codigo))
        else:
            self.cur.execute("UPDATE producto SET stock_actual = %s, stock_minimo = %s WHERE codigo = %s", (existencia, minimo, codigo))
        self.conn.commit()

    def abiertas(self, codigo, tipo=None):
        self.cur.execute("""SELECT n.* FROM notificacion n JOIN producto p USING (id_producto)
                             WHERE p.codigo = %s AND NOT n.resuelta AND (%s::text IS NULL OR n.tipo = %s::text)""", (codigo, tipo, tipo))
        return self.cur.fetchall()

    def vender(self, codigo, cantidad, pago="tarjeta"):
        p = self.producto(codigo)
        return ventas.registrar_venta(self.conn, self.uid("gerente.admin"), None, pago,
                                      [{"tipo": "producto", "id": p["id_producto"], "cantidad": cantidad}], "5000" if pago == "efectivo" else None)


class PruebasCorteDeCaja(Base):
    def test_sin_ventas_no_se_puede_cortar(self):
        with self.assertRaises(caja.CajaError) as e:
            caja.registrar_corte(self.conn, self.uid("gerente.admin"), date.today(), "0")
        self.assertIn("nada que cortar", str(e.exception))

    def test_boton_deshabilitado_sin_ventas_y_habilitado_con_ventas(self):
        self.entrar()
        h = self.cli.get("/caja").get_data(as_text=True)
        self.assertIn('id="guardar-corte"', h)
        self.assertRegex(h, r'<button[^>]*id="guardar-corte"[^>]*disabled|<button[^>]*disabled[^>]*id="guardar-corte"')
        self.assertIn("sin-ventas", h)
        self.vender("BAL-001", 1, "efectivo")
        h = self.cli.get("/caja").get_data(as_text=True)
        self.assertNotRegex(h, r'<button[^>]*id="guardar-corte"[^>]*disabled|<button[^>]*disabled[^>]*id="guardar-corte"')
        self.assertNotIn("sin-ventas", h)

    def test_post_directo_sin_ventas_se_rechaza(self):
        self.entrar()
        self.cli.post("/caja", data={"fecha": date.today().isoformat(), "efectivo_contado": "0"})
        self.cur.execute("SELECT COUNT(*) n FROM corte_caja")
        self.assertEqual(self.cur.fetchone()["n"], 0)

    def test_corte_con_ventas_funciona(self):
        self.vender("BAL-001", 1, "efectivo")
        c = caja.corte(self.cur, date.today())
        caja.registrar_corte(self.conn, self.uid("gerente.admin"), date.today(), str(c["efectivo"]))


class PruebasDevolucion(Base):
    def test_textos_de_devolucion(self):
        self.entrar()
        self.assertIn("Devolución", self.cli.get("/ventas/nueva").get_data(as_text=True))
        idv = self.vender("BAL-001", 1, "efectivo")
        t = self.cli.get("/ventas/%d/comprobante" % idv).get_data(as_text=True)
        self.assertIn("Su devolución", t)
        self.assertNotIn("Su cambio", t)
        self.assertNotIn("Cambio a entregar", self.cli.get("/ventas/nueva").get_data(as_text=True))


class PruebasNotificaciones(Base):
    def test_producto_agotado_genera_notificacion(self):
        self.poner_stock("BAL-001", 10, 5)
        self.assertEqual(self.abiertas("BAL-001"), [])
        self.poner_stock("BAL-001", 0)
        n = self.abiertas("BAL-001", "agotado")
        self.assertEqual(len(n), 1)
        self.assertIn("agotado", n[0]["mensaje"].lower())

    def test_llegar_al_minimo_avisa(self):
        """Con el mínimo único de 3: balatas con 7 piezas no avisan; al bajar a 3 avisa que hay que comprar más."""
        self.poner_stock("BAL-001", 7, 3)
        self.assertEqual(self.abiertas("BAL-001"), [])
        self.poner_stock("BAL-001", 4)
        self.assertEqual(self.abiertas("BAL-001"), [])
        self.poner_stock("BAL-001", 3)
        n = self.abiertas("BAL-001", "minimo")
        self.assertEqual((len(n), n[0]["stock_actual"], n[0]["stock_minimo"]), (1, 3, 3))
        self.assertIn("comprar más", n[0]["mensaje"])

    def test_no_duplica_y_pasa_de_minimo_a_agotado(self):
        self.poner_stock("BAL-001", 4, 4)
        self.poner_stock("BAL-001", 3)
        self.assertEqual(len(self.abiertas("BAL-001")), 1)
        self.poner_stock("BAL-001", 0)
        a = self.abiertas("BAL-001")
        self.assertEqual([x["tipo"] for x in a], ["agotado"])

    def test_reabastecer_resuelve_la_alerta(self):
        self.poner_stock("BAL-001", 0, 4)
        self.assertEqual(len(self.abiertas("BAL-001")), 1)
        self.poner_stock("BAL-001", 20)
        self.assertEqual(self.abiertas("BAL-001"), [])

    def test_una_venta_dispara_la_notificacion(self):
        self.poner_stock("BAL-001", 6, 4)
        self.vender("BAL-001", 2)
        self.assertEqual(len(self.abiertas("BAL-001", "minimo")), 1)
        self.vender("BAL-001", 4)
        self.assertEqual(len(self.abiertas("BAL-001", "agotado")), 1)

    def test_ventana_emergente_lista_pendientes_y_entendido(self):
        self.poner_stock("BAL-001", 0, 3)
        self.poner_stock("ACE-5W30", 3, 3)
        self.entrar()
        r = self.cli.get("/alerta-stock").get_json()
        por_codigo = {a["codigo"]: a for a in r["alertas"]}
        self.assertTrue(por_codigo["BAL-001"]["agotado"])
        self.assertFalse(por_codigo["ACE-5W30"]["agotado"])
        self.assertEqual((por_codigo["ACE-5W30"]["existencia"], por_codigo["ACE-5W30"]["minimo"]), (3, 3))
        self.assertTrue(r["alertas"][0]["agotado"])                                   # agotados primero
        self.assertEqual(r["minimo"], 3)
        self.assertIn("/compras", r["compras"])
        ids = ",".join(str(a["id"]) for a in r["alertas"])
        self.assertTrue(self.cli.post("/alerta-stock/enterado", data={"ids": ids}).get_json()["ok"])
        self.assertEqual(self.cli.get("/alerta-stock").get_json()["alertas"], [])      # ya no vuelve a salir
        self.poner_stock("BAL-001", 20)
        self.poner_stock("BAL-001", 0)                                                 # se vuelve a agotar: sale otra vez
        self.assertEqual([a["codigo"] for a in self.cli.get("/alerta-stock").get_json()["alertas"]], ["BAL-001"])

    def test_la_pantalla_incluye_la_ventana_y_no_hay_modulo_de_notificaciones(self):
        self.entrar()
        h = self.cli.get("/tablero").get_data(as_text=True)
        self.assertIn("alerta_stock.js", h)
        self.assertNotIn("Notificaciones", h)
        self.assertEqual(self.cli.get("/notificaciones").status_code, 404)
        js = open("static/alerta_stock.js", encoding="utf-8").read()
        self.assertIn("Hay que comprar más", js)
        self.assertIn("Se necesita comprar más", js)

    def test_solo_inventario_ve_la_ventana(self):
        self.entrar("mecanico1")
        self.assertEqual(self.cli.get("/alerta-stock").status_code, 403)
        self.assertNotIn("alerta_stock.js", self.cli.get("/ordenes").get_data(as_text=True))


class PruebasStockEstandar(Base):
    def test_el_minimo_unico_es_3(self):
        self.assertEqual(catalogo.STOCK_MINIMO_ESTANDAR, 3)
        self.cur.execute("SELECT COUNT(*) n FROM producto WHERE stock_minimo <> 3")
        self.assertEqual(self.cur.fetchone()["n"], 0)

    def datos(self, codigo, **extra):
        self.cur.execute("SELECT id_categoria FROM categoria LIMIT 1"); cat = self.cur.fetchone()["id_categoria"]
        self.cur.execute("SELECT id_proveedor FROM proveedor LIMIT 1"); prov = self.cur.fetchone()["id_proveedor"]
        d = {"codigo": codigo, "nombre": "Pieza prueba", "marca": "Bosch", "id_categoria": cat, "id_proveedor": prov,
             "precio_compra": "50", "precio_venta": "90", "stock_inicial": "10", "ubicacion": "Estante Z-1"}
        d.update(extra)
        return d

    def test_formulario_ya_no_pide_el_minimo(self):
        self.entrar()
        h = self.cli.get("/refacciones/nueva").get_data(as_text=True)
        self.assertNotIn('name="stock_minimo"', h)
        self.assertIn("<b>3 piezas</b>", h)

    def test_nueva_refaccion_queda_con_minimo_3_aunque_se_envie_otro(self):
        self.entrar()
        for cod, valor in (("TST-STD1", None), ("TST-STD2", "9")):
            d = self.datos(cod)
            if valor:
                d["stock_minimo"] = valor
            self.assertIn(self.cli.post("/refacciones/nueva", data=d).status_code, (200, 302))
            self.cur.execute("SELECT stock_minimo FROM producto WHERE codigo = %s", (cod,))
            self.assertEqual(self.cur.fetchone()["stock_minimo"], 3)

    def test_editar_restablece_el_minimo_a_3(self):
        self.cur.execute("UPDATE producto SET stock_minimo = 9 WHERE codigo = 'BAL-001'")
        self.conn.commit()
        p = self.producto("BAL-001")
        catalogo.guardar(self.conn, self.uid("gerente.admin"), self.datos("BAL-001", nombre=p["nombre"], precio_venta=str(p["precio_venta"])), p["id_producto"])
        self.assertEqual(self.producto("BAL-001")["stock_minimo"], 3)


class PruebasMarca(unittest.TestCase):
    def test_marcas_validas(self):
        self.assertEqual(validar.marca("nissan", "La marca", ValueError), "Nissan")
        self.assertEqual(validar.marca(" bmw ", "La marca", ValueError), "BMW")
        self.assertEqual(validar.marca("Mercedes-Benz", "La marca", ValueError), "Mercedes-Benz")

    def test_marcas_invalidas(self):
        for malo in ("", "N", "123", "Nis$an", "Niiisan", "a" * 31, "<b>x</b>"):
            with self.assertRaises(ValueError, msg=malo):
                validar.marca(malo, "La marca", ValueError)

    def test_formulario_de_vehiculo_valida_marca(self):
        cli = crear_app().test_client()
        cli.post("/login", data={"usuario": "gerente.admin", "contrasena": CLAVE})
        h = cli.get("/vehiculos/nuevo").get_data(as_text=True)
        self.assertIn('data-v="marca"', h)
        self.assertIn('<datalist id="marcas">', h)
        r = cli.post("/vehiculos/nuevo", data={"id_cliente": "1", "placas": "TST-901", "marca": "123", "modelo": "Versa", "anio": "2020", "tipo_uso": "particular"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("marca", r.get_data(as_text=True).lower())
        c = soporte.conn(); cur = c.cursor()
        cur.execute("SELECT COUNT(*) n FROM vehiculo WHERE placas = 'TST-901'")
        self.assertEqual(cur.fetchone()["n"], 0); c.close()


class PruebasEtiquetaAbierta(Base):
    def test_abierta_tiene_su_propio_color(self):
        self.cur.execute("SELECT id_vehiculo, kilometraje_actual FROM vehiculo LIMIT 1")
        v = self.cur.fetchone()
        taller.crear_orden(self.conn, v["id_vehiculo"], self.uid("mecanico1"), v["kilometraje_actual"] + 10, "")
        self.entrar()
        h = self.cli.get("/ordenes").get_data(as_text=True)
        self.assertIn('class="pill abierta"', h)
        css = open("static/style.css", encoding="utf-8").read()
        self.assertIn(".pill.abierta", css)
        self.assertRegex(css, r"\.pill\s*\{[^}]*font-size:\s*12px")


class PruebasRegistrosPorPagina(Base):
    def test_opciones_validas(self):
        self.assertEqual(paginacion.OPCIONES, (10, 25, 50, 100))
        self.assertEqual(paginacion.cantidad(None), 10)

    def test_selector_en_pantalla_y_filas(self):
        self.entrar()
        h = self.cli.get("/refacciones").get_data(as_text=True)
        for n in ("10", "25", "50", "100"):
            self.assertIn('<option value="%s"' % n, h)
        self.assertIn("Mostrando 1–10 de 70", h)
        self.assertIn("Mostrando 1–25 de 70", self.cli.get("/refacciones?por_pagina=25").get_data(as_text=True))
        self.assertIn("Mostrando 1–50 de 70", self.cli.get("/refacciones?por_pagina=50").get_data(as_text=True))
        self.assertIn("Mostrando 1–70 de 70", self.cli.get("/refacciones?por_pagina=100").get_data(as_text=True))
        self.assertIn("Mostrando 1–10 de 70", self.cli.get("/refacciones?por_pagina=999").get_data(as_text=True))

    def test_el_enlace_de_pagina_conserva_la_cantidad(self):
        self.entrar()
        h = self.cli.get("/refacciones?por_pagina=25").get_data(as_text=True)
        self.assertIn("por_pagina=25", h.split('<nav aria-label="Páginas">')[1])


class PruebasRecordatoriosRojos(Base):
    def seguimiento(self, dias):
        self.cur.execute("SELECT id_vehiculo, id_cliente FROM vehiculo WHERE placas = 'OAX-123'")
        v = self.cur.fetchone()
        self.cur.execute("UPDATE cliente SET acepta_notificaciones = TRUE, telefono = '9511112222', correo = 'a@b.com' WHERE id_cliente = %s", (v["id_cliente"],))
        self.cur.execute("SELECT id_componente FROM componente WHERE nombre = 'Aceite de motor'")
        comp = self.cur.fetchone()["id_componente"]
        self.conn.commit()
        return semaforo.registrar_servicio(self.conn, v["id_vehiculo"], comp, 0, (date.today() - timedelta(days=dias)).isoformat())

    def test_estados_filtra_rojo(self):
        ids = self.seguimiento(400)
        rojos = [c["id_seguimiento"] for c in recordatorios.pendientes_de_aviso(self.cur, estados=("rojo",))]
        self.assertIn(ids, rojos)
        self.assertEqual(sum(1 for c in recordatorios.pendientes_de_aviso(self.cur, estados=("rojo",)) if c["estado"] != "rojo"), 0)
        self.assertEqual([c for c in recordatorios.pendientes_de_aviso(self.cur, estados=("amarillo",)) if c["estado"] == "rojo"], [])

    def test_ciclo_automatico_solo_avisa_rojos(self):
        self.seguimiento(400)
        vistos = []
        with mock.patch.object(recordatorios.envios, "configurado", return_value=True), \
                mock.patch.object(recordatorios, "avisar", side_effect=lambda conn, c, medios: vistos.append(c["estado"]) or (1, 1, 0)):
            g, o, m = recordatorios.ciclo_automatico(self.conn)
        self.assertTrue(vistos)
        self.assertEqual(set(vistos), {"rojo"})
        self.assertEqual((g, o, m), (len(vistos), len(vistos), 0))

    def test_sin_medio_configurado_no_hace_nada(self):
        self.seguimiento(400)
        with mock.patch.object(recordatorios.envios, "configurado", return_value=False):
            self.assertEqual(recordatorios.ciclo_automatico(self.conn), (0, 0, 0))

    def test_disparador_no_corre_en_pruebas(self):
        self.assertFalse(recordatorios.disparar_automatico())

    def test_pantalla_explica_automatico_y_manual(self):
        self.seguimiento(400)
        self.entrar()
        h = self.cli.get("/recordatorios").get_data(as_text=True)
        self.assertIn("automáticamente", h)
        self.assertIn("manualmente", h)


class PruebasTableroExistencias(Base):
    def test_tablero_cuenta_agotados_y_minimo(self):
        self.poner_stock("BAL-001", 0, 4)
        self.poner_stock("ACE-5W30", 4, 4)
        t = caja.tablero(self.cur)
        self.assertGreaterEqual(t["agotados_n"], 1)
        self.assertGreaterEqual(t["minimo_n"], 1)
        self.assertEqual(t["agotados_n"] + t["minimo_n"], t["reabasto_n"])
        self.assertTrue(t["alertas"][0]["agotado"])
        self.assertIn(("BAL-001", "agotado"), [(a["codigo"], "agotado" if a["agotado"] else "minimo") for a in t["alertas"]])

    def test_tablero_muestra_alerta_existencia_y_existencia_sobre_minimo(self):
        self.poner_stock("BAL-001", 3, 3)
        self.entrar()
        h = self.cli.get("/tablero").get_data(as_text=True)
        self.assertIn("Alerta de existencia", h)
        self.assertRegex(h, r"<b>\d+/3</b>")
        self.assertIn("Stock mínimo", h)
        self.assertNotIn("/notificaciones", h)
        self.assertIn("estatus=reabastecer", h)
        inv = self.cli.get("/inventario?q=BAL-001").get_data(as_text=True)
        self.assertIn("<b>3/3</b>", inv)

    def test_tablero_sin_alertas(self):
        self.cur.execute("UPDATE producto SET stock_actual = stock_minimo + 100")
        self.conn.commit()
        t = caja.tablero(self.cur)
        self.assertEqual((t["reabasto_n"], t["agotados_n"], t["minimo_n"], t["alertas"]), (0, 0, 0, []))


class PruebasMilDatos(Base):
    def contar(self, sql):
        self.cur.execute(sql)
        return self.cur.fetchone()["n"]

    def test_carga_mil_datos_es_idempotente_y_reversible(self):
        antes = [self.contar("SELECT COUNT(*) n FROM %s" % t) for t in ("producto", "cliente", "vehiculo", "venta")]
        try:
            res = cargar_mil.cargar(self.conn)
            self.assertEqual((res["refacciones"], res["clientes"], res["vehiculos"], res["ventas"]), (250, 250, 250, 250))
            self.assertIsNone(cargar_mil.cargar(self.conn))                          # segunda vez: no duplica
            despues = [self.contar("SELECT COUNT(*) n FROM %s" % t) for t in ("producto", "cliente", "vehiculo", "venta")]
            self.assertEqual([d - a for d, a in zip(despues, antes)], [250, 250, 250, 250])
            self.assertEqual(self.contar("SELECT COUNT(*) n FROM producto WHERE stock_actual < 0"), 0)
            self.assertEqual(self.contar("SELECT COUNT(*) n FROM producto WHERE codigo LIKE 'MIL-%' AND stock_minimo <> 3"), 0)
            self.assertEqual(self.contar("SELECT COUNT(*) n FROM cliente WHERE correo LIKE '%@datos-prueba.mx' AND acepta_notificaciones"), 0)
            self.assertEqual(self.contar("SELECT COUNT(*) n FROM venta WHERE fecha::date = current_date"), 0)
            self.assertGreaterEqual(self.contar("SELECT COUNT(*) n FROM notificacion WHERE NOT resuelta AND tipo = 'agotado'"), res["agotadas"])
            # la bitácora de movimientos cuadra con el stock de lo cargado
            self.assertEqual(self.contar("""SELECT COUNT(*) n FROM producto p WHERE codigo LIKE 'MIL-%%' AND stock_actual <>
                               COALESCE((SELECT SUM(CASE tipo WHEN 'salida' THEN -cantidad ELSE cantidad END) FROM movimiento_inventario m
                                          WHERE m.id_producto = p.id_producto), 0)"""), 0)
        finally:
            cargar_mil.quitar(self.conn)
        self.assertEqual([self.contar("SELECT COUNT(*) n FROM %s" % t) for t in ("producto", "cliente", "vehiculo", "venta")], antes)


if __name__ == "__main__":
    unittest.main()
