"""Administración de usuarios y roles (RF-28, HU-23). Solo el Gerente Principal."""
import re

from werkzeug.security import generate_password_hash

import buscar
import validar


class UsuarioError(Exception):
    """Error de validación o de regla de negocio de usuarios."""


def roles(cur):
    cur.execute("SELECT id_rol, nombre FROM rol ORDER BY id_rol")
    return cur.fetchall()


def listar(cur, texto=""):
    def consulta(q):
        cond, params = buscar.condicion(["u.nombre_completo", "u.nombre_usuario", "r.nombre"], q)
        cur.execute("""SELECT u.id_usuario, u.nombre_completo, u.nombre_usuario, u.activo, r.nombre AS rol, u.id_rol
                         FROM usuario u JOIN rol r ON r.id_rol = u.id_rol WHERE """ + cond + " ORDER BY u.activo DESC, r.id_rol, u.nombre_completo", params)
        return cur.fetchall()
    return buscar.con_respaldo(consulta, texto, ["nombre_completo", "nombre_usuario", "rol"])


def obtener(cur, id_usuario):
    cur.execute("SELECT id_usuario, id_rol, nombre_completo, nombre_usuario, activo FROM usuario WHERE id_usuario = %s", (id_usuario,))
    return cur.fetchone()


def contrasena(valor, err=UsuarioError):
    v = valor or ""
    if len(v) < 8 or len(v) > 64:
        raise err("La contraseña debe tener entre 8 y 64 caracteres.")
    if not (re.search(r"[a-záéíóúñ]", v) and re.search(r"[A-ZÁÉÍÓÚÑ]", v) and re.search(r"[0-9]", v)
            and re.search(r"[^A-Za-z0-9áéíóúñÁÉÍÓÚÑ]", v)):
        raise err("La contraseña debe combinar mayúsculas, minúsculas, números y signos especiales (por ejemplo: ! @ # $ % & *).")
    if " " in v:
        raise err("La contraseña no puede llevar espacios.")
    return v


def guardar(conn, id_actual, datos, id_usuario=None):
    """Crea o edita un usuario. No permite que el gerente principal se desactive a sí mismo ni deje el sistema sin gerente principal."""
    E = UsuarioError
    nombre = validar.nombre(datos.get("nombre_completo"), "El nombre completo", E)
    usuario = (datos.get("nombre_usuario") or "").strip()
    if len(usuario) < 3 or len(usuario) > 30:
        raise E("El usuario debe tener entre 3 y 30 caracteres.")
    if not validar.PAT_USUARIO.match(usuario):
        raise E("El usuario solo puede llevar letras, números, punto, guion y guion bajo.")
    usuario = usuario.lower()
    id_rol = validar.entero(datos.get("id_rol"), "El rol", E, 1, 2147483647)
    activo = bool(datos.get("activo")) if id_usuario else True
    cur = conn.cursor()
    try:
        cur.execute("SELECT nombre FROM rol WHERE id_rol = %s", (id_rol,))
        rol = cur.fetchone()
        if rol is None:
            raise E("El rol seleccionado no existe.")
        cur.execute("SELECT id_usuario FROM usuario WHERE nombre_usuario = %s", (usuario,))
        otro = cur.fetchone()
        if otro and otro["id_usuario"] != id_usuario:
            raise E("Ya existe un usuario con ese nombre de acceso.")
        if id_usuario is None:
            clave = contrasena(datos.get("contrasena"))
            cur.execute("""INSERT INTO usuario (id_rol, nombre_completo, nombre_usuario, contrasena_hash) VALUES (%s,%s,%s,%s) RETURNING id_usuario""",
                        (id_rol, nombre, usuario, generate_password_hash(clave)))
            id_usuario = cur.fetchone()["id_usuario"]
        else:
            cur.execute("SELECT u.activo, r.nombre AS rol FROM usuario u JOIN rol r ON r.id_rol = u.id_rol WHERE u.id_usuario = %s FOR UPDATE", (id_usuario,))
            previo = cur.fetchone()
            if previo is None:
                raise E("El usuario no existe.")
            if id_usuario == id_actual and (not activo or rol["nombre"] != previo["rol"]):
                raise E("No puede desactivarse ni cambiarse el rol a sí mismo.")
            if previo["rol"] == "Gerente Principal" and previo["activo"] and (not activo or rol["nombre"] != "Gerente Principal"):
                cur.execute("""SELECT COUNT(*) AS n FROM usuario u JOIN rol r ON r.id_rol = u.id_rol
                                WHERE r.nombre = 'Gerente Principal' AND u.activo AND u.id_usuario <> %s""", (id_usuario,))
                if cur.fetchone()["n"] == 0:
                    raise E("Debe quedar al menos un Gerente Principal activo.")
            cur.execute("UPDATE usuario SET id_rol=%s, nombre_completo=%s, nombre_usuario=%s, activo=%s WHERE id_usuario=%s",
                        (id_rol, nombre, usuario, activo, id_usuario))
            if datos.get("contrasena"):
                cur.execute("UPDATE usuario SET contrasena_hash=%s WHERE id_usuario=%s",
                            (generate_password_hash(contrasena(datos.get("contrasena"))), id_usuario))
        conn.commit()
        return id_usuario
    except Exception:
        conn.rollback()
        raise
