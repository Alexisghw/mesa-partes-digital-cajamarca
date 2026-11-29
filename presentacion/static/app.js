"use strict";

/*
 * CAPA DE PRESENTACIÓN — CLIENTE WEB (JavaScript puro, sin librerías externas)
 * Seguridad: todo texto dinámico se inserta usando textContent (nunca innerHTML)
 * para prevenir ataques XSS.
 */

const estadoApp = {
  token: sessionStorage.getItem("mp_token") || "",
  usuario: null,
  areas: [],
  estados: [],
};

// Referencias DOM
const vistaLogin = document.getElementById("vista-login");
const vistaApp = document.getElementById("vista-app");
const formLogin = document.getElementById("form-login");
const loginUser = document.getElementById("login-user");
const loginPass = document.getElementById("login-pass");
const loginError = document.getElementById("login-error");
const userNombre = document.getElementById("user-nombre");
const userRol = document.getElementById("user-rol");
const alertaGlobal = document.getElementById("alerta-global");

const formExpediente = document.getElementById("form-expediente");
const expDni = document.getElementById("exp-dni");
const expCiudadano = document.getElementById("exp-ciudadano");
const expAsunto = document.getElementById("exp-asunto");
const expArea = document.getElementById("exp-area");
const expFolios = document.getElementById("exp-folios");

const buscarCodigo = document.getElementById("buscar-codigo");
const buscarDni = document.getElementById("buscar-dni");
const resumenTabla = document.getElementById("resumen-tabla");
const tablaExpedientesBody = document.getElementById("tabla-expedientes-body");

const filtroAuditoria = document.getElementById("filtro-auditoria");
const tablaAuditoriaBody = document.getElementById("tabla-auditoria-body");

const kpiGrid = document.getElementById("kpi-grid");
const resumenBinaria = document.getElementById("resumen-binaria");
const tablaBinariaBody = document.getElementById("tabla-binaria-body");
const tablaAlgoritmosBody = document.getElementById("tabla-algoritmos-body");

function mostrarAlerta(mensaje, esError = false) {
  alertaGlobal.textContent = mensaje;
  alertaGlobal.className = "alerta " + (esError ? "alerta-error" : "alerta-ok");
  alertaGlobal.classList.remove("oculto");
}

function ocultarAlerta() {
  alertaGlobal.classList.add("oculto");
}

function limpiarElemento(nodo) {
  while (nodo.firstChild) {
    nodo.removeChild(nodo.firstChild);
  }
}

function crearCelda(texto) {
  const td = document.createElement("td");
  td.textContent = String(texto);
  return td;
}

function claseEstado(estado) {
  if (estado === "EN EVALUACIÓN") return "estado-EN_EVALUACION";
  return "estado-" + estado;
}

