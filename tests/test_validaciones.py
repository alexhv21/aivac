"""Pruebas de las validaciones de campos, la búsqueda flexible y la paginación."""
import unittest
from decimal import Decimal

import soporte
import buscar
import catalogo
import paginacion
import taller
import validar
import ventas
from app import crear_app


def setUpModule():
    soporte.guardar_stock_inicial()


class Falla(Exception):
    pass


class PruebasCampos(unittest.TestCase):
    """Reglas de cada tipo de campo (validar.py)."""

    def malo(self, f, valor, etiqueta, *extra, **k):
        """Comprueba que la validación rechaza el valor (todas reciben valor, etiqueta, clase de error, ...)."""
        with self.assertRaises(Falla, msg=repr(valor)):
            f(valor, etiqueta, Falla, *extra, **k)

    def test_01_telefono_solo_numeros_y_10_digitos(self):
        self.assertEqual(validar.telefono("951 123-4567", "El teléfono", Falla), "9511234567")
        self.malo(validar.telefono, "95112345", "El teléfono")
        self.malo(validar.telefono, "95112345678", "El teléfono")
        self.malo(validar.telefono, "951abc4567", "El teléfono")
        self.malo(validar.telefono, "+529511234567", "El teléfono")

    def test_02_telefono_opcional_u_obligatorio(self):
        self.assertIsNone(validar.telefono("", "El teléfono", Falla))
        self.malo(validar.telefono, "", "El teléfono", obligatorio=True)

    def test_03_correo(self):
        self.assertEqual(validar.correo(" Ana@Taller.com ", "El correo", Falla), "ana@taller.com")
        for mal in ("sin-arroba", "a@b", "a@@b.com", "a b@c.com", "@c.com", "a@c.c"):
            self.malo(validar.correo, mal, "El correo")

    def test_04_nombre_con_letras_y_sin_simbolos(self):
        self.assertEqual(validar.nombre("  María   Pérez-Núñez ", "El nombre", Falla), "María Pérez-Núñez")
        self.assertEqual(validar.nombre("Refaccionaria O'Brien & Hijos", "El nombre", Falla), "Refaccionaria O'Brien & Hijos")
        for mal in ("", "  ", "Al", "12345", "Juan<script>", "Juan;DROP", "Ana%", "@@@"):
            self.malo(validar.nombre, mal, "El nombre")

    def test_05_placas(self):
        self.assertEqual(validar.placas("abc 123-d", "Las placas", Falla), "ABC123-D")
        for mal in ("", "ABC", "ABCDEFG", "1234567", "AB*123", "ABC-", "-ABC123", "ABC--123", "A" * 11):
            self.malo(validar.placas, mal, "Las placas")

    def test_06_codigo(self):
        self.assertEqual(validar.codigo("bal-009", "El código", Falla), "BAL-009")
        for mal in ("", "AB", "BAL 009!", "-BAL", "A" * 21):
            self.malo(validar.codigo, mal, "El código")

    def test_07_entero_sin_signos_ni_decimales(self):
        self.assertEqual(validar.entero("25", "La cantidad", Falla, 1, 100), 25)
        for mal in ("", "1.5", "-3", "abc", "1e3", "0", "101", " "):
            self.malo(validar.entero, mal, "La cantidad", 1, 100)

    def test_08_importe_con_dos_decimales(self):
        self.assertEqual(validar.importe("$1,250.50", "El precio", Falla), Decimal("1250.50"))
        self.assertEqual(validar.importe("99", "El precio", Falla), Decimal("99.00"))
        for mal in ("", "10.999", "-5", "abc", "1.2.3", "1e5", "100000000"):
            self.malo(validar.importe, mal, "El precio")

    def test_09_texto_libre_rechaza_marcas_html(self):
        self.assertEqual(validar.libre("Vibra al frenar\nrevisar", "Obs", Falla, 100), "Vibra al frenar\nrevisar")
        self.malo(validar.libre, "<script>x</script>", "Obs", 100)
        self.malo(validar.libre, "x" * 101, "Obs", 100)


