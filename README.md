# Sistema de Mesa de Partes Digital — Municipalidad Distrital de Los Baños del Inca (Cajamarca)

**Versión:** v1.2 (Entrega Final — Arquitectura en 3 Capas + Interfaz Web)  
**Curso:** Fundamentos de Programación (CIIN1205P) — Universidad Privada del Norte (UPN) - Sede Cajamarca  
**Docente:** Ing. Edwuard Jhonatan Pereda Cabanillas  
**Normativa:** Ley N.° 31170 y Decreto Legislativo N.° 1412 (Ley de Gobierno Digital)

## Descripción del Proyecto
Prototipo funcional desarrollado **100 % con la librería estándar de Python 3** (sin Flask ni paquetes externos) y HTML/CSS/JavaScript puro. Implementa registro, validación, búsqueda binaria O(log₂ n) iterativa y recursiva, búsqueda secuencial O(n) por DNI/RUC, ordenamiento Burbuja Mejorado y Selección sobre **8 arreglos paralelos sincronizados**, eliminación sincronizada controlada por rol, autenticación con contraseñas hasheadas, auditoría completa en SQLite y archivo `.log`, y una interfaz web REST sobre `http.server`.

## Arquitectura en 3 Capas
| Ruta | Capa | Responsabilidad |
|---|---|---|
| `datos/modelos.py` | Datos | Constantes del sistema y los 8 arreglos paralelos sincronizados |
| `datos/persistencia.py` | Datos | Base SQLite con 3 tablas (`expedientes`, `usuarios`, `auditoria`), migración CSV, exportación CSV/JSON y bitácora `.log` |
| `negocio/validacion.py` | Negocio | Validación de DNI/RUC, nombre, asunto, folios (1–500), área (1–6), estado, credenciales y neutralización OWASP CSV |
| `negocio/autenticacion.py` | Negocio | Hashing PBKDF2-HMAC-SHA256 (`hashlib`), usuarios por defecto y sesiones por token en memoria |
| `negocio/algoritmos.py` | Negocio | Inserción, actualización de estado, `eliminar_expediente` sincronizado, Burbuja Mejorado, Selección y búsquedas |
| `negocio/recursividad.py` | Negocio | Búsqueda binaria recursiva, suma y conteo divide y vencerás, y tabla iterativa vs. recursiva |
| `negocio/analisis.py` | Negocio | Comparación experimental de comparaciones e intercambios: Burbuja Mejorado vs. Selección |
| `presentacion/servidor.py` | Presentación | Servidor `ThreadingHTTPServer` (`http://127.0.0.1:8000`) con API REST en JSON y archivos estáticos |
| `presentacion/static/` | Presentación | Interfaz web (`index.html`, `styles.css`, `app.js`): Login, CRUD, Auditoría, Reportes y Exportación |
| `presentacion/interfaz.py` | Presentación | Menú interactivo por consola (respaldo por teclado) |
| `main.py` | Raíz | Punto de entrada único (web, `--consola` y `--auto`) |
| `pruebas.py` | Raíz | Simulación automática de 7 fases en base de prueba aislada |
| `tests/test_mesa_partes.py` | Pruebas | 32 pruebas automáticas (`CP-01` a `CP-32`) con `unittest` |

## Cuentas de Demostración
Se crean automáticamente en la tabla `usuarios` de SQLite al iniciar el sistema:

| Usuario | Contraseña | Rol | Permisos |
|---|---|---|---|
| `admin` | `admin123` | `ADMIN` | Acceso completo (registrar, buscar, ordenar, cambiar estado, **eliminar**, auditar, exportar) |
| `operador` | `operador123` | `OPERADOR` | Registrar, buscar, ordenar, cambiar estado, auditar y exportar (**no puede eliminar**) |

## Cómo Ejecutar
Requiere Python 3.10 o superior (sin dependencias externas):

```bash
python main.py                           # Inicia la interfaz web en http://127.0.0.1:8000
python main.py --consola                 # Abre el menú interactivo por teclado (respaldo)
python main.py --auto                    # Ejecuta la simulación automática de campo
python -m unittest discover -s tests -v  # Ejecuta las 32 pruebas automáticas (CP-01 a CP-32)
```

## Medidas de Seguridad Básicas
- **Consultas SQL parametrizadas (`?`) y restricciones `CHECK`:** previenen inyección SQL y validan integridad directamente en SQLite (tablas `expedientes`, `usuarios` y `auditoria`).
- **Autenticación y control de acceso:** contraseñas hasheadas con `hashlib.pbkdf2_hmac('sha256')` + salt aleatorio, tokens `Bearer` en memoria y verificación de rol `ADMIN` para eliminar.
- **Protección contra datos infinitos:** límite máximo de **16 KB** en peticiones HTTP (`413 Payload Too Large`), atributos `maxlength` en HTML y límites estrictos en `negocio/validacion.py`.
- **Prevención de XSS:** el cliente `app.js` inserta todo contenido dinámico únicamente con `textContent` (nunca `innerHTML`).
- **Inyección CSV (OWASP):** al exportar para Excel se antepone un apóstrofo a valores que inicien en `=`, `+`, `-`, `@` o variantes de ancho completo.
- **Estabilidad ante fallos:** manejo centralizado `try/except` en la API y la consola para evitar caídas y registrar errores en auditoría.
