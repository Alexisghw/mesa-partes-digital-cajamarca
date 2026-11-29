#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CAPA DE NEGOCIO — VALIDACIÓN Y MANIPULACIÓN DE CADENAS DE CARACTERES
Centraliza todas las reglas de negocio y límites de longitud para impedir datos
inválidos o excesivos tanto desde consola como desde la API web.
"""

import unicodedata
from datetime import datetime
from typing import List, Optional, Tuple

from datos.modelos import AREAS_MUNICIPALES, ESTADOS_VALIDOS

FOLIOS_MINIMO = 1
FOLIOS_MAXIMO = 500
LARGO_MAXIMO_NOMBRE = 120    # Mismos límites que las restricciones CHECK de SQLite
LARGO_MAXIMO_ASUNTO = 250
LARGO_MINIMO_USUARIO = 3
LARGO_MAXIMO_USUARIO = 40
LARGO_MINIMO_PASSWORD = 4
LARGO_MAXIMO_PASSWORD = 64
DIGITOS = "0123456789"


def es_numero_ascii(texto: str) -> bool:
    """
    True solo si el texto tiene únicamente dígitos ASCII del 0 al 9.
    Evita aceptar dígitos Unicode como '²', '７' o '٣' que provocan ValueError en int().
    """
    return len(texto) > 0 and all(c in DIGITOS for c in texto)


def normalizar_texto(texto: str) -> str:
    """Quita caracteres de control o invisibles, colapsa espacios y convierte a mayúsculas."""
    visible = "".join(c if c.isprintable() else " " for c in str(texto))
    palabras = visible.strip().upper().split()
    return " ".join(palabras)


def clave_orden_alfabetico(texto: str) -> str:
    """
    Clave de ordenamiento A-Z en español: elimina tildes (Á->A, É->E, Ü->U) y ubica la Ñ
    después de la N y antes de la O reemplazándola por 'N{' ('{' > 'Z' en ASCII).
    """
    texto = unicodedata.normalize("NFC", normalizar_texto(texto)).replace("Ñ", "N{")
    descompuesto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


def validar_dni_o_ruc(documento: str) -> Tuple[bool, str]:
    """Valida que el documento sea un DNI (8 dígitos) o RUC (11 dígitos iniciando en 10 o 20)."""
    doc_limpio = str(documento).strip()
    if not es_numero_ascii(doc_limpio):
        return False, "Error: El documento debe contener únicamente dígitos numéricos (0-9)."
    if len(doc_limpio) == 8:
        return True, doc_limpio
    if len(doc_limpio) == 11 and (doc_limpio.startswith("10") or doc_limpio.startswith("20")):
        return True, doc_limpio
    return False, "Error: Ingrese un DNI válido (8 dígitos) o RUC válido (11 dígitos iniciando en 10 o 20)."


def validar_nombre_ciudadano(nombre: str) -> Tuple[bool, str]:
    """Valida longitud (5 a 120 caracteres) y presencia de letras en el nombre o razón social."""
    nombre_norm = normalizar_texto(nombre)
    if len(nombre_norm) < 5:
        return False, "Error: El nombre del ciudadano debe tener al menos 5 caracteres."
    if len(nombre_norm) > LARGO_MAXIMO_NOMBRE:
        return False, f"Error: El nombre del ciudadano no puede pasar de {LARGO_MAXIMO_NOMBRE} caracteres."
    if not any(c.isalpha() for c in nombre_norm):
        return False, "Error: El nombre del ciudadano debe contener letras."
    sin_espacios = nombre_norm.replace(" ", "").replace(",", "").replace(".", "")
    if sin_espacios.isdigit():
        return False, "Error: El nombre del ciudadano no puede estar compuesto solo por números."
    return True, nombre_norm


def validar_asunto(asunto: str) -> Tuple[bool, str]:
    """Valida longitud (8 a 250 caracteres) y reemplaza el delimitador CSV (;) por coma."""
    asunto_norm = normalizar_texto(asunto).replace(";", ",")
    if len(asunto_norm) < 8:
        return False, "Error: El asunto debe detallar el trámite (mínimo 8 caracteres)."
    if len(asunto_norm) > LARGO_MAXIMO_ASUNTO:
        return False, f"Error: El asunto no puede pasar de {LARGO_MAXIMO_ASUNTO} caracteres."
    return True, asunto_norm


def validar_folios(valor_texto: str) -> Tuple[bool, int]:
    """Valida que el número de folios sea un entero ASCII entre 1 y 500."""
    limpio = str(valor_texto).strip()
    if not es_numero_ascii(limpio) or len(limpio) > 4:
        return False, 0
    num = int(limpio)
    if FOLIOS_MINIMO <= num <= FOLIOS_MAXIMO:
        return True, num
    return False, 0


def validar_opcion_area(opcion_texto: str) -> Tuple[bool, int]:
    """Convierte la opción elegida por el usuario (1 a 6) en el índice interno (0 a 5)."""
    limpio = str(opcion_texto).strip()
    if not es_numero_ascii(limpio) or len(limpio) > 2:
        return False, -1
    opcion = int(limpio)
    if 1 <= opcion <= len(AREAS_MUNICIPALES):
        return True, opcion - 1
    return False, -1


def validar_indice_area(indice: int) -> bool:
    """Comprueba que un índice interno (0 a 5) exista en AREAS_MUNICIPALES."""
    return isinstance(indice, int) and not isinstance(indice, bool) and 0 <= indice < len(AREAS_MUNICIPALES)


def validar_estado(estado_texto: str) -> Tuple[bool, str]:
    """Valida el estado aceptando minúsculas o ausencia de tilde y devuelve el nombre oficial."""
    buscado = clave_orden_alfabetico(estado_texto)
    for estado in ESTADOS_VALIDOS:
        if clave_orden_alfabetico(estado) == buscado:
            return True, estado
    return False, "Error: Estado no válido. Use: " + ", ".join(ESTADOS_VALIDOS) + "."


def validar_codigo_expediente(codigo: str) -> bool:
    """Comprueba el formato EXP-AAAA-XXXX con dígitos ASCII."""
    partes = str(codigo).strip().split("-")
    return (
        len(partes) == 3
        and partes[0] == "EXP"
        and len(partes[1]) == 4
        and len(partes[2]) == 4
        and es_numero_ascii(partes[1] + partes[2])
    )


def validar_credenciales(username: str, password: str) -> Tuple[bool, str]:
    """Valida límites básicos de usuario y contraseña antes de autenticar."""
    user_limpio = str(username).strip()
    pwd_texto = str(password)
    if not (LARGO_MINIMO_USUARIO <= len(user_limpio) <= LARGO_MAXIMO_USUARIO):
        return False, f"Error: El usuario debe tener entre {LARGO_MINIMO_USUARIO} y {LARGO_MAXIMO_USUARIO} caracteres."
    if not all(c.isalnum() or c in "._-" for c in user_limpio):
        return False, "Error: El usuario solo puede contener letras, números, punto, guion o guion bajo."
    if not (LARGO_MINIMO_PASSWORD <= len(pwd_texto) <= LARGO_MAXIMO_PASSWORD):
        return False, f"Error: La contraseña debe tener entre {LARGO_MINIMO_PASSWORD} y {LARGO_MAXIMO_PASSWORD} caracteres."
    return True, user_limpio.lower()


def neutralizar_formula_csv(texto: str) -> str:
    """
    Protección contra inyección CSV (guía OWASP): si un campo empieza con = + - @
    (o tabulación / salto / variantes de ancho completo), antepone un apóstrofo.
    """
    if texto and texto[0] in "=+-@\t\r\n＝＋－＠":
        return "'" + texto
    return texto


def generar_codigo_expediente(lista_codigos: List[str], anio: Optional[int] = None) -> str:
    """Genera un código correlativo único con formato EXP-AAAA-XXXX."""
    if anio is None:
        anio = datetime.now().year
    if len(lista_codigos) == 0:
        return f"EXP-{anio}-0001"
    max_correlativo = 0
    for cod in lista_codigos:
        partes = cod.split("-")
        if len(partes) == 3 and es_numero_ascii(partes[2]):
            corr = int(partes[2])
            if corr > max_correlativo:
                max_correlativo = corr
    return f"EXP-{anio}-{max_correlativo + 1:04d}"
