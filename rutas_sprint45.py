"""Rutas de los Sprints 4 y 5: tablero, corte de caja, proveedores y compras, semáforo, cotizaciones,
recordatorios, entregas y administración de usuarios."""
import os
from datetime import date

from flask import abort, flash, jsonify, redirect, render_template, request, session, url_for

import auth
import caja
import compras
import cotizaciones
import entregas
import envios
import letras
import alerta_stock
import recordatorios
import semaforo
import taller
import usuarios
import ventas
import catalogo


def registrar(app, conexion, pagina_de, datos_negocio):
    cur = lambda: conexion().cursor()  # noqa: E731

    # ------------------------------------------------------------------ tablero (RF-26)
    @app.route("/tablero")
    @auth.rol_requerido(*auth.ROLES_INVENTARIO)
    def tablero():
        recordatorios.disparar_automatico()
        return render_template("tablero.html", t=caja.tablero(cur()))

    # ------------------------------------------------------------------ aviso emergente de existencias
    @app.route("/alerta-stock")
    @auth.rol_requerido(*auth.ROLES_INVENTARIO)
    def alerta_stock_pendientes():
        """Refacciones agotadas o en el mínimo que aún no se han mostrado en la ventana emergente."""
        filas = alerta_stock.pendientes(cur())
        return jsonify({"alertas": [dict(f) for f in filas], "minimo": catalogo.STOCK_MINIMO_ESTANDAR,
                        "compras": url_for("nueva_compra")})

    @app.route("/alerta-stock/enterado", methods=["POST"])
    @auth.rol_requerido(*auth.ROLES_INVENTARIO)
    def alerta_stock_enterado():
        n = alerta_stock.enterado(conexion(), request.form.get("ids", "").split(","))
        return jsonify({"ok": True, "n": n})

    # ------------------------------------------------------------------ corte de caja (RF-06)
    @app.route("/caja", methods=["GET", "POST"])
    @auth.rol_requerido(*auth.ROLES_INVENTARIO)
    def corte_caja():
        error = None
        try:
            fecha = caja.fecha_valida(request.values.get("fecha"))
        except caja.CajaError as e:
            fecha, error = date.today(), str(e)
        if request.method == "POST" and error is None:
            try:
                caja.registrar_corte(conexion(), session["id_usuario"], fecha, request.form.get("efectivo_contado"), request.form.get("observaciones"))
                flash("Corte de caja guardado.", "ok")
                return redirect(url_for("corte_caja", fecha=fecha.isoformat()))
            except caja.CajaError as e:
                error = str(e)
        return render_template("corte_caja.html", c=caja.corte(cur(), fecha), error=error, hoy=date.today().isoformat(),
                               historial=caja.historial(cur(), 10))

    # ------------------------------------------------------------------ proveedores
    @app.route("/proveedores")
    @auth.rol_requerido(*auth.ROLES_INVENTARIO)
    def lista_proveedores():
        q = request.args.get("q", "")
        filas, pag = pagina_de(compras.listar_proveedores(cur(), q))
        return render_template("proveedores.html", filas=filas, pag=pag, q=q)

    @app.route("/proveedores/nuevo", methods=["GET", "POST"])
    @app.route("/proveedores/<int:id_proveedor>/editar", methods=["GET", "POST"])
    @auth.rol_requerido(*auth.ROLES_INVENTARIO)
    def form_proveedor(id_proveedor=None):
        datos, error = (compras.obtener_proveedor(cur(), id_proveedor) or abort(404)) if id_proveedor else {}, None
        if request.method == "POST":
            datos = request.form
            try:
                compras.guardar_proveedor(conexion(), datos, id_proveedor)
                flash("Proveedor guardado.", "ok")
                return redirect(url_for("lista_proveedores"))
            except compras.CompraError as e:
                error = str(e)
        return render_template("form_proveedor.html", d=datos, error=error, nuevo=id_proveedor is None)

    # ------------------------------------------------------------------ compras
    @app.route("/compras")
    @auth.rol_requerido(*auth.ROLES_INVENTARIO)
    def lista_compras():
        q = request.args.get("q", "")
        filas, pag = pagina_de(compras.listar_compras(cur(), q))
        return render_template("compras.html", filas=filas, pag=pag, q=q)

    @app.route("/compras/nueva")
    @auth.rol_requerido(*auth.ROLES_INVENTARIO)
    def nueva_compra():
        return render_template("nueva_compra.html", proveedores=catalogo.proveedores(cur()))

    @app.route("/api/refacciones")
    @auth.rol_requerido(*auth.ROLES_INVENTARIO)
    def api_refacciones():
        texto = request.args.get("q", "")
        if len(texto.strip()) < 2:
            return jsonify([])
        filas = [f for f in ventas.buscar_catalogo(cur(), texto) if f["tipo"] == "producto"]
        c = cur()
        for f in filas:
            c.execute("SELECT precio_compra FROM producto WHERE id_producto = %s", (f["id"],))
            f["costo"] = float(c.fetchone()["precio_compra"])
            f["precio"] = float(f["precio"])
        return jsonify(filas)

    @app.route("/compras", methods=["POST"])
    @auth.rol_requerido(*auth.ROLES_INVENTARIO)
    def registrar_compra():
        d = request.get_json(silent=True) or {}
        try:
            idc = compras.registrar_compra(conexion(), session["id_usuario"], d.get("id_proveedor"), d.get("partidas"),
                                           d.get("referencia"), d.get("observaciones"), bool(d.get("actualizar_costo", True)))
        except compras.CompraError as e:
            return jsonify({"ok": False, "error": str(e)}), 422
        return jsonify({"ok": True, "url": url_for("ver_compra", id_compra=idc)})

    @app.route("/compras/<int:id_compra>")
    @auth.rol_requerido(*auth.ROLES_INVENTARIO)
    def ver_compra(id_compra):
        cab, filas, total = compras.obtener_compra(cur(), id_compra)
        if cab is None:
            abort(404)
        return render_template("compra.html", cab=cab, filas=filas, total=total)

    # ------------------------------------------------------------------ semáforo de desgaste
    @app.route("/semaforo")
    @auth.rol_requerido(*auth.ROLES_ORDENES)
    def ver_semaforo():
        q, estado = request.args.get("q", ""), request.args.get("estado") or None
        if estado not in (None, "verde", "amarillo", "rojo"):
            estado = None
        filas, pag = pagina_de(semaforo.resumen(cur(), estado, q))
        return render_template("semaforo.html", filas=filas, pag=pag, q=q, estado=estado)

    @app.route("/semaforo/vehiculo/<int:id_vehiculo>", methods=["GET", "POST"])
    @auth.rol_requerido(*auth.ROLES_ORDENES)
    def semaforo_vehiculo(id_vehiculo):
        c = cur()
        veh = taller.obtener_vehiculo(c, id_vehiculo) or abort(404)
        error = None
        if request.method == "POST":
            try:
                if request.form.get("accion") == "medicion":
                    semaforo.registrar_medicion(conexion(), session["id_usuario"], id_vehiculo, request.form.get("id_componente"),
                                                request.form.get("valor"), request.form.get("unidad"), request.form.get("nota"))
                    flash("Medición registrada.", "ok")
                    recordatorios.disparar_automatico()
                else:
                    semaforo.registrar_servicio(conexion(), id_vehiculo, request.form.get("id_componente"),
                                                request.form.get("km"), request.form.get("fecha"))
                    flash("Servicio registrado; el semáforo se recalculó.", "ok")
                return redirect(url_for("semaforo_vehiculo", id_vehiculo=id_vehiculo))
            except semaforo.SemaforoError as e:
                error = str(e)
        c = cur()
        return render_template("semaforo_vehiculo.html", v=veh, filas=semaforo.de_vehiculo(c, id_vehiculo), componentes=semaforo.componentes(c),
                               mediciones=semaforo.mediciones(c, id_vehiculo), unidades=semaforo.UNIDADES, error=error, hoy=date.today().isoformat())

    @app.route("/componentes")
    @auth.rol_requerido(*auth.ROLES_GERENCIA)
    def lista_componentes():
        return render_template("componentes.html", filas=semaforo.componentes(cur()))

    @app.route("/componentes/nuevo", methods=["GET", "POST"])
    @app.route("/componentes/<int:id_componente>/editar", methods=["GET", "POST"])
    @auth.rol_requerido(*auth.ROLES_GERENCIA)
    def form_componente(id_componente=None):
        datos, error = {"umbral_amarillo": 70, "umbral_rojo": 90}, None
        if id_componente:
            datos = next((f for f in semaforo.componentes(cur()) if f["id_componente"] == id_componente), None) or abort(404)
        if request.method == "POST":
            datos = request.form
            try:
                semaforo.guardar_componente(conexion(), datos, id_componente)
                flash("Componente guardado.", "ok")
                return redirect(url_for("lista_componentes"))
            except semaforo.SemaforoError as e:
                error = str(e)
        return render_template("form_componente.html", d=datos, error=error, nuevo=id_componente is None)

    # ------------------------------------------------------------------ recordatorios
    @app.route("/recordatorios")
    @auth.rol_requerido(*auth.ROLES_CLIENTES)
    def lista_recordatorios():
        q = request.args.get("q", "")
        recordatorios.disparar_automatico()
        c = cur()
        todos = recordatorios.pendientes_de_aviso(c, q, reintento=True)
        cand, pag = pagina_de(todos)
        hist = recordatorios.listar(c)
        return render_template("recordatorios.html", candidatos=cand, pag=pag, q=q, hist=hist, total=len(todos), ia=recordatorios.ia_activa(), conf=envios.medios_configurados(), cada=os.environ.get("AIVAC_INTERVALO_MIN", "60"),
                               auto=os.environ.get("AIVAC_AUTO_RECORDATORIOS", "0") == "1")

    @app.route("/recordatorios/enviar", methods=["POST"])
    @app.route("/recordatorios/enviar/<int:uno>", methods=["POST"])
    @auth.rol_requerido(*auth.ROLES_CLIENTES)
    def enviar_elegidos(uno=None):
        """Envía solo a los clientes que el personal eligió (casillas) o a uno con su botón."""
        ids = [uno] if uno else request.form.getlist("id_seguimiento")
        if not ids:
            flash("Marque al menos un cliente.", "err")
            return redirect(url_for("lista_recordatorios"))
        try:
            ok, mal, motivos = recordatorios.enviar_a(conexion(), ids)
            flash("Enviados: %d · Fallidos: %d" % (ok, mal) + ((" · " + "; ".join(motivos)) if motivos else ""), "ok" if not mal and not motivos else "err")
        except recordatorios.RecordatorioError as e:
            flash(str(e), "err")
        return redirect(url_for("lista_recordatorios"))

    # ------------------------------------------------------------------ cotizaciones
    @app.route("/cotizaciones")
    @auth.rol_requerido(*auth.ROLES_VENTAS)
    def lista_cotizaciones():
        q = request.args.get("q", "")
        filas, pag = pagina_de(cotizaciones.listar(cur(), q))
        return render_template("cotizaciones.html", filas=filas, pag=pag, q=q)

    @app.route("/cotizaciones/nueva")
    @auth.rol_requerido(*auth.ROLES_VENTAS)
    def nueva_cotizacion():
        return render_template("nueva_cotizacion.html")

    @app.route("/cotizaciones", methods=["POST"])
    @auth.rol_requerido(*auth.ROLES_VENTAS)
    def registrar_cotizacion():
        d = request.get_json(silent=True) or {}
        try:
            idq = cotizaciones.crear(conexion(), session["id_usuario"], d.get("id_cliente"), d.get("partidas"), d.get("vigencia_dias"), d.get("observaciones"))
        except cotizaciones.CotizacionError as e:
            return jsonify({"ok": False, "error": str(e)}), 422
        return jsonify({"ok": True, "url": url_for("ver_cotizacion", id_cotizacion=idq)})

    @app.route("/cotizaciones/<int:id_cotizacion>")
    @auth.rol_requerido(*auth.ROLES_VENTAS)
    def ver_cotizacion(id_cotizacion):
        cab, filas, total = cotizaciones.obtener(cur(), id_cotizacion)
        if cab is None:
            abort(404)
        return render_template("cotizacion.html", cab=cab, filas=filas, total=total, total_letras=letras.importe_en_letras(total),
                               negocio=datos_negocio(), formas_pago=ventas.FORMAS_PAGO)

    @app.route("/cotizaciones/<int:id_cotizacion>/cancelar", methods=["POST"])
    @auth.rol_requerido(*auth.ROLES_VENTAS)
    def cancelar_cotizacion(id_cotizacion):
        try:
            cotizaciones.cancelar(conexion(), id_cotizacion)
            flash("Cotización cancelada.", "ok")
        except cotizaciones.CotizacionError as e:
            flash(str(e), "err")
        return redirect(url_for("ver_cotizacion", id_cotizacion=id_cotizacion))

    @app.route("/cotizaciones/<int:id_cotizacion>/vender", methods=["POST"])
    @auth.rol_requerido(*auth.ROLES_VENTAS)
    def convertir_cotizacion(id_cotizacion):
        try:
            idv = cotizaciones.convertir_en_venta(conexion(), session["id_usuario"], id_cotizacion, request.form.get("forma_pago"),
                                                  request.form.get("monto_recibido"))
            return redirect(url_for("ver_comprobante", id_venta=idv))
        except cotizaciones.CotizacionError as e:
            flash(str(e), "err")
            return redirect(url_for("ver_cotizacion", id_cotizacion=id_cotizacion))

    # ------------------------------------------------------------------ entregas
    @app.route("/entregas")
    @auth.rol_requerido(*auth.ROLES_ENTREGAS)
    def lista_entregas():
        q, estatus = request.args.get("q", ""), request.args.get("estatus") or None
        if estatus not in (None, "pendiente", "entregada", "no_entregada"):
            estatus = None
        solo_mias = session["rol"] == "Repartidor"
        filas, pag = pagina_de(entregas.listar(cur(), session["id_usuario"] if solo_mias else None, estatus, q))
        return render_template("entregas.html", filas=filas, pag=pag, q=q, estatus=estatus, solo_mias=solo_mias,
                               puede_asignar=session["rol"] in auth.ROLES_INVENTARIO)

    @app.route("/entregas/nueva", methods=["GET", "POST"])
    @auth.rol_requerido(*auth.ROLES_INVENTARIO)
    def nueva_entrega():
        error, d = None, {}
        if request.method == "POST":
            d = request.form
            try:
                entregas.asignar(conexion(), d.get("id_venta"), d.get("id_repartidor"), d.get("destino"), d.get("id_vehiculo"))
                flash("Entrega asignada.", "ok")
                return redirect(url_for("lista_entregas"))
            except entregas.EntregaError as e:
                error = str(e)
        c = cur()
        return render_template("nueva_entrega.html", d=d, error=error, ventas=entregas.ventas_sin_entrega(c), repartidores=entregas.repartidores(c),
                               vehiculos=entregas.vehiculos_reparto(c))

    @app.route("/entregas/<int:id_entrega>/confirmar", methods=["POST"])
    @auth.rol_requerido(*auth.ROLES_ENTREGAS)
    def confirmar_entrega(id_entrega):
        try:
            entregas.confirmar(conexion(), session["id_usuario"], session["rol"] == "Repartidor", id_entrega, request.form.get("resultado"),
                               request.form.get("kilometraje"), request.form.get("observaciones"))
            flash("Entrega actualizada.", "ok")
        except entregas.EntregaError as e:
            flash(str(e), "err")
        return redirect(url_for("lista_entregas"))

    # ------------------------------------------------------------------ usuarios y roles (RF-28)
    @app.route("/usuarios")
    @auth.rol_requerido(*auth.ROLES_ADMIN)
    def lista_usuarios():
        q = request.args.get("q", "")
        filas, pag = pagina_de(usuarios.listar(cur(), q))
        return render_template("usuarios.html", filas=filas, pag=pag, q=q)

    @app.route("/usuarios/nuevo", methods=["GET", "POST"])
    @app.route("/usuarios/<int:id_usuario>/editar", methods=["GET", "POST"])
    @auth.rol_requerido(*auth.ROLES_ADMIN)
    def form_usuario(id_usuario=None):
        datos, error = {"activo": True}, None
        if id_usuario:
            datos = usuarios.obtener(cur(), id_usuario) or abort(404)
        if request.method == "POST":
            datos = {**request.form, "activo": request.form.get("activo") == "1" or id_usuario == session["id_usuario"]}
            try:
                usuarios.guardar(conexion(), session["id_usuario"], datos, id_usuario)
                flash("Usuario guardado.", "ok")
                return redirect(url_for("lista_usuarios"))
            except usuarios.UsuarioError as e:
                error = str(e)
        return render_template("form_usuario.html", d=datos, error=error, nuevo=id_usuario is None, roles=usuarios.roles(cur()),
                               es_yo=id_usuario == session["id_usuario"])
