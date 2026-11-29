#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CAPA DE NEGOCIO — RECURSIVIDAD (DIVIDE Y VENCERÁS)
Toda función recursiva define caso base, caso recursivo y condición de parada.
Expone tanto funciones de datos (para la API web) como reportes de texto (para consola).
"""

import math
from typing import Dict, List, Optional

from datos.modelos import ESTADOS_VALIDOS, codigos, estados, folios
from negocio.algoritmos import busqueda_binaria_iterativa, ordenar_expedientes_por_codigo
from negocio.validacion import normalizar_texto


def busqueda_binaria_recursiva(
    lista: List[str],
    objetivo: str,
    izquierda: int,
    derecha: int,
    contador: Optional[List[int]] = None,
) -> int:
    """
    Búsqueda binaria recursiva sobre una lista ordenada ascendentemente.
    Caso base 1: izquierda > derecha -> no encontrado (-1).
    Caso base 2: lista[medio] == objetivo -> retorna medio.
    Caso recursivo: busca solo en la mitad correspondiente.
    """
    if izquierda > derecha:
        return -1
    medio = (izquierda + derecha) // 2
    if contador is not None:
        contador[0] += 1
    if lista[medio] == objetivo:
        return medio
    if lista[medio] < objetivo:
        return busqueda_binaria_recursiva(lista, objetivo, medio + 1, derecha, contador)
    return busqueda_binaria_recursiva(lista, objetivo, izquierda, medio - 1, contador)


def buscar_por_codigo_recursiva(codigo_buscado: str) -> int:
    """Ordena el padrón en memoria por código y aplica búsqueda binaria recursiva."""
    ordenar_expedientes_por_codigo(ascendente=True, guardar=False)
    return busqueda_binaria_recursiva(codigos, normalizar_texto(codigo_buscado), 0, len(codigos) - 1)


def sumar_folios_recursivo(lista: List[int], izquierda: int, derecha: int) -> int:
    """
    Suma los folios del tramo [izquierda, derecha] con divide y vencerás.
    Profundidad O(log2 n), evitando RecursionError incluso con miles de registros.
    """
    if izquierda > derecha:
        return 0
    if izquierda == derecha:
        return lista[izquierda]
    medio = (izquierda + derecha) // 2
    return (
        sumar_folios_recursivo(lista, izquierda, medio)
        + sumar_folios_recursivo(lista, medio + 1, derecha)
    )


def contar_por_estado_recursivo(lista: List[str], estado: str, izquierda: int, derecha: int) -> int:
    """Cuenta recursivamente cuántos expedientes del tramo tienen el estado indicado."""
    if izquierda > derecha:
        return 0
    if izquierda == derecha:
        return 1 if lista[izquierda] == estado else 0
    medio = (izquierda + derecha) // 2
    return (
        contar_por_estado_recursivo(lista, estado, izquierda, medio)
        + contar_por_estado_recursivo(lista, estado, medio + 1, derecha)
    )


def obtener_reporte_recursivo_dict() -> Dict[str, object]:
    """Calcula el reporte recursivo como diccionario estructurado (usado por consola y API web)."""
    n = len(codigos)
    total_folios = sumar_folios_recursivo(folios, 0, n - 1) if n > 0 else 0
    por_estado = {
        estado: contar_por_estado_recursivo(estados, estado, 0, n - 1) if n > 0 else 0
        for estado in ESTADOS_VALIDOS
    }
    return {
        "total_expedientes": n,
        "total_folios": total_folios,
        "por_estado": por_estado,
    }


def reporte_recursivo() -> str:
    """Resumen en texto del padrón calculado con las funciones recursivas."""
    datos_rep = obtener_reporte_recursivo_dict()
    n = int(datos_rep["total_expedientes"])
    if n == 0:
        return "No existen expedientes registrados en el sistema."
    lineas = [
        "-" * 50,
        f"{'Expedientes registrados':<35}{n:>10}",
        f"{'Folios recibidos (suma recursiva)':<35}{int(datos_rep['total_folios']):>10}",
        "-" * 50,
    ]
    por_estado: Dict[str, int] = datos_rep["por_estado"]  # type: ignore[assignment]
    for estado in ESTADOS_VALIDOS:
        lineas.append(f"  {estado:<33}{por_estado[estado]:>10}")
    lineas.append("-" * 50)
    return "\n".join(lineas)


def obtener_comparacion_iterativa_vs_recursiva() -> Dict[str, object]:
    """Compara búsqueda binaria iterativa y recursiva sobre todo el padrón más 2 códigos ausentes."""
    ordenar_expedientes_por_codigo(ascendente=True, guardar=False)
    lista = list(codigos)
    n = len(lista)
    maximo = math.ceil(math.log2(n + 1)) if n > 0 else 0
    consultas = lista + ["EXP-0000-0000", "EXP-9999-9999"]

    filas = []
    todos_iguales = True
    for objetivo in consultas:
        c_it, c_rec = [0], [0]
        pos_it = busqueda_binaria_iterativa(lista, objetivo, c_it)
        pos_rec = busqueda_binaria_recursiva(lista, objetivo, 0, n - 1, c_rec)
        iguales = pos_it == pos_rec and c_it[0] == c_rec[0] and c_it[0] <= maximo
        todos_iguales = todos_iguales and iguales
        filas.append({
            "codigo": objetivo,
            "pos_iterativa": pos_it,
            "pos_recursiva": pos_rec,
            "rev_iterativa": c_it[0],
            "rev_recursiva": c_rec[0],
            "equivalente": iguales,
        })

    return {
        "n": n,
        "maximo_teorico": maximo,
        "todos_iguales": todos_iguales,
        "filas": filas,
    }


def comparar_iterativa_vs_recursiva() -> bool:
    """Imprime la tabla de equivalencia iterativa vs. recursiva y retorna True si coinciden."""
    res = obtener_comparacion_iterativa_vs_recursiva()
    print(
        f"\nTABLA DE EQUIVALENCIA — n = {res['n']} expedientes, "
        f"máximo teórico ⌈log2(n+1)⌉ = {res['maximo_teorico']} revisiones"
    )
    print("-" * 78)
    print(
        f"{'CÓDIGO BUSCADO':<16}| {'POS. ITER.':>10} | {'POS. REC.':>9} | "
        f"{'REVIS. ITER.':>12} | {'REVIS. REC.':>11} | OK"
    )
    print("-" * 78)
    for f in res["filas"]:
        print(
            f"{f['codigo']:<16}| {f['pos_iterativa']:>10} | {f['pos_recursiva']:>9} | "
            f"{f['rev_iterativa']:>12} | {f['rev_recursiva']:>11} | {'Sí' if f['equivalente'] else 'NO'}"
        )
    print("-" * 78)
    print(
        "Resultado: ambas versiones son equivalentes."
        if res["todos_iguales"]
        else "Resultado: se encontraron diferencias entre las versiones."
    )
    return bool(res["todos_iguales"])
