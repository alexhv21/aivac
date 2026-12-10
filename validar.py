"""Validaciones de campos compartidas por todos los módulos (lado servidor).

Las mismas reglas se aplican en el navegador (static/validacion.js) para avisar campo por campo;
aquí se repiten porque el servidor nunca debe confiar en lo que envía el navegador.
Cada función recibe la clase de error del módulo que la llama (TallerError, CatalogoError, ...).
"""
import re
from datetime import date
from decimal import Decimal, InvalidOperation

LETRAS = "A-Za-zÁÉÍÓÚÜÑáéíóúüñ"
# Nombres y textos cortos: letras (con acentos), números, espacio y . , ' & ( ) / -
PAT_TEXTO = re.compile(r"^[%s0-9][%s0-9 .,'&()/\-]*$" % (LETRAS, LETRAS))
PAT_CORREO = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}$")
PAT_PLACAS = re.compile(r"^(?=.*[A-Z])(?=.*[0-9])[A-Z0-9]+(-[A-Z0-9]+)*$")
PAT_CODIGO = re.compile(r"^[A-Z0-9][A-Z0-9._\-]*$")
PAT_UBICACION = re.compile(r"^[%s0-9][%s0-9 ./\-]*$" % (LETRAS, LETRAS))
PAT_LIBRE = re.compile(r"^[^\x00-\x08\x0b-\x1f<>]*$")  # texto libre: sin caracteres de control ni < >
PAT_REFERENCIA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._/\-]*$")
PAT_USUARIO = re.compile(r"^[A-Za-z0-9._\-]+$")


def _oblig(etiqueta):
    return "Es obligatorio capturar %s." % (etiqueta[:1].lower() + etiqueta[1:])


def texto(valor, etiqueta, err, obligatorio=False, minimo=0, maximo=100, patron=PAT_TEXTO, ayuda=None):
    """Texto de una línea: se recortan espacios y se juntan los espacios repetidos."""
    v = re.sub(r"[ \t]+", " ", (valor or "").strip())
    if not v:
        if obligatorio:
            raise err(_oblig(etiqueta))
        return None
    if len(v) < minimo:
        raise err("%s debe tener al menos %d caracteres." % (etiqueta, minimo))
    if len(v) > maximo:
        raise err("%s no puede tener más de %d caracteres." % (etiqueta, maximo))
    if patron is not None and not patron.match(v):
        raise err("%s contiene caracteres no permitidos%s." % (etiqueta, ayuda or " (use letras, números y . , ' & ( ) / -)"))
    return v


def nombre(valor, etiqueta, err, obligatorio=True, minimo=3, maximo=100):
    """Nombre de persona o empresa: además de las reglas de texto, debe llevar al menos dos letras."""
    v = texto(valor, etiqueta, err, obligatorio, minimo, maximo)
    if v is not None and len(re.findall("[%s]" % LETRAS, v)) < 2:
        raise err("%s debe contener letras." % etiqueta)
    return v


MARCAS = ("Acura", "Alfa Romeo", "Audi", "Buick", "BYD", "BMW", "Cadillac", "Chery", "Chevrolet", "Chirey", "Chrysler", "Dodge", "DS", "Fiat",
          "Ford", "Geely", "GMC", "Great Wall", "Honda", "Hyundai", "Infiniti", "Isuzu", "JAC", "Jaguar", "Jeep", "Kia", "Land Rover", "Lexus",
          "Lincoln", "Mazda", "Mercedes-Benz", "MG", "Mini", "Mitsubishi", "Nissan", "Peugeot", "Porsche", "Ram", "Renault", "Seat",
          "Smart", "Subaru", "Suzuki", "Tesla", "Toyota", "Volkswagen", "Volvo")
_MARCA_CANON = {m.lower(): m for m in MARCAS}
PAT_MARCA = re.compile(r"^[%s][%s .\-]*$" % (LETRAS, LETRAS))


def marca(valor, etiqueta, err, obligatorio=True, maximo=30):
    """Marca de vehículo: solo letras (con acentos), espacio, punto y guion; sin números ni letras repetidas tres veces seguidas.
    Si es una marca conocida se guarda con su escritura oficial (nissan → Nissan, bmw → BMW)."""
    v = re.sub(r"\s+", " ", (valor or "").strip())
    if not v:
        if obligatorio:
            raise err(_oblig(etiqueta))
        return None
    if len(v) < 2:
        raise err("%s debe tener al menos 2 caracteres." % etiqueta)
    if len(v) > maximo:
        raise err("%s no puede tener más de %d caracteres." % (etiqueta, maximo))
    if not PAT_MARCA.match(v) or len(re.findall("[%s]" % LETRAS, v)) < 2:
        raise err("%s solo puede llevar letras (por ejemplo Nissan o Mercedes-Benz); no use números ni símbolos." % etiqueta)
    if re.search(r"([%s])\1\1" % LETRAS, v, re.IGNORECASE):
        raise err("%s no parece válida: tiene la misma letra repetida tres veces seguidas." % etiqueta)
    canon = _MARCA_CANON.get(v.lower())
    if canon:
        return canon
    return " ".join(p if (len(p) <= 3 and p.isupper()) else p[:1].upper() + p[1:].lower() for p in v.split(" "))


