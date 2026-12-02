(() => {
  const dashboard = document.getElementById('dashboardEjecutivo');
  const mensaje = document.getElementById('mensajeEjecutivo');
  const filas = document.getElementById('filasDelegaciones');
  const porcentajeGlobal = document.getElementById('cumplimientoGlobal');
  const porcentajeEsperado = document.getElementById('porcentajeEsperado');
  const periodo = document.getElementById('periodoEjecutivo');
  const filtro = document.getElementById('filtroDelegacion');
  const totales = document.getElementById('totalesGlobales');
  const detalle = document.getElementById('detalleDelegaciones');
  let opcionesCargadas = false;

  const TG = window.TerriiaGraficos;
  const graficos = {};
  const TEXTO_SIN_APROBADAS = 'Aún no hay actividades aprobadas en este período';

  function renderGraficos(r) {
    if (!TG) return;
    const panel = document.getElementById('graficosEjecutivo');
    const sinChart = typeof Chart === 'undefined' || !TG;
    const num = (v) => Number(v).toLocaleString('es-CL', { maximumFractionDigits: 2 });

    // Cumplimiento por delegación (semáforo según la API).
    const dels = r.delegaciones;
    const cvCump = document.getElementById('graficoCumplimiento');
    TG.tablaResumen(cvCump, 'Cumplimiento por delegación', ['Delegación', 'Cumplimiento', 'Semáforo'],
      dels.map((d) => [`${d.codigo} · ${d.nombre}`, TG.fmtPct(d.cumplimiento_pct), d.color_semaforo]));
    const hayCump = dels.length > 0 && dels.some((d) => Number(d.cumplimiento_pct) > 0);
    if (!sinChart && TG.vacio(cvCump, hayCump, dels.length ? TEXTO_SIN_APROBADAS : 'No hay delegaciones para mostrar.')) {
      const datasets = TG.datasetsCumplimiento({
        etiqueta: 'Cumplimiento', valores: dels.map((d) => Number(d.cumplimiento_pct)),
        colorBarras: dels.map((d) => TG.colorSemaforo(d.color_semaforo)),
        detalles: dels.map((d) => `${d.codigo} · ${d.nombre}: ${TG.fmtPct(d.cumplimiento_pct)}`),
        esperado: Number(r.porcentaje_esperado),
      });
      graficos.cumplimiento = TG.crearOActualizar(graficos.cumplimiento, cvCump, {
        type: 'bar', data: { labels: dels.map((d) => d.codigo), datasets }, options: TG.opcionesBarras({ porcentaje: true }),
      });
    }

    // Solicitudes por estado.
    const estados = r.volumen_global.por_estado;
    const cvEst = document.getElementById('graficoEstados');
    const totalEst = estados.reduce((a, e) => a + Number(e.cantidad), 0);
    TG.tablaResumen(cvEst, 'Solicitudes por estado', ['Estado', 'Cantidad', '% del total'],
      estados.map((e) => [e.etiqueta, num(e.cantidad), TG.fmtPct(totalEst ? (Number(e.cantidad) / totalEst) * 100 : 0)]));
    if (!sinChart && TG.vacio(cvEst, totalEst > 0, 'Aún no hay solicitudes en este período')) {
      const datasets = [{ data: estados.map((e) => Number(e.cantidad)), backgroundColor: TG.paleta(estados.length) }];
      graficos.estados = TG.crearOActualizar(graficos.estados, cvEst, {
        type: 'doughnut', data: { labels: estados.map((e) => e.etiqueta), datasets }, options: TG.opcionesTorta(),
      });
    }

    // Solicitudes por área.
    const areas = r.volumen_global.por_area.filter((a) => a.clave || a.cantidad);
    const cvAreas = document.getElementById('graficoAreas');
    const totalAreas = areas.reduce((a, e) => a + Number(e.cantidad), 0);
    TG.tablaResumen(cvAreas, 'Solicitudes por área', ['Área', 'Cantidad', '% del total'],
      areas.map((a) => [a.etiqueta, num(a.cantidad), TG.fmtPct(totalAreas ? (Number(a.cantidad) / totalAreas) * 100 : 0)]));
    if (!sinChart && TG.vacio(cvAreas, totalAreas > 0, 'Aún no hay solicitudes en este período')) {
      const opciones = TG.opcionesBarras({ porcentaje: false, leyenda: false });
      opciones.plugins.tooltip.callbacks.label = (item) => {
        const p = totalAreas ? (Number(item.parsed.y) / totalAreas) * 100 : 0;
        return `${num(item.parsed.y)} · ${TG.fmtPct(p)} del total`;
      };
      const datasets = [{ type: 'bar', label: 'Solicitudes', data: areas.map((a) => Number(a.cantidad)),
        backgroundColor: TG.colores().rojo, mostrarValor: true, formatoValor: (v) => num(v) }];
      graficos.areas = TG.crearOActualizar(graficos.areas, cvAreas, {
        type: 'bar', data: { labels: areas.map((a) => a.etiqueta), datasets }, options: opciones,
      });
    }
    panel.hidden = false;
  }

  function esc(valor) {
    return String(valor ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
  }

  function bloqueVolumen(volumen, indicadores) {
    const estados = volumen.por_estado
      .map((e) => `<li>${esc(e.etiqueta)}: <strong>${esc(e.cantidad)}</strong></li>`).join('');
    const areas = volumen.por_area
      .filter((a) => a.clave || a.cantidad)
      .map((a) => `<li>${esc(a.etiqueta)}: <strong>${esc(a.cantidad)}</strong></li>`).join('');
    const ultimo = indicadores.fecha_ultimo_ingreso
      ? fecha(indicadores.fecha_ultimo_ingreso) : 'Sin ingresos';
    const dias = indicadores.dias_desde_ultimo_ingreso === null
      ? '—' : indicadores.dias_desde_ultimo_ingreso;
    const promedio = Number(indicadores.promedio_ingresos_diarios)
      .toLocaleString('es-CL', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    return `<div class="ejecutivo-tarjeta"><h3>Por estado (total ${esc(volumen.total)})</h3><ul>${estados}</ul></div>`
      + `<div class="ejecutivo-tarjeta"><h3>Por área</h3><ul>${areas}</ul></div>`
      + '<div class="ejecutivo-tarjeta"><h3>Actividad</h3><ul>'
      + `<li>Último ingreso: <strong>${esc(ultimo)}</strong></li>`
      + `<li>Días desde el último ingreso: <strong>${esc(dias)}</strong></li>`
      + `<li>Total de ingresos: <strong>${esc(indicadores.total_ingresos)}</strong></li>`
      + `<li>Promedio diario: <strong>${esc(promedio)}</strong></li></ul></div>`;
  }

  function mostrarDetalle(resultado) {
    totales.innerHTML = bloqueVolumen(resultado.volumen_global, resultado.indicadores_actividad_global);
    detalle.innerHTML = resultado.delegaciones.map((d) => `<article class="ejecutivo-delegacion">`
      + `<h3>${esc(d.codigo)} · ${esc(d.nombre)}</h3>`
      + `<div class="ejecutivo-tarjetas">${bloqueVolumen(d.volumen, d.indicadores_actividad)}</div>`
      + '</article>').join('');
  }

  function llenarFiltro(delegaciones) {
    delegaciones.forEach((d) => {
      const opcion = document.createElement('option');
      opcion.value = d.delegacion_id;
      opcion.textContent = `${d.codigo} · ${d.nombre}`;
      filtro.append(opcion);
    });
    opcionesCargadas = true;
  }

  function urlConsulta() {
    const parametros = new URLSearchParams();
    const periodoUrl = new URLSearchParams(window.location.search).get('periodo');
    if (periodoUrl) parametros.set('periodo', periodoUrl);
    if (filtro.value) parametros.set('delegacion', filtro.value);
    const texto = parametros.toString();
    return texto ? `${dashboard.dataset.endpoint}?${texto}` : dashboard.dataset.endpoint;
  }

  function porcentaje(valor) {
    return `${Number(valor).toLocaleString('es-CL', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}%`;
  }

  function fecha(valor) {
    return new Date(`${valor}T00:00:00`).toLocaleDateString('es-CL');
  }

  function mostrarDelegacion(delegacion) {
    const fila = document.createElement('tr');
    const nombre = document.createElement('th');
    const cumplimiento = document.createElement('td');
    const estado = document.createElement('td');
    const indicador = document.createElement('span');

    nombre.scope = 'row';
    nombre.textContent = `${delegacion.codigo} · ${delegacion.nombre}`;
    cumplimiento.textContent = porcentaje(delegacion.cumplimiento_pct);
    indicador.className = `ejecutivo-estado ${delegacion.color_semaforo}`;
    indicador.textContent = delegacion.color_semaforo[0].toUpperCase()
      + delegacion.color_semaforo.slice(1);
    estado.append(indicador);
    fila.append(nombre, cumplimiento, estado);
    filas.append(fila);
  }

  /* Aprobadas / pendientes de verificación: se leen de /api/actividades/ (campo `count`). Esa API no
     filtra por delegación, así que con un filtro de delegación activo las tarjetas se ocultan, y si el
     rol no tiene acceso (403) o hay error, se ocultan sin afectar el resto de la pantalla. */
  const kpis = document.getElementById('kpisEjecutivo');
  async function contarActividades(estadoVerificacion, periodoApi) {
    const q = new URLSearchParams({
      estado_verificacion: estadoVerificacion,
      desde: periodoApi.fecha_inicio,
      hasta: periodoApi.fecha_termino,
      page_size: '1',
    });
    const resp = await fetch(`/api/actividades/?${q.toString()}`, {
      credentials: 'same-origin', headers: { Accept: 'application/json' },
    });
    if (!resp.ok) throw new Error('sin acceso');
    const datos = await resp.json();
    if (typeof datos.count !== 'number') throw new Error('respuesta inesperada');
    return datos.count;
  }

  async function cargarKpis(periodoApi, ficha) {
    const tarjetas = [
      ['kpiAprobadas', 'aprobada'],
      ['kpiPendientes', 'pendiente'],
    ];
    if (filtro.value) { kpis.hidden = true; return; }
    const resultados = await Promise.all(tarjetas.map(async ([id, estadoVer]) => {
      try { return [id, await contarActividades(estadoVer, periodoApi)]; } catch (e) { return [id, null]; }
    }));
    if (ficha !== fichaCarga) return;
    let alguna = false;
    resultados.forEach(([id, cantidad]) => {
      const tarjeta = document.getElementById(id);
      tarjeta.hidden = cantidad === null;
      if (cantidad !== null) {
        alguna = true;
        tarjeta.querySelector('.kpi-valor').textContent = cantidad.toLocaleString('es-CL');
      }
    });
    kpis.hidden = !alguna;
  }

  let fichaCarga = 0; // descarta respuestas viejas si cambia el filtro mientras se carga
  async function cargarDashboard(silencioso) {
    const ficha = ++fichaCarga;
    try {
      const respuesta = await fetch(urlConsulta(), {
        headers: { Accept: 'application/json' },
      });
      const resultado = await respuesta.json();
      if (!respuesta.ok) {
        throw new Error(resultado.detail || resultado.error || 'No se pudo cargar el dashboard.');
      }
      if (ficha !== fichaCarga) return false;

      porcentajeGlobal.textContent = porcentaje(resultado.cumplimiento_global_pct);
      porcentajeEsperado.textContent = `Esperado al día: ${porcentaje(resultado.porcentaje_esperado)}`;
      periodo.textContent = `Período ${fecha(resultado.periodo.fecha_inicio)} a ${fecha(resultado.periodo.fecha_termino)}`;
      filas.replaceChildren();
      if (!opcionesCargadas) llenarFiltro(resultado.delegaciones);
      resultado.delegaciones.forEach(mostrarDelegacion);
      mostrarDetalle(resultado);
      renderGraficos(resultado);
      mensaje.textContent = resultado.delegaciones.length
        ? ''
        : 'No hay delegaciones para mostrar.';
      cargarKpis(resultado.periodo, ficha);
      return true;
    } catch (error) {
      if (ficha !== fichaCarga || silencioso) return false; // al refrescar se conserva lo último mostrado
      mensaje.textContent = error.message || 'No se pudo cargar el dashboard ejecutivo.';
      porcentajeGlobal.textContent = '—';
      porcentajeEsperado.textContent = '';
      return false;
    }
  }

  const refresco = TG
    ? TG.refrescar({ cargar: () => cargarDashboard(true), etiqueta: document.getElementById('actualizadoEjecutivo') })
    : null;
  filtro.addEventListener('change', async () => { if (await cargarDashboard() && refresco) refresco.marcar(); });
  cargarDashboard().then((ok) => { if (ok && refresco) refresco.marcar(); });
})();
