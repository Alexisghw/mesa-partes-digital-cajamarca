#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CAPA DE DATOS — MODELOS Y ARREGLOS PARALELOS (ESTRUCTURAS LINEALES DE DATOS)
Los ocho arreglos paralelos siguen siendo la estructura de trabajo en memoria
para ordenar y buscar; SQLite (persistencia.py) los guarda de forma permanente.
Los arreglos se comparten entre módulos: siempre se modifican en el lugar
(append, pop, clear, intercambio por índice) y nunca se reasignan.
"""

from typing import Dict, List

ARCHIVO_DATOS = "mesa_partes.db"                    # Base de datos SQLite principal (3 tablas)
ARCHIVO_CSV_ORIGEN = "expedientes_cajamarca.csv"    # Padrón inicial que se migra la primera vez
ARCHIVO_EXPORTACION = "expedientes_exportados.csv"  # Exportación CSV compatible con Excel
ARCHIVO_EXPORTACION_JSON = "expedientes_exportados.json"
ARCHIVO_AUDITORIA = "auditoria_mesa_partes.log"     # Bitácora de respaldo en texto plano
ARCHIVO_PRUEBAS = "mesa_partes_prueba.db"           # Base aparte para la simulación automática

AREAS_MUNICIPALES = [
    "Subgerencia de Desarrollo Urbano y Rural",
    "Subgerencia de Administración Tributaria (SAT)",
    "Subgerencia de Licencias y Comercialización",
    "Oficina de Registro Civil",
    "Subgerencia de Medio Ambiente y Servicios Públicos",
    "Gerencia Municipal",
]

ESTADOS_VALIDOS = ["REGISTRADO", "EN EVALUACIÓN", "OBSERVADO", "ATENDIDO"]
ROLES_VALIDOS = ["ADMIN", "OPERADOR"]
ACCIONES_AUDITORIA = [
    "INSERTAR",
    "MODIFICAR",
    "ELIMINAR",
    "BUSCAR",
    "LOGIN",
    "LOGOUT",
    "SISTEMA",
    "ERROR",
]

# 8 Arreglos paralelos (listas unidimensionales sincronizadas por el mismo índice i)
codigos: List[str] = []       # Ej: "EXP-2026-0001"
dnis: List[str] = []          # Ej: "71458923"
ciudadanos: List[str] = []    # Ej: "CHILÓN CHUQUIMANGO, JORGE LUIS"
asuntos: List[str] = []       # Ej: "SOLICITUD DE LICENCIA DE EDIFICACIÓN EN C.P. OTUZCO"
areas: List[str] = []         # Ej: "Subgerencia de Desarrollo Urbano y Rural"
folios: List[int] = []        # Ej: 18
fechas: List[str] = []        # Ej: "2026-10-14 08:35:10"
estados: List[str] = []       # Ej: "REGISTRADO"

# Agrupación de los 8 arreglos para respaldarlos, vaciarlos o eliminar un índice en bloque
ARREGLOS = [codigos, dnis, ciudadanos, asuntos, areas, folios, fechas, estados]


def obtener_expediente_dict(indice: int) -> Dict[str, object]:
    """Convierte el expediente de la posición `indice` en un diccionario serializable a JSON."""
    return {
        "codigo": codigos[indice],
        "dni_ruc": dnis[indice],
        "ciudadano": ciudadanos[indice],
        "asunto": asuntos[indice],
        "area": areas[indice],
        "folios": folios[indice],
        "fecha_hora": fechas[indice],
        "estado": estados[indice],
    }
