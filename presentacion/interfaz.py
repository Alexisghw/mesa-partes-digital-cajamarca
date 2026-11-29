#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CAPA DE PRESENTACIÓN — INTERFAZ DE CONSOLA (RESPALDO INTERACTIVO POR TECLADO)
Mantiene todas las operaciones del menú de consola adaptadas a la arquitectura de 3 capas,
incorporando eliminación de expedientes, exportación JSON y consulta de auditoría.
"""

from datos.modelos import (
    ARCHIVO_DATOS,
    ARCHIVO_EXPORTACION,
    ARCHIVO_EXPORTACION_JSON,
    AREAS_MUNICIPALES,
    ESTADOS_VALIDOS,
    areas,
    asuntos,
    ciudadanos,
    codigos,
    dnis,
    estados,
    fechas,
    folios,
)
from datos.persistencia import (
    cargar_padron,
    exportar_csv,
    exportar_json,
    guardar_padron,
    listar_auditoria,
    registrar_auditoria,
)
from negocio.algoritmos import (
    actualizar_estado_expediente,
    buscar_por_codigo_binaria,
    buscar_por_dni_secuencial,
    eliminar_expediente,
    insertar_expediente,
    mostrar_tabla_expedientes,
    ordenar_expedientes_por_ciudadano,
    ordenar_expedientes_por_codigo,
)
from negocio.analisis import comparar_burbuja_vs_seleccion
from negocio.autenticacion import inicializar_usuarios_por_defecto
from negocio.recursividad import (
    buscar_por_codigo_recursiva,
    comparar_iterativa_vs_recursiva,
    reporte_recursivo,
)
from negocio.validacion import (
    es_numero_ascii,
    normalizar_texto,
    validar_asunto,
    validar_dni_o_ruc,
    validar_folios,
    validar_nombre_ciudadano,
    validar_opcion_area,
)
from pruebas import ejecutar_simulacion_cajamarca


def _opcion_registrar() -> None:
    """Opción 1: pide los datos por teclado, valida campo por campo y registra el expediente."""
    print("\n--- INGRESO DE DATOS DEL EXPEDIENTE ---")
    dni_in = input("Ingrese DNI (8 dígitos) o RUC (11 dígitos): ").strip()
    ok_dni, msg_dni = validar_dni_o_ruc(dni_in)
    if not ok_dni:
        print(f"[ERROR] {msg_dni.removeprefix('Error: ')}")
        return

    nombre_in = input("Ingrese Apellidos y Nombres (o Razón Social): ").strip()
    ok_nom, msg_nom = validar_nombre_ciudadano(nombre_in)
    if not ok_nom:
        print(f"[ERROR] {msg_nom.removeprefix('Error: ')}")
        return

    asunto_in = input("Ingrese Asunto del trámite: ").strip()
    ok_asu, msg_asu = validar_asunto(asunto_in)
    if not ok_asu:
        print(f"[ERROR] {msg_asu.removeprefix('Error: ')}")
        return

    print("\nÁreas de destino municipal disponibles:")
    for i, area in enumerate(AREAS_MUNICIPALES, start=1):
        print(f"  [{i}] {area}")
    area_str = input(f"Seleccione el número de área (1-{len(AREAS_MUNICIPALES)}): ").strip()
    ok_area, area_idx = validar_opcion_area(area_str)
    if not ok_area:
        print("[ERROR] Selección de área inválida.")
        return

    folios_str = input("Ingrese número de folios (1-500): ").strip()
    ok_fol, num_fol = validar_folios(folios_str)
    if not ok_fol:
        print("[ERROR] El número de folios debe ser un entero entre 1 y 500.")
        return

    exito, cod_generado = insertar_expediente(
        dni_in, nombre_in, asunto_in, area_idx, num_fol, usuario="consola"
    )
    if exito:
        print("\n" + "*" * 60)
        print("  ¡TRÁMITE REGISTRADO CON ÉXITO!")
        print(f"  Código Asignado: {cod_generado}")
        print(f"  Administrado:    {normalizar_texto(nombre_in)}")
        print(f"  Destino:         {AREAS_MUNICIPALES[area_idx]}")
        print(f"  Guardado en:     {ARCHIVO_DATOS} (SQLite)")
        print("*" * 60)
    else:
        print(f"[ERROR] No se pudo registrar: {cod_generado.removeprefix('Error: ')}")


def _opcion_buscar_codigo() -> None:
    """Opción 2: búsqueda binaria por código."""
    cod_in = input("\nIngrese código a buscar (ej. EXP-2026-0001): ").strip()
    pos = buscar_por_codigo_binaria(cod_in, usuario="consola")
    pos_recursiva = buscar_por_codigo_recursiva(cod_in)
    print(f"  (Binaria iterativa -> posición {pos} | binaria recursiva -> posición {pos_recursiva})")
    if pos != -1:
        print("\n" + "=" * 60)
        print(f"  EXPEDIENTE ENCONTRADO (Posición {pos}):")
        print(f"  Código:      {codigos[pos]}")
        print(f"  DNI/RUC:     {dnis[pos]}")
        print(f"  Ciudadano:   {ciudadanos[pos]}")
        print(f"  Asunto:      {asuntos[pos]}")
        print(f"  Área:        {areas[pos]}")
        print(f"  Folios:      {folios[pos]}")
        print(f"  Fecha/Hora:  {fechas[pos]}")
        print(f"  Estado:      {estados[pos]}")
        print("=" * 60)
    else:
        print(f"\n[AVISO] No se encontró ningún trámite con el código '{cod_in}'.")


def _opcion_buscar_dni() -> None:
    """Opción 3: búsqueda secuencial por DNI/RUC."""
    dni_in = input("\nIngrese DNI o RUC a consultar: ").strip()
    hallados = buscar_por_dni_secuencial(dni_in, usuario="consola")
    if hallados:
        print(f"\nExpedientes encontrados para el documento {dni_in}:")
        print(mostrar_tabla_expedientes(hallados))
    else:
        print(f"\n[AVISO] No hay expedientes registrados para el DNI/RUC '{dni_in}'.")


def _opcion_actualizar_estado() -> None:
    """Opción 4: cambia el estado de un expediente."""
    cod_in = input("\nIngrese el código del expediente (ej. EXP-2026-0001): ").strip()
    print("Estados disponibles:")
    for i, estado in enumerate(ESTADOS_VALIDOS, start=1):
        print(f"  [{i}] {estado}")
    eleccion = input(f"Seleccione el nuevo estado (1-{len(ESTADOS_VALIDOS)}): ").strip()
    if es_numero_ascii(eleccion) and len(eleccion) == 1 and 1 <= int(eleccion) <= len(ESTADOS_VALIDOS):
        eleccion = ESTADOS_VALIDOS[int(eleccion) - 1]
    exito, mensaje = actualizar_estado_expediente(cod_in, eleccion, usuario="consola")
    print(f"[ESTADO ACTUALIZADO] {mensaje}" if exito else f"[RECHAZADO] {mensaje.removeprefix('Error: ')}")


def _opcion_listar_por_codigo() -> None:
    ordenar_expedientes_por_codigo(ascendente=True)
    print("\nPADRÓN ORDENADO POR CÓDIGO:")
    print(mostrar_tabla_expedientes())


def _opcion_listar_por_ciudadano() -> None:
    ordenar_expedientes_por_ciudadano()
    print("\nPADRÓN ORDENADO ALFABÉTICAMENTE POR CIUDADANO:")
    print(mostrar_tabla_expedientes())


def _opcion_reporte_recursivo() -> None:
    print("\nREPORTE DEL PADRÓN (CÁLCULO RECURSIVO):")
    print(reporte_recursivo())


def _opcion_comparar_algoritmos() -> None:
    comparar_iterativa_vs_recursiva()
    comparar_burbuja_vs_seleccion()


def _opcion_exportar_csv() -> None:
    if exportar_csv(usuario="consola"):
        print(f"\n[EXPORTADO] {len(codigos)} expedientes en '{ARCHIVO_EXPORTACION}' (compatible con Excel).")


def _opcion_eliminar() -> None:
    """Opción 11: elimina un expediente sincronizado en los 8 arreglos y SQLite (con confirmación)."""
    cod_in = input("\nIngrese el código del expediente a eliminar (ej. EXP-2026-0001): ").strip()
    conf = input(f"¿Confirma eliminar el expediente '{normalizar_texto(cod_in)}'? (S/N): ").strip().upper()
    if conf != "S":
        print("[CANCELADO] No se eliminó ningún expediente.")
        return
    exito, mensaje = eliminar_expediente(cod_in, usuario="consola", rol="ADMIN")
    print(f"[ELIMINADO] {mensaje}" if exito else f"[RECHAZADO] {mensaje.removeprefix('Error: ')}")


def _opcion_exportar_json() -> None:
    """Opción 12: exporta el padrón en formato JSON."""
    if exportar_json(usuario="consola"):
        print(f"\n[EXPORTADO] {len(codigos)} expedientes en '{ARCHIVO_EXPORTACION_JSON}'.")


def _opcion_ver_auditoria() -> None:
    """Opción 13: muestra los últimos 15 registros de la tabla auditoria en SQLite."""
    registros = listar_auditoria(limite=15)
    if not registros:
        print("\nNo hay registros de auditoría.")
        return
    print("\nÚLTIMOS REGISTROS DE AUDITORÍA (SQLite):")
    print("-" * 100)
    for r in registros:
        print(f"[{r['fecha_hora']}] [{r['usuario']:<10}] [{r['accion']:<9}] {r['detalle']}")
    print("-" * 100)


OPCIONES_MENU = {
    "1": ("Registrar nuevo expediente por teclado", _opcion_registrar),
    "2": ("Buscar expediente por código (Búsqueda Binaria O(log2 n))", _opcion_buscar_codigo),
    "3": ("Buscar expedientes por DNI/RUC del ciudadano", _opcion_buscar_dni),
    "4": ("Actualizar el estado de un expediente", _opcion_actualizar_estado),
    "5": ("Listar expedientes ordenados por código", _opcion_listar_por_codigo),
    "6": ("Listar expedientes ordenados alfabéticamente por ciudadano", _opcion_listar_por_ciudadano),
    "7": ("Reporte de folios y estados (funciones recursivas)", _opcion_reporte_recursivo),
    "8": ("Comparar algoritmos (iterativo vs. recursivo, Burbuja vs. Selección)", _opcion_comparar_algoritmos),
    "9": ("Ejecutar simulación automática con datos de Cajamarca", ejecutar_simulacion_cajamarca),
    "10": ("Exportar el padrón a CSV para Excel", _opcion_exportar_csv),
    "11": ("Eliminar un expediente (sincronizado en 8 arreglos y SQLite)", _opcion_eliminar),
    "12": ("Exportar el padrón a JSON", _opcion_exportar_json),
    "13": ("Ver últimos registros de auditoría (SQLite)", _opcion_ver_auditoria),
}
OPCION_SALIR = "0"


def menu_interactivo() -> None:
    """Menú interactivo por consola (respaldo de la interfaz web)."""
    inicializar_usuarios_por_defecto()
    cargar_padron()
    while True:
        print("\n" + "=" * 70)
        print("  MESA DE PARTES DIGITAL — MUNICIPALIDAD DE LOS BAÑOS DEL INCA (CAJAMARCA)")
        print("=" * 70)
        for numero, (texto, _) in OPCIONES_MENU.items():
            print(f"  [{numero}] {texto}")
        print(f"  [{OPCION_SALIR}] Salir del sistema")
        print("-" * 70)

        opcion = input("Seleccione una opción: ").strip()
        if opcion == OPCION_SALIR:
            guardar_padron(usuario="consola")
            print("\n¡Gracias! Datos persistidos en disco. Cerrando sistema...")
            break
        if opcion in OPCIONES_MENU:
            try:
                OPCIONES_MENU[opcion][1]()
            except Exception as error:
                registrar_auditoria("ERROR", f"Opción {opcion}: {type(error).__name__}: {error}", usuario="consola")
                print("[ERROR] La operación se canceló por un dato inesperado. Los datos guardados no cambiaron.")
        else:
            print("[ERROR] Opción no válida. Elija una de las opciones del menú.")
