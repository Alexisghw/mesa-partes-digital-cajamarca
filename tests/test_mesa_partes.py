#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PRUEBAS AUTOMÁTICAS (matriz de casos de prueba CP-01 a CP-32)
Adaptadas a la arquitectura en 3 Capas: datos/, negocio/ y presentacion/.
Usa únicamente la librería estándar de Python (unittest y urllib.request).

Ejecutar desde la carpeta raíz del proyecto:
    python -m unittest discover -s tests -v

Cada prueba con persistencia trabaja en una carpeta temporal: nunca toca mesa_partes.db real.
"""

import contextlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import closing
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datos import modelos                                                   # noqa: E402
from datos.modelos import ARREGLOS, ciudadanos, codigos, estados, folios    # noqa: E402
from datos.persistencia import (                                            # noqa: E402
    base_activa,
    cargar_padron,
    conectar,
    exportar_csv,
    exportar_json,
    listar_auditoria,
    migrar_csv_a_sqlite,
)
from negocio.algoritmos import (                                            # noqa: E402
    actualizar_estado_expediente,
    buscar_por_codigo_binaria,
    buscar_por_dni_secuencial,
    busqueda_binaria_iterativa,
    eliminar_expediente,
    insertar_expediente,
    ordenar_expedientes_por_ciudadano,
    ordenar_expedientes_por_codigo,
    ordenar_expedientes_por_codigo_seleccion,
)
from negocio.autenticacion import (                                         # noqa: E402
    inicializar_usuarios_por_defecto,
    iniciar_sesion,
    limpiar_sesiones,
    validar_token,
)
from negocio.recursividad import (                                          # noqa: E402
    busqueda_binaria_recursiva,
    contar_por_estado_recursivo,
    sumar_folios_recursivo,
)
from negocio.validacion import (                                            # noqa: E402
    clave_orden_alfabetico,
    generar_codigo_expediente,
    neutralizar_formula_csv,
    validar_asunto,
    validar_dni_o_ruc,
    validar_estado,
    validar_folios,
    validar_nombre_ciudadano,
    validar_opcion_area,
)
from presentacion.servidor import MesaPartesHandler                         # noqa: E402
from pruebas import ejecutar_simulacion_cajamarca                           # noqa: E402

CAMPO = [
    ("71458923", "Chilón Chuquimango, Jorge Luis", "Solicitud de Licencia de Edificación", 0, 18),
    ("42891034", "Vásquez Rabanal, María Elena", "Reclamo por Arbitrios Municipales 2026", 1, 6),
    ("20453891201", "Lácteos Huacariz Cajamarca S.A.C.", "Renovación de Licencia de Funcionamiento", 2, 24),
]


class BaseConCarpetaTemporal(unittest.TestCase):
    """Cambia a una carpeta temporal vacía y reinicia arreglos y sesiones antes de cada prueba."""

    def setUp(self):
        self._carpeta_original = os.getcwd()
        self._temporal = tempfile.TemporaryDirectory()
        os.chdir(self._temporal.name)
        for lista in ARREGLOS:
            lista.clear()
        limpiar_sesiones()

    def tearDown(self):
        limpiar_sesiones()
        os.chdir(self._carpeta_original)
        self._temporal.cleanup()

    def registrar_campo(self):
        for dni, nom, asu, area, fol in CAMPO:
            ok, msg = insertar_expediente(dni, nom, asu, area, fol, "2026-10-14 08:00:00")
            self.assertTrue(ok, msg)


class TestValidaciones(unittest.TestCase):
    """CP-01 a CP-08: reglas de negocio con valores límite."""

    def test_cp01_dni_longitud(self):
        self.assertTrue(validar_dni_o_ruc("71458923")[0])        # 8 dígitos: normal
        self.assertFalse(validar_dni_o_ruc("7145892")[0])        # 7: adyacente inferior
        self.assertFalse(validar_dni_o_ruc("714589231")[0])      # 9: adyacente superior

    def test_cp02_ruc_prefijo(self):
        self.assertTrue(validar_dni_o_ruc("10458912345")[0])
        self.assertTrue(validar_dni_o_ruc("20453891201")[0])
        self.assertFalse(validar_dni_o_ruc("15453891201")[0])    # 11 dígitos, prefijo inválido

    def test_cp03_documento_invalido(self):
        for valor in ["7145AB23", "", "   ", "71458-23"]:
            self.assertFalse(validar_dni_o_ruc(valor)[0], valor)

    def test_cp04_folios_limites(self):
        self.assertEqual(validar_folios("1"), (True, 1))
        self.assertEqual(validar_folios("500"), (True, 500))
        for valor in ["0", "501", "-1", "abc", "", "3.5"]:
            self.assertFalse(validar_folios(valor)[0], valor)

    def test_cp05_nombre(self):
        self.assertFalse(validar_nombre_ciudadano("Luis")[0])     # 4 caracteres
        self.assertTrue(validar_nombre_ciudadano("Luisa")[0])     # 5: límite
        self.assertFalse(validar_nombre_ciudadano("12345678")[0])
        self.assertEqual(validar_nombre_ciudadano("  ana   ruiz ")[1], "ANA RUIZ")

    def test_cp06_asunto(self):
        self.assertFalse(validar_asunto("Trámite")[0])            # 7 caracteres
        self.assertTrue(validar_asunto("Trámites")[0])            # 8: límite
        self.assertNotIn(";", validar_asunto("Licencia; edificación")[1])

    def test_cp07_area_1_a_6(self):
        self.assertEqual(validar_opcion_area("1"), (True, 0))
        self.assertEqual(validar_opcion_area("6"), (True, 5))
        for valor in ["0", "7", "x", ""]:
            self.assertFalse(validar_opcion_area(valor)[0], valor)

    def test_cp08_codigo_correlativo(self):
        self.assertEqual(generar_codigo_expediente([], 2026), "EXP-2026-0001")
        self.assertEqual(
            generar_codigo_expediente(["EXP-2026-0001", "EXP-2026-0007"], 2026),
            "EXP-2026-0008",
        )


class TestBusquedas(unittest.TestCase):
    """CP-09 a CP-11: búsqueda binaria iterativa y recursiva."""

    LISTA = [f"EXP-2026-{k:04d}" for k in range(1, 101)]

    def test_cp09_binaria_extremos_y_ausentes(self):
        for objetivo, esperado in [
            ("EXP-2026-0001", 0),
            ("EXP-2026-0100", 99),
            ("EXP-2026-0050", 49),
            ("EXP-2026-0101", -1),
            ("EXP-2025-0001", -1),
        ]:
            self.assertEqual(busqueda_binaria_iterativa(self.LISTA, objetivo), esperado)

    def test_cp10_recursiva_equivale_a_iterativa(self):
        for objetivo in self.LISTA + ["EXP-0000-0000", "EXP-9999-9999"]:
            c_it, c_rec = [0], [0]
            self.assertEqual(
                busqueda_binaria_iterativa(self.LISTA, objetivo, c_it),
                busqueda_binaria_recursiva(self.LISTA, objetivo, 0, 99, c_rec),
            )
            self.assertEqual(c_it[0], c_rec[0])
            self.assertLessEqual(c_rec[0], 7)                     # ⌈log2(101)⌉ = 7

    def test_cp11_lista_vacia_y_un_elemento(self):
        self.assertEqual(busqueda_binaria_recursiva([], "EXP-2026-0001", 0, -1), -1)
        self.assertEqual(busqueda_binaria_recursiva(["EXP-2026-0001"], "EXP-2026-0001", 0, 0), 0)


class TestRecursividadSobreArreglos(unittest.TestCase):
    """CP-12: suma y conteo recursivos, incluido un arreglo de 5000 elementos."""

    def test_cp12_suma_y_conteo(self):
        self.assertEqual(sumar_folios_recursivo([], 0, -1), 0)
        self.assertEqual(sumar_folios_recursivo([18, 6, 24], 0, 2), 48)
        grande = list(range(1, 5001))
        self.assertEqual(sumar_folios_recursivo(grande, 0, 4999), 5000 * 5001 // 2)
        self.assertEqual(
            contar_por_estado_recursivo(["REGISTRADO", "ATENDIDO", "REGISTRADO"], "REGISTRADO", 0, 2),
            2,
        )


class TestOperacionesSobreElPadron(BaseConCarpetaTemporal):
    """CP-13 a CP-20: registro, ordenamientos, estados, persistencia SQLite y migración."""

    def test_cp13_registro_y_rechazo(self):
        self.registrar_campo()
        self.assertEqual(list(codigos), ["EXP-2026-0001", "EXP-2026-0002", "EXP-2026-0003"])
        ok, _ = insertar_expediente("71458923", "Persona Valida", "Asunto valido largo", 6, 3)
        self.assertFalse(ok)
        ok, _ = insertar_expediente("71458923", "Persona Valida", "Asunto valido largo", 0, 501)
        self.assertFalse(ok)
        self.assertEqual(len(codigos), 3)
        self.assertEqual(buscar_por_dni_secuencial("42891034"), [1])

    def test_cp14_orden_alfabetico_con_tildes_y_enie(self):
        for nombre in ["Zavala Luis", "Ñontol Brayan", "Álvarez Ana", "Novoa Rai", "Ocaña Pedro"]:
            insertar_expediente("71458923", nombre, "Asunto de prueba", 0, 1)
        ordenar_expedientes_por_ciudadano()
        self.assertEqual(
            list(ciudadanos),
            ["ÁLVAREZ ANA", "NOVOA RAI", "ÑONTOL BRAYAN", "OCAÑA PEDRO", "ZAVALA LUIS"],
        )
        self.assertLess(clave_orden_alfabetico("Nuñez"), clave_orden_alfabetico("Nuzco"))

    def test_cp15_burbuja_y_seleccion_mismo_resultado(self):
        self.registrar_campo()
        ordenar_expedientes_por_codigo(ascendente=False, guardar=False)
        self.assertEqual(codigos[0], "EXP-2026-0003")
        contador = {"comparaciones": 0, "intercambios": 0}
        ordenar_expedientes_por_codigo_seleccion(guardar=False, contador=contador)
        self.assertEqual(list(codigos), ["EXP-2026-0001", "EXP-2026-0002", "EXP-2026-0003"])
        self.assertEqual(contador["comparaciones"], 3)
        self.assertEqual(folios[0], 18)

    def test_cp16_simulacion_no_altera_el_padron(self):
        self.registrar_campo()
        with open(modelos.ARCHIVO_DATOS, "rb") as archivo:
            antes = archivo.read()
        with contextlib.redirect_stdout(io.StringIO()):
            ejecutar_simulacion_cajamarca()
        with open(modelos.ARCHIVO_DATOS, "rb") as archivo:
            self.assertEqual(archivo.read(), antes)
        self.assertEqual(len(codigos), 3)
        self.assertTrue(os.path.exists(modelos.ARCHIVO_PRUEBAS))
        self.assertEqual(base_activa(), modelos.ARCHIVO_DATOS)

    def test_cp17_actualizar_estado(self):
        self.registrar_campo()
        self.assertTrue(actualizar_estado_expediente("exp-2026-0002", "en evaluacion")[0])
        self.assertEqual(estados[buscar_por_codigo_binaria("EXP-2026-0002")], "EN EVALUACIÓN")
        self.assertFalse(actualizar_estado_expediente("EXP-2026-0002", "EN EVALUACIÓN")[0])
        self.assertTrue(actualizar_estado_expediente("EXP-2026-0002", "ATENDIDO")[0])
        self.assertFalse(actualizar_estado_expediente("EXP-2026-0002", "OBSERVADO")[0])
        self.assertFalse(actualizar_estado_expediente("EXP-2026-0001", "ARCHIVADO")[0])
        self.assertFalse(actualizar_estado_expediente("EXP-2026-0099", "ATENDIDO")[0])

    def test_cp18_persistencia_ida_y_vuelta(self):
        self.registrar_campo()
        actualizar_estado_expediente("EXP-2026-0003", "OBSERVADO")
        for lista in ARREGLOS:
            lista.clear()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cargar_padron(), 3)
        self.assertEqual(estados[codigos.index("EXP-2026-0003")], "OBSERVADO")
        self.assertEqual(ciudadanos[0], "CHILÓN CHUQUIMANGO, JORGE LUIS")

    def test_cp19_migracion_csv_descarta_filas_invalidas(self):
        with open(modelos.ARCHIVO_CSV_ORIGEN, "w", encoding="utf-8") as f:
            f.write(
                "CODIGO;DNI_RUC;CIUDADANO;ASUNTO;AREA_DESTINO;FOLIOS;FECHA_HORA;ESTADO\n"
                "EXP-2026-0001;71458923;CHILON, JORGE;LICENCIA DE OBRA;Gerencia Municipal;18;2026-10-14 08:35:10;REGISTRADO\n"
                "EXP-2026-0002;DATO;INCOMPLETO\n"
                "EXP-2026-0003;7145AB23;PEREZ, ANA;LICENCIA DE OBRA;Gerencia Municipal;5;2026-10-14;REGISTRADO\n"
                "EXP-2026-0001;42891034;REPETIDO, CODIGO;RECLAMO ARBITRIOS;Gerencia Municipal;6;2026-10-14;REGISTRADO\n"
            )
        self.assertEqual(migrar_csv_a_sqlite(), (1, 3))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cargar_padron(), 1)

    def test_cp20_estado_valido_acepta_minusculas(self):
        self.assertEqual(validar_estado("en evaluación"), (True, "EN EVALUACIÓN"))
        self.assertFalse(validar_estado("pendiente")[0])


class TestSeguridadSQLite(BaseConCarpetaTemporal):
    """CP-21 a CP-24: inyección SQL, restricciones CHECK e inyección CSV."""

    def contar(self):
        with closing(conectar()) as con:
            return con.execute("SELECT COUNT(*) FROM expedientes").fetchone()[0]

    def test_cp21_inyeccion_sql_en_el_nombre(self):
        self.registrar_campo()
        ataque = "Robert'); DROP TABLE expedientes; --"
        ok, codigo = insertar_expediente("74892011", ataque, "Prueba de inyeccion SQL", 0, 1)
        self.assertTrue(ok)
        self.assertEqual(self.contar(), 4)
        with closing(conectar()) as con:
            guardado = con.execute("SELECT ciudadano FROM expedientes WHERE codigo = ?", (codigo,)).fetchone()[0]
        self.assertEqual(guardado, ataque.upper())

    def test_cp22_inyeccion_sql_en_codigo_y_estado(self):
        self.registrar_campo()
        for ataque in ["' OR '1'='1", "EXP-2026-0001' OR 1=1 --", "x'; DELETE FROM expedientes; --"]:
            self.assertEqual(buscar_por_codigo_binaria(ataque), -1)
            self.assertFalse(actualizar_estado_expediente(ataque, "ATENDIDO")[0])
        with closing(conectar()) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM expedientes WHERE estado = 'ATENDIDO'").fetchone()[0], 0)
        self.assertEqual(self.contar(), 3)

    def test_cp23_restricciones_check_de_la_base(self):
        self.registrar_campo()
        for sql in [
            "UPDATE expedientes SET folios = 999",
            "UPDATE expedientes SET estado = 'BORRADO'",
            "UPDATE expedientes SET dni_ruc = '12AB5678'",
            "UPDATE expedientes SET area = 'Otra'",
        ]:
            with self.assertRaises(sqlite3.IntegrityError):
                with closing(conectar()) as con, con:
                    con.execute(sql)
        ok, _ = insertar_expediente("71458923", "N" * 300, "Asunto de prueba largo", 0, 1)
        self.assertFalse(ok)
        self.assertEqual((len(codigos), self.contar()), (3, 3))

    def test_cp24_exportacion_neutraliza_formulas(self):
        insertar_expediente("71458923", '=HYPERLINK("http://malo.com","clic")', "Asunto de prueba largo", 0, 1)
        insertar_expediente("71458923", "@SUMA(A1:A9) prueba", "+Asunto con signo", 0, 1)
        self.assertTrue(exportar_csv())
        with open(modelos.ARCHIVO_EXPORTACION, encoding="utf-8-sig") as f:
            contenido = f.read()
        self.assertIn("'=HYPERLINK", contenido)
        self.assertIn("'@SUMA", contenido)
        self.assertIn("'+ASUNTO", contenido)


class TestEntradasMaliciosas(unittest.TestCase):
    """CP-25 a CP-27: entradas Unicode raras, caracteres de control y robustez del menú consola."""

    def test_cp25_digitos_unicode_rechazados_sin_error(self):
        for raro in ["７１４５８９２３", "٧١٤٥٨٩٢٣", "7145892³", "²"]:
            self.assertFalse(validar_dni_o_ruc(raro)[0], raro)
        for raro in ["²", "１０", "٣", "99999"]:
            self.assertEqual(validar_folios(raro), (False, 0), raro)
            self.assertFalse(validar_opcion_area(raro)[0], raro)
        self.assertEqual(generar_codigo_expediente(["EXP-2026-000²"], 2026), "EXP-2026-0001")
        self.assertEqual(neutralizar_formula_csv("＝SUMA(1;1)"), "'＝SUMA(1;1)")

    def test_cp26_largos_control_y_letras(self):
        self.assertFalse(validar_nombre_ciudadano("A" * 121)[0])
        self.assertTrue(validar_nombre_ciudadano("A" * 120)[0])
        self.assertFalse(validar_asunto("B" * 251)[0])
        self.assertFalse(validar_nombre_ciudadano("!!!!! ?????")[0])
        self.assertEqual(validar_nombre_ciudadano("Ana\x1b[2J\x07 Ruiz\u200b")[1], "ANA [2J RUIZ")

    def test_cp27_el_menu_no_se_cae_con_entradas_raras(self):
        entradas = "\n".join([
            "²", "abc", "-1", "99",
            "1", "71458923", "Ana Ruiz Perez", "Licencia de funcionamiento", "²",
            "1", "71458923", "Ana Ruiz Perez", "Licencia de funcionamiento", "1", "³",
            "4", "EXP-2026-0001", "²",
            "4", "' OR '1'='1", "2",
            "3", "x' OR 1=1 --",
            "0",
        ]) + "\n"
        raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run(
                [sys.executable, os.path.join(raiz, "main.py"), "--consola"],
                input=entradas,
                cwd=tmp,
                capture_output=True,
                text=True,
                timeout=60,
            )
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stdout + r.stderr)
        self.assertIn("Cerrando sistema", r.stdout)


class TestEntregaFinalTresCapas(BaseConCarpetaTemporal):
    """CP-28 a CP-32: autenticación, eliminación sincronizada, auditoría, JSON/CSV y servidor HTTP."""

    def test_cp28_login_roles_e_inyeccion_sql(self):
        creados = inicializar_usuarios_por_defecto()
        self.assertEqual(creados, 2)

        ok_admin, tok_admin, user_admin = iniciar_sesion("admin", "admin123")
        self.assertTrue(ok_admin)
        self.assertEqual(user_admin["rol"], "ADMIN")
        self.assertEqual(validar_token(tok_admin)["username"], "admin")

        ok_op, tok_op, user_op = iniciar_sesion("operador", "operador123")
        self.assertTrue(ok_op)
        self.assertEqual(user_op["rol"], "OPERADOR")
        self.assertEqual(validar_token(tok_op)["rol"], "OPERADOR")

        # Contraseña incorrecta e inyección SQL en login
        self.assertFalse(iniciar_sesion("admin", "incorrecta")[0])
        self.assertFalse(iniciar_sesion("' OR '1'='1", "' OR '1'='1")[0])
        self.assertFalse(iniciar_sesion("admin' --", "cualquiera")[0])

        with closing(conectar()) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0], 2)

    def test_cp29_eliminar_expediente_sincronizado_y_permisos(self):
        self.registrar_campo()

        # OPERADOR no puede eliminar
        ok_op, msg_op = eliminar_expediente("EXP-2026-0002", usuario="operador", rol="OPERADOR")
        self.assertFalse(ok_op)
        self.assertIn("ADMIN", msg_op)
        self.assertEqual(len(codigos), 3)

        # ADMIN sí puede eliminar y sincroniza los 8 arreglos paralelos y SQLite
        ok_adm, _ = eliminar_expediente("EXP-2026-0002", usuario="admin", rol="ADMIN")
        self.assertTrue(ok_adm)
        self.assertTrue(all(len(arr) == 2 for arr in ARREGLOS))
        self.assertEqual(list(codigos), ["EXP-2026-0001", "EXP-2026-0003"])
        self.assertEqual(list(folios), [18, 24])
        with closing(conectar()) as con:
            total_bd = con.execute("SELECT COUNT(*) FROM expedientes").fetchone()[0]
            existe = con.execute(
                "SELECT COUNT(*) FROM expedientes WHERE codigo = ?", ("EXP-2026-0002",)
            ).fetchone()[0]
        self.assertEqual(total_bd, 2)
        self.assertEqual(existe, 0)

    def test_cp30_auditoria_sqlite_cuatro_acciones(self):
        ok, codigo = insertar_expediente(
            "71458923", "Chilón Chuquimango, Jorge Luis", "Licencia de Edificación", 0, 18, usuario="admin"
        )
        self.assertTrue(ok)
        self.assertEqual(buscar_por_codigo_binaria(codigo, usuario="operador"), 0)
        self.assertEqual(buscar_por_dni_secuencial("71458923", usuario="operador"), [0])
        self.assertTrue(actualizar_estado_expediente(codigo, "EN EVALUACIÓN", usuario="operador")[0])
        self.assertTrue(eliminar_expediente(codigo, usuario="admin", rol="ADMIN")[0])

        registros = listar_auditoria(limite=50)
        acciones = {r["accion"] for r in registros}
        for obligatoria in ("INSERTAR", "MODIFICAR", "ELIMINAR", "BUSCAR"):
            self.assertIn(obligatoria, acciones)
        for r in registros:
            self.assertTrue(bool(r["usuario"]))
            self.assertTrue(bool(r["fecha_hora"]))
            self.assertTrue(bool(r["detalle"]))

        with open(modelos.ARCHIVO_AUDITORIA, encoding="utf-8") as f_log:
            contenido_log = f_log.read()
        for obligatoria in ("INSERTAR", "MODIFICAR", "ELIMINAR", "BUSCAR"):
            self.assertIn(f"[{obligatoria}]", contenido_log)

    def test_cp31_exportacion_json_y_csv_owasp(self):
        insertar_expediente("71458923", '=HYPERLINK("http://malo.com","ver")', "+Asunto con formula", 0, 5)
        self.assertTrue(exportar_json(usuario="admin"))
        self.assertTrue(exportar_csv(usuario="admin"))

        with open(modelos.ARCHIVO_EXPORTACION_JSON, encoding="utf-8") as f_json:
            data = json.load(f_json)
        self.assertEqual(data["total"], 1)
        self.assertEqual(len(data["expedientes"]), 1)
        self.assertEqual(data["expedientes"][0]["dni_ruc"], "71458923")

        with open(modelos.ARCHIVO_EXPORTACION, encoding="utf-8-sig") as f_csv:
            contenido_csv = f_csv.read()
        self.assertIn("'=HYPERLINK", contenido_csv)
        self.assertIn("'+ASUNTO", contenido_csv)

    def test_cp32_servidor_http_401_y_413(self):
        inicializar_usuarios_por_defecto()
        servidor = ThreadingHTTPServer(("127.0.0.1", 0), MesaPartesHandler)
        puerto = servidor.server_address[1]
        hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
        hilo.start()
        try:
            # Ruta protegida sin token -> 401
            with self.assertRaises(urllib.error.HTTPError) as ctx_401:
                urllib.request.urlopen(f"http://127.0.0.1:{puerto}/api/expedientes", timeout=5)
            self.assertEqual(ctx_401.exception.code, 401)

            # Petición mayor a 16 KB -> 413
            cuerpo_grande = b"x" * (16 * 1024 + 64)
            peticion = urllib.request.Request(
                f"http://127.0.0.1:{puerto}/api/login",
                data=cuerpo_grande,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx_413:
                urllib.request.urlopen(peticion, timeout=5)
            self.assertEqual(ctx_413.exception.code, 413)
        finally:
            servidor.shutdown()
            servidor.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
