"""Paginación de listados: divide una lista en páginas y calcula los datos para los controles."""
POR_PAGINA = 15


def paginar(filas, pagina, por_pagina=POR_PAGINA):
    """Devuelve (filas de la página, info). La página se ajusta al rango válido."""
    total = len(filas)
    paginas = max(1, -(-total // por_pagina))
    try:
        pagina = int(pagina)
    except (TypeError, ValueError):
        pagina = 1
    pagina = min(max(pagina, 1), paginas)
    ini = (pagina - 1) * por_pagina
    visibles = list(filas[ini:ini + por_pagina])
    # números a mostrar: primera, última y 2 a cada lado de la actual
    nums = sorted({1, paginas} | {p for p in range(pagina - 2, pagina + 3) if 1 <= p <= paginas})
    lista, previo = [], 0
    for n in nums:
        if n - previo > 1:
            lista.append(None)  # puntos suspensivos
        lista.append(n)
        previo = n
    return visibles, {"pagina": pagina, "paginas": paginas, "total": total, "por_pagina": por_pagina,
                      "desde": ini + 1 if total else 0, "hasta": ini + len(visibles), "numeros": lista}
