// Solo se incluye en modo `demo`. Datos sintéticos en memoria; recargar los reinicia.
import { ApiError } from './api.js';
import { today, validate, parseLiters, litersText, litersLabel, addDays, dateLabel, exitTypes, states } from './domain.js';

export function createDemoApi() {
  let current = null;
  const users = [
    { id: 1, nombre: 'Ana Martínez', email: 'admin@demo.local', rol: 'administrador', activo: true },
    { id: 2, nombre: 'Carlos Restrepo', email: 'operario@demo.local', rol: 'operario', activo: true },
    { id: 3, nombre: 'María López', email: 'propietario@demo.local', rol: 'propietario', activo: true },
    { id: 4, nombre: 'Luis Torres', email: 'inactivo@demo.local', rol: 'operario', activo: false },
  ];
  const passwords = new Map(users.map(user => [user.id, 'Demo12345']));
  const person = id => { const u = users.find(x => x.id === id); return u ? { id: u.id, nombre: u.nombre } : null; };
  const stamp = (date, hour = 14) => `${date}T${String(hour).padStart(2, '0')}:${String((date.charCodeAt(9) * 7) % 60).padStart(2, '0')}:00Z`;
  const now = () => new Date().toISOString();
  const shiftName = turno => (turno === 'mañana' ? 'Mañana' : 'Tarde');

  // Historial de estados por animal (ESTADO_ANIMAL). El último aplicable define el estado vigente.
  const seed = [
    ['V-001', 'Luna', 'Holstein', 'en_produccion'], ['V-002', 'Estrella', 'Jersey', 'seco'],
    ['V-003', 'Lucero', 'Holstein', 'en_produccion'], ['V-004', 'Aurora', 'Normando', 'en_produccion'],
    ['V-005', 'Almendra', 'Jersey', 'no_productivo'], ['V-006', 'Brisa', 'Holstein', 'seco'],
    ['V-007', 'Canela', 'Jersey', 'en_produccion'], ['V-008', 'Oliva', 'Normando', 'fuera_del_hato'],
  ];
  const reasons = { seco: 'Fin del período de lactancia.', no_productivo: 'En tratamiento veterinario; leche no apta.' };
  let stateSeq = 0;
  const animals = seed.map(([arete, nombre, raza, estado], i) => {
    const history = [{ id: ++stateSeq, estado: 'en_produccion', fecha_desde: '2022-06-15', motivo: 'Estado inicial al registrar el animal', responsable_id: 1, tipo_salida: null, observaciones: null, instante: stamp('2022-06-15') }];
    if (estado === 'fuera_del_hato') history.push({ id: ++stateSeq, estado, fecha_desde: '2025-09-01', motivo: 'Venta a la finca vecina.', responsable_id: 1, tipo_salida: 'venta', observaciones: null, instante: stamp('2025-09-01') });
    else if (estado !== 'en_produccion') history.push({ id: ++stateSeq, estado, fecha_desde: '2025-09-01', motivo: reasons[estado], responsable_id: 1, tipo_salida: null, observaciones: null, instante: stamp('2025-09-01') });
    return { id: i + 1, arete, nombre, raza, procedencia: 'Nacimiento en finca', fecha_ingreso: '2022-06-15', fecha_nacimiento: '2021-09-10', edad_estimada_meses: null, history, version: history.length };
  });
  const stateOn = (animal, date) => [...animal.history].filter(s => s.fecha_desde <= date).sort((a, b) => a.fecha_desde.localeCompare(b.fecha_desde) || a.id - b.id).at(-1);
  const publicAnimal = animal => {
    const { history, ...rest } = animal; const vigente = stateOn(animal, today()) || history[0];
    return structuredClone({ ...rest, estado_actual: vigente.estado, estado_desde: vigente.fecha_desde, tipo_salida: vigente.tipo_salida });
  };

  // Ordeños de los últimos 14 días para los animales en producción. Un turno queda sin registrar a propósito.
  const milkings = [];
  let milkingSeq = 0;
  const base = { 1: [1340, 1010], 3: [1185, 905], 4: [1460, 1120], 7: [980, 760] };
  for (let back = 13; back >= 0; back--) {
    const fecha = addDays(today(), -back);
    for (const [animalId, [morning, afternoon]] of Object.entries(base)) {
      for (const [turno, cl] of [['mañana', morning], ['tarde', afternoon]]) {
        if (back === 0 && turno === 'tarde') continue; // la tarde de hoy queda libre para registrarla
        if (Number(animalId) === 7 && back === 3 && turno === 'tarde') continue; // turno ausente: no equivale a cero
        const wave = ((back * 37 + Number(animalId) * 11 + (turno === 'tarde' ? 5 : 0)) % 9) - 4;
        const producidos = Math.max(0, cl + wave * 35);
        const descartados = (back + Number(animalId)) % 6 === 0 ? 40 + ((back * 13) % 5) * 15 : 0;
        milkings.push({ id: ++milkingSeq, animal_id: Number(animalId), fecha, turno, producidos, descartados, observaciones: descartados ? 'Leche con grumos en un cuarto; se separó.' : null, anulado: false, version: 1, creado_por: 2, creado_en: stamp(fecha, turno === 'mañana' ? 10 : 20), actualizado_en: null, events: [] });
      }
    }
  }
  // Un registro anulado y uno corregido para mostrar la trazabilidad.
  const voided = milkings.find(m => m.animal_id === 3 && m.fecha === addDays(today(), -2) && m.turno === 'tarde');
  voided.anulado = true; voided.version = 2; voided.actualizado_en = stamp(addDays(today(), -1), 13);
  voided.events.push({ tipo: 'anulacion', instante: voided.actualizado_en, responsable_id: 1, motivo: 'Se registró en Lucero, pero el ordeño fue de Aurora.', antes: null, despues: null });
  const corrected = milkings.find(m => m.animal_id === 1 && m.fecha === addDays(today(), -1) && m.turno === 'mañana');
  corrected.version = 2; corrected.actualizado_en = stamp(addDays(today(), -1), 16);
  corrected.events.push({ tipo: 'correccion', instante: corrected.actualizado_en, responsable_id: 1, motivo: 'Se digitó 31,40 en lugar de 13,40.', antes: { producidos: 3140, descartados: 0 }, despues: { producidos: corrected.producidos, descartados: corrected.descartados } });

  const fail = (status, code, message, fields, extra = {}) => { throw new ApiError(status, code, message, fields, extra); };
  const ensure = (...allowed) => {
    if (!current || !users.find(u => u.id === current.id)?.activo) fail(401, 'SESION_EXPIRADA', 'Tu sesión terminó. Vuelve a ingresar.');
    current = users.find(u => u.id === current.id);
    if (allowed.length && !allowed.includes(current.rol)) fail(403, 'SIN_PERMISO', allowed.length === 1 ? 'Esta acción está reservada al administrador.' : 'Tu rol no permite realizar esta acción.');
  };
  const admin = () => ensure('administrador');
  const check = (kind, data) => { const fields = validate(kind, data); if (Object.keys(fields).length) fail(422, 'VALIDACION', 'Revisa los campos indicados.', fields); };
  const find = (list, id) => list.find(item => item.id === Number(id)) || fail(404, 'NO_ENCONTRADO', 'No encontramos este registro.');
  const page = (rows, { page = 1, page_size = 20 } = {}) => ({ items: structuredClone(rows.slice((page - 1) * page_size, page * page_size)), total: rows.length, page: Number(page), page_size: Number(page_size) });
  const list = (rows, { search = '', estado = '', ...rest } = {}) => page(rows.filter(row => (!estado || row.estado_actual === estado) && `${row.arete || ''} ${row.nombre} ${row.email || ''}`.toLowerCase().includes(search.toLowerCase())), rest);
  const liters = data => ({ producidos: parseLiters(data.litros_producidos).cl, descartados: parseLiters(data.litros_descartados).cl });
  const publicMilking = m => {
    const animal = find(animals, m.animal_id);
    return { id: m.id, animal: { id: animal.id, arete: animal.arete, nombre: animal.nombre }, fecha: m.fecha, turno: m.turno, litros_producidos: litersText(m.producidos), litros_descartados: litersText(m.descartados), litros_disponibles: litersText(m.producidos - m.descartados), observaciones: m.observaciones, anulado: m.anulado, version: m.version, creado_por: person(m.creado_por), creado_en: m.creado_en, actualizado_en: m.actualizado_en };
  };
  const totals = rows => {
    const live = rows.filter(m => !m.anulado);
    const p = live.reduce((t, m) => t + m.producidos, 0); const d = live.reduce((t, m) => t + m.descartados, 0);
    return { registros_vigentes: live.length, litros_producidos: litersText(p), litros_descartados: litersText(d), litros_disponibles: litersText(p - d) };
  };
  const checkVersion = (record, version) => { if (version !== record.version) fail(409, 'VERSION_OBSOLETA', 'Otra persona modificó este registro. Vuelve a abrirlo para ver la versión actual.'); };

  const api = {
    session() { ensure(); return { usuario: { ...current } }; },
    login(data) {
      const user = users.find(u => u.email === data.email.trim().toLowerCase());
      if (!user || passwords.get(user.id) !== data.password) fail(401, 'CREDENCIALES_INVALIDAS', 'Correo o contraseña incorrectos.');
      if (!user.activo) fail(403, 'CUENTA_INACTIVA', 'Tu cuenta está inactiva. Contacta al administrador.');
      current = user; return { usuario: { ...user } };
    },
    logout() { current = null; return null; },
    animals(params) { ensure(); return list(animals.map(publicAnimal), params); },
    animal(id) { ensure(); return publicAnimal(find(animals, id)); },
    users(params) { admin(); return list(users, params); },
    user(id) { admin(); return { ...find(users, id) }; },
    createUser(data) {
      admin(); check('user', data);
      if (users.some(u => u.email.toLowerCase() === data.email.toLowerCase())) fail(409, 'EMAIL_DUPLICADO', 'Ese correo ya está registrado.', { email: 'Usa otro correo.' });
      const user = { id: Math.max(...users.map(u => u.id)) + 1, nombre: data.nombre, email: data.email, rol: data.rol, activo: true };
      users.push(user); passwords.set(user.id, data.password); return { ...user };
    },
    updateUser(id, data) {
      admin(); const user = find(users, id); check('user', { ...user, ...data });
      if (data.email && users.some(u => u.id !== user.id && u.email.toLowerCase() === data.email.toLowerCase())) fail(409, 'EMAIL_DUPLICADO', 'Ese correo ya está registrado.', { email: 'Usa otro correo.' });
      const { motivo, ...changes } = data; Object.assign(user, changes); return { ...user };
    },
    createAnimal(data) {
      admin(); check('animal', data);
      const arete = data.arete.trim().toUpperCase();
      if (animals.some(a => a.arete === arete)) fail(409, 'ARETE_DUPLICADO', 'Ese arete ya está registrado.', { arete: 'El arete no se puede repetir ni reutilizar.' });
      const { estado_inicial, ...rest } = data;
      const animal = { ...rest, id: Math.max(0, ...animals.map(a => a.id)) + 1, arete, history: [{ id: ++stateSeq, estado: estado_inicial, fecha_desde: data.fecha_ingreso, motivo: 'Estado inicial al registrar el animal', responsable_id: current.id, tipo_salida: null, observaciones: null, instante: now() }], version: 1 };
      animals.push(animal); return publicAnimal(animal);
    },
    changeState(id, data) {
      admin(); check('state', data); const animal = find(animals, id);
      checkVersion(animal, data.version);
      if (publicAnimal(animal).estado_actual === 'fuera_del_hato') fail(409, 'ESTADO_INCOMPATIBLE', 'Este animal ya salió del hato.');
      if (data.fecha_desde < animal.fecha_ingreso) fail(422, 'VALIDACION', 'Revisa la fecha.', { fecha_desde: 'No puede ser anterior al ingreso.' });
      if (animal.history.some(s => s.fecha_desde === data.fecha_desde)) fail(409, 'CAMBIO_DIARIO_DUPLICADO', 'Ya existe un cambio en esa fecha.', { fecha_desde: 'Selecciona otra fecha.' });
      if (stateOn(animal, data.fecha_desde)?.estado === data.estado) fail(422, 'VALIDACION', 'El animal ya tiene ese estado en esa fecha.', { estado: 'Selecciona un estado distinto.' });
      const next = animal.history.filter(s => s.fecha_desde > data.fecha_desde).map(s => s.fecha_desde).sort()[0];
      if (data.estado !== 'en_produccion' && milkings.some(m => m.animal_id === animal.id && !m.anulado && m.fecha >= data.fecha_desde && (!next || m.fecha < next))) fail(409, 'ESTADO_INCOMPATIBLE', 'Hay ordeños vigentes desde esa fecha. Anúlalos o elige otra fecha.', { fecha_desde: 'Existen ordeños vigentes en el tramo.' });
      const { version, ...change } = data;
      const estado = { id: ++stateSeq, ...change, responsable_id: current.id, tipo_salida: null, observaciones: null, instante: now() };
      animal.history.push(estado); animal.version++;
      return { animal: publicAnimal(animal), estado: { ...estado, animal_id: animal.id } };
    },
    registerExit(id, data) {
      admin(); check('exit', data); const animal = find(animals, id);
      checkVersion(animal, data.version);
      if (animal.history.some(s => s.estado === 'fuera_del_hato')) fail(409, 'ESTADO_INCOMPATIBLE', 'Este animal ya salió del hato.');
      if (data.fecha_efectiva < animal.fecha_ingreso) fail(422, 'VALIDACION', 'Revisa la fecha.', { fecha_efectiva: 'No puede ser anterior al ingreso.' });
      if (animal.history.some(s => s.fecha_desde >= data.fecha_efectiva)) fail(409, 'ESTADO_INCOMPATIBLE', 'Hay un cambio de estado en esa fecha o después. La salida debe ser el último cambio.', { fecha_efectiva: 'Elige una fecha posterior al último cambio de estado.' });
      const blocking = milkings.filter(m => m.animal_id === animal.id && !m.anulado && m.fecha >= data.fecha_efectiva);
      if (blocking.length) fail(409, 'ESTADO_INCOMPATIBLE', `Hay ${blocking.length} ordeño${blocking.length === 1 ? '' : 's'} vigente${blocking.length === 1 ? '' : 's'} desde esa fecha. Anúlalos o elige una fecha posterior.`, { fecha_efectiva: `Último ordeño vigente: ${dateLabel(blocking.map(m => m.fecha).sort().at(-1))}.` });
      const estado = { id: ++stateSeq, estado: 'fuera_del_hato', fecha_desde: data.fecha_efectiva, motivo: data.motivo, tipo_salida: data.tipo, observaciones: data.observaciones || null, responsable_id: current.id, instante: now() };
      animal.history.push(estado); animal.version++;
      return { animal: publicAnimal(animal), estado: { ...estado, animal_id: animal.id } };
    },
    history(id, { tipo = '', ...params } = {}) {
      ensure(); const animal = find(animals, id);
      const events = [];
      const sorted = [...animal.history].sort((a, b) => a.fecha_desde.localeCompare(b.fecha_desde) || a.id - b.id);
      sorted.forEach((s, i) => {
        if (s.estado === 'fuera_del_hato') events.push({ id: `estado-${s.id}`, tipo: 'salida', fecha: s.fecha_desde, instante: s.instante, responsable: person(s.responsable_id), titulo: `Salida del hato · ${exitTypes[s.tipo_salida] || 'Sin tipo'}`, detalle: s.observaciones, motivo: s.motivo });
        else events.push({ id: `estado-${s.id}`, tipo: 'estado', fecha: s.fecha_desde, instante: s.instante, responsable: person(s.responsable_id), titulo: i === 0 ? `Ingreso al hato · ${states[s.estado]}` : `Cambio de estado · ${states[s.estado]}`, detalle: i === 0 ? null : `Antes: ${states[sorted[i - 1].estado]}`, motivo: s.motivo });
      });
      for (const m of milkings.filter(x => x.animal_id === animal.id)) {
        const original = m.events.find(ev => ev.tipo === 'correccion')?.antes || m;
        events.push({ id: `ordeno-${m.id}`, tipo: 'ordeno', fecha: m.fecha, instante: m.creado_en, responsable: person(m.creado_por), titulo: `Ordeño registrado · ${shiftName(m.turno)}`, detalle: `${litersLabel(original.producidos)} producidos · ${litersLabel(original.descartados)} descartados`, motivo: null, ordeno_id: m.id });
        m.events.forEach((ev, i) => events.push({ id: `ordeno-${m.id}-${ev.tipo}-${i}`, tipo: ev.tipo, fecha: m.fecha, instante: ev.instante, responsable: person(ev.responsable_id), titulo: `${{ correccion: 'Ordeño corregido', anulacion: 'Ordeño anulado', reactivacion: 'Ordeño reactivado' }[ev.tipo]} · ${shiftName(m.turno)}`, detalle: ev.antes ? `Producción ${litersLabel(ev.antes.producidos)} → ${litersLabel(ev.despues.producidos)} · descarte ${litersLabel(ev.antes.descartados)} → ${litersLabel(ev.despues.descartados)}` : null, motivo: ev.motivo, ordeno_id: m.id }));
      }
      const wanted = String(tipo).split(',').filter(Boolean);
      const rows = events.filter(ev => !wanted.length || wanted.includes(ev.tipo)).sort((a, b) => b.fecha.localeCompare(a.fecha) || b.instante.localeCompare(a.instante));
      return page(rows, params);
    },
    audit({ entidad, entidad_id, ...params } = {}) {
      admin(); const animal = find(animals, entidad_id);
      const rows = [...animal.history].sort((a, b) => b.instante.localeCompare(a.instante)).map((s, i, all) => ({ id: s.id, entidad, entidad_id: animal.id, accion: s.estado === 'fuera_del_hato' ? 'registrar_salida' : i === all.length - 1 ? 'crear' : 'cambiar_estado', usuario: users.find(u => u.id === s.responsable_id)?.email, usuario_id: s.responsable_id, momento: s.instante, antes: i === all.length - 1 ? null : { estado: all[i + 1].estado }, despues: { estado: s.estado, fecha_desde: s.fecha_desde, ...(s.tipo_salida ? { tipo_salida: s.tipo_salida } : {}) }, motivo: s.motivo }));
      return page(rows, params);
    },
    milkings({ animal_id = '', desde = '', hasta = '', turno = '', incluir_anulados = false, ...params } = {}) {
      ensure();
      const rows = milkings.filter(m => (!animal_id || m.animal_id === Number(animal_id)) && (!desde || m.fecha >= desde) && (!hasta || m.fecha <= hasta) && (!turno || m.turno === turno))
        .sort((a, b) => b.fecha.localeCompare(a.fecha) || b.turno.localeCompare(a.turno) || b.id - a.id);
      const visible = String(incluir_anulados) === 'true' ? rows : rows.filter(m => !m.anulado);
      return { ...page(visible.map(publicMilking), params), totales: totals(rows) };
    },
    milking(id) { ensure(); return publicMilking(find(milkings, id)); },
    profile(id) {
      ensure(); const animal = find(animals, id);
      const own = milkings.filter(m => m.animal_id === animal.id); const live = own.filter(m => !m.anulado).map(m => m.fecha).sort();
      const exit = animal.history.find(h => h.estado === 'fuera_del_hato');
      return { totales: totals(own), desde: live[0] || null, hasta: live.at(-1) || null, salida: exit ? { tipo: exit.tipo_salida, fecha: exit.fecha_desde, motivo: exit.motivo, observaciones: exit.observaciones } : null };
    },
    createMilking(data) {
      ensure('administrador', 'operario'); check('milking', data);
      const animal = find(animals, data.animal_id);
      if (data.fecha < animal.fecha_ingreso) fail(422, 'VALIDACION', 'Revisa la fecha.', { fecha: 'No puede ser anterior al ingreso del animal.' });
      const existing = milkings.find(m => m.animal_id === animal.id && m.fecha === data.fecha && m.turno === data.turno);
      if (existing) fail(409, 'ORDENO_DUPLICADO', `${animal.arete} ya tiene un ordeño ${existing.anulado ? 'anulado ' : ''}el ${dateLabel(data.fecha)} en la ${data.turno}.`, { turno: existing.anulado ? 'Ese registro está anulado. Un administrador puede reactivarlo.' : 'Corrige el registro existente en lugar de crear otro.' }, { existente_id: existing.id });
      const state = stateOn(animal, data.fecha);
      if (state?.estado !== 'en_produccion') fail(409, 'ESTADO_INCOMPATIBLE', `${animal.arete} figuraba como «${states[state?.estado] || 'sin estado'}» en esa fecha. Solo se registran ordeños de animales en producción.`, { animal_id: 'El animal no estaba en producción en esa fecha.' });
      const { producidos, descartados } = liters(data);
      const m = { id: ++milkingSeq, animal_id: animal.id, fecha: data.fecha, turno: data.turno, producidos, descartados, observaciones: data.observaciones || null, anulado: false, version: 1, creado_por: current.id, creado_en: now(), actualizado_en: null, events: [] };
      milkings.push(m); return publicMilking(m);
    },
    correctMilking(id, data) {
      admin(); check('correction', data); const m = find(milkings, id);
      checkVersion(m, data.version);
      if (m.anulado) fail(409, 'ESTADO_INCOMPATIBLE', 'Este ordeño está anulado. Reactívalo antes de corregirlo.');
      const next = liters(data);
      if (next.producidos === m.producidos && next.descartados === m.descartados && (data.observaciones || null) === m.observaciones) fail(422, 'VALIDACION', 'No hay cambios para guardar.', { litros_producidos: 'Modifica al menos un valor antes de guardar.' });
      m.events.push({ tipo: 'correccion', instante: now(), responsable_id: current.id, motivo: data.motivo, antes: { producidos: m.producidos, descartados: m.descartados }, despues: next });
      Object.assign(m, next, { observaciones: data.observaciones || null, version: m.version + 1, actualizado_en: now() });
      return publicMilking(m);
    },
    voidMilking(id, data) {
      admin(); check('reason', data); const m = find(milkings, id);
      checkVersion(m, data.version);
      if (m.anulado) fail(409, 'ESTADO_INCOMPATIBLE', 'Este ordeño ya estaba anulado.');
      m.events.push({ tipo: 'anulacion', instante: now(), responsable_id: current.id, motivo: data.motivo, antes: null, despues: null });
      Object.assign(m, { anulado: true, version: m.version + 1, actualizado_en: now() }); return publicMilking(m);
    },
    restoreMilking(id, data) {
      admin(); check('reason', data); const m = find(milkings, id);
      checkVersion(m, data.version);
      if (!m.anulado) fail(409, 'ESTADO_INCOMPATIBLE', 'Este ordeño ya está vigente.');
      if (stateOn(find(animals, m.animal_id), m.fecha)?.estado !== 'en_produccion') fail(409, 'ESTADO_INCOMPATIBLE', 'El animal ya no figura en producción en esa fecha; no se puede reactivar.');
      m.events.push({ tipo: 'reactivacion', instante: now(), responsable_id: current.id, motivo: data.motivo, antes: null, despues: null });
      Object.assign(m, { anulado: false, version: m.version + 1, actualizado_en: now() }); return publicMilking(m);
    },
  };
  return Object.fromEntries(Object.entries(api).map(([key, fn]) => [key, async (...args) => {
    await new Promise(resolve => setTimeout(resolve, 180));
    return fn(...args);
  }]));
}
