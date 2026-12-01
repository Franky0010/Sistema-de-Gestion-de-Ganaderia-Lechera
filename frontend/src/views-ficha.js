// Sprint 2 · Ficha e historial del animal (#55) y salida del rebaño (#45).
import { escapeHtml as e, states, exitTypes, canManage, canRecordMilking, dateLabel, timeLabel, today, addDays } from './domain.js';
import { icon, heading, field, formAlert, section, submit, back, badge } from './views.js';
import { totalsStrip } from './views-ordenos.js';

export const historyFilters = { '': 'Todo', 'estado,salida': 'Estados y salida', ordeno: 'Ordeños', 'correccion,anulacion,reactivacion': 'Correcciones' };
const eventLabels = { estado: 'Estado', salida: 'Salida', ordeno: 'Ordeño', correccion: 'Corrección', anulacion: 'Anulación', reactivacion: 'Reactivación' };

function ageLabel(animal) {
  if (animal.fecha_nacimiento) return `Nació el ${dateLabel(animal.fecha_nacimiento)}`;
  if (animal.edad_estimada_meses != null) return `${animal.edad_estimada_meses} meses estimados al ingreso`;
  return 'Sin dato';
}

export function animalProfile(animal, user, profile) {
  const summary = profile.totales;
  const out = animal.estado_actual === 'fuera_del_hato';
  const actions = [
    !out && animal.estado_actual === 'en_produccion' && canRecordMilking(user) ? `<a class="btn btn-primary" href="#/ordenos/nuevo?animal=${animal.id}">${icon('drop')}Registrar ordeño</a>` : '',
    !out && canManage(user) ? `<a class="btn btn-secondary" href="#/animales/${animal.id}/estado">Cambiar estado</a>` : '',
    !out && canManage(user) ? `<a class="btn btn-secondary" href="#/animales/${animal.id}/salida">${icon('leave')}Registrar salida</a>` : '',
  ].join('');
  const title = `${animal.arete}${animal.nombre ? ` · ${animal.nombre}` : ''}`;
  const exitNote = out ? `<div class="status-note" role="note"><strong>Fuera del hato desde el ${dateLabel(animal.estado_desde)}${animal.tipo_salida ? ` · ${e(exitTypes[animal.tipo_salida] || animal.tipo_salida)}` : ''}.</strong> El historial se conserva y sigue disponible para consulta.</div>` : '';
  const period = profile.desde ? (profile.desde === profile.hasta ? `del ${dateLabel(profile.desde)}` : `del ${dateLabel(profile.desde)} al ${dateLabel(profile.hasta)}`) : '';
  const production = summary.registros_vigentes
    ? totalsStrip(summary, `Todos los ordeños vigentes del animal${period ? `, ${period}` : ''}. Los anulados no suman.`)
    : `<p class="hint profile-quiet">Este animal no tiene ordeños vigentes registrados.</p>`;
  return `${back('animales', 'Volver a animales')}${heading(title, `${animal.raza} · ${animal.procedencia}`, actions ? `<div class="heading-actions">${actions}</div>` : '')}${exitNote}<div class="profile-layout"><div class="profile-main">${production}<section class="history" aria-labelledby="history-title"><div class="history-head"><h2 id="history-title">${icon('history')}Historial</h2><div class="chips" role="group" aria-label="Filtrar historial">${Object.entries(historyFilters).map(([value, label]) => `<button type="button" class="chip" data-history="${value}" aria-pressed="${value === '' ? 'true' : 'false'}">${label}</button>`).join('')}</div></div><div id="history-list" aria-live="polite"><div class="empty" role="status">Cargando historial…</div></div></section>${canManage(user) ? `<details class="audit" id="audit"><summary>Auditoría administrativa<small>Registro técnico de cada cambio. Solo visible para el administrador.</small></summary><div id="audit-list"><div class="empty" role="status">Cargando auditoría…</div></div></details>` : ''}</div><aside class="profile-facts" aria-label="Datos del animal"><h2>Datos del animal</h2><dl><div><dt>Estado vigente</dt><dd>${badge(animal.estado_actual, states[animal.estado_actual] || animal.estado_actual)}<span class="subtle">Desde el ${dateLabel(animal.estado_desde)}</span></dd></div><div><dt>Arete</dt><dd>${e(animal.arete)}</dd></div><div><dt>Nombre</dt><dd>${e(animal.nombre || 'Sin nombre')}</dd></div><div><dt>Raza</dt><dd>${e(animal.raza)}</dd></div><div><dt>Procedencia</dt><dd>${e(animal.procedencia)}</dd></div><div><dt>Ingreso al hato</dt><dd>${dateLabel(animal.fecha_ingreso)}</dd></div><div><dt>Edad</dt><dd>${e(ageLabel(animal))}</dd></div></dl></aside></div>`;
}

