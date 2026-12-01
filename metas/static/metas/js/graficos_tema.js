/* Tema y utilidades comunes de los gráficos (Chart.js 4) de «Cumplimiento» y «Dashboard ejecutivo».
   Solo presentación: no calcula cumplimiento; usa los valores y colores que entrega la API. */
(function () {
  'use strict';

  const ANGOSTO = 576;
  const TOPE = 120; // tope de cumplimiento del sistema (metas/cumplimiento.py, TOPE_CUMPLIMIENTO)
  const esAngosto = () => window.innerWidth < ANGOSTO;

  function variable(nombre, respaldo) {
    const v = getComputedStyle(document.documentElement).getPropertyValue(nombre).trim();
    return v || respaldo;
  }

  // Paleta tomada de terriia.css; el semáforo es fijo (verde/naranja/rojo del sitio).
  function colores() {
    return {
      rojo: variable('--rojo', '#ad0000'),
      rojoOsc: variable('--rojo-osc', '#7d0000'),
      verde: variable('--verde', '#1b6e3a'),
      ambar: '#b35c00',
      negro: variable('--negro', '#1a1a1a'),
      gris700: variable('--gris-700', '#555'),
      gris500: variable('--gris-500', '#8a8a8a'),
      gris300: variable('--gris-300', '#d9d9d9'),
    };
  }
  function colorSemaforo(valor) {
    const c = colores();
    return { verde: c.verde, ambar: c.ambar, rojo: c.rojo }[valor] || c.rojo;
  }
  // Serie para áreas/estados (no es semáforo).
  function paleta(n) {
    const c = colores();
    const base = [c.rojo, c.gris700, c.verde, c.ambar, c.rojoOsc, c.gris500, '#d98c8c', '#2b2b2b'];
    return Array.from({ length: n }, (_, i) => base[i % base.length]);
  }

  const fmtPct = (v) => `${Number(v).toLocaleString('es-CL', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} %`;
  const fmtNum = (v) => Number(v).toLocaleString('es-CL', { maximumFractionDigits: 2 });
  const acortar = (texto, max) => {
    const t = String(texto ?? '');
    return t.length > max ? `${t.slice(0, max - 1)}…` : t;
  };

  /* ---- Plugins propios (opt-in por dataset) ---- */
  const pluginValores = {
    id: 'terriiaValores',
    afterDatasetsDraw(chart) {
      const ctx = chart.ctx;
      chart.data.datasets.forEach((ds, i) => {
        if (!ds.mostrarValor || !chart.isDatasetVisible(i)) return;
        const meta = chart.getDatasetMeta(i);
        ctx.save();
        ctx.font = `bold ${esAngosto() ? 10 : 11}px Arial, Helvetica, sans-serif`;
        ctx.fillStyle = colores().negro;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'bottom';
        meta.data.forEach((barra, j) => {
          const v = ds.data[j];
          if (v === null || v === undefined || Number.isNaN(Number(v))) return;
          const txt = ds.formatoValor ? ds.formatoValor(v) : `${Number(v).toLocaleString('es-CL', { maximumFractionDigits: 1 })}`;
          // Contorno blanco: el valor se lee aunque lo cruce la línea del esperado o de la meta.
          ctx.lineWidth = 3;
          ctx.strokeStyle = '#fff';
          ctx.strokeText(txt, barra.x, barra.y - 3);
          ctx.fillText(txt, barra.x, barra.y - 3);
        });
        ctx.restore();
      });
    },
  };

  const pluginEtiquetasLinea = {
    id: 'terriiaEtiquetasLinea',
    afterDatasetsDraw(chart) {
      const ctx = chart.ctx;
      const area = chart.chartArea;
      chart.data.datasets.forEach((ds, i) => {
        if (!ds.etiquetaLinea || !chart.isDatasetVisible(i) || !ds.data.length) return;
        // La línea se dibuja aquí a todo el ancho: con una sola barra Chart.js no traza línea.
        const y = chart.scales.y.getPixelForValue(Number(ds.data[0]));
        ctx.save();
        ctx.beginPath();
        ctx.lineWidth = ds.borderWidth || 2;
        ctx.strokeStyle = ds.borderColor;
        ctx.setLineDash(ds.borderDash || []);
        ctx.moveTo(area.left, y);
        ctx.lineTo(area.right, y);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.font = 'bold 11px Arial, Helvetica, sans-serif';
        ctx.fillStyle = ds.borderColor;
        ctx.textAlign = 'right';
        ctx.textBaseline = ds.posEtiqueta === 'abajo' ? 'top' : 'bottom';
        ctx.fillText(ds.etiquetaLinea, area.right - 4, ds.posEtiqueta === 'abajo' ? y + 3 : y - 3);
        ctx.restore();
      });
    },
  };

  let iniciado = false;
  function iniciar() {
    if (iniciado || typeof Chart === 'undefined') return;
    iniciado = true;
    Chart.register(pluginEtiquetasLinea, pluginValores); // líneas primero: el valor queda encima
    Chart.defaults.font.family = 'Arial, Helvetica, sans-serif';
    Chart.defaults.color = colores().negro;
    Chart.defaults.datasets.bar.borderRadius = 4;
    Chart.defaults.datasets.bar.maxBarThickness = 56;
  }

  function posLeyenda() { return esAngosto() ? 'bottom' : 'top'; }

  // Opciones para barras de cumplimiento (eje Y 0–120 %, sin cuadrícula vertical).
  function opcionesBarras({ porcentaje, leyenda }) {
    const c = colores();
    return {
      responsive: true,
      maintainAspectRatio: false,
      layout: { padding: { top: 18 } },
      onResize(chart, tam) {
        const pos = tam.width < ANGOSTO ? 'bottom' : 'top';
        if (chart.options.plugins.legend.position !== pos) {
          chart.options.plugins.legend.position = pos;
          chart.update('none');
        }
      },
      plugins: {
        legend: { display: leyenda !== false, position: posLeyenda(), labels: { boxWidth: 14, usePointStyle: false } },
        tooltip: {
          callbacks: {
            title(items) { return items.length ? String(items[0].chart.data.labels[items[0].dataIndex]) : ''; },
            label(item) {
              const ds = item.dataset;
              const v = item.parsed.y;
              if (ds.type === 'line') return `${ds.label}: ${porcentaje ? fmtPct(v) : fmtNum(v)}`;
              const detalle = ds.detalles && ds.detalles[item.dataIndex];
              if (detalle) return detalle;
              return `${ds.label}: ${porcentaje ? fmtPct(v) : fmtNum(v)}`;
            },
          },
        },
      },
      scales: {
        x: {
          grid: { display: false },
          ticks: {
            autoSkip: false,
            maxRotation: 45,
            callback(valor) {
              const l = this.getLabelForValue(valor);
              return esAngosto() ? acortar(l, 8) : acortar(l, 22);
            },
          },
        },
        y: porcentaje
          ? { beginAtZero: true, min: 0, max: TOPE, ticks: { stepSize: 20, callback: (v) => `${v} %` }, grid: { color: c.gris300 } }
          : { beginAtZero: true, ticks: { precision: 0 }, grid: { color: c.gris300 } },
      },
    };
  }

  function datasetLinea(etiqueta, valor, n, color, punteada, pos) {
    return {
      type: 'line', label: etiqueta, etiquetaLinea: etiqueta, posEtiqueta: pos, order: 1,
      data: Array.from({ length: n }, () => valor),
      borderColor: color, borderWidth: 2, borderDash: punteada ? [6, 4] : [], pointRadius: 0, pointHoverRadius: 0, fill: false,
      showLine: false, // la traza el plugin terriiaEtiquetasLinea; aquí solo leyenda y tooltip
    };
  }

  /* Datasets de un gráfico de cumplimiento: barras + «Esperado al día» (punteada) + «Meta (100 %)». */
  function datasetsCumplimiento({ etiqueta, valores, colorBarras, detalles, esperado }) {
    const c = colores();
    const n = valores.length;
    // Solo presentación: lo que supera el tope (120 %) se dibuja topado en 120 %.
    const topados = valores.map((v) => Math.min(Number(v), TOPE));
    const ds = [{
      type: 'bar', label: etiqueta, data: topados, backgroundColor: colorBarras, detalles: detalles || null,
      mostrarValor: true, formatoValor: (v) => `${Number(v).toLocaleString('es-CL', { maximumFractionDigits: 1 })} %`, order: 2,
    }];
    if (esperado !== null && esperado !== undefined && !Number.isNaN(Number(esperado))) {
      ds.push(datasetLinea('Esperado al día', Number(esperado), n, c.negro, true, 'abajo'));
    }
    ds.push(datasetLinea('Meta (100 %)', 100, n, c.gris700, false, 'arriba'));
    return ds;
  }

  /* Reemplaza datos sin destruir ni recrear el gráfico (sin parpadeo). */
  function actualizar(chart, labels, datasets) {
    chart.data.labels = labels;
    datasets.forEach((nuevo, i) => {
      if (chart.data.datasets[i]) {
        Object.keys(chart.data.datasets[i]).forEach((k) => { if (!(k in nuevo)) delete chart.data.datasets[i][k]; });
        Object.assign(chart.data.datasets[i], nuevo);
      } else {
        chart.data.datasets.push(nuevo);
      }
    });
    chart.data.datasets.length = datasets.length;
    chart.update('none');
  }

  /* Crea el gráfico solo la primera vez; luego actualiza. Devuelve el gráfico. */
  function crearOActualizar(chart, canvas, config) {
    iniciar();
    if (chart) {
      actualizar(chart, config.data.labels, config.data.datasets);
      return chart;
    }
    return new Chart(canvas, config);
  }

  /* Tooltip de torta: «cantidad · % del total». */
  function opcionesTorta() {
    return {
      responsive: true,
      maintainAspectRatio: false,
      onResize(chart, tam) {
        const pos = 'bottom';
        if (chart.options.plugins.legend.position !== pos) chart.options.plugins.legend.position = pos;
      },
      plugins: {
        legend: { position: 'bottom' },
        tooltip: {
          callbacks: {
            label(item) {
              const total = item.dataset.data.reduce((a, b) => a + Number(b), 0);
              const cant = Number(item.parsed);
              const p = total ? (cant / total) * 100 : 0;
              return `${item.label}: ${fmtNum(cant)} · ${fmtPct(p)} del total`;
            },
          },
        },
      },
    };
  }

  /* Estado vacío: oculta el canvas y muestra un texto; true si se muestra el gráfico. */
  function vacio(canvas, hayDatos, texto) {
    const caja = canvas.closest('.grafico-caja');
    if (!caja) return hayDatos;
    let aviso = caja.nextElementSibling;
    if (!aviso || !aviso.classList.contains('grafico-vacio')) {
      aviso = document.createElement('p');
      aviso.className = 'grafico-vacio';
      aviso.setAttribute('role', 'status');
      caja.insertAdjacentElement('afterend', aviso);
    }
    caja.hidden = !hayDatos;
    aviso.hidden = hayDatos;
    aviso.textContent = hayDatos ? '' : texto;
    return hayDatos;
  }

  /* Tabla resumen visualmente oculta (.sr) con los mismos datos del gráfico. */
  function tablaResumen(canvas, titulo, columnas, filas) {
    const tarjeta = canvas.closest('.grafico-tarjeta') || canvas.parentElement;
    let tabla = tarjeta.querySelector('table.grafico-resumen');
    if (!tabla) {
      tabla = document.createElement('table');
      tabla.className = 'sr grafico-resumen';
      tabla.innerHTML = '<caption></caption><thead><tr></tr></thead><tbody></tbody>';
      tarjeta.appendChild(tabla);
    }
    tabla.querySelector('caption').textContent = titulo;
    const cab = tabla.querySelector('thead tr');
    cab.replaceChildren(...columnas.map((t) => { const th = document.createElement('th'); th.scope = 'col'; th.textContent = t; return th; }));
    tabla.querySelector('tbody').replaceChildren(...filas.map((f) => {
      const tr = document.createElement('tr');
      f.forEach((v) => { const td = document.createElement('td'); td.textContent = v; tr.appendChild(td); });
      return tr;
    }));
  }

  /* Refresco automático: cada 60 s, pausado con la pestaña oculta y al volver a ser visible.
     cargar() debe devolver una promesa que resuelva true si actualizó los datos. */
  function refrescar({ cargar, etiqueta, intervalo }) {
    const cada = intervalo || 60000;
    let ultima = null;
    let timer = null;
    let enCurso = false;

    function pintar() {
      if (!etiqueta) return;
      if (ultima === null) { etiqueta.textContent = ''; return; }
      const s = Math.max(0, Math.round((Date.now() - ultima) / 1000));
      etiqueta.textContent = s < 60 ? `Actualizado hace ${s} s` : `Actualizado hace ${Math.floor(s / 60)} min`;
    }
    async function ciclo() {
      if (enCurso || document.hidden) return;
      enCurso = true;
      try {
        if (await cargar()) { ultima = Date.now(); pintar(); }
      } catch (e) { /* se conserva lo último mostrado */ } finally { enCurso = false; }
    }
    function arrancar() {
      detener();
      timer = { carga: setInterval(ciclo, cada), reloj: setInterval(pintar, 10000) };
    }
    function detener() {
      if (timer) { clearInterval(timer.carga); clearInterval(timer.reloj); timer = null; }
    }
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) { detener(); return; }
      ciclo();
      arrancar();
    });
    arrancar();
    return { marcar() { ultima = Date.now(); pintar(); }, ahora: ciclo };
  }

  window.TerriiaGraficos = {
    colores, colorSemaforo, paleta, fmtPct, fmtNum, acortar, esAngosto,
    opcionesBarras, opcionesTorta, datasetsCumplimiento, actualizar, crearOActualizar,
    vacio, tablaResumen, refrescar,
  };
})();
