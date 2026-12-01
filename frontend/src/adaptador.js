// Traduce las respuestas del backend del Sprint 2 (rama feature/s2-ht-02-ordenos) al modelo que usan las
// vistas. Así las pantallas, la demo y la API real comparten una sola forma de datos.
import { litersLabel, states, exitTypes } from './domain.js';

// El backend devuelve litros como número (12.5); las vistas trabajan con texto de dos decimales ("12.50").
export const fixed = value => (value == null || value === '' ? null : Number(value).toFixed(2));
// El backend identifica al responsable por su correo; las vistas muestran `responsable.nombre`.
export const person = value => (value == null ? null : typeof value === 'object' ? value : { id: null, nombre: String(value) });
const shift = turno => (turno === 'mañana' ? 'Mañana' : turno === 'tarde' ? 'Tarde' : '');
const liters = value => (value == null ? '—' : litersLabel(String(value)));
const withShift = (title, turno) => (shift(turno) ? `${title} · ${shift(turno)}` : title);

export function milkingOut(m, animal) {
  if (m.animal) return m; // ya viene con la forma de la vista (demo o una API futura)
  return {
    id: m.id, animal: animal || { id: m.animal_id, arete: `#${m.animal_id}`, nombre: null },
    fecha: m.fecha, turno: m.turno,
    litros_producidos: fixed(m.litros_producidos), litros_descartados: fixed(m.litros_descartados),
    litros_disponibles: fixed(m.litros_disponibles),
    observaciones: m.observaciones ?? null, anulado: Boolean(m.anulado), version: m.version,
    creado_por: person(m.creado_por ?? m.responsable), creado_en: m.creado_en ?? null, actualizado_en: m.actualizado_en ?? null,
  };
}

export function totalsOut(t = {}) {
  return {
    registros_vigentes: t.registros_vigentes ?? t.ordenos_vigentes ?? 0,
    litros_producidos: fixed(t.litros_producidos) ?? '0.00',
    litros_descartados: fixed(t.litros_descartados) ?? '0.00',
    litros_disponibles: fixed(t.litros_disponibles) ?? '0.00',
  };
}

// GET /animales/{id}/ficha -> resumen de la ficha
export function profileOut(data) {
  const r = data.resumen_productivo || {};
  return { totales: totalsOut(r), desde: r.primer_ordeno ?? null, hasta: r.ultimo_ordeno ?? null, salida: data.salida ?? null };
}

function changeText(antes, despues) {
  if (!antes || !despues) return null;
  return `Producción ${liters(antes.litros_producidos)} → ${liters(despues.litros_producidos)} · descarte ${liters(antes.litros_descartados)} → ${liters(despues.litros_descartados)}`;
}

// Evento de GET /animales/{id}/historial -> evento de la línea de tiempo
export function eventOut(ev) {
  if (ev.titulo) return ev;
  const d = ev.detalle || {};
  const titles = {
    estado: () => `Estado · ${states[d.estado] || d.estado || 'Sin dato'}`,
    salida: () => `Salida del hato · ${exitTypes[d.tipo] || d.tipo || 'Sin tipo'}`,
    ordeno: () => withShift('Ordeño registrado', d.turno),
    correccion: () => withShift('Ordeño corregido', d.turno),
    anulacion: () => withShift('Ordeño anulado', d.turno),
    reactivacion: () => withShift('Ordeño reactivado', d.turno),
  };
  const details = {
    salida: () => d.observaciones || null,
    ordeno: () => `${liters(d.litros_producidos)} producidos · ${liters(d.litros_descartados)} descartados${d.actual?.anulado ? ' · hoy anulado' : ''}`,
    correccion: () => changeText(d.antes, d.despues),
  };
  return {
    id: `${ev.tipo}-${ev.entidad}-${ev.entidad_id}-${ev.momento}`,
    tipo: ev.tipo, fecha: ev.fecha || ev.momento?.slice(0, 10) || null, instante: ev.momento,
    responsable: person(ev.responsable), titulo: (titles[ev.tipo] || (() => ev.tipo))(),
    detalle: (details[ev.tipo] || (() => null))(), motivo: ev.motivo ?? null,
    ordeno_id: ev.entidad === 'ordeno' ? ev.entidad_id : null,
  };
}

// Junta varias listas de eventos (el servidor filtra un tipo a la vez) y pagina en el cliente.
export function mergeEvents(lists, page, pageSize) {
  const rows = lists.flat().sort((a, b) => String(b.momento).localeCompare(String(a.momento)));
  return { items: rows.slice((page - 1) * pageSize, page * pageSize), total: rows.length, page, page_size: pageSize };
}
