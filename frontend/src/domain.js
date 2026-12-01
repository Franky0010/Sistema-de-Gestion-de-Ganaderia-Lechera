export const roles = { administrador: 'Administrador', operario: 'Operario', propietario: 'Propietario' };
export const states = { en_produccion: 'En producción', seco: 'Seco', no_productivo: 'No productivo', fuera_del_hato: 'Fuera del hato' };
export const canManage = user => user?.rol === 'administrador';
export const canRecordMilking = user => user?.rol === 'administrador' || user?.rol === 'operario';
export const shifts = { 'mañana': 'Mañana', tarde: 'Tarde' };
export const exitTypes = { venta: 'Venta', muerte: 'Muerte', descarte: 'Descarte', robo: 'Robo', traslado: 'Traslado' };

// Litros con hasta dos decimales -> centilitros enteros (RF06). Acepta coma o punto decimal.
export function parseLiters(value) {
  const text = String(value ?? '').trim().replace(',', '.');
  if (!text) return { error: 'empty' };
  if (!/^\d{1,5}(\.\d{1,2})?$/.test(text)) return { error: /^\d+\.\d{3,}$/.test(text) ? 'decimals' : 'format' };
  const [whole, fraction = ''] = text.split('.');
  return { cl: Number(whole) * 100 + Number(fraction.padEnd(2, '0')) };
}
export const litersText = cl => `${Math.trunc(cl / 100)}.${String(Math.abs(cl % 100)).padStart(2, '0')}`;
const litersFormat = new Intl.NumberFormat('es-CO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const litersLabel = value => `${litersFormat.format(typeof value === 'string' ? Number(value) : value / 100)} L`;
export const timeLabel = value => value ? new Intl.DateTimeFormat('es-CO', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Bogota' }).format(new Date(value)) : '';
export const addDays = (value, days) => { const d = new Date(`${value}T12:00:00Z`); d.setUTCDate(d.getUTCDate() + days); return d.toISOString().slice(0, 10); };
export const today = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Bogota', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
export const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const dateLabel = value => value ? new Intl.DateTimeFormat('es-CO', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date(`${value}T12:00:00Z`)) : 'Sin fecha';

export function validate(kind, data, now = today()) {
  const errors = {};
  const required = (key, label, max) => {
    if (!String(data[key] ?? '').trim()) errors[key] = `Ingresa ${label}.`;
    else if (max && String(data[key]).length > max) errors[key] = `Usa máximo ${max} caracteres.`;
  };
  if (kind === 'login' || kind === 'user') {
    required('email', 'el correo electrónico', 254);
    if (data.email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(data.email)) errors.email = 'Escribe un correo electrónico válido.';
    if (kind === 'login' || !data.id) required('password', 'la contraseña');
    if (kind === 'user') {
      required('nombre', 'el nombre completo', 120);
      if (!roles[data.rol]) errors.rol = 'Selecciona un rol.';
      if (!data.id && (data.password?.length < 8 || data.password?.length > 128)) errors.password = 'Usa entre 8 y 128 caracteres.';
    }
  }
  if (kind === 'animal') {
    required('arete', 'el arete', 40); required('raza', 'la raza', 80); required('procedencia', 'la procedencia', 160);
    if (data.nombre?.length > 120) errors.nombre = 'Usa máximo 120 caracteres.';
    required('fecha_ingreso', 'la fecha de ingreso');
    if (data.fecha_ingreso > now) errors.fecha_ingreso = 'La fecha de ingreso no puede ser futura.';
    if (Boolean(data.fecha_nacimiento) === (data.edad_estimada_meses !== null)) errors.fecha_nacimiento = 'Indica nacimiento o edad estimada, solo uno de los dos.';
    if (data.fecha_nacimiento && (data.fecha_nacimiento > now || data.fecha_nacimiento > data.fecha_ingreso)) errors.fecha_nacimiento = 'El nacimiento debe ser anterior o igual al ingreso.';
    if (data.edad_estimada_meses !== null && (!Number.isInteger(data.edad_estimada_meses) || data.edad_estimada_meses < 0)) errors.edad_estimada_meses = 'Ingresa una edad válida en meses completos.';
    if (!['en_produccion', 'seco', 'no_productivo'].includes(data.estado_inicial)) errors.estado_inicial = 'Selecciona un estado inicial válido.';
  }
  if (kind === 'state') {
    required('motivo', 'el motivo del cambio', 500); required('fecha_desde', 'la fecha efectiva');
    if (!['en_produccion', 'seco', 'no_productivo'].includes(data.estado)) errors.estado = 'Selecciona un estado productivo.';
    if (data.fecha_desde > now) errors.fecha_desde = 'La fecha efectiva no puede ser futura.';
  }
  if (kind === 'milking' || kind === 'correction') {
    if (kind === 'milking') {
      if (!Number.isInteger(data.animal_id) || data.animal_id < 1) errors.animal_id = 'Selecciona el animal ordeñado.';
      required('fecha', 'la fecha del ordeño');
      if (data.fecha > now) errors.fecha = 'La fecha del ordeño no puede ser futura.';
      if (!shifts[data.turno]) errors.turno = 'Selecciona el turno.';
    } else required('motivo', 'el motivo de la corrección', 500);
    const liters = {};
    for (const [key, label] of [['litros_producidos', 'los litros producidos'], ['litros_descartados', 'los litros descartados']]) {
      const parsed = parseLiters(data[key]);
      if (parsed.error === 'empty') errors[key] = `Ingresa ${label}. Si no hubo leche, escribe 0.`;
      else if (parsed.error === 'decimals') errors[key] = 'Usa máximo dos decimales.';
      else if (parsed.error) errors[key] = 'Escribe una cantidad válida, sin signos. Ej. 12,5';
      else liters[key] = parsed.cl;
    }
    if (liters.litros_descartados > liters.litros_producidos) errors.litros_descartados = 'El descarte no puede superar la producción.';
    if (data.observaciones?.length > 500) errors.observaciones = 'Usa máximo 500 caracteres.';
  }
  if (kind === 'exit') {
    if (!exitTypes[data.tipo]) errors.tipo = 'Selecciona el tipo de salida.';
    required('fecha_efectiva', 'la fecha efectiva'); required('motivo', 'el motivo de la salida', 500);
    if (data.fecha_efectiva > now) errors.fecha_efectiva = 'La fecha efectiva no puede ser futura.';
    if (data.observaciones?.length > 500) errors.observaciones = 'Usa máximo 500 caracteres.';
  }
  if (kind === 'reason') required('motivo', 'el motivo', 500);
  return errors;
}
