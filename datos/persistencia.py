#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CAPA DE DATOS — PERSISTENCIA EN SQLITE (3 TABLAS), EXPORTACIÓN Y BITÁCORA
Tablas gestionadas:
  1. expedientes : padrón principal con restricciones CHECK.
  2. usuarios    : cuentas con contraseñas hasheadas (PBKDF2-SHA256 + salt) y rol.
  3. auditoria   : trazabilidad en base de datos (INSERTAR, MODIFICAR, ELIMINAR, BUSCAR, etc.)
                   espejada en el archivo auditoria_mesa_partes.log.

Reglas de seguridad aplicadas:
  - Todas las consultas usan parámetros (?) para prevenir inyección SQL.
  - Restricciones CHECK en las 3 tablas como defensa adicional en la base de datos.
  - Neutralización OWASP de fórmulas al exportar CSV para Excel.
"""

import csv
import io
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from datos.modelos import (
    ACCIONES_AUDITORIA,
    ARCHIVO_AUDITORIA,
    ARCHIVO_CSV_ORIGEN,
    ARCHIVO_DATOS,
    ARCHIVO_EXPORTACION,
    ARCHIVO_EXPORTACION_JSON,
    AREAS_MUNICIPALES,
    ARREGLOS,
    ESTADOS_VALIDOS,
    ROLES_VALIDOS,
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

_ruta_bd = ARCHIVO_DATOS   # Base activa; la simulación de pruebas la cambia temporalmente


def _lista_sql(valores: List[str]) -> str:
    """Convierte constantes internas del programa en 'a', 'b' para los CHECK del esquema."""
    return ", ".join("'" + v.replace("'", "''") + "'" for v in valores)


ESQUEMA_EXPEDIENTES = f"""
CREATE TABLE IF NOT EXISTS expedientes (
    codigo      TEXT PRIMARY KEY
                CHECK (codigo GLOB 'EXP-[0-9][0-9][0-9][0-9]-[0-9][0-9][0-9][0-9]'),
    dni_ruc     TEXT NOT NULL
                CHECK (length(dni_ruc) IN (8, 11) AND dni_ruc NOT GLOB '*[^0-9]*'),
    ciudadano   TEXT NOT NULL CHECK (length(ciudadano) BETWEEN 5 AND 120),
    asunto      TEXT NOT NULL CHECK (length(asunto) BETWEEN 8 AND 250),
    area        TEXT NOT NULL CHECK (area IN ({_lista_sql(AREAS_MUNICIPALES)})),
    folios      INTEGER NOT NULL CHECK (folios BETWEEN 1 AND 500),
    fecha_hora  TEXT NOT NULL,
    estado      TEXT NOT NULL CHECK (estado IN ({_lista_sql(ESTADOS_VALIDOS)})),
    orden       INTEGER NOT NULL
)
"""

ESQUEMA_USUARIOS = f"""
CREATE TABLE IF NOT EXISTS usuarios (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT NOT NULL UNIQUE CHECK (length(username) BETWEEN 3 AND 40),
    password_hash   TEXT NOT NULL,
    salt            TEXT NOT NULL,
    nombre_completo TEXT NOT NULL CHECK (length(nombre_completo) BETWEEN 3 AND 120),
    rol             TEXT NOT NULL CHECK (rol IN ({_lista_sql(ROLES_VALIDOS)})),
    activo          INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
    creado_en       TEXT NOT NULL
)
"""

ESQUEMA_AUDITORIA = f"""
CREATE TABLE IF NOT EXISTS auditoria (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario     TEXT NOT NULL CHECK (length(usuario) BETWEEN 1 AND 60),
    accion      TEXT NOT NULL CHECK (accion IN ({_lista_sql(ACCIONES_AUDITORIA)})),
    detalle     TEXT NOT NULL CHECK (length(detalle) BETWEEN 1 AND 500),
    fecha_hora  TEXT NOT NULL
)
"""

COLUMNAS_EXP = "codigo, dni_ruc, ciudadano, asunto, area, folios, fecha_hora, estado, orden"
SQL_INSERTAR_EXP = f"INSERT INTO expedientes ({COLUMNAS_EXP}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"


def usar_base(ruta: str) -> str:
    """Cambia la base de datos activa y devuelve la ruta anterior."""
    global _ruta_bd
    anterior, _ruta_bd = _ruta_bd, ruta
    return anterior


def base_activa() -> str:
    """Retorna la ruta de la base SQLite actualmente activa."""
    return _ruta_bd


def conectar() -> sqlite3.Connection:
    """Abre la base activa y garantiza que existan las 3 tablas (expedientes, usuarios, auditoria)."""
    conexion = sqlite3.connect(_ruta_bd)
    conexion.execute(ESQUEMA_EXPEDIENTES)
    conexion.execute(ESQUEMA_USUARIOS)
    conexion.execute(ESQUEMA_AUDITORIA)
    return conexion


# ---------------------------------------------------------------------------
# AUDITORÍA (SQLite + archivo .log)
# ---------------------------------------------------------------------------

def _limpiar_texto_log(texto: str, maximo: int) -> str:
    """Elimina saltos de línea y caracteres de control para mantener íntegra la bitácora."""
    limpio = "".join(c if c.isprintable() else " " for c in str(texto)).strip()
    return limpio[:maximo]


def registrar_auditoria(accion: str, detalle: str, usuario: str = "SISTEMA") -> None:
    """
    Registra un evento tanto en la tabla `auditoria` de SQLite como en el archivo .log.
    Soporta las 4 acciones principales (INSERTAR, MODIFICAR, ELIMINAR, BUSCAR) y eventos de sistema.
    """
    marca_tiempo = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    accion_norm = str(accion).strip().upper()
    if accion_norm not in ACCIONES_AUDITORIA:
        accion_norm = "SISTEMA"
    usuario_limpio = _limpiar_texto_log(usuario, 60) or "SISTEMA"
    detalle_limpio = _limpiar_texto_log(detalle, 500) or "Sin detalle"

    try:
        with closing(conectar()) as con, con:
            con.execute(
                "INSERT INTO auditoria (usuario, accion, detalle, fecha_hora) VALUES (?, ?, ?, ?)",
                (usuario_limpio, accion_norm, detalle_limpio, marca_tiempo),
            )
    except sqlite3.Error as error:
        print(f"[ADVERTENCIA] No se pudo guardar la auditoría en SQLite: {error}")

    try:
        with open(ARCHIVO_AUDITORIA, mode="a", encoding="utf-8") as f_log:
            f_log.write(f"[{marca_tiempo}] [{usuario_limpio}] [{accion_norm}] {detalle_limpio}\n")
    except OSError as error:
        print(f"[ADVERTENCIA] No se pudo escribir en la bitácora: {error}")


def listar_auditoria(limite: int = 100, accion: Optional[str] = None) -> List[Dict[str, object]]:
    """Retorna los registros más recientes de la tabla `auditoria` en SQLite."""
    limite_seguro = max(1, min(int(limite), 500))
    try:
        with closing(conectar()) as con:
            if accion and accion.strip().upper() in ACCIONES_AUDITORIA:
                filas = con.execute(
                    "SELECT id, usuario, accion, detalle, fecha_hora "
                    "FROM auditoria WHERE accion = ? ORDER BY id DESC LIMIT ?",
                    (accion.strip().upper(), limite_seguro),
                ).fetchall()
            else:
                filas = con.execute(
                    "SELECT id, usuario, accion, detalle, fecha_hora "
                    "FROM auditoria ORDER BY id DESC LIMIT ?",
                    (limite_seguro,),
                ).fetchall()
        return [
            {
                "id": f[0],
                "usuario": f[1],
                "accion": f[2],
                "detalle": f[3],
                "fecha_hora": f[4],
            }
            for f in filas
        ]
    except sqlite3.Error:
        return []


# ---------------------------------------------------------------------------
# USUARIOS EN SQLITE
# ---------------------------------------------------------------------------

def obtener_usuario_por_username(username: str) -> Optional[Dict[str, object]]:
    """Busca un usuario por su username (consulta parametrizada)."""
    try:
        with closing(conectar()) as con:
            fila = con.execute(
                "SELECT id, username, password_hash, salt, nombre_completo, rol, activo, creado_en "
                "FROM usuarios WHERE username = ?",
                (username.strip().lower(),),
            ).fetchone()
        if not fila:
            return None
        return {
            "id": fila[0],
            "username": fila[1],
            "password_hash": fila[2],
            "salt": fila[3],
            "nombre_completo": fila[4],
            "rol": fila[5],
            "activo": bool(fila[6]),
            "creado_en": fila[7],
        }
    except sqlite3.Error:
        return None


def crear_usuario_en_bd(
    username: str,
    password_hash: str,
    salt: str,
    nombre_completo: str,
    rol: str,
) -> Tuple[bool, str]:
    """Inserta un usuario en la tabla `usuarios` de SQLite."""
    marca_tiempo = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with closing(conectar()) as con, con:
            con.execute(
                "INSERT INTO usuarios (username, password_hash, salt, nombre_completo, rol, activo, creado_en) "
                "VALUES (?, ?, ?, ?, ?, 1, ?)",
                (username.strip().lower(), password_hash, salt, nombre_completo.strip(), rol.strip().upper(), marca_tiempo),
            )
        return True, "ok"
    except sqlite3.IntegrityError:
        return False, "Error: El nombre de usuario ya existe o los datos incumplen las restricciones."
    except sqlite3.Error as error:
        return False, f"Error: No se pudo crear el usuario ({error})."


def contar_usuarios() -> int:
    """Devuelve la cantidad de usuarios registrados en SQLite."""
    try:
        with closing(conectar()) as con:
            return con.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]
    except sqlite3.Error:
        return 0


def listar_usuarios() -> List[Dict[str, object]]:
    """Lista los usuarios registrados sin exponer hashes ni salts."""
    try:
        with closing(conectar()) as con:
            filas = con.execute(
                "SELECT id, username, nombre_completo, rol, activo, creado_en "
                "FROM usuarios ORDER BY id ASC"
            ).fetchall()
        return [
            {
                "id": f[0],
                "username": f[1],
                "nombre_completo": f[2],
                "rol": f[3],
                "activo": bool(f[4]),
                "creado_en": f[5],
            }
            for f in filas
        ]
    except sqlite3.Error:
        return []


# ---------------------------------------------------------------------------
# EXPEDIENTES EN SQLITE, MIGRACIÓN Y EXPORTACIÓN
# ---------------------------------------------------------------------------

def _fila_expediente(i: int, orden: int) -> tuple:
    return (codigos[i], dnis[i], ciudadanos[i], asuntos[i], areas[i], folios[i], fechas[i], estados[i], orden)


def insertar_en_bd(i: int) -> Tuple[bool, str]:
    """Inserta el expediente de la posición `i` de los arreglos paralelos en SQLite."""
    try:
        with closing(conectar()) as con, con:
            siguiente = con.execute("SELECT COALESCE(MAX(orden), 0) + 1 FROM expedientes").fetchone()[0]
            con.execute(SQL_INSERTAR_EXP, _fila_expediente(i, siguiente))
        return True, "ok"
    except sqlite3.Error as error:
        return False, f"Error: La base de datos rechazó el registro ({error})."


def actualizar_estado_en_bd(codigo: str, estado: str) -> Tuple[bool, str]:
    """Actualiza el estado de un expediente en SQLite mediante consulta parametrizada."""
    try:
        with closing(conectar()) as con, con:
            filas = con.execute(
                "UPDATE expedientes SET estado = ? WHERE codigo = ?",
                (estado, codigo),
            ).rowcount
        return (filas == 1), ("ok" if filas == 1 else "Error: El expediente no existe en la base de datos.")
    except sqlite3.Error as error:
        return False, f"Error: La base de datos rechazó el cambio ({error})."


def eliminar_en_bd(codigo: str) -> Tuple[bool, str]:
    """Elimina un expediente por código en SQLite mediante DELETE parametrizado."""
    try:
        with closing(conectar()) as con, con:
            filas = con.execute("DELETE FROM expedientes WHERE codigo = ?", (codigo,)).rowcount
        return (filas == 1), ("ok" if filas == 1 else "Error: El expediente no existe en la base de datos.")
    except sqlite3.Error as error:
        return False, f"Error: La base de datos rechazó la eliminación ({error})."


def guardar_padron(usuario: str = "SISTEMA") -> bool:
    """Reescribe la tabla `expedientes` con el orden actual de los arreglos en una sola transacción."""
    try:
        with closing(conectar()) as con, con:
            con.execute("DELETE FROM expedientes")
            con.executemany(SQL_INSERTAR_EXP, [_fila_expediente(i, i + 1) for i in range(len(codigos))])
        registrar_auditoria("SISTEMA", f"Se guardaron {len(codigos)} expedientes en {_ruta_bd}.", usuario=usuario)
        return True
    except sqlite3.Error as error:
        print(f"[ERROR CRÍTICO] No se pudo guardar en la base de datos: {error}")
        return False


def validar_fila(fila: List[str]) -> Tuple[bool, tuple]:
    """Valida una fila externa (CSV o base) con las mismas reglas de negocio del sistema."""
    from negocio.validacion import (
        validar_asunto,
        validar_codigo_expediente,
        validar_dni_o_ruc,
        validar_estado,
        validar_folios,
        validar_nombre_ciudadano,
    )

    if len(fila) != 8:
        return False, ()
    codigo, dni, nombre, asunto, area, num_folios, fecha, estado = [str(x) for x in fila]
    ok_cod = validar_codigo_expediente(codigo)
    ok_dni, dni = validar_dni_o_ruc(dni)
    ok_nom, nombre = validar_nombre_ciudadano(nombre)
    ok_asu, asunto = validar_asunto(asunto)
    ok_fol, num = validar_folios(num_folios)
    ok_est, estado = validar_estado(estado)
    ok_area = area in AREAS_MUNICIPALES
    if ok_cod and ok_dni and ok_nom and ok_asu and ok_fol and ok_est and ok_area:
        return True, (codigo, dni, nombre, asunto, area, num, fecha.strip(), estado)
    return False, ()


def migrar_csv_a_sqlite(ruta_csv: str = ARCHIVO_CSV_ORIGEN) -> Tuple[int, int]:
    """
    Migración inicial desde el archivo CSV del padrón hacia SQLite, validando cada fila.
    Las filas dañadas, inválidas o con código repetido se descartan. Retorna (migradas, descartadas).
    """
    migradas, descartadas = 0, 0
    if not os.path.exists(ruta_csv):
        return 0, 0
    with open(ruta_csv, mode="r", encoding="utf-8", newline="") as archivo, closing(conectar()) as con, con:
        lector = csv.reader(archivo, delimiter=";")
        next(lector, None)
        for fila in lector:
            if not fila:
                continue
            ok, valores = validar_fila(fila)
            if not ok:
                descartadas += 1
                continue
            try:
                con.execute(SQL_INSERTAR_EXP, valores + (migradas + 1,))
                migradas += 1
            except sqlite3.IntegrityError:
                descartadas += 1
    registrar_auditoria(
        "SISTEMA",
        f"Migración: {migradas} expedientes de {ruta_csv} a {_ruta_bd}; {descartadas} descartados.",
    )
    return migradas, descartadas


def cargar_padron() -> int:
    """
    Reconstruye los 8 arreglos paralelos desde SQLite. Si la base aún no existe y hay un CSV
    inicial, realiza la migración automáticamente. Retorna la cantidad de expedientes cargados.
    """
    if not os.path.exists(_ruta_bd) and _ruta_bd == ARCHIVO_DATOS and os.path.exists(ARCHIVO_CSV_ORIGEN):
        migradas, descartadas = migrar_csv_a_sqlite()
        print(
            f"[MIGRACIÓN] {migradas} expedientes pasaron de {ARCHIVO_CSV_ORIGEN} a {ARCHIVO_DATOS}"
            + (f" ({descartadas} filas inválidas descartadas)." if descartadas else ".")
        )
    for lista in ARREGLOS:
        lista.clear()
    descartadas = 0
    try:
        with closing(conectar()) as con:
            filas = con.execute(f"SELECT {COLUMNAS_EXP} FROM expedientes ORDER BY orden").fetchall()
    except sqlite3.Error as error:
        print(f"[ERROR] No se pudo leer la base de datos: {error}")
        return 0
    for fila in filas:
        ok, valores = validar_fila(list(fila[:8]))
        if not ok:
            descartadas += 1
            continue
        for lista, valor in zip(ARREGLOS, valores):
            lista.append(valor)
    if descartadas:
        print(f"[ADVERTENCIA] Se ignoraron {descartadas} registro(s) inválido(s) de la base de datos.")
    registrar_auditoria("SISTEMA", f"Carga inicial: {len(codigos)} expedientes desde {_ruta_bd}.")
    return len(codigos)


def generar_csv_texto() -> str:
    """Construye el contenido CSV (delimitador ';', fórmulas neutralizadas) listo para Excel."""
    from negocio.validacion import neutralizar_formula_csv

    buffer = io.StringIO()
    escritor = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    escritor.writerow(["CODIGO", "DNI_RUC", "CIUDADANO", "ASUNTO", "AREA_DESTINO", "FOLIOS", "FECHA_HORA", "ESTADO"])
    for i in range(len(codigos)):
        escritor.writerow([neutralizar_formula_csv(str(x)) for x in _fila_expediente(i, 0)[:8]])
    return buffer.getvalue()


def exportar_csv(ruta: str = ARCHIVO_EXPORTACION, usuario: str = "SISTEMA") -> bool:
    """Exporta el padrón a CSV (UTF-8 con BOM, ';') para abrir en Excel, neutralizando fórmulas."""
    try:
        with open(ruta, mode="w", encoding="utf-8-sig", newline="") as archivo:
            archivo.write(generar_csv_texto())
        registrar_auditoria("SISTEMA", f"Exportación CSV: {len(codigos)} expedientes en {ruta}.", usuario=usuario)
        return True
    except OSError as error:
        print(f"[ERROR] No se pudo exportar a CSV: {error}")
        return False


def generar_json_texto() -> str:
    """Construye el contenido JSON con los expedientes del padrón actual."""
    datos_export = {
        "total": len(codigos),
        "generado_en": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "expedientes": [obtener_expediente_dict(i) for i in range(len(codigos))],
    }
    return json.dumps(datos_export, ensure_ascii=False, indent=2)


def exportar_json(ruta: str = ARCHIVO_EXPORTACION_JSON, usuario: str = "SISTEMA") -> bool:
    """Exporta el padrón actual a un archivo JSON legible en UTF-8."""
    try:
        with open(ruta, mode="w", encoding="utf-8") as archivo:
            archivo.write(generar_json_texto())
        registrar_auditoria("SISTEMA", f"Exportación JSON: {len(codigos)} expedientes en {ruta}.", usuario=usuario)
        return True
    except OSError as error:
        print(f"[ERROR] No se pudo exportar a JSON: {error}")
        return False
