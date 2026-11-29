#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PUNTO DE ENTRADA — MESA DE PARTES DIGITAL (MUNICIPALIDAD DE LOS BAÑOS DEL INCA, CAJAMARCA)
Arquitectura en 3 Capas: datos/ · negocio/ · presentacion/

Modos de ejecución:
    python main.py             -> inicia la interfaz web (http://127.0.0.1:8000)
    python main.py --consola   -> abre el menú interactivo por teclado (respaldo)
    python main.py --auto      -> ejecuta la simulación automática de pruebas
    python -m unittest discover -s tests -v -> ejecuta pruebas CP-01 a CP-32
"""

import sys

from presentacion.interfaz import menu_interactivo
from presentacion.servidor import iniciar_servidor
from pruebas import ejecutar_simulacion_cajamarca


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg in ("--auto", "--simulacion"):
        ejecutar_simulacion_cajamarca()
    elif arg == "--consola":
        try:
            menu_interactivo()
        except (EOFError, KeyboardInterrupt):
            print("\n\nPrograma interrumpido. Los expedientes registrados ya están guardados en la base de datos.")
    else:
        iniciar_servidor()