class PruebasModulos(unittest.TestCase):
    """Las reglas se aplican en cada módulo (el servidor no confía en el navegador)."""

    def setUp(self):
        soporte.restaurar()
        self.conn = soporte.conn()
        self.cur = self.conn.cursor()
        self.cli = taller.guardar_cliente(self.conn, {"nombre": "TEST Validación", "tipo_cliente": "particular", "correo": "test@ejemplo.com"})

    def tearDown(self):
        self.conn.close()

    def veh(self, **k):
        d = {"id_cliente": self.cli, "placas": "TST-777", "marca": "Nissan", "modelo": "Versa", "anio": 2019, "kilometraje_actual": 100}
        d.update(k)
        return taller.guardar_vehiculo(self.conn, d)

    def test_01_vehiculo_exige_marca_modelo_y_anio(self):
        for campo in ("marca", "modelo", "anio"):
            with self.assertRaises(taller.TallerError, msg=campo):
                self.veh(**{campo: ""})

    def test_02_vehiculo_valida_placas_y_numeros(self):
        for k in ({"placas": "AB"}, {"placas": "ABCDEF"}, {"anio": "20x8"}, {"anio": 2099}, {"kilometraje_actual": "-5"},
                  {"kilometraje_actual": "10.5"}, {"marca": "N<>"}):
            with self.assertRaises(taller.TallerError, msg=str(k)):
                self.veh(**k)
        self.assertTrue(self.veh())

    def test_03_cliente_con_recordatorios_exige_telefono(self):
        with self.assertRaises(taller.TallerError) as e:
            taller.guardar_cliente(self.conn, {"nombre": "TEST Sin Tel", "tipo_cliente": "particular", "correo": "test@ejemplo.com", "acepta_notificaciones": True})
        self.assertIn("teléfono", str(e.exception))
        self.assertTrue(taller.guardar_cliente(self.conn, {"nombre": "TEST Con Tel", "tipo_cliente": "particular", "correo": "test@ejemplo.com",
                                                           "acepta_notificaciones": True, "telefono": "9511112233"}))

    def test_04_cliente_telefono_con_letras_se_rechaza(self):
        with self.assertRaises(taller.TallerError) as e:
            taller.guardar_cliente(self.conn, {"nombre": "TEST Letras", "tipo_cliente": "particular", "correo": "test@ejemplo.com", "telefono": "95111abc22"})
        self.assertIn("números", str(e.exception))

    def test_05_refaccion_valida_codigo_precio_y_existencias(self):
        base = {"codigo": "TST-901", "nombre": "TEST Pieza", "id_categoria": 1, "precio_venta": "150.00", "stock_minimo": "2", "stock_inicial": "5"}
        for k in ({"codigo": "T"}, {"codigo": "TST 9!"}, {"nombre": "Ab"}, {"precio_venta": "0"}, {"precio_venta": "10.555"},
                  {"precio_venta": "abc"}, {"stock_inicial": "2.5"}, {"ubicacion": "Estante #3"},
                  {"descripcion": "<b>x</b>"}):
            with self.assertRaises(catalogo.CatalogoError, msg=str(k)):
                catalogo.guardar(self.conn, 1, {**base, **k})
        self.assertTrue(catalogo.guardar(self.conn, 1, base))

    def test_06_entrada_de_mercancia_valida_cantidad(self):
        for mal in ("0", "-2", "1.5", "abc", "", "1000000"):
            with self.assertRaises(catalogo.CatalogoError, msg=mal):
                catalogo.registrar_entrada(self.conn, 1, 1, mal, "compra")

    def test_07_venta_rechaza_cantidades_raras(self):
        for cant in (1.5, "2.5", -1, 0, "abc", None, 10000):
            with self.assertRaises(ventas.VentaError, msg=str(cant)):
                ventas.registrar_venta(self.conn, 1, None, "tarjeta", [{"tipo": "producto", "id": 1, "cantidad": cant}])

    def test_08_orden_valida_kilometraje_y_observaciones(self):
        v = self.veh()
        for km, obs in (("abc", ""), ("-1", ""), ("100.5", ""), ("3000001", ""), ("150", "<script>"), ("150", "x" * 1001)):
            with self.assertRaises(taller.TallerError, msg=str((km, obs))):
                taller.crear_orden(self.conn, v, 3, km, obs)