def libre(valor, etiqueta, err, maximo, obligatorio=False):
    """Texto libre (observaciones, características...): puede tener varias líneas."""
    v = (valor or "").strip()
    if not v:
        if obligatorio:
            raise err(_oblig(etiqueta))
        return None
    if len(v) > maximo:
        raise err("%s no puede tener más de %d caracteres." % (etiqueta, maximo))
    if not PAT_LIBRE.match(v):
        raise err("%s contiene caracteres no permitidos (< >)." % etiqueta)
    return v


def telefono(valor, etiqueta, err, obligatorio=False):
    """Teléfono mexicano: exactamente 10 dígitos (se toleran espacios, guiones y paréntesis al capturar)."""
    v = re.sub(r"[\s\-()]", "", (valor or ""))
    if not v:
        if obligatorio:
            raise err(_oblig(etiqueta))
        return None
    if not v.isdigit():
        raise err("%s solo puede contener números." % etiqueta)
    if len(v) != 10:
        raise err("%s debe tener exactamente 10 dígitos." % etiqueta)
    return v


def correo(valor, etiqueta, err, obligatorio=False):
    v = (valor or "").strip().lower()
    if not v:
        if obligatorio:
            raise err(_oblig(etiqueta))
        return None
    if len(v) > 100:
        raise err("%s no puede tener más de 100 caracteres." % etiqueta)
    if not PAT_CORREO.match(v):
        raise err("%s no tiene un formato válido (ejemplo: nombre@dominio.com)." % etiqueta)
    return v


def placas(valor, etiqueta, err):
    v = (valor or "").strip().upper().replace(" ", "")
    if not v:
        raise err("%s son obligatorias." % etiqueta)
    if not 5 <= len(v) <= 10:
        raise err("%s deben tener entre 5 y 10 caracteres." % etiqueta)
    if not PAT_PLACAS.match(v):
        raise err("%s no tienen un formato válido: letras, números y guiones, con al menos una letra y un número (ejemplo: ABC-123-D)." % etiqueta)
    return v


def codigo(valor, etiqueta, err, minimo=3, maximo=20):
    v = (valor or "").strip().upper().replace(" ", "")
    if not v:
        raise err(_oblig(etiqueta))
    if not minimo <= len(v) <= maximo:
        raise err("%s debe tener entre %d y %d caracteres." % (etiqueta, minimo, maximo))
    if not PAT_CODIGO.match(v):
        raise err("%s solo puede llevar letras, números, punto, guion y guion bajo." % etiqueta)
    return v


def entero(valor, etiqueta, err, minimo, maximo, obligatorio=True, defecto=None):
    v = str(valor if valor is not None else "").strip()
    if v == "":
        if obligatorio:
            raise err(_oblig(etiqueta))
        return defecto
    if not re.fullmatch(r"[0-9]+", v):
        raise err("%s debe ser un número entero, sin signos ni decimales." % etiqueta)
    n = int(v)
    if n < minimo or n > maximo:
        raise err("%s debe estar entre %s y %s." % (etiqueta, format(minimo, ","), format(maximo, ",")))
    return n


def importe(valor, etiqueta, err, minimo=Decimal("0"), maximo=Decimal("99999999.99"), obligatorio=True):
    """Importe en pesos con máximo dos decimales."""
    v = str(valor if valor is not None else "").replace("$", "").replace(",", "").strip()
    if not v:
        if obligatorio:
            raise err(_oblig(etiqueta))
        return None
    if not re.fullmatch(r"[0-9]+(\.[0-9]{1,2})?", v):
        raise err("%s debe ser un importe válido, con máximo dos decimales." % etiqueta)
    try:
        d = Decimal(v)
    except InvalidOperation:
        raise err("%s debe ser un importe válido." % etiqueta)
    if d < minimo or d > maximo:
        raise err("%s debe estar entre %s y %s." % (etiqueta, "{:,.2f}".format(minimo), "{:,.2f}".format(maximo)))
    return d.quantize(Decimal("0.01"))


def anio_valido():
    return date.today().year + 1
