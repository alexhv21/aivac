"""Importe en letras para el ticket: 1234.50 -> «MIL DOSCIENTOS TREINTA Y CUATRO PESOS 50/100 M.N.»"""
from decimal import Decimal, ROUND_HALF_UP

_U = ["", "UN", "DOS", "TRES", "CUATRO", "CINCO", "SEIS", "SIETE", "OCHO", "NUEVE", "DIEZ", "ONCE", "DOCE", "TRECE", "CATORCE",
      "QUINCE", "DIECISÉIS", "DIECISIETE", "DIECIOCHO", "DIECINUEVE", "VEINTE", "VEINTIÚN", "VEINTIDÓS", "VEINTITRÉS",
      "VEINTICUATRO", "VEINTICINCO", "VEINTISÉIS", "VEINTISIETE", "VEINTIOCHO", "VEINTINUEVE"]
_D = ["", "", "", "TREINTA", "CUARENTA", "CINCUENTA", "SESENTA", "SETENTA", "OCHENTA", "NOVENTA"]
_C = ["", "CIENTO", "DOSCIENTOS", "TRESCIENTOS", "CUATROCIENTOS", "QUINIENTOS", "SEISCIENTOS", "SETECIENTOS", "OCHOCIENTOS", "NOVECIENTOS"]


def _menor_mil(n):
    if n == 100:
        return "CIEN"
    c, r = divmod(n, 100)
    t = _C[c]
    if r < 30:
        u = _U[r]
    else:
        d, u0 = divmod(r, 10)
        u = _D[d] + (" Y " + _U[u0] if u0 else "")
    return (t + " " + u).strip()


def entero_a_letras(n):
    if n == 0:
        return "CERO"
    if n >= 10 ** 12:
        raise ValueError("Importe demasiado grande")
    millones, resto = divmod(n, 1_000_000)
    miles, unidades = divmod(resto, 1000)
    partes = []
    if millones:
        partes.append("UN MILLÓN" if millones == 1 else entero_a_letras(millones) + " MILLONES")
    if miles:
        partes.append("MIL" if miles == 1 else _menor_mil(miles).replace("UN", "UN") + " MIL")
    if unidades:
        partes.append(_menor_mil(unidades))
    texto = " ".join(partes)
    return texto


def importe_en_letras(valor):
    v = Decimal(valor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    pesos, cent = int(v), int((v - int(v)) * 100)
    if pesos == 1:
        txt = "UN PESO"
    else:
        txt = entero_a_letras(pesos)
        if pesos % 1_000_000 == 0 and pesos:
            txt += " DE"
        txt += " PESOS"
    return "%s %02d/100 M.N." % (txt, cent)