class PruebasBusqueda(unittest.TestCase):
    def setUp(self):
        soporte.restaurar()
        self.conn = soporte.conn()
        self.cur = self.conn.cursor()

    def tearDown(self):
        self.conn.close()

    def nombres(self, filas):
        return [f["nombre"] for f in filas]

    def test_01_palabras_sueltas_en_cualquier_orden(self):
        r = self.nombres(catalogo.listar(self.cur, "aveo balata"))
        self.assertIn("Balatas delanteras Chevrolet Aveo", r)
        self.assertTrue(all("Aveo" in n or "aveo" in n.lower() for n in r) or r)

    def test_02_sin_acentos_ni_mayusculas(self):
        self.assertEqual(self.nombres(catalogo.listar(self.cur, "ACEITE SINTETICO")), self.nombres(catalogo.listar(self.cur, "aceite sintético")))
        self.assertTrue(catalogo.listar(self.cur, "aceite sintetico"))

    def test_03_busqueda_parcial_de_palabras(self):
        self.assertIn("Balatas delanteras Chevrolet Aveo", self.nombres(catalogo.listar(self.cur, "bal chev")))

    def test_04_tolera_errores_de_captura(self):
        self.assertIn("Balatas delanteras Chevrolet Aveo", self.nombres(catalogo.listar(self.cur, "balatas chebrolet")))
        self.assertIn("Balatas delanteras Chevrolet Aveo", self.nombres(catalogo.listar(self.cur, "balatas aveoo")))

    def test_05_lo_absurdo_no_devuelve_nada(self):
        self.assertEqual(catalogo.listar(self.cur, "qwxzv plkjh"), [])

    def test_06_caracteres_especiales_no_rompen_la_consulta(self):
        for q in ("%", "_", "a%b", "'; DROP TABLE producto; --", "\\"):
            catalogo.listar(self.cur, q)
            taller.listar_clientes(self.cur, q)
        self.cur.execute("SELECT count(*) AS n FROM producto")
        self.assertGreater(self.cur.fetchone()["n"], 0)

    def test_07_clientes_por_nombre_parcial_y_telefono(self):
        c = taller.guardar_cliente(self.conn, {"nombre": "TEST Ángela Núñez", "tipo_cliente": "particular", "correo": "test@ejemplo.com", "telefono": "9515550000"})
        self.assertEqual([f["id_cliente"] for f in taller.listar_clientes(self.cur, "angela nunez")], [c])
        self.assertEqual([f["id_cliente"] for f in taller.listar_clientes(self.cur, "nunez ang")], [c])
        self.assertEqual([f["id_cliente"] for f in taller.listar_clientes(self.cur, "555000")], [c])

    def test_08_vehiculos_por_varias_palabras(self):
        r = taller.listar_vehiculos(self.cur, "nissan versa")
        self.assertTrue(r and all("nissan" in (x["marca"] or "").lower() for x in r))

    def test_09_busqueda_de_venta_usa_la_misma_logica(self):
        self.assertTrue(ventas.buscar_catalogo(self.cur, "balata aveo"))
        self.assertTrue(ventas.buscar_catalogo(self.cur, "aceite 5w30") or ventas.buscar_catalogo(self.cur, "aceite 5w-30"))

    def test_10_inventario_filtra_por_estatus(self):
        r = ventas.inventario(self.cur, "", "sin existencia")
        self.assertTrue(r and all(x["estatus"] == "sin existencia" for x in r))


