import { milkingOut, totalsOut, profileOut, eventOut, mergeEvents } from './adaptador.js';

export class ApiError extends Error {
  constructor(status, code, message, fields = {}, extra = {}) {
    super(message); this.status = status; this.code = code; this.fields = fields;
    if (extra.existente_id) this.existingId = extra.existente_id;
  }
}

export function normalizeError(status, body) {
  if (body?.error) return new ApiError(status, body.error.code, body.error.message || 'No se pudo completar la operación.', body.error.fields || {}, body.error);
  if (Array.isArray(body?.detail)) {
    const fields = {};
    for (const item of body.detail) fields[item.loc?.at(-1)] = 'Revisa este valor.';
    return new ApiError(status, 'VALIDACION', 'Revisa los campos indicados.', fields);
  }
  const fallback = status === 401 ? 'La sesión terminó. Inicia sesión de nuevo.' : status === 403 ? 'No tienes permiso para realizar esta acción.' : status === 404 ? 'No se encontró el recurso. Si estás integrando la API, verifica que la ruta esté implementada.' : status === 429 ? 'Demasiados intentos. Espera un momento antes de volver a intentar.' : 'No se pudo completar la operación. Intenta de nuevo.';
  return new ApiError(status, 'HTTP_ERROR', typeof body?.detail === 'string' ? body.detail : fallback);
}

export function createApi(fetcher = fetch) {
  async function request(path, method = 'GET', data, csrf) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 15000);
    try {
      const headers = { Accept: 'application/json' };
      if (data !== undefined) headers['Content-Type'] = 'application/json';
      if (csrf) headers['X-CSRF-Token'] = csrf;
      const response = await fetcher(`/api/v1${path}`, { method, headers, credentials: 'same-origin', cache: 'no-store', signal: controller.signal, ...(data === undefined ? {} : { body: JSON.stringify(data) }) });
      if (response.status === 204) return null;
      const body = await response.json().catch(() => null);
      if (!response.ok) throw normalizeError(response.status, body);
      if (!body) throw new ApiError(502, 'RESPUESTA_INVALIDA', 'El servidor devolvió una respuesta inesperada.');
      return body;
    } catch (error) {
      if (error instanceof ApiError) throw error;
      throw new ApiError(0, 'CONEXION', method === 'GET' ? 'No pudimos conectar con el servidor. Comprueba tu conexión e intenta de nuevo.' : 'No recibimos confirmación del servidor. Comprueba el registro antes de repetir para evitar duplicados.');
    } finally { clearTimeout(timeout); }
  }
  async function write(path, method, data) {
    const { csrf_token } = await request('/auth/csrf');
    if (!csrf_token) throw new ApiError(502, 'CSRF_AUSENTE', 'No se pudo preparar una solicitud segura. Vuelve a intentar.');
    return request(path, method, data, csrf_token);
  }
  const query = values => new URLSearchParams(Object.entries(values).filter(([,v]) => v !== '' && v != null)).toString();
  // Recorre todas las páginas cuando el servidor no ofrece el filtro que necesita la vista.
  async function everything(path, params = {}) {
    const rows = [];
    for (let page = 1; ; page++) {
      const data = await request(`${path}?${query({ ...params, page, page_size: 100 })}`);
      rows.push(...data.items);
      if (page * 100 >= data.total || !data.items.length) return rows;
    }
  }
  const slice = (rows, page = 1, pageSize = 20) => ({ items: rows.slice((page - 1) * pageSize, page * pageSize), total: rows.length, page: Number(page), page_size: Number(pageSize) });
  const animalRefs = new Map();
  const animalRef = id => {
    if (!animalRefs.has(id)) animalRefs.set(id, request(`/animales/${id}`).then(a => ({ id: a.id, arete: a.arete, nombre: a.nombre })).catch(() => { animalRefs.delete(id); return null; }));
    return animalRefs.get(id);
  };
  const milking = async m => milkingOut(m, m.animal ? null : await animalRef(m.animal_id));
  // Cambia el nombre de los campos de error para que aparezcan junto al control correcto.
  const renameFields = (map, promise) => promise.catch(error => {
    if (error instanceof ApiError && error.fields) error.fields = Object.fromEntries(Object.entries(error.fields).map(([k, v]) => [map[k] || k, v]));
    throw error;
  });
  return {
    session: () => request('/auth/session'),
    login: data => write('/auth/login', 'POST', data),
    logout: () => write('/auth/logout', 'POST'),
    // El backend busca por arete (`q`) y no filtra por estado: ese filtro se aplica aquí.
    animals: async ({ search = '', estado = '', page = 1, page_size = 20 } = {}) => {
      if (!estado) return request(`/animales?${query({ q: search, page, page_size })}`);
      return slice((await everything('/animales', { q: search })).filter(a => a.estado_actual === estado), page, page_size);
    },
    animal: id => request(`/animales/${id}`),
    createAnimal: data => write('/animales', 'POST', data),
    changeState: (id, data) => write(`/animales/${id}/estados`, 'POST', data),
    users: params => request(`/usuarios?${query(params)}`),
    user: id => request(`/usuarios/${id}`),
    createUser: data => write('/usuarios', 'POST', data),
    updateUser: (id, data) => write(`/usuarios/${id}`, 'PATCH', data),
    // Sprint 2: rutas de la rama feature/s2-ht-02-ordenos (ver docs/contrato-api-sprint2.md)
    profile: async id => profileOut(await request(`/animales/${id}/ficha`)),
    history: async (id, { tipo = '', page = 1, page_size = 20 } = {}) => {
      const types = String(tipo).split(',').filter(Boolean);
      if (types.length <= 1) {
        const data = await request(`/animales/${id}/historial?${query({ tipo: types[0], orden: 'desc', page, page_size })}`);
        return { ...data, items: data.items.map(eventOut) };
      }
      const lists = await Promise.all(types.map(t => everything(`/animales/${id}/historial`, { tipo: t, orden: 'desc' })));
      const merged = mergeEvents(lists, Number(page), Number(page_size));
      return { ...merged, items: merged.items.map(eventOut) };
    },
    audit: ({ entidad_id, page = 1, page_size = 50 } = {}) => request(`/animales/${entidad_id}/auditoria?${query({ page, page_size: Math.min(page_size, 100) })}`),
    registerExit: (id, { fecha_efectiva, ...data }) => renameFields({ fecha: 'fecha_efectiva' }, write(`/animales/${id}/salida`, 'POST', { ...data, fecha: fecha_efectiva })),
    // El listado general de ordeños con totales (#52) aún no existe en el backend.
    milkings: async params => {
      try {
        const data = await request(`/ordenos?${query(params)}`);
        return { ...data, items: await Promise.all(data.items.map(milking)), totales: totalsOut(data.totales) };
      } catch (error) {
        if (error instanceof ApiError && (error.status === 404 || error.status === 405)) throw new ApiError(501, 'NO_DISPONIBLE', 'El listado de ordeños con totales todavía no está disponible en el servidor (subtarea #52).');
        throw error;
      }
    },
    milking: async id => milking(await request(`/ordenos/${id}`)),
    createMilking: async data => milking(await write('/ordenos', 'POST', data)),
    correctMilking: async (id, data) => milking(await write(`/ordenos/${id}`, 'PATCH', data)),
    voidMilking: async (id, data) => milking(await write(`/ordenos/${id}/anular`, 'POST', data)),
    restoreMilking: async (id, data) => milking(await write(`/ordenos/${id}/reactivar`, 'POST', data)),
  };
}
