/* Pantallas «Cumplimiento por delegación» y «Mi cumplimiento». Solo presentan lo que devuelven
   /api/dashboard/delegacion/<id>/ y /api/dashboard/funcionario/<id>/; los permisos por rol y
   por delegación los valida el servidor. */
(function () {
  'use strict';

  const CFG = JSON.parse(document.getElementById('configCumplimiento').textContent);
  const PROPIO = CFG.modo === 'propio';
  const $ = (id) => document.getElementById(id);

  function esc(v) {
    return String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }
  const pct = (v) => `${Number(v).toLocaleString('es-CL', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} %`;
  const num = (v) => Number(v).toLocaleString('es-CL', { maximumFractionDigits: 2 });
  const COLORES = { verde: 'Verde', ambar: 'Ámbar', rojo: 'Rojo' };
  const semaforo = (color) => {
    const c = COLORES[color] ? color : 'rojo';
    return `<span class="cump-semaforo ${c}">${esc(COLORES[color] || color)}</span>`;
  };
  const opciones = (lista) => lista.map((o) => `<option value="${esc(o.id)}">${esc(o.texto)}</option>`).join('');

  async function api(url) {
    const resp = await fetch(url, { credentials: 'same-origin', headers: { Accept: 'application/json' } });
    let datos = null;
    try { datos = await resp.json(); } catch (e) { datos = null; }
    if (!resp.ok) {
      const d = datos || {};
      const detalle = d.detail || d.error || (d.periodo && [].concat(d.periodo).join(' '));
      const err = new Error(detalle || 'No se pudo cargar el cumplimiento.');
      err.status = resp.status;
      throw err;
    }
    return datos;
  }

  function estado(texto, error) {
    const e = $('estadoCumplimiento');
    e.innerHTML = texto ? `<i class="bi ${error ? 'bi-exclamation-triangle' : 'bi-info-circle'}" aria-hidden="true"></i><strong>${esc(texto)}</strong>` : '';
    e.classList.toggle('visible', Boolean(texto));
  }

  const TG = window.TerriiaGraficos;
  const TEXTO_SIN_APROBADAS = 'Aún no hay actividades aprobadas en este período';
  let ficha = 0; // descarta respuestas viejas si el usuario consulta otra cosa
  let detalleAbierto = null; // {id, nombre} del detalle visible, para refrescarlo
  let graficoItems = null;

  function graficarItems(d) {
    const canvas = $('graficoItems');
    if (!canvas) return;
    const items = d.items;
    const hay = items.length > 0 && items.some((i) => Number(i.cumplimiento_pct) > 0);
    const texto = items.length ? TEXTO_SIN_APROBADAS : 'No tiene metas asignadas en este período.';
    TG.tablaResumen(canvas, 'Cumplimiento por ítem', ['Ítem', 'Meta', 'Avance aprobado', 'Cumplimiento'],
      items.map((i) => [i.nombre_item, num(i.meta_objetivo), num(i.avance_aprobado), pct(i.cumplimiento_pct)]));
    if (typeof Chart === 'undefined') { TG.vacio(canvas, false, texto); return; }
    if (!TG.vacio(canvas, hay, texto)) return;
    const labels = items.map((i) => i.nombre_item);
    const detalles = items.map((i) => `Avance aprobado ${num(i.avance_aprobado)} de ${num(i.meta_objetivo)} · ${pct(Math.min(Number(i.cumplimiento_pct), 120))}`);
    const datasets = TG.datasetsCumplimiento({ etiqueta: 'Cumplimiento por ítem', valores: items.map((i) => Number(i.cumplimiento_pct)),
      colorBarras: TG.colores().gris700, detalles, esperado: Number(d.porcentaje_esperado) });
    graficoItems = TG.crearOActualizar(graficoItems, canvas, { type: 'bar', data: { labels, datasets }, options: TG.opcionesBarras({ porcentaje: true }) });
  }

  async function verDetalle(funcionarioId, nombre, silencioso) {
    const mio = ++ficha;
    if (!silencioso) estado('Cargando detalle…');
    try {
      const d = await api(`/api/dashboard/funcionario/${funcionarioId}/?periodo=${encodeURIComponent($('selPeriodo').value)}`);
      if (mio !== ficha) return false;
      estado('');
      detalleAbierto = { id: funcionarioId, nombre };
      $('tituloDetalle').textContent = nombre ? `Detalle de ${nombre}` : 'Detalle';
      $('semaforoDetalle').innerHTML = semaforo(d.color_semaforo);
      $('detComputable').textContent = pct(d.cumplimiento_computable);
      $('detBruto').textContent = pct(d.cumplimiento_bruto);
      $('detEsperado').textContent = pct(d.porcentaje_esperado);
      $('cuerpoItems').innerHTML = d.items.length
        ? d.items.map((i) => `<tr><td>${esc(i.nombre_item)}</td><td>${num(i.meta_objetivo)}</td><td>${num(i.avance_aprobado)}</td><td>${pct(i.ponderador)}</td><td>${pct(i.cumplimiento_pct)}</td><td>${pct(i.aporte_ponderado)}</td></tr>`).join('')
        : '<tr><td colspan="6">No tiene metas asignadas en este período.</td></tr>';
      const estabaOculto = $('panelDetalle').hidden;
      $('panelDetalle').hidden = false;
      graficarItems(d);
      if (!PROPIO && !silencioso && estabaOculto) $('panelDetalle').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      return true;
    } catch (e) {
      if (mio !== ficha) return false;
      if (silencioso) return false; // se conserva lo último mostrado
      detalleAbierto = null;
      $('panelDetalle').hidden = true;
      estado(e.message, true);
      return false;
    }
  }

  let grafico = null;
  let tokenGrafico = 0;
  let esperadoCache = { clave: null, valor: null, hora: 0 };
  // La API de delegación no trae el esperado; es igual para todo el período, se toma del detalle del primer funcionario.
  async function graficar(d) {
    const tarjeta = $('tarjetaGrafico');
    if (!tarjeta) return;
    const canvas = $('graficoFuncionarios');
    const fs = d.funcionarios;
    const textoVacio = fs.length ? TEXTO_SIN_APROBADAS : 'La delegación no tiene funcionarios activos.';
    TG.tablaResumen(canvas, 'Cumplimiento computable por funcionario', ['Funcionario', 'Cumplimiento computable', 'Semáforo'],
      fs.map((f) => [f.nombre, pct(f.cumplimiento_computable), COLORES[f.color_semaforo] || f.color_semaforo]));
    const hay = fs.length > 0 && fs.some((f) => Number(f.cumplimiento_computable) > 0);
    if (typeof Chart === 'undefined') { TG.vacio(canvas, false, textoVacio); return; }
    const mio = ++tokenGrafico;
    let esperado = null;
    if (hay) {
      const clave = `${$('selPeriodo').value}|${fs[0].funcionario_id}`;
      if (esperadoCache.clave === clave && Date.now() - esperadoCache.hora < 300000) {
        esperado = esperadoCache.valor;
      } else {
        try {
          const f = await api(`/api/dashboard/funcionario/${fs[0].funcionario_id}/?periodo=${encodeURIComponent($('selPeriodo').value)}`);
          esperado = Number(f.porcentaje_esperado);
          esperadoCache = { clave, valor: esperado, hora: Date.now() };
        } catch (e) { esperado = null; }
      }
    }
    if (mio !== tokenGrafico) return;
    if (!TG.vacio(canvas, hay, textoVacio)) return;
    const datasets = TG.datasetsCumplimiento({ etiqueta: 'Cumplimiento computable', valores: fs.map((f) => Number(f.cumplimiento_computable)),
      colorBarras: fs.map((f) => TG.colorSemaforo(f.color_semaforo)), esperado });
    grafico = TG.crearOActualizar(grafico, canvas, { type: 'bar', data: { labels: fs.map((f) => f.nombre), datasets }, options: TG.opcionesBarras({ porcentaje: true }) });
  }

  let fichaDel = 0;
  async function cargarDelegacion(silencioso) {
    const mio = ++fichaDel;
    const delegacion = $('selDelegacion').value;
    if (!silencioso) estado('Cargando…');
    try {
      const d = await api(`/api/dashboard/delegacion/${encodeURIComponent(delegacion)}/?periodo=${encodeURIComponent($('selPeriodo').value)}`);
      if (mio !== fichaDel) return false;
      estado('');
      $('promedioDelegacion').textContent = `Promedio de la delegación: ${pct(d.promedio_cumplimiento_delegacion)} · ${d.total_funcionarios} funcionario${d.total_funcionarios === 1 ? '' : 's'}`;
      $('cuerpoFuncionarios').innerHTML = d.funcionarios.length
        ? d.funcionarios.map((f) => `<tr><td>${esc(f.nombre)}</td><td>${pct(f.cumplimiento_computable)}</td><td>${semaforo(f.color_semaforo)}</td><td class="acciones"><button type="button" class="btn-accion" data-id="${esc(f.funcionario_id)}" data-nombre="${esc(f.nombre)}"><i class="bi bi-eye"></i> Ver detalle</button></td></tr>`).join('')
        : '<tr><td colspan="4">La delegación no tiene funcionarios activos.</td></tr>';
      $('panelDelegacion').hidden = false;
      graficar(d);
      return true;
    } catch (e) {
      if (mio === fichaDel && !silencioso) estado(e.message, true);
      return false;
    }
  }

  async function consultar() {
    ficha++;
    detalleAbierto = null;
    $('panelDetalle').hidden = true;
    if (!$('selPeriodo').value) { estado('No hay períodos registrados.', true); return; }
    if (PROPIO) {
      if (!CFG.funcionario_id) { estado('Tu cuenta no tiene una ficha de funcionario asociada.', true); return; }
      if (await verDetalle(CFG.funcionario_id, CFG.nombre)) refresco.marcar();
      return;
    }
    $('panelDelegacion').hidden = true;
    if (!$('selDelegacion').value) { estado('No tiene una delegación asignada para consultar.', true); return; }
    if (await cargarDelegacion(false)) refresco.marcar();
  }

  // Refresco silencioso: no toca filtros, no cierra ni oculta paneles.
  async function recargar() {
    if (!$('selPeriodo').value) return false;
    if (PROPIO) return CFG.funcionario_id ? verDetalle(CFG.funcionario_id, CFG.nombre, true) : false;
    if (!$('selDelegacion').value) return false;
    const ok = await cargarDelegacion(true);
    if (ok && detalleAbierto && !$('panelDetalle').hidden) await verDetalle(detalleAbierto.id, detalleAbierto.nombre, true);
    return ok;
  }
  const refresco = TG.refrescar({ cargar: recargar, etiqueta: $('actualizadoCumplimiento') });

  /* ---------------- Inicio ---------------- */
  $('selPeriodo').innerHTML = opciones(CFG.periodos);
  const vigente = CFG.periodos.find((p) => p.vigente) || CFG.periodos[0];
  if (vigente) $('selPeriodo').value = String(vigente.id);
  if (!PROPIO) {
    $('selDelegacion').innerHTML = opciones(CFG.delegaciones);
    // Delegado y Encargado tienen una sola delegación: queda fija.
    if (CFG.delegaciones.length === 1) $('selDelegacion').disabled = true;
    $('cuerpoFuncionarios').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-id]');
      if (b) verDetalle(b.dataset.id, b.dataset.nombre);
    });
  }
  $('btnConsultar').addEventListener('click', consultar);
  $('selPeriodo').addEventListener('change', consultar);
  if (!PROPIO) $('selDelegacion').addEventListener('change', consultar);
  consultar();
})();