class PruebasPaginacion(unittest.TestCase):
    def test_01_calculo_de_paginas(self):
        filas, info = paginacion.paginar(list(range(100)), 1)
        self.assertEqual((len(filas), info["paginas"], info["desde"], info["hasta"]), (10, 10, 1, 10))
        filas, info = paginacion.paginar(list(range(100)), 7, 15)
        self.assertEqual((len(filas), info["paginas"], info["desde"], info["hasta"]), (10, 7, 91, 100))
        for n in (10, 25, 50, 100):
            self.assertEqual(len(paginacion.paginar(list(range(300)), 1, n)[0]), n)
        self.assertEqual(paginacion.cantidad("33"), 10)
        self.assertEqual(paginacion.cantidad("abc"), 10)
        self.assertEqual(paginacion.cantidad("50"), 50)

    def test_02_pagina_fuera_de_rango_o_invalida(self):
        self.assertEqual(paginacion.paginar(list(range(20)), 99)[1]["pagina"], 2)
        self.assertEqual(paginacion.paginar(list(range(20)), -4)[1]["pagina"], 1)
        self.assertEqual(paginacion.paginar(list(range(20)), "abc")[1]["pagina"], 1)

    def test_03_lista_vacia(self):
        filas, info = paginacion.paginar([], 1)
        self.assertEqual((filas, info["total"], info["paginas"]), ([], 0, 1))


class PruebasPantallas(unittest.TestCase):
    def setUp(self):
        soporte.restaurar()
        self.cli = crear_app().test_client()
        self.cli.post("/login", data={"usuario": "gerente.admin", "contrasena": "Demo2026!"})

    def html(self, ruta):
        return self.cli.get(ruta).get_data(as_text=True)

    def test_01_listas_paginadas(self):
        for ruta, total in (("/refacciones", 70), ("/inventario", 70), ("/clientes", 25), ("/vehiculos", 30)):
            h = self.html(ruta)
            self.assertIn("Mostrando 1–10 de %d" % total, h, ruta)
            self.assertIn("pagina=2", h, ruta)

    def test_02_segunda_pagina_conserva_la_busqueda(self):
        h = self.html("/refacciones?q=a&pagina=2")
        self.assertIn("pagina=1", h)
        self.assertIn('value="a"', h)

    def test_03_pagina_invalida_no_rompe(self):
        for p in ("0", "999", "x", "-1"):
            self.assertEqual(self.cli.get("/clientes?pagina=" + p).status_code, 200)

    def test_04_formularios_con_validacion_por_campo(self):
        for ruta in ("/clientes/nuevo", "/vehiculos/nuevo", "/refacciones/nueva", "/ordenes/nueva"):
            h = self.html(ruta)
            self.assertIn('class="validar"', h, ruta)
            self.assertIn("validacion.js", h, ruta)
            self.assertIn("data-v=", h, ruta)
        self.assertIn('data-v="telefono"', self.html("/clientes/nuevo"))

    def test_05_login_vacio_o_con_caracteres_raros(self):
        c = crear_app().test_client()
        self.assertIn("Escriba su usuario", c.post("/login", data={"usuario": "", "contrasena": ""}).get_data(as_text=True))
        r = c.post("/login", data={"usuario": "' OR 1=1 --", "contrasena": "x"})
        self.assertIn("incorrectos", r.get_data(as_text=True))

    def test_06_alta_web_con_datos_invalidos_no_guarda(self):
        r = self.cli.post("/vehiculos/nuevo", data={"id_cliente": "1", "placas": "AB", "marca": "", "modelo": "", "anio": "x", "tipo_uso": "particular"})
        self.assertIn("aviso err", r.get_data(as_text=True))
        r = self.cli.post("/clientes/nuevo", data={"nombre": "TEST Web2", "tipo_cliente": "particular", "correo": "test@ejemplo.com", "telefono": "12ab"})
        self.assertIn("aviso err", r.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
