#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CAPA DE PRESENTACIÓN — SERVIDOR WEB Y API REST EN JSON (SOLO LIBRERÍA ESTÁNDAR)
Sirve la interfaz web de presentacion/static/ y expone la API REST sobre
http.server.ThreadingHTTPServer en http://127.0.0.1:8000.

Blindaje aplicado:
  - Autenticación con token Bearer en memoria (Authorization: Bearer <token>).
  - Control de rol ADMIN para DELETE /api/expedientes/<codigo>.
  - Límite máximo de 16 KB por petición HTTP (responde 413 si se excede).
  - Manejo de JSON inválido (400) y try/except general (500 sin tracebacks).
  - RLock para proteger el acceso concurrente a los 8 arreglos paralelos.
"""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlparse

from datos.modelos import AREAS_MUNICIPALES, ESTADOS_VALIDOS, codigos, obtener_expediente_dict
from datos.persistencia import (
    cargar_padron,
    generar_csv_texto,
    generar_json_texto,
    listar_auditoria,
    registrar_auditoria,
)
from negocio.algoritmos import (
    actualizar_estado_expediente,
    buscar_por_codigo_binaria,
    buscar_por_dni_secuencial,
    eliminar_expediente,
    insertar_expediente,
    listar_expedientes_dicts,
    ordenar_expedientes_por_ciudadano,
    ordenar_expedientes_por_codigo,
)
from negocio.analisis import comparar_burbuja_vs_seleccion
from negocio.autenticacion import (
    cerrar_sesion,
    inicializar_usuarios_por_defecto,
    iniciar_sesion,
    tiene_permiso_eliminar,
    validar_token,
)
from negocio.recursividad import (
    obtener_comparacion_iterativa_vs_recursiva,
    obtener_reporte_recursivo_dict,
)

HOST = "127.0.0.1"
PORT = 8000
MAX_BODY_BYTES = 16 * 1024   # Límite de 16 KB por petición HTTP

DIR_STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
ARCHIVOS_ESTATICOS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
}

_LOCK = threading.RLock()


class MesaPartesHandler(BaseHTTPRequestHandler):
    """Manejador HTTP para archivos estáticos y endpoints REST en JSON."""

    def log_message(self, format: str, *args: Any) -> None:
        """Registro compacto en consola sin exponer datos sensibles."""
        print(f"[HTTP] {self.address_string()} - {format % args}")

    def _enviar_bytes(
        self,
        codigo_http: int,
        datos: bytes,
        content_type: str,
        cabeceras_extra: Optional[Dict[str, str]] = None,
    ) -> None:
        self.send_response(codigo_http)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if cabeceras_extra:
            for clave, valor in cabeceras_extra.items():
                self.send_header(clave, valor)
        self.end_headers()
        self.wfile.write(datos)

    def _enviar_json(self, codigo_http: int, payload: Dict[str, Any]) -> None:
        cuerpo = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._enviar_bytes(
            codigo_http,
            cuerpo,
            "application/json; charset=utf-8",
            {"Cache-Control": "no-store"},
        )

    def _leer_json_body(self) -> Tuple[bool, int, Any]:
        """Lee y valida el cuerpo JSON respetando el límite máximo de 16 KB."""
        raw_len = self.headers.get("Content-Length", "0").strip()
        if not raw_len.isdigit():
            return False, 400, "Error: Cabecera Content-Length inválida."
        longitud = int(raw_len)
        if longitud > MAX_BODY_BYTES:
            return False, 413, "Error: La petición supera el límite máximo permitido de 16 KB."
        if longitud == 0:
            return True, 200, {}
        try:
            crudo = self.rfile.read(longitud).decode("utf-8")
            datos = json.loads(crudo)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return False, 400, "Error: El cuerpo de la petición no es un JSON válido."
        if not isinstance(datos, dict):
            return False, 400, "Error: Se esperaba un objeto JSON."
        return True, 200, datos

    def _obtener_sesion(self) -> Tuple[Optional[Dict[str, object]], str]:
        """Extrae y valida el token Bearer de la cabecera Authorization."""
        auth = self.headers.get("Authorization", "").strip()
        if not auth.startswith("Bearer "):
            return None, ""
        token = auth[7:].strip()
        sesion = validar_token(token)
        return sesion, token

    def _requerir_sesion(self) -> Tuple[Optional[Dict[str, object]], str]:
        sesion, token = self._obtener_sesion()
        if sesion is None:
            self._enviar_json(401, {"ok": False, "error": "Sesión no válida o expirada. Inicie sesión nuevamente."})
        return sesion, token

    def _servir_estatico(self, ruta: str) -> None:
        nombre_archivo, content_type = ARCHIVOS_ESTATICOS[ruta]
        ruta_completa = os.path.join(DIR_STATIC, nombre_archivo)
        if not os.path.isfile(ruta_completa):
            self._enviar_json(404, {"ok": False, "error": "Recurso estático no encontrado."})
            return
        with open(ruta_completa, "rb") as archivo:
            self._enviar_bytes(200, archivo.read(), content_type)

    # ------------------------------------------------------------------
    # GET
    # ------------------------------------------------------------------
    def do_GET(self) -> None:
        try:
            parsed = urlparse(self.path)
            ruta = parsed.path
            params = parse_qs(parsed.query)

            if ruta in ARCHIVOS_ESTATICOS:
                self._servir_estatico(ruta)
                return

            sesion, _ = self._requerir_sesion()
            if sesion is None:
                return
            usuario = str(sesion["username"])

            if ruta == "/api/me":
                self._enviar_json(200, {
                    "ok": True,
                    "usuario": sesion,
                    "areas": AREAS_MUNICIPALES,
                    "estados": ESTADOS_VALIDOS,
                })
                return

            if ruta == "/api/expedientes":
                codigo_q = params.get("codigo", [""])[0].strip()
                dni_q = params.get("dni", [""])[0].strip()
                orden_q = params.get("orden", [""])[0].strip().lower()

                with _LOCK:
                    if codigo_q:
                        pos = buscar_por_codigo_binaria(codigo_q, usuario=usuario)
                        hallados = [obtener_expediente_dict(pos)] if pos != -1 else []
                        self._enviar_json(200, {
                            "ok": True,
                            "modo": "binaria",
                            "posicion": pos,
                            "total": len(hallados),
                            "expedientes": hallados,
                        })
                        return

                    if dni_q:
                        indices = buscar_por_dni_secuencial(dni_q, usuario=usuario)
                        hallados = listar_expedientes_dicts(indices)
                        self._enviar_json(200, {
                            "ok": True,
                            "modo": "secuencial",
                            "total": len(hallados),
                            "expedientes": hallados,
                        })
                        return

                    if orden_q == "codigo":
                        ordenar_expedientes_por_codigo(ascendente=True, guardar=True)
                    elif orden_q == "ciudadano":
                        ordenar_expedientes_por_ciudadano(guardar=True)

                    self._enviar_json(200, {
                        "ok": True,
                        "modo": "listado",
                        "total": len(codigos),
                        "expedientes": listar_expedientes_dicts(),
                    })
                return

            if ruta == "/api/auditoria":
                accion_q = params.get("accion", [""])[0].strip().upper() or None
                limite_str = params.get("limite", ["100"])[0].strip()
                limite = int(limite_str) if limite_str.isdigit() else 100
                with _LOCK:
                    registros = listar_auditoria(limite=limite, accion=accion_q)
                self._enviar_json(200, {"ok": True, "total": len(registros), "registros": registros})
                return

            if ruta == "/api/reportes":
                with _LOCK:
                    rep_rec = obtener_reporte_recursivo_dict()
                    comp_busq = obtener_comparacion_iterativa_vs_recursiva()
                    comp_ord = comparar_burbuja_vs_seleccion(imprimir=False)
                self._enviar_json(200, {
                    "ok": True,
                    "reporte_recursivo": rep_rec,
                    "comparacion_busqueda": comp_busq,
                    "comparacion_ordenamiento": comp_ord,
                })
                return

            if ruta == "/api/exportar/csv":
                with _LOCK:
                    contenido_csv = generar_csv_texto().encode("utf-8-sig")
                    registrar_auditoria(
                        "SISTEMA",
                        f"Exportación CSV vía web ({len(codigos)} expedientes).",
                        usuario=usuario,
                    )
                self._enviar_bytes(
                    200,
                    contenido_csv,
                    "text/csv; charset=utf-8",
                    {
                        "Content-Disposition": 'attachment; filename="expedientes_exportados.csv"',
                        "Cache-Control": "no-store",
                    },
                )
                return

            if ruta == "/api/exportar/json":
                with _LOCK:
                    contenido_json = generar_json_texto().encode("utf-8")
                    registrar_auditoria(
                        "SISTEMA",
                        f"Exportación JSON vía web ({len(codigos)} expedientes).",
                        usuario=usuario,
                    )
                self._enviar_bytes(
                    200,
                    contenido_json,
                    "application/json; charset=utf-8",
                    {
                        "Content-Disposition": 'attachment; filename="expedientes_exportados.json"',
                        "Cache-Control": "no-store",
                    },
                )
                return

            self._enviar_json(404, {"ok": False, "error": "Ruta no encontrada."})
        except Exception as error:
            registrar_auditoria("ERROR", f"GET {self.path}: {type(error).__name__}: {error}")
            self._enviar_json(500, {"ok": False, "error": "Error interno al procesar la solicitud."})

    # ------------------------------------------------------------------
    # POST
    # ------------------------------------------------------------------
    def do_POST(self) -> None:
        try:
            ruta = urlparse(self.path).path
            ok_body, status_body, body = self._leer_json_body()
            if not ok_body:
                self._enviar_json(status_body, {"ok": False, "error": body})
                return

            if ruta == "/api/login":
                username = str(body.get("username", ""))
                password = str(body.get("password", ""))
                with _LOCK:
                    ok, res, usuario = iniciar_sesion(username, password)
                if ok:
                    self._enviar_json(200, {"ok": True, "token": res, "usuario": usuario})
                else:
                    self._enviar_json(401, {"ok": False, "error": res.removeprefix("Error: ")})
                return

            sesion, token = self._requerir_sesion()
            if sesion is None:
                return
            usuario = str(sesion["username"])

            if ruta == "/api/logout":
                with _LOCK:
                    cerrar_sesion(token)
                self._enviar_json(200, {"ok": True, "mensaje": "Sesión cerrada correctamente."})
                return

            if ruta == "/api/expedientes":
                dni_in = str(body.get("dni_ruc", ""))
                ciudadano_in = str(body.get("ciudadano", ""))
                asunto_in = str(body.get("asunto", ""))
                area_raw = body.get("area_idx", -1)
                folios_raw = body.get("folios", 0)

                try:
                    area_idx = int(area_raw) if not isinstance(area_raw, bool) else -1
                except (TypeError, ValueError):
                    area_idx = -1

                with _LOCK:
                    ok, msg = insertar_expediente(
                        dni_in,
                        ciudadano_in,
                        asunto_in,
                        area_idx,
                        folios_raw,
                        usuario=usuario,
                    )
                    if ok:
                        nuevo = obtener_expediente_dict(len(codigos) - 1)
                        self._enviar_json(201, {"ok": True, "codigo": msg, "expediente": nuevo})
                    else:
                        self._enviar_json(400, {"ok": False, "error": msg.removeprefix("Error: ")})
                return

            self._enviar_json(404, {"ok": False, "error": "Ruta no encontrada."})
        except Exception as error:
            registrar_auditoria("ERROR", f"POST {self.path}: {type(error).__name__}: {error}")
            self._enviar_json(500, {"ok": False, "error": "Error interno al procesar la solicitud."})

    # ------------------------------------------------------------------
    # PUT
    # ------------------------------------------------------------------
    def do_PUT(self) -> None:
        try:
            ruta = urlparse(self.path).path
            sesion, _ = self._requerir_sesion()
            if sesion is None:
                return
            usuario = str(sesion["username"])

            ok_body, status_body, body = self._leer_json_body()
            if not ok_body:
                self._enviar_json(status_body, {"ok": False, "error": body})
                return

            partes = [p for p in ruta.split("/") if p]
            if len(partes) == 4 and partes[0] == "api" and partes[1] == "expedientes" and partes[3] == "estado":
                codigo = unquote(partes[2])
                nuevo_estado = str(body.get("estado", ""))
                with _LOCK:
                    ok, msg = actualizar_estado_expediente(codigo, nuevo_estado, usuario=usuario)
                if ok:
                    self._enviar_json(200, {"ok": True, "mensaje": msg})
                else:
                    self._enviar_json(400, {"ok": False, "error": msg.removeprefix("Error: ")})
                return

            self._enviar_json(404, {"ok": False, "error": "Ruta no encontrada."})
        except Exception as error:
            registrar_auditoria("ERROR", f"PUT {self.path}: {type(error).__name__}: {error}")
            self._enviar_json(500, {"ok": False, "error": "Error interno al procesar la solicitud."})

    # ------------------------------------------------------------------
    # DELETE
    # ------------------------------------------------------------------
    def do_DELETE(self) -> None:
        try:
            ruta = urlparse(self.path).path
            sesion, _ = self._requerir_sesion()
            if sesion is None:
                return

            partes = [p for p in ruta.split("/") if p]
            if len(partes) == 3 and partes[0] == "api" and partes[1] == "expedientes":
                if not tiene_permiso_eliminar(sesion):
                    self._enviar_json(403, {"ok": False, "error": "Solo el rol ADMIN tiene permiso para eliminar expedientes."})
                    return
                codigo = unquote(partes[2])
                with _LOCK:
                    ok, msg = eliminar_expediente(
                        codigo,
                        usuario=str(sesion["username"]),
                        rol=str(sesion["rol"]),
                    )
                if ok:
                    self._enviar_json(200, {"ok": True, "mensaje": msg})
                else:
                    status = 404 if "No existe" in msg else 400
                    self._enviar_json(status, {"ok": False, "error": msg.removeprefix("Error: ")})
                return

            self._enviar_json(404, {"ok": False, "error": "Ruta no encontrada."})
        except Exception as error:
            registrar_auditoria("ERROR", f"DELETE {self.path}: {type(error).__name__}: {error}")
            self._enviar_json(500, {"ok": False, "error": "Error interno al procesar la solicitud."})


def iniciar_servidor(host: str = HOST, port: int = PORT) -> None:
    """Inicializa usuarios por defecto, carga el padrón y levanta el servidor HTTP."""
    inicializar_usuarios_por_defecto()
    cargar_padron()
    servidor = ThreadingHTTPServer((host, port), MesaPartesHandler)
    print("=" * 72)
    print("  MESA DE PARTES DIGITAL — MUNICIPALIDAD DE LOS BAÑOS DEL INCA (CAJAMARCA)")
    print(f"  Servidor web activo en: http://{host}:{port}")
    print("  Usuarios por defecto:   admin / admin123 (ADMIN) | operador / operador123")
    print("  Presione Ctrl+C para detener el servidor.")
    print("=" * 72)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido correctamente. Todos los datos están guardados en SQLite.")
    finally:
        servidor.server_close()


if __name__ == "__main__":
    iniciar_servidor()
