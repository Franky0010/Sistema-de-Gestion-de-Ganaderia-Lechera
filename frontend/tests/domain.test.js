import test from 'node:test';
import assert from 'node:assert/strict';
import { validate, escapeHtml, canManage } from '../src/domain.js';
import { createApi, normalizeError } from '../src/api.js';
import { createDemoApi } from '../src/demo.js';

const animal={arete:'V-100',nombre:null,raza:'Jersey',procedencia:'Compra',fecha_ingreso:'2026-10-01',fecha_nacimiento:'2022-02-01',edad_estimada_meses:null,estado_inicial:'seco'};
test('animal: nacimiento o edad, fechas y estado de salida',()=>{
  assert.deepEqual(validate('animal',animal,'2026-11-02'),{});
  assert.ok(validate('animal',{...animal,edad_estimada_meses:12},'2026-11-02').fecha_nacimiento);
  assert.ok(validate('animal',{...animal,fecha_nacimiento:'2026-10-02'},'2026-11-02').fecha_nacimiento);
  assert.ok(validate('animal',{...animal,fecha_ingreso:'2027-01-01'},'2026-11-02').fecha_ingreso);
  assert.ok(validate('animal',{...animal,estado_inicial:'fuera_del_hato'},'2026-11-02').estado_inicial);
  assert.deepEqual(validate('animal',{...animal,fecha_nacimiento:null,edad_estimada_meses:0},'2026-11-02'),{});
});
test('usuarios: no exigir password al editar y rechazar rol inválido',()=>{
  assert.deepEqual(validate('user',{id:1,nombre:'Ana',email:'ana@test.co',rol:'administrador'}),{});
  assert.ok(validate('user',{nombre:'Ana',email:'ana@test.co',rol:'root',password:'short'}).password);
  assert.equal(canManage({rol:'operario'}),false);
  assert.equal(escapeHtml('<script>"x"</script>'),'&lt;script&gt;&quot;x&quot;&lt;/script&gt;');
});
test('API: escritura obtiene CSRF, envía cookie y no altera contraseña',async()=>{
  const calls=[];
  const api=createApi(async(url,opts)=>{
    calls.push({url,...opts});
    return new Response(JSON.stringify(url.endsWith('csrf')?{csrf_token:'secret'}:{usuario:{id:1}}),{status:200});
  });
  await api.login({email:'ana@test.co',password:' pass word '});
  assert.equal(calls.length,2);
  assert.equal(calls[0].url,'/api/v1/auth/csrf');
  assert.equal(calls[1].headers['X-CSRF-Token'],'secret');
  assert.equal(calls[1].credentials,'same-origin');
  assert.equal(JSON.parse(calls[1].body).password,' pass word ');
});
test('API: falla cerrada sin CSRF y no reintenta una escritura fallida',async()=>{
  let n=0;
  const api=createApi(async()=>{ n++; return new Response('{}',{status:200}); });
  await assert.rejects(api.logout(),{code:'CSRF_AUSENTE'});
  assert.equal(n,1);
  n=0;
  const failing=createApi(async()=>{
    n++; if(n===1) return new Response('{"csrf_token":"x"}',{status:200});
    throw new TypeError('offline');
  });
  await assert.rejects(failing.createAnimal(animal),{code:'CONEXION'});
  assert.equal(n,2);
});
test('API: logout 204 y normalización de errores FastAPI',async()=>{
  const api=createApi(async url=>url.endsWith('csrf')?new Response('{"csrf_token":"x"}'):new Response(null,{status:204}));
  assert.equal(await api.logout(),null);
  assert.equal(normalizeError(422,{detail:[{loc:['body','arete'],msg:'bad'}]}).fields.arete,'Revisa este valor.');
  assert.equal(normalizeError(409,{error:{code:'ARETE_DUPLICADO',message:'Duplicado',fields:{arete:'Otro'}}}).code,'ARETE_DUPLICADO');
});
test('demo: permisos, duplicados y conflicto de versión',async()=>{
  const api=createDemoApi();
  await api.login({email:'operario@demo.local',password:'Demo12345'});
  await assert.rejects(api.createAnimal(animal),{status:403});
  await api.login({email:'admin@demo.local',password:'Demo12345'});
  const created=await api.createAnimal(animal);
  await assert.rejects(api.createAnimal({...animal,arete:' v-100 '}),{code:'ARETE_DUPLICADO'});
  await assert.rejects(api.changeState(created.id,{estado:'en_produccion',fecha_desde:'2026-10-02',motivo:'Cambio',version:0}),{code:'VERSION_OBSOLETA'});
});

