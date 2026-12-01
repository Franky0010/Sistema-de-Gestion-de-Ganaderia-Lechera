// Prueba contra el backend REAL del Sprint 2. Solo corre si se define INTEGRACION_URL, por ejemplo:
//   INTEGRACION_URL=http://127.0.0.1:5175/ui/ INTEGRACION_EMAIL=admin@finca.co INTEGRACION_PASSWORD=... npx playwright test integracion
// Requiere la API levantada con una base vacía y un administrador (python -m app.cli.crear_admin).
import { test, expect } from '@playwright/test';

const url = process.env.INTEGRACION_URL;
test.skip(!url, 'Define INTEGRACION_URL para probar contra la API real.');
test.describe.configure({ mode: 'serial' });

const daysAgo = n => { const d = new Date(Date.now() - 5 * 3600e3); d.setUTCDate(d.getUTCDate() - n); return d.toISOString().slice(0, 10); };
const suffix = String(Date.now()).slice(-4);
const areteA = `I-${suffix}A`, areteB = `I-${suffix}B`;

async function login(page) {
  await page.goto(url);
  await page.getByLabel('Correo electrónico').fill(process.env.INTEGRACION_EMAIL);
  await page.locator('#password').fill(process.env.INTEGRACION_PASSWORD);
  await page.getByRole('button', { name: 'Iniciar sesión', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Animales', exact: true })).toBeVisible();
}
async function createAnimal(page, arete, nombre) {
  await page.goto(`${url}#/animales/nuevo`);
  await page.getByLabel('Arete', { exact: false }).fill(arete);
  await page.getByLabel('Nombre (opcional)').fill(nombre);
  await page.getByLabel('Raza', { exact: false }).fill('Holstein');
  await page.getByLabel('Procedencia', { exact: false }).fill('Prueba de integración');
  await page.getByLabel('Fecha de ingreso', { exact: false }).fill(daysAgo(5));
  await page.getByLabel('Fecha de nacimiento', { exact: false }).fill('2022-01-01');
  await page.getByLabel('Estado inicial', { exact: false }).selectOption('en_produccion');
  await page.getByRole('button', { name: 'Guardar animal', exact: true }).click();
  await expect(page.locator('#notice')).toContainText('registró');
}
async function addMilking(page, arete, fecha, turno, producidos, descartados = '0') {
  await page.goto(`${url}#/ordenos/nuevo`);
  await page.getByLabel('Animal', { exact: false }).selectOption({ label: arete });
  await page.getByLabel('Fecha del ordeño', { exact: false }).fill(fecha);
  await page.getByRole('radio', { name: turno }).check();
  await page.getByLabel('Litros producidos', { exact: false }).fill(producidos);
  await page.getByLabel('Litros descartados', { exact: false }).fill(descartados);
  await page.getByRole('button', { name: 'Guardar ordeño', exact: true }).click();
}

test('integración: ordeño, duplicado, corrección, anulación, ficha, auditoría y salida', async ({ page }) => {
  await login(page);
  await createAnimal(page, areteA, 'Integración A');
  await createAnimal(page, areteB, 'Integración B');

  // Búsqueda por arete y filtro de estado (aplicado en el cliente)
  await page.goto(`${url}#/animales?search=${areteA}`);
  await expect(page.getByRole('link', { name: areteA, exact: true })).toBeVisible();
  await page.goto(`${url}#/animales?estado=seco`);
  await expect(page.getByRole('link', { name: areteA, exact: true })).toHaveCount(0);

  // Registro (#47): litros como texto y llegada a la ficha
  await addMilking(page, `${areteA} · Integración A`, daysAgo(1), 'Mañana', '12,5', '0,5');
  await expect(page.getByRole('heading', { name: `${areteA} · Integración A` })).toBeVisible();
  await expect(page.locator('.totals-main dd')).toHaveText('12,00 L');

  // Duplicado y validación del servidor (#49)
  await addMilking(page, `${areteA} · Integración A`, daysAgo(1), 'Mañana', '9');
  await expect(page.locator('#form-error')).toContainText('Ya existe');
  await expect(page.locator('#turno-error')).toBeVisible();

  // Ficha e historial (#55)
  await page.goto(`${url}#/animales`);
  await page.getByRole('link', { name: areteA, exact: true }).click();
  await expect(page.locator('.timeline')).toContainText('Ordeño registrado · Mañana');
  await expect(page.locator('.timeline')).toContainText('12,50 L producidos');
  await expect(page.locator('.timeline')).toContainText('admin@finca.co');
  await page.getByRole('button', { name: 'Estados y salida', exact: true }).click();
  await expect(page.locator('.timeline')).toContainText('Estado · En producción');
  await expect(page.locator('.timeline')).not.toContainText('Ordeño registrado');

  // Auditoría completa y corrección (#53) desde el historial
  await page.getByText('Auditoría administrativa').click();
  await expect(page.locator('.audit-table')).toContainText('ordeño #');
  await page.getByRole('button', { name: 'Todo', exact: true }).click();
  const link = page.getByRole('link', { name: 'Corregir o anular' }).first();
  const ordenoId = (await link.getAttribute('href')).match(/ordenos\/(\d+)/)[1];
  await link.click();
  await expect(page.getByRole('heading', { name: 'Corregir ordeño' })).toBeVisible();
  await expect(page.getByLabel('Litros producidos', { exact: false })).toHaveValue('12,50');
  await page.getByLabel('Litros producidos', { exact: false }).fill('13,4');
  await page.getByLabel('Motivo de la corrección', { exact: false }).fill('Lectura errada del medidor');
  await page.getByRole('button', { name: 'Guardar corrección', exact: true }).click();
  await expect(page.locator('.totals-main dd')).toHaveText('12,90 L');
  await expect(page.locator('.timeline')).toContainText('Ordeño corregido · Mañana');
  await expect(page.locator('.timeline')).toContainText('12,50 L → 13,40 L');

  // Anular y reactivar con motivo
  await page.goto(`${url}#/ordenos/${ordenoId}/corregir`);
  await page.getByRole('button', { name: 'Anular este ordeño' }).click();
  await page.getByLabel('Motivo de la anulación').fill('Prueba de anulación');
  await page.getByRole('dialog').getByRole('button', { name: 'Anular ordeño', exact: true }).click();
  await expect(page.locator('.profile-quiet')).toContainText('no tiene ordeños vigentes');
  await page.goto(`${url}#/ordenos/${ordenoId}/corregir`);
  await expect(page.getByRole('heading', { name: 'Ordeño anulado' })).toBeVisible();
  await page.getByRole('button', { name: 'Reactivar ordeño' }).click();
  await page.getByLabel('Motivo de la reactivación').fill('Prueba de reactivación');
  await page.getByRole('dialog').getByRole('button', { name: 'Reactivar ordeño', exact: true }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.goto(`${url}#/animales`);
  await page.getByRole('link', { name: areteA, exact: true }).click();
  await expect(page.locator('.totals-main dd')).toHaveText('12,90 L');
  await page.getByRole('button', { name: 'Correcciones', exact: true }).click();
  await expect(page.locator('.timeline')).toContainText('Ordeño reactivado');
  await expect(page.locator('.timeline')).toContainText('Ordeño anulado');

  // Salida (#45): bloqueada por ordeño vigente posterior, luego permitida en el otro animal
  await page.goto(`${url}#/animales/${page.url().match(/animales\/(\d+)/)?.[1] || ''}`);
  await page.getByRole('link', { name: 'Registrar salida', exact: true }).click();
  await page.getByRole('radio', { name: 'Venta' }).check();
  await page.getByLabel('Fecha efectiva', { exact: false }).fill(daysAgo(2));
  await page.getByRole('textbox', { name: 'Motivo', exact: true }).fill('Venta de prueba');
  await page.getByRole('button', { name: 'Registrar salida', exact: true }).click();
  await page.getByRole('button', { name: 'Registrar salida', exact: true }).last().click();
  await expect(page.locator('#form-error')).toBeVisible();
  const blocked = await page.locator('#form-error').innerText();

  await page.goto(`${url}#/animales`);
  await page.getByRole('link', { name: areteB, exact: true }).click();
  await page.getByRole('link', { name: 'Registrar salida', exact: true }).click();
  await page.getByRole('radio', { name: 'Traslado' }).check();
  await page.getByLabel('Fecha efectiva', { exact: false }).fill(daysAgo(1));
  await page.getByRole('textbox', { name: 'Motivo', exact: true }).fill('Traslado a otra finca');
  await page.getByRole('button', { name: 'Registrar salida', exact: true }).click();
  await page.getByRole('button', { name: 'Registrar salida', exact: true }).last().click();
  await expect(page.locator('.status-note')).toContainText('Traslado');
  await expect(page.locator('.timeline')).toContainText('Salida del hato · Traslado');

  // Listado general (#51): el backend aún no tiene GET /ordenos
  await page.goto(`${url}#/ordenos`);
  await expect(page.getByRole('heading', { name: 'El listado general aún no está disponible' })).toBeVisible();
  test.info().annotations.push({ type: 'salida bloqueada', description: blocked });
});
