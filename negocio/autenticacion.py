#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CAPA DE NEGOCIO — AUTENTICACIÓN Y CONTROL DE SESIONES EN MEMORIA
Usa únicamente la librería estándar de Python:
  - hashlib.pbkdf2_hmac('sha256', ...) para hashear contraseñas con salt aleatorio.
  - hmac.compare_digest para comparar hashes sin filtrar tiempos.
  - secrets.token_urlsafe para generar tokens de sesión aleatorios en memoria.

Usuarios creados automáticamente al iniciar el sistema:
  - admin    / admin123    (rol ADMIN: acceso total, puede eliminar expedientes)
  - operador / operador123 (rol OPERADOR: registra, busca y actualiza, no elimina)
"""

import hashlib
import hmac
import secrets
import time
from typing import Dict, Optional, Tuple

from datos.persistencia import (
    contar_usuarios,
    crear_usuario_en_bd,
    obtener_usuario_por_username,
    registrar_auditoria,
)
from negocio.validacion import validar_credenciales

ITERACIONES_HASH = 100_000
DURACION_SESION_SEGUNDOS = 8 * 3600   # 8 horas

USUARIOS_POR_DEFECTO = [
    ("admin", "admin123", "Administrador de Mesa de Partes", "ADMIN"),
    ("operador", "operador123", "Operador de Mesa de Partes", "OPERADOR"),
]

# Almacén de sesiones activas en memoria: token -> {username, nombre_completo, rol, expira_en}
_SESIONES: Dict[str, Dict[str, object]] = {}


def hashear_password(password: str, salt: Optional[str] = None) -> Tuple[str, str]:
    """Deriva el hash PBKDF2-HMAC-SHA256 de una contraseña con un salt hexadecimal."""
    if salt is None:
        salt = secrets.token_hex(16)
    clave = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        ITERACIONES_HASH,
    )
    return clave.hex(), salt


def verificar_password(password: str, password_hash: str, salt: str) -> bool:
    """Compara de forma segura la contraseña ingresada contra el hash almacenado."""
    hash_calculado, _ = hashear_password(password, salt)
    return hmac.compare_digest(hash_calculado, password_hash)


def inicializar_usuarios_por_defecto() -> int:
    """
    Crea automáticamente las cuentas `admin` (ADMIN) y `operador` (OPERADOR)
    si todavía no existen en la tabla `usuarios` de SQLite.
    Retorna cuántos usuarios nuevos fueron creados.
    """
    creados = 0
    for username, password, nombre_completo, rol in USUARIOS_POR_DEFECTO:
        if obtener_usuario_por_username(username) is None:
            pwd_hash, salt = hashear_password(password)
            ok, _ = crear_usuario_en_bd(username, pwd_hash, salt, nombre_completo, rol)
            if ok:
                creados += 1
    if creados > 0:
        registrar_auditoria(
            "SISTEMA",
            f"Se inicializaron {creados} usuario(s) por defecto (admin y operador).",
        )
    return creados


def iniciar_sesion(username: str, password: str) -> Tuple[bool, str, Optional[Dict[str, object]]]:
    """
    Valida credenciales contra SQLite, crea un token en memoria y registra el ingreso.
    Retorna (True, token, datos_usuario) o (False, mensaje_error, None).
    """
    if contar_usuarios() == 0:
        inicializar_usuarios_por_defecto()

    ok_cred, res_user = validar_credenciales(username, password)
    if not ok_cred:
        return False, res_user, None

    usuario_bd = obtener_usuario_por_username(res_user)
    if not usuario_bd or not usuario_bd["activo"]:
        return False, "Error: Usuario o contraseña incorrectos.", None

    if not verificar_password(password, str(usuario_bd["password_hash"]), str(usuario_bd["salt"])):
        registrar_auditoria("LOGIN", f"Intento fallido de inicio de sesión para '{res_user}'.", usuario=res_user)
        return False, "Error: Usuario o contraseña incorrectos.", None

    token = secrets.token_urlsafe(32)
    datos_publicos = {
        "username": usuario_bd["username"],
        "nombre_completo": usuario_bd["nombre_completo"],
        "rol": usuario_bd["rol"],
    }
    _SESIONES[token] = {
        **datos_publicos,
        "expira_en": time.time() + DURACION_SESION_SEGUNDOS,
    }
    registrar_auditoria("LOGIN", f"Inicio de sesión exitoso (rol {usuario_bd['rol']}).", usuario=str(usuario_bd["username"]))
    return True, token, datos_publicos


def validar_token(token: str) -> Optional[Dict[str, object]]:
    """Verifica si un token está activo y vigente; devuelve los datos públicos del usuario o None."""
    if not token or token not in _SESIONES:
        return None
    sesion = _SESIONES[token]
    if time.time() > float(sesion["expira_en"]):
        _SESIONES.pop(token, None)
        return None
    return {
        "username": sesion["username"],
        "nombre_completo": sesion["nombre_completo"],
        "rol": sesion["rol"],
    }


def cerrar_sesion(token: str) -> bool:
    """Invalida un token de sesión en memoria y registra el cierre en auditoría."""
    sesion = _SESIONES.pop(token, None)
    if sesion is None:
        return False
    registrar_auditoria("LOGOUT", "Cierre de sesión del usuario.", usuario=str(sesion["username"]))
    return True


def tiene_permiso_eliminar(usuario: Optional[Dict[str, object]]) -> bool:
    """Solo el rol ADMIN puede eliminar expedientes."""
    return bool(usuario and usuario.get("rol") == "ADMIN")


def limpiar_sesiones() -> None:
    """Elimina todas las sesiones en memoria (útil para pruebas automáticas)."""
    _SESIONES.clear()