// Sprint 2
import { parseLiters, litersText, litersLabel, today as hoy } from '../src/domain.js';
const ordeno={animal_id:1,fecha:'2026-11-01',turno:'mañana',litros_producidos:'12,5',litros_descartados:'0',observaciones:null};
test('litros: dos decimales, coma o punto y centilitros enteros',()=>{
  assert.deepEqual(parseLiters('12,5'),{cl:1250});
  assert.deepEqual(parseLiters('0'),{cl:0});
  assert.equal(parseLiters('1.234').error,'decimals');
  assert.equal(parseLiters('-3').error,'format');
  assert.equal(parseLiters('').error,'empty');
  assert.equal(litersText(1205),'12.05');
  assert.equal(litersLabel('3.50').replace(/\s/g,' '),'3,50 L');
});
test('ordeño: turno, fecha futura, descarte mayor y motivo en corrección',()=>{
  assert.deepEqual(validate('milking',ordeno,'2026-11-02'),{});
  assert.ok(validate('milking',{...ordeno,turno:'noche'},'2026-11-02').turno);
  assert.ok(validate('milking',{...ordeno,fecha:'2026-11-03'},'2026-11-02').fecha);
  assert.ok(validate('milking',{...ordeno,litros_descartados:'13'},'2026-11-02').litros_descartados);
  assert.ok(validate('milking',{...ordeno,animal_id:null},'2026-11-02').animal_id);
  assert.ok(validate('correction',{litros_producidos:'1',litros_descartados:'0',motivo:''}).motivo);
  assert.ok(validate('exit',{tipo:'regalo',fecha_efectiva:'2026-11-01',motivo:'x'},'2026-11-02').tipo);
});
test('demo: duplicado con id existente, estado incompatible, totales sin anulados y salida bloqueada',async()=>{
  const api=createDemoApi();
  await api.login({email:'operario@demo.local',password:'Demo12345'});
  const payload={animal_id:1,fecha:hoy(),turno:'mañana',litros_producidos:'10.00',litros_descartados:'0.00',observaciones:null};
  const dup=await api.createMilking(payload).catch(err=>err);
  assert.equal(dup.code,'ORDENO_DUPLICADO'); assert.ok(dup.existingId);
  await assert.rejects(api.createMilking({...payload,animal_id:2}),{code:'ESTADO_INCOMPATIBLE'});
  const created=await api.createMilking({...payload,turno:'tarde'});
  assert.equal(created.litros_disponibles,'10.00');
  await assert.rejects(api.voidMilking(created.id,{motivo:'x',version:1}),{status:403});
  await api.login({email:'admin@demo.local',password:'Demo12345'});
  const before=(await api.milkings({animal_id:1})).totales;
  await api.voidMilking(created.id,{motivo:'Error de digitación',version:1});
  const after=(await api.milkings({animal_id:1})).totales;
  assert.equal(after.registros_vigentes,before.registros_vigentes-1);
  await assert.rejects(api.restoreMilking(created.id,{motivo:'x',version:1}),{code:'VERSION_OBSOLETA'});
  const animal=await api.animal(1);
  await assert.rejects(api.registerExit(1,{tipo:'venta',fecha_efectiva:hoy(),motivo:'Venta',observaciones:null,version:animal.version}),{code:'ESTADO_INCOMPATIBLE'});
  const history=await api.history(1,{tipo:'anulacion'});
  assert.equal(history.items[0].motivo,'Error de digitación');
});

// Adaptador al backend real (rama feature/s2-ht-02-ordenos)
import { milkingOut, eventOut, profileOut, mergeEvents } from '../src/adaptador.js';
test('adaptador: ordeño, ficha e historial del backend a la forma de las vistas',()=>{
  const m=milkingOut({id:5,animal_id:3,fecha:'2026-11-30',turno:'mañana',litros_producidos:12.5,litros_descartados:0.5,litros_disponibles:12,observaciones:null,anulado:false,version:2,responsable:'ana@finca.co'},{id:3,arete:'V-003',nombre:'Lucero'});
  assert.equal(m.litros_producidos,'12.50'); assert.equal(m.litros_disponibles,'12.00');
  assert.equal(m.animal.arete,'V-003'); assert.equal(m.creado_por.nombre,'ana@finca.co');
  const p=profileOut({salida:{tipo:'venta'},resumen_productivo:{ordenos_vigentes:2,litros_producidos:20.1,litros_descartados:0,litros_disponibles:20.1,primer_ordeno:'2026-11-01',ultimo_ordeno:'2026-11-02'}});
  assert.deepEqual(p.totales,{registros_vigentes:2,litros_producidos:'20.10',litros_descartados:'0.00',litros_disponibles:'20.10'});
  assert.equal(p.salida.tipo,'venta');
  const ev=eventOut({tipo:'correccion',momento:'2026-12-01T15:00:00Z',fecha:'2026-11-30',entidad:'ordeno',entidad_id:5,responsable:'ana@finca.co',motivo:'Error',detalle:{turno:'tarde',antes:{litros_producidos:12.5,litros_descartados:0},despues:{litros_producidos:13.4,litros_descartados:0}}});
  assert.equal(ev.titulo,'Ordeño corregido · Tarde'); assert.match(ev.detalle,/12,50\sL → 13,40\sL/); assert.equal(ev.ordeno_id,5);
  assert.equal(eventOut({tipo:'salida',momento:'x',fecha:'2026-11-01',entidad:'salida',entidad_id:1,detalle:{tipo:'traslado'}}).titulo,'Salida del hato · Traslado');
  const merged=mergeEvents([[{momento:'2026-01-01T00:00:00Z'}],[{momento:'2026-02-01T00:00:00Z'}]],1,20);
  assert.equal(merged.items[0].momento,'2026-02-01T00:00:00Z'); assert.equal(merged.total,2);
});
