"""Búsqueda flexible: sin acentos, sin importar mayúsculas, por palabras sueltas y con tolerancia a errores.

* «balata aveo» encuentra «Balatas delanteras Chevrolet Aveo» (cada palabra puede estar en cualquier campo y orden).
* «perez» encuentra «Pérez»; «aveoo» o «chebrolet» se encuentran por parecido cuando no hay coincidencia exacta.
"""
import difflib
import re
import unicodedata

CON = "áéíóúüñÁÉÍÓÚÜÑ"
SIN = "aeiouunaeiouun"


def normalizar(texto):
    t = unicodedata.normalize("NFD", str(texto or ""))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn" or c == "̃" and False)
    return re.sub(r"\s+", " ", t.lower()).strip()


def palabras(texto):
    return [p for p in normalizar(texto).split(" ") if p][:8]


def condicion(campos, texto):
    """Devuelve (fragmento SQL, parámetros): todas las palabras deben aparecer en alguno de los campos."""
    ps = palabras(texto)
    if not ps:
        return "TRUE", ()
    pajar = " || ' ' || ".join("COALESCE(%s::text, '')" % c for c in campos)
    expr = "translate(lower(%s), '%s', '%s')" % (pajar, CON, SIN)
    sql = " AND ".join("%s LIKE %%s" % expr for _ in ps)
    params = tuple("%" + p.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%" for p in ps)
    return "(" + sql + ")", params


def _parece(palabra, vocabulario):
    """Mejor parecido (0 a 1) de una palabra buscada con las palabras de un registro."""
    mejor = 0.0
    for w in vocabulario:
        if palabra in w:
            return 1.0
        if len(palabra) >= 4:
            mejor = max(mejor, difflib.SequenceMatcher(None, palabra, w).ratio())
    return mejor


def difuso(filas, texto, claves, umbral=0.78):
    """Filtra y ordena por parecido las filas (diccionarios) cuyas palabras se parecen a las buscadas."""
    ps = palabras(texto)
    if not ps:
        return list(filas)
    puntuadas = []
    for f in filas:
        vocab = normalizar(" ".join(str(f.get(k) if f.get(k) is not None else "") for k in claves)).split(" ")
        notas = [_parece(p, vocab) for p in ps]
        if all(n >= umbral for n in notas):
            puntuadas.append((sum(notas) / len(notas), f))
    puntuadas.sort(key=lambda x: -x[0])
    return [f for _, f in puntuadas]


def con_respaldo(consulta, texto, claves, limite=None):
    """Ejecuta la consulta exacta; si no hay resultados, reintenta con coincidencia por parecido."""
    filas = consulta(texto)
    if filas or not palabras(texto):
        return filas
    parecidas = difuso(consulta(""), texto, claves)
    return parecidas[:limite] if limite else parecidas