async function apiFetch(ruta, opciones = {}) {
  const headers = Object.assign({}, opciones.headers || {});
  if (estadoApp.token) {
    headers["Authorization"] = "Bearer " + estadoApp.token;
  }
  if (opciones.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const resp = await fetch(ruta, Object.assign({}, opciones, { headers }));
  if (resp.status === 401 && ruta !== "/api/login") {
    cerrarVistaApp();
    throw new Error("Su sesión expiró. Inicie sesión nuevamente.");
  }
  return resp;
}

function mostrarVistaLogin() {
  vistaApp.classList.add("oculto");
  vistaLogin.classList.remove("oculto");
}

function cerrarVistaApp() {
  estadoApp.token = "";
  estadoApp.usuario = null;
  sessionStorage.removeItem("mp_token");
  mostrarVistaLogin();
}

function poblarAreasSelect() {
  limpiarElemento(expArea);
  estadoApp.areas.forEach((nombreArea, idx) => {
    const opt = document.createElement("option");
    opt.value = String(idx);
    opt.textContent = (idx + 1) + ". " + nombreArea;
    expArea.appendChild(opt);
  });
}

async function iniciarApp() {
  try {
    const resp = await apiFetch("/api/me");
    const data = await resp.json();
    if (!resp.ok || !data.ok) {
      cerrarVistaApp();
      return;
    }
    estadoApp.usuario = data.usuario;
    estadoApp.areas = data.areas || [];
    estadoApp.estados = data.estados || [];

    userNombre.textContent = estadoApp.usuario.nombre_completo + " (" + estadoApp.usuario.username + ")";
    userRol.textContent = estadoApp.usuario.rol;
    poblarAreasSelect();

    vistaLogin.classList.add("oculto");
    vistaApp.classList.remove("oculto");
    ocultarAlerta();
    await cargarExpedientes();
  } catch (err) {
    cerrarVistaApp();
  }
}

// ---------------------------------------------------------------------------
// EXPEDIENTES (CRUD, BÚSQUEDA Y ORDENAMIENTO)
// ---------------------------------------------------------------------------
async function cargarExpedientes(queryString = "") {
  const resp = await apiFetch("/api/expedientes" + queryString);
  const data = await resp.json();
  if (!resp.ok || !data.ok) {
    mostrarAlerta(data.error || "No se pudo cargar el padrón.", true);
    return;
  }
  renderizarExpedientes(data.expedientes || [], data.modo, data.posicion);
}

function renderizarExpedientes(lista, modo, posicion) {
  limpiarElemento(tablaExpedientesBody);
  const esAdmin = estadoApp.usuario && estadoApp.usuario.rol === "ADMIN";

  if (modo === "binaria") {
    resumenTabla.textContent = lista.length
      ? "Búsqueda binaria O(log2 n): expediente hallado en la posición " + posicion + "."
      : "Búsqueda binaria O(log2 n): no se encontró ningún expediente con ese código.";
  } else if (modo === "secuencial") {
    resumenTabla.textContent = "Búsqueda secuencial O(n): " + lista.length + " coincidencia(s).";
  } else {
    resumenTabla.textContent = "Total de expedientes en padrón: " + lista.length;
  }

  if (lista.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 9;
    td.textContent = "No hay expedientes para mostrar.";
    tr.appendChild(td);
    tablaExpedientesBody.appendChild(tr);
    return;
  }

  lista.forEach((exp) => {
    const tr = document.createElement("tr");
    tr.appendChild(crearCelda(exp.codigo));
    tr.appendChild(crearCelda(exp.dni_ruc));
    tr.appendChild(crearCelda(exp.ciudadano));
    tr.appendChild(crearCelda(exp.asunto));
    tr.appendChild(crearCelda(exp.area));
    tr.appendChild(crearCelda(exp.folios));
    tr.appendChild(crearCelda(exp.fecha_hora));

    const tdEstado = document.createElement("td");
    const spanBadge = document.createElement("span");
    spanBadge.className = "estado-badge " + claseEstado(exp.estado);
    spanBadge.textContent = exp.estado;
    tdEstado.appendChild(spanBadge);
    tr.appendChild(tdEstado);

    const tdAcc = document.createElement("td");
    const cont = document.createElement("div");
    cont.className = "accion-celda";

    if (exp.estado !== "ATENDIDO") {
      const sel = document.createElement("select");
      estadoApp.estados.forEach((est) => {
        const opt = document.createElement("option");
        opt.value = est;
        opt.textContent = est;
        if (est === exp.estado) opt.selected = true;
        sel.appendChild(opt);
      });
      const btnEst = document.createElement("button");
      btnEst.type = "button";
      btnEst.className = "btn btn-outline btn-sm";
      btnEst.textContent = "Guardar";
      btnEst.addEventListener("click", () => actualizarEstado(exp.codigo, sel.value));
      cont.appendChild(sel);
      cont.appendChild(btnEst);
    }

    if (esAdmin) {
      const btnDel = document.createElement("button");
      btnDel.type = "button";
      btnDel.className = "btn btn-danger btn-sm";
      btnDel.textContent = "Eliminar";
      btnDel.addEventListener("click", () => eliminarExpedienteWeb(exp.codigo));
      cont.appendChild(btnDel);
    }

    tdAcc.appendChild(cont);
    tr.appendChild(tdAcc);
    tablaExpedientesBody.appendChild(tr);
  });
}

async function actualizarEstado(codigo, nuevoEstado) {
  ocultarAlerta();
  const resp = await apiFetch("/api/expedientes/" + encodeURIComponent(codigo) + "/estado", {
    method: "PUT",
    body: JSON.stringify({ estado: nuevoEstado }),
  });
  const data = await resp.json();
  if (!resp.ok || !data.ok) {
    mostrarAlerta(data.error || "No se pudo actualizar el estado.", true);
    return;
  }
  mostrarAlerta("Estado actualizado: " + data.mensaje, false);
  await cargarExpedientes();
}

async function eliminarExpedienteWeb(codigo) {
  const confirmado = window.confirm(
    "¿Está seguro de eliminar el expediente " + codigo + "? Esta acción actualiza los 8 arreglos paralelos y SQLite."
  );
  if (!confirmado) return;
  ocultarAlerta();
  const resp = await apiFetch("/api/expedientes/" + encodeURIComponent(codigo), {
    method: "DELETE",
  });
  const data = await resp.json();
  if (!resp.ok || !data.ok) {
    mostrarAlerta(data.error || "No se pudo eliminar el expediente.", true);
    return;
  }
  mostrarAlerta(data.mensaje, false);
  await cargarExpedientes();
}

async function descargarExportacion(tipo) {
  ocultarAlerta();
  const ruta = tipo === "csv" ? "/api/exportar/csv" : "/api/exportar/json";
  const nombre = tipo === "csv" ? "expedientes_exportados.csv" : "expedientes_exportados.json";
  const resp = await apiFetch(ruta);
  if (!resp.ok) {
    mostrarAlerta("No se pudo descargar el archivo de exportación.", true);
    return;
  }
  const blob = await resp.blob();
  const url = URL.createObjectURL(blob);
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = nombre;
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  URL.revokeObjectURL(url);
  mostrarAlerta("Archivo " + nombre + " descargado correctamente.", false);
}

// ---------------------------------------------------------------------------
// AUDITORÍA EN VIVO
// ---------------------------------------------------------------------------
async function cargarAuditoria() {
  const accion = filtroAuditoria.value;
  const qs = accion ? "?accion=" + encodeURIComponent(accion) + "&limite=100" : "?limite=100";
  const resp = await apiFetch("/api/auditoria" + qs);
  const data = await resp.json();
  if (!resp.ok || !data.ok) {
    mostrarAlerta(data.error || "No se pudo cargar la auditoría.", true);
    return;
  }
  limpiarElemento(tablaAuditoriaBody);
  const registros = data.registros || [];
  if (registros.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 5;
    td.textContent = "Sin registros de auditoría para el filtro seleccionado.";
    tr.appendChild(td);
    tablaAuditoriaBody.appendChild(tr);
    return;
  }
  registros.forEach((r) => {
    const tr = document.createElement("tr");
    tr.appendChild(crearCelda(r.id));
    tr.appendChild(crearCelda(r.fecha_hora));
    tr.appendChild(crearCelda(r.usuario));
    tr.appendChild(crearCelda(r.accion));
    tr.appendChild(crearCelda(r.detalle));
    tablaAuditoriaBody.appendChild(tr);
  });
}

// ---------------------------------------------------------------------------
// REPORTES RECURSIVOS Y COMPARACIÓN DE ALGORITMOS
// ---------------------------------------------------------------------------
async function cargarReportes() {
  const resp = await apiFetch("/api/reportes");
  const data = await resp.json();
  if (!resp.ok || !data.ok) {
    mostrarAlerta(data.error || "No se pudieron cargar los reportes.", true);
    return;
  }

  // 1. KPIs recursivos
  limpiarElemento(kpiGrid);
  const rep = data.reporte_recursivo;
  const tarjetas = [
    ["Total Expedientes", rep.total_expedientes],
    ["Folios (Suma Recursiva)", rep.total_folios],
  ];
  Object.keys(rep.por_estado || {}).forEach((est) => {
    tarjetas.push([est, rep.por_estado[est]]);
  });
  tarjetas.forEach(([etiqueta, valor]) => {
    const div = document.createElement("div");
    div.className = "kpi-card";
    const lbl = document.createElement("div");
    lbl.className = "kpi-label";
    lbl.textContent = etiqueta;
    const val = document.createElement("div");
    val.className = "kpi-value";
    val.textContent = String(valor);
    div.appendChild(lbl);
    div.appendChild(val);
    kpiGrid.appendChild(div);
  });

  // 2. Iterativa vs Recursiva
  const cb = data.comparacion_busqueda;
  resumenBinaria.textContent =
    "n = " + cb.n + " expedientes | Máximo teórico ⌈log2(n+1)⌉ = " + cb.maximo_teorico +
    " revisiones | Resultado: " + (cb.todos_iguales ? "Equivalentes" : "Con diferencias");
  limpiarElemento(tablaBinariaBody);
  (cb.filas || []).forEach((f) => {
    const tr = document.createElement("tr");
    tr.appendChild(crearCelda(f.codigo));
    tr.appendChild(crearCelda(f.pos_iterativa));
    tr.appendChild(crearCelda(f.pos_recursiva));
    tr.appendChild(crearCelda(f.rev_iterativa));
    tr.appendChild(crearCelda(f.rev_recursiva));
    tr.appendChild(crearCelda(f.equivalente ? "Sí" : "NO"));
    tablaBinariaBody.appendChild(tr);
  });

  // 3. Burbuja vs Selección
  limpiarElemento(tablaAlgoritmosBody);
  (data.comparacion_ordenamiento || []).forEach((f) => {
    const tr = document.createElement("tr");
    tr.appendChild(crearCelda(f.n));
    tr.appendChild(crearCelda(f.caso));
    tr.appendChild(crearCelda(f.burbuja_comp));
    tr.appendChild(crearCelda(f.burbuja_inter));
    tr.appendChild(crearCelda(f.seleccion_comp));
    tr.appendChild(crearCelda(f.seleccion_inter));
    tr.appendChild(crearCelda(f.teorico));
    tablaAlgoritmosBody.appendChild(tr);
  });
}

// ---------------------------------------------------------------------------
// EVENTOS
// ---------------------------------------------------------------------------
formLogin.addEventListener("submit", async (e) => {
  e.preventDefault();
  loginError.classList.add("oculto");
  try {
    const resp = await apiFetch("/api/login", {
      method: "POST",
      body: JSON.stringify({
        username: loginUser.value.trim(),
        password: loginPass.value,
      }),
    });
    const data = await resp.json();
    if (!resp.ok || !data.ok) {
      loginError.textContent = data.error || "Credenciales inválidas.";
      loginError.classList.remove("oculto");
      return;
    }
    estadoApp.token = data.token;
    sessionStorage.setItem("mp_token", data.token);
    loginPass.value = "";
    await iniciarApp();
  } catch (err) {
    loginError.textContent = "No se pudo conectar con el servidor.";
    loginError.classList.remove("oculto");
  }
});

document.getElementById("btn-logout").addEventListener("click", async () => {
  try {
    await apiFetch("/api/logout", { method: "POST" });
  } catch (_) {}
  cerrarVistaApp();
});

formExpediente.addEventListener("submit", async (e) => {
  e.preventDefault();
  ocultarAlerta();
  const payload = {
    dni_ruc: expDni.value.trim(),
    ciudadano: expCiudadano.value.trim(),
    asunto: expAsunto.value.trim(),
    area_idx: Number(expArea.value),
    folios: Number(expFolios.value),
  };
  const resp = await apiFetch("/api/expedientes", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  const data = await resp.json();
  if (!resp.ok || !data.ok) {
    mostrarAlerta(data.error || "No se pudo registrar el expediente.", true);
    return;
  }
  mostrarAlerta("Expediente registrado con código " + data.codigo + ".", false);
  formExpediente.reset();
  expFolios.value = "1";
  await cargarExpedientes();
});

document.getElementById("btn-buscar-codigo").addEventListener("click", () => {
  ocultarAlerta();
  const q = buscarCodigo.value.trim();
  if (!q) {
    mostrarAlerta("Ingrese un código para la búsqueda binaria.", true);
    return;
  }
  cargarExpedientes("?codigo=" + encodeURIComponent(q));
});

document.getElementById("btn-buscar-dni").addEventListener("click", () => {
  ocultarAlerta();
  const q = buscarDni.value.trim();
  if (!q) {
    mostrarAlerta("Ingrese un DNI o RUC para la búsqueda secuencial.", true);
    return;
  }
  cargarExpedientes("?dni=" + encodeURIComponent(q));
});

document.getElementById("btn-orden-codigo").addEventListener("click", () => {
  ocultarAlerta();
  cargarExpedientes("?orden=codigo");
});

document.getElementById("btn-orden-ciudadano").addEventListener("click", () => {
  ocultarAlerta();
  cargarExpedientes("?orden=ciudadano");
});

document.getElementById("btn-mostrar-todos").addEventListener("click", () => {
  ocultarAlerta();
  buscarCodigo.value = "";
  buscarDni.value = "";
  cargarExpedientes();
});

document.getElementById("btn-export-csv").addEventListener("click", () => descargarExportacion("csv"));
document.getElementById("btn-export-json").addEventListener("click", () => descargarExportacion("json"));

document.getElementById("btn-refrescar-auditoria").addEventListener("click", cargarAuditoria);
filtroAuditoria.addEventListener("change", cargarAuditoria);
document.getElementById("btn-refrescar-reportes").addEventListener("click", cargarReportes);

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const objetivo = btn.dataset.tab;
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
    document.querySelectorAll(".tab-panel").forEach((panel) => {
      panel.classList.toggle("oculto", panel.id !== "tab-" + objetivo);
    });
    ocultarAlerta();
    if (objetivo === "expedientes") cargarExpedientes();
    if (objetivo === "auditoria") cargarAuditoria();
    if (objetivo === "reportes") cargarReportes();
  });
});

// Arranque automático si ya había sesión activa
if (estadoApp.token) {
  iniciarApp();
} else {
  mostrarVistaLogin();
}
