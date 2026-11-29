#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CAPA DE NEGOCIO — OPERACIONES ALGORÍTMICAS (CRUD, ORDENAMIENTO Y BÚSQUEDA)
Mantiene los algoritmos fundamentales sobre los 8 arreglos paralelos sincronizados:
  - Inserción validada + SQLite (auditoría: INSERTAR)
  - Actualización de estado + SQLite (auditoría: MODIFICAR)
  - Eliminación sincronizada en los 8 arreglos y SQLite, solo rol ADMIN (auditoría: ELIMINAR)
  - Ordenamiento Burbuja Mejorado y Selección (con contador opcional para el módulo de análisis)
  - Búsqueda Binaria O(log2 n) por código y Secuencial O(n) por DNI/RUC (auditoría: BUSCAR)
"""

from datetime import datetime
from typing import Dict, List, Optional, Tuple

from datos.modelos import (
    AREAS_MUNICIPALES,
    ARREGLOS,
    areas,
    asuntos,
    ciudadanos,
    codigos,
    dnis,
    estados,
    fechas,
    folios,
    obtener_expediente_dict,
)
from datos.persistencia import (
    actualizar_estado_en_bd,
    eliminar_en_bd,
    guardar_padron,
    insertar_en_bd,
    registrar_auditoria,
)
from negocio.validacion import (
    clave_orden_alfabetico,
    generar_codigo_expediente,
    normalizar_texto,
    validar_asunto,
    validar_dni_o_ruc,
    validar_estado,
    validar_folios,
    validar_indice_area,
    validar_nombre_ciudadano,
)


def insertar_expediente(
    dni_doc: str,
    nombre_ciud: str,
    asunto_tramite: str,
    indice_area: int,
    num_folios: int,
    fecha_manual: str = "",
    usuario: str = "SISTEMA",
) -> Tuple[bool, str]:
    """
    Valida las entradas, genera el código único, inserta en los 8 arreglos paralelos
    y guarda inmediatamente en SQLite. Si SQLite lo rechaza, revierte los arreglos.
    """
    ok_dni, res_dni = validar_dni_o_ruc(dni_doc)
    if not ok_dni:
        return False, res_dni

    ok_nom, res_nom = validar_nombre_ciudadano(nombre_ciud)
    if not ok_nom:
        return False, res_nom

    ok_asu, res_asu = validar_asunto(asunto_tramite)
    if not ok_asu:
        return False, res_asu

    if not validar_indice_area(indice_area):
        return False, "Error: El área municipal seleccionada no es válida (opciones 1 a 6)."

    ok_fol, num_folios_val = validar_folios(str(num_folios))
    if not ok_fol:
        return False, "Error: El número de folios debe estar entre 1 y 500."

    nuevo_codigo = generar_codigo_expediente(codigos)
    marca_fecha = fecha_manual if fecha_manual else datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Inserción sincronizada en los 8 arreglos paralelos
    codigos.append(nuevo_codigo)
    dnis.append(res_dni)
    ciudadanos.append(res_nom)
    asuntos.append(res_asu)
    areas.append(AREAS_MUNICIPALES[indice_area])
    folios.append(num_folios_val)
    fechas.append(marca_fecha)
    estados.append("REGISTRADO")

    ok_bd, msg_bd = insertar_en_bd(len(codigos) - 1)
    if not ok_bd:
        for lista in ARREGLOS:
            lista.pop()
        return False, msg_bd

    registrar_auditoria(
        "INSERTAR",
        f"Nuevo expediente {nuevo_codigo} - DNI/RUC: {res_dni} - Ciudadano: {res_nom}",
        usuario=usuario,
    )
    return True, nuevo_codigo


def intercambiar_indices(i: int, j: int) -> None:
    """Intercambia los elementos de las posiciones i y j en todos los 8 arreglos paralelos."""
    codigos[i], codigos[j] = codigos[j], codigos[i]
    dnis[i], dnis[j] = dnis[j], dnis[i]
    ciudadanos[i], ciudadanos[j] = ciudadanos[j], ciudadanos[i]
    asuntos[i], asuntos[j] = asuntos[j], asuntos[i]
    areas[i], areas[j] = areas[j], areas[i]
    folios[i], folios[j] = folios[j], folios[i]
    fechas[i], fechas[j] = fechas[j], fechas[i]
    estados[i], estados[j] = estados[j], estados[i]


def ordenar_expedientes_por_codigo(
    ascendente: bool = True,
    guardar: bool = True,
    contador: Optional[Dict[str, int]] = None,
) -> None:
    """
    Ordenamiento Burbuja Mejorado (con bandera de corte temprano) sobre el arreglo de códigos,
    sincronizado con los 8 arreglos paralelos. Complejidad: O(n^2) peor caso, O(n) ya ordenado.
    """
    n = len(codigos)
    for i in range(n - 1):
        hubo_intercambio = False
        for j in range(0, n - i - 1):
            condicion = (codigos[j] > codigos[j + 1]) if ascendente else (codigos[j] < codigos[j + 1])
            if contador is not None:
                contador["comparaciones"] += 1
            if condicion:
                intercambiar_indices(j, j + 1)
                hubo_intercambio = True
                if contador is not None:
                    contador["intercambios"] += 1
        if not hubo_intercambio:
            break
    if guardar:
        guardar_padron()


def ordenar_expedientes_por_ciudadano(guardar: bool = True) -> None:
    """
    Ordena alfabéticamente (A-Z en español, respetando tildes y Ñ) los expedientes
    por nombre del ciudadano usando Burbuja Mejorado sobre los 8 arreglos paralelos.
    """
    n = len(ciudadanos)
    for i in range(n - 1):
        hubo_intercambio = False
        for j in range(0, n - i - 1):
            if clave_orden_alfabetico(ciudadanos[j]) > clave_orden_alfabetico(ciudadanos[j + 1]):
                intercambiar_indices(j, j + 1)
                hubo_intercambio = True
        if not hubo_intercambio:
            break
    if guardar:
        guardar_padron()


def ordenar_expedientes_por_codigo_seleccion(
    guardar: bool = True,
    contador: Optional[Dict[str, int]] = None,
) -> None:
    """
    Ordenamiento por Selección (ascendente por código) sobre los 8 arreglos paralelos.
    Comparaciones: siempre n(n-1)/2. Intercambios: a lo más n-1.
    """
    n = len(codigos)
    for i in range(n - 1):
        pos_menor = i
        for j in range(i + 1, n):
            if contador is not None:
                contador["comparaciones"] += 1
            if codigos[j] < codigos[pos_menor]:
                pos_menor = j
        if pos_menor != i:
            intercambiar_indices(i, pos_menor)
            if contador is not None:
                contador["intercambios"] += 1
    if guardar:
        guardar_padron()


def busqueda_binaria_iterativa(
    lista: List[str],
    objetivo: str,
    contador: Optional[List[int]] = None,
) -> int:
    """Búsqueda Binaria iterativa O(log2 n) sobre una lista ordenada ascendentemente."""
    izquierda, derecha = 0, len(lista) - 1
    while izquierda <= derecha:
        medio = (izquierda + derecha) // 2
        if contador is not None:
            contador[0] += 1
        if lista[medio] == objetivo:
            return medio
        if lista[medio] < objetivo:
            izquierda = medio + 1
        else:
            derecha = medio - 1
    return -1


def buscar_por_codigo_binaria(codigo_buscado: str, usuario: Optional[str] = None) -> int:
    """
    Busca un expediente por código mediante Búsqueda Binaria O(log2 n).
    Si se indica `usuario`, registra la consulta en auditoría con acción BUSCAR.
    """
    ordenar_expedientes_por_codigo(ascendente=True, guardar=False)
    codigo_norm = normalizar_texto(codigo_buscado)
    pos = busqueda_binaria_iterativa(codigos, codigo_norm)
    if usuario is not None:
        resultado = f"ENCONTRADO en posición {pos}" if pos != -1 else "NO ENCONTRADO"
        registrar_auditoria(
            "BUSCAR",
            f"Búsqueda binaria por código '{codigo_norm}': {resultado}.",
            usuario=usuario,
        )
    return pos


def buscar_por_dni_secuencial(dni_buscado: str, usuario: Optional[str] = None) -> List[int]:
    """
    Búsqueda Lineal/Secuencial O(n) para hallar todos los expedientes de un DNI o RUC.
    Si se indica `usuario`, registra la consulta en auditoría con acción BUSCAR.
    """
    objetivo = str(dni_buscado).strip()
    indices_encontrados: List[int] = []
    for i in range(len(dnis)):
        if dnis[i] == objetivo:
            indices_encontrados.append(i)
    if usuario is not None:
        registrar_auditoria(
            "BUSCAR",
            f"Búsqueda secuencial por DNI/RUC '{objetivo}': {len(indices_encontrados)} coincidencia(s).",
            usuario=usuario,
        )
    return indices_encontrados


def actualizar_estado_expediente(
    codigo_buscado: str,
    estado_nuevo: str,
    usuario: str = "SISTEMA",
) -> Tuple[bool, str]:
    """
    Cambia el estado de un expediente (ATENDIDO es estado final).
    Actualiza el arreglo en memoria, persiste en SQLite y registra MODIFICAR en auditoría.
    """
    ok_est, estado_oficial = validar_estado(estado_nuevo)
    if not ok_est:
        return False, estado_oficial
    pos = buscar_por_codigo_binaria(codigo_buscado)
    if pos == -1:
        return False, f"Error: No existe el expediente '{normalizar_texto(codigo_buscado)}'."
    estado_anterior = estados[pos]
    if estado_anterior == "ATENDIDO":
        return False, f"Error: {codigos[pos]} ya fue ATENDIDO; su estado no puede cambiar."
    if estado_anterior == estado_oficial:
        return False, f"Error: {codigos[pos]} ya se encuentra en estado {estado_oficial}."

    estados[pos] = estado_oficial
    ok_bd, msg_bd = actualizar_estado_en_bd(codigos[pos], estado_oficial)
    if not ok_bd:
        estados[pos] = estado_anterior
        return False, msg_bd

    registrar_auditoria(
        "MODIFICAR",
        f"{codigos[pos]}: {estado_anterior} -> {estado_oficial}",
        usuario=usuario,
    )
    return True, f"{codigos[pos]}: {estado_anterior} -> {estado_oficial}"


def eliminar_expediente(
    codigo_buscado: str,
    usuario: str = "SISTEMA",
    rol: str = "ADMIN",
) -> Tuple[bool, str]:
    """
    Elimina un expediente de forma sincronizada en los 8 arreglos paralelos y en SQLite.
    Solo permite la operación si `rol == 'ADMIN'`. Registra ELIMINAR en auditoría.
    """
    if str(rol).strip().upper() != "ADMIN":
        return False, "Error: Solo un usuario con rol ADMIN puede eliminar expedientes."

    pos = buscar_por_codigo_binaria(codigo_buscado)
    if pos == -1:
        return False, f"Error: No existe el expediente '{normalizar_texto(codigo_buscado)}'."

    codigo_real = codigos[pos]
    dni_real = dnis[pos]
    ciudadano_real = ciudadanos[pos]

    ok_bd, msg_bd = eliminar_en_bd(codigo_real)
    if not ok_bd:
        return False, msg_bd

    # Eliminación sincronizada del mismo índice `pos` en los 8 arreglos paralelos
    for lista in ARREGLOS:
        lista.pop(pos)

    registrar_auditoria(
        "ELIMINAR",
        f"Expediente {codigo_real} eliminado (DNI/RUC: {dni_real}, Ciudadano: {ciudadano_real}).",
        usuario=usuario,
    )
    return True, f"Expediente {codigo_real} eliminado correctamente."


def listar_expedientes_dicts(indices: Optional[List[int]] = None) -> List[Dict[str, object]]:
    """Devuelve los expedientes indicados (o todo el padrón) como lista de diccionarios."""
    if indices is None:
        indices = list(range(len(codigos)))
    return [obtener_expediente_dict(i) for i in indices]


def mostrar_tabla_expedientes(indices: Optional[List[int]] = None) -> str:
    """Genera una representación tabular formateada de los expedientes para consola."""
    if len(codigos) == 0:
        return "No existen expedientes registrados en el sistema."

    if indices is None:
        indices = list(range(len(codigos)))

    lineas = []
    separador = "-" * 116
    lineas.append(separador)
    lineas.append(
        f"{'CÓDIGO':<14} | {'DNI/RUC':<11} | {'CIUDADANO / ADMINISTRADO':<28} | "
        f"{'ASUNTO DEL TRÁMITE':<30} | {'FOLIOS':<6} | {'ESTADO':<13}"
    )
    lineas.append(separador)
    for idx in indices:
        ciud_corto = ciudadanos[idx][:27]
        asunto_corto = asuntos[idx][:29]
        lineas.append(
            f"{codigos[idx]:<14} | {dnis[idx]:<11} | {ciud_corto:<28} | "
            f"{asunto_corto:<30} | {folios[idx]:>6} | {estados[idx]:<13}"
        )
    lineas.append(separador)
    lineas.append(f"Total de registros listados: {len(indices)}")
    return "\n".join(lineas)
