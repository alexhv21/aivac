"""Envío real de recordatorios por correo (SMTP).

Se configura con variables de entorno (ver configuracion.ejemplo.bat). Si falta la configuración, el correo queda «no configurado».
"""
import os
import smtplib
import ssl
from email.message import EmailMessage


class EnvioError(Exception):
    """No se pudo enviar el mensaje; el texto explica el motivo."""


def _e(nombre, defecto=""):
    return os.environ.get(nombre, defecto).strip()


def configurado(medio):
    if medio == "correo":
        return bool(_e("AIVAC_SMTP_HOST") and _e("AIVAC_SMTP_USUARIO") and _e("AIVAC_SMTP_CLAVE"))
    return False


def medios_configurados():
    return {"correo": configurado("correo")}


def _enviar_correo(destino, mensaje):
    msg = EmailMessage()
    msg["Subject"] = "Recordatorio de servicio de su vehículo"
    msg["From"] = _e("AIVAC_SMTP_REMITENTE") or _e("AIVAC_SMTP_USUARIO")
    msg["To"] = destino
    msg.set_content(mensaje)
    try:
        preferido = int(_e("AIVAC_SMTP_PUERTO") or "587")
    except ValueError:
        raise EnvioError("El puerto SMTP de configuracion.bat no es un número.")
    # Si la conexión se corta (antivirus, red o puerto bloqueado) se prueba el otro puerto estándar de Gmail.
    puertos = [preferido] + [p for p in (587, 465) if p != preferido]
    ultimo = None
    for puerto in puertos:
        try:
            if puerto == 465:
                with smtplib.SMTP_SSL(_e("AIVAC_SMTP_HOST"), puerto, timeout=20, context=ssl.create_default_context()) as s:
                    s.login(_e("AIVAC_SMTP_USUARIO"), _e("AIVAC_SMTP_CLAVE")); s.send_message(msg)
            else:
                with smtplib.SMTP(_e("AIVAC_SMTP_HOST"), puerto, timeout=20) as s:
                    s.starttls(context=ssl.create_default_context())
                    s.login(_e("AIVAC_SMTP_USUARIO"), _e("AIVAC_SMTP_CLAVE")); s.send_message(msg)
            return
        except smtplib.SMTPAuthenticationError:
            raise EnvioError("Correo no enviado: usuario o contraseña de aplicación incorrectos (revise AIVAC_SMTP_USUARIO y AIVAC_SMTP_CLAVE).")
        except (smtplib.SMTPException, OSError) as e:
            ultimo = "puerto %d: %s" % (puerto, str(e)[:100])
    raise EnvioError("Correo no enviado (%s). Revise internet, antivirus/firewall y AIVAC_SMTP_HOST." % ultimo)


def enviar(medio, telefono, correo, mensaje):
    """Envía el mensaje por el medio indicado; lanza EnvioError si no se pudo."""
    if not configurado(medio):
        raise EnvioError("El envío por %s no está configurado (ver configuracion.bat)." % medio)
    if not correo:
        raise EnvioError("El cliente no tiene correo.")
    return _enviar_correo(correo, mensaje)