export function historyItems(data, append = false, admin = false) {
  if (!data.items.length && !append) return '<div class="empty"><h2>Sin eventos</h2><p>No hay registros de este tipo para el animal.</p></div>';
  const items = data.items.map(ev => `<li class="event ${e(ev.tipo)}"><span class="event-date">${dateLabel(ev.fecha)}</span><span class="event-mark" aria-hidden="true"></span><div class="event-body"><p class="event-title"><span class="sr-only">${e(eventLabels[ev.tipo] || ev.tipo)}: </span>${e(ev.titulo)}</p>${ev.detalle ? `<p class="event-detail">${e(ev.detalle)}</p>` : ''}${ev.motivo ? `<p class="event-reason">Motivo: ${e(ev.motivo)}</p>` : ''}<p class="event-meta">${e(ev.responsable?.nombre || 'Sistema')} · ${e(timeLabel(ev.instante))}${admin && ev.tipo === 'ordeno' && ev.ordeno_id ? ` · <a href="#/ordenos/${ev.ordeno_id}/corregir">Corregir o anular</a>` : ''}</p></div></li>`).join('');
  return items;
}

export function historyBlock(data, admin = false) {
  const more = data.page * data.page_size < data.total;
  return `${data.items.length ? `<ol class="timeline" id="timeline">${historyItems(data, false, admin)}</ol>` : historyItems(data)}${more ? `<button class="btn btn-quiet load-more" id="history-more" data-next="${data.page + 1}">Ver eventos anteriores</button>` : ''}`;
}

const auditActions = { crear: 'Creación', cambiar_estado: 'Cambio de estado', registrar_salida: 'Salida del hato', corregir: 'Corrección', anular: 'Anulación', reactivar: 'Reactivación' };
const auditEntities = { animal: 'animal', ordeno: 'ordeño', salida: 'salida', estado_animal: 'estado' };
const changeText = value => value ? Object.entries(value).map(([k, v]) => `${k}: ${v}`).join(', ') : '—';
// Con antes y después solo se muestran los campos que cambiaron.
function auditChange(antes, despues) {
  if (!antes || !despues) return `<code>${e(changeText(antes || despues))}</code>`;
  const keys = [...new Set([...Object.keys(antes), ...Object.keys(despues)])].filter(k => JSON.stringify(antes[k]) !== JSON.stringify(despues[k]));
  if (!keys.length) return '<span class="hint">Sin cambios de valores</span>';
  return keys.map(k => `<code>${e(k)}: ${e(antes[k] ?? '—')} → ${e(despues[k] ?? '—')}</code>`).join('<br>');
}
export function auditTable(data) {
  if (!data.items.length) return '<p class="hint">Sin registros de auditoría para este animal.</p>';
  return `<div class="table-wrap"><table class="audit-table"><thead><tr><th scope="col">Momento</th><th scope="col">Acción</th><th scope="col">Usuario</th><th scope="col">Cambio</th><th scope="col">Motivo</th></tr></thead><tbody>${data.items.map(a => `<tr><td>${e(timeLabel(a.momento))}</td><td data-label="Acción">${e(auditActions[a.accion] || a.accion)}${a.entidad && a.entidad !== 'animal' ? `<span class="subtle">${e(auditEntities[a.entidad] || a.entidad)} #${e(a.entidad_id)}</span>` : ''}</td><td data-label="Usuario">${e(a.usuario || '')}</td><td data-label="Cambio">${auditChange(a.antes, a.despues)}</td><td data-label="Motivo">${e(a.motivo || '—')}</td></tr>`).join('')}</tbody></table></div>`;
}

export function exitForm(animal) {
  const tipos = Object.entries(exitTypes).map(([key, label]) => `<label><input type="radio" name="tipo" value="${key}" required><span>${label}</span></label>`).join('');
  return `${back(`animales/${animal.id}`, `Volver a ${animal.arete}`)}${heading('Registrar salida del hato', `${animal.arete}${animal.nombre ? ' · ' + animal.nombre : ''} · ${states[animal.estado_actual]} desde el ${dateLabel(animal.estado_desde)}`)}<div class="form-layout"><form id="exit-form" class="panel" novalidate>${formAlert()}${section('Salida', 'Indica cómo y cuándo salió el animal.', `<fieldset class="field full segmented" id="tipo-group" aria-describedby="tipo-error"><legend>Tipo de salida <span aria-hidden="true">*</span></legend><div class="segments segments-wrap">${tipos}</div><small id="tipo-error" class="field-error" hidden></small></fieldset>` + field('fecha_efectiva', 'Fecha efectiva', { type: 'date', required: true, value: today(), attrs: `min="${addDays(animal.estado_desde, 1)}" max="${today()}"`, hint: `Posterior al último cambio de estado (${dateLabel(animal.estado_desde)}).` }) + field('motivo', 'Motivo', { type: 'textarea', required: true, max: 500, full: true, attrs: 'placeholder="Ej. Venta a la finca La Esperanza."' }) + field('observaciones', 'Observaciones (opcional)', { type: 'textarea', max: 500, full: true }))}${submit('Registrar salida', `animales/${animal.id}`)}</form><aside class="aside-note"><h2>Una salida es definitiva</h2><p>El animal queda «fuera del hato» desde la fecha efectiva. No se podrán registrar ordeños ni cambios de estado posteriores.</p><p>El arete no se reutiliza y el historial completo se conserva para consulta.</p><p>Si hay ordeños vigentes desde esa fecha, anúlalos antes o elige una fecha posterior.</p></aside></div>`;
}
