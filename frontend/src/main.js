import './styles.css';
import { createApi } from './api.js';
import { canManage, canRecordMilking, escapeHtml as e, validate, today, addDays, parseLiters, litersLabel, litersText, dateLabel } from './domain.js';
import { shell, loginView, listView, animalForm, userForm, stateForm, heading, field } from './views.js';
import { milkingList, milkingForm, pendingList, correctionForm, voidedNotice, milkingsUnavailable, animalLabel } from './views-ordenos.js';
import { animalProfile, historyBlock, historyItems, auditTable, exitForm } from './views-ficha.js';

const demo = __DEMO__;
const api = demo ? (await import('./demo.js')).createDemoApi() : createApi();
const app = document.querySelector('#app');
document.querySelector('.skip-link').addEventListener('click', event => {
  event.preventDefault();
  const main = document.querySelector('#main');
  main.setAttribute('tabindex', '-1');
  main.focus();
  main.scrollIntoView({ block: 'start' });
});
let user = null;
let revision = 0;
let noticeTimer;
let loginMessage = '';

function notify(message) {
  const el = document.querySelector('#notice');
  clearTimeout(noticeTimer); el.textContent = message; el.hidden = false;
  noticeTimer = setTimeout(() => { el.hidden = true; }, 6000);
}
function go(route) {
  if (location.hash === `#/${route}`) render(); else location.hash = `#/${route}`;
}
function login(message = '') {
  user = null; loginMessage = message;
  document.querySelector('dialog')?.remove();
  document.querySelector('#notice').hidden = true;
  go('login');
}
function clearErrors(form) {
  form.querySelectorAll('[aria-invalid]').forEach(el => el.removeAttribute('aria-invalid'));
  form.querySelectorAll('.field-error').forEach(el => { el.hidden = true; el.textContent = ''; });
}
function showErrors(form, error) {
  clearErrors(form);
  const alert = document.querySelector('#form-error');
  alert.textContent = error.message || 'Revisa los campos indicados.';
  if (error.existingId) {
    const link = document.createElement('a');
    link.href = canManage(user) ? `#/ordenos/${error.existingId}/corregir` : '#/ordenos?incluir_anulados=true';
    link.textContent = canManage(user) ? 'Abrir el registro existente' : 'Ver ordeños registrados';
    alert.append(' ', link);
  }
  alert.hidden = false;
  for (const [name,message] of Object.entries(error.fields || {})) {
    const input = form.elements.namedItem(name);
    const group = document.getElementById(`${name}-group`);
    const hint = document.getElementById(`${name}-error`);
    if (group) group.setAttribute('aria-invalid','true');
    else if (input && !input.disabled) input.setAttribute('aria-invalid','true');
    if (hint) { hint.textContent = message; hint.hidden = false; }
  }
  const first = form.querySelector('[aria-invalid="true"]');
  const target = first?.matches('fieldset') ? first.querySelector('input') : first;
  (target || alert).focus();
}
function privateError(error) {
  if (error.status === 401) {
    login('Tu sesión terminó. Inicia sesión de nuevo para continuar.'); return true;
  }
  return false;
}
function bindForm(id, kind, read, save, done) {
  const form = document.getElementById(id);
  const owner = revision;
  let sending = false;
  // Al corregir un campo se retira su error para no mostrar avisos ya resueltos.
  form.addEventListener('input', event => {
    const name = event.target.name; if (!name) return;
    const holder = document.getElementById(`${name}-group`) || event.target;
    if (!holder.hasAttribute('aria-invalid')) return;
    holder.removeAttribute('aria-invalid');
    const hint = document.getElementById(`${name}-error`); if (hint) { hint.hidden = true; hint.textContent = ''; }
  });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if(sending) return;
    const submitter = event.submitter?.matches('[type="submit"]') ? event.submitter : form.querySelector('.btn-primary[type="submit"]');
    const values = read(new FormData(form));
    const fields = validate(kind,values);
    if(Object.keys(fields).length) { showErrors(form,{fields}); return; }
    const buttons = [...form.querySelectorAll('[type="submit"]')];
    const label = submitter.textContent;
    sending = true; buttons.forEach(b => { b.disabled = true; }); submitter.textContent = 'Guardando…';
    form.setAttribute('aria-busy','true');
    document.querySelector('#form-error').hidden = true;
    try {
      const result = await save(values);
      if(owner === revision) await done(result, submitter);
    } catch(error) {
      if(error?.silent) return;
      if(owner === revision && (kind==='login' || !privateError(error))) showErrors(form,error);
    } finally {
      sending = false;
      if(form.isConnected) { buttons.forEach(b => { b.disabled = false; }); submitter.textContent=label; form.removeAttribute('aria-busy'); }
    }
  });
}
const text = (form,key) => String(form.get(key) ?? '').trim();

// Confirmación con motivo obligatorio: desactivar cuentas, anular y reactivar ordeños.
function reasonDialog({ title, body, label, confirm, danger = true, action, success }) {
  const owner=revision;
  const dialog=document.createElement('dialog');
  dialog.setAttribute('aria-labelledby','confirm-title');
  dialog.innerHTML=`<h2 id="confirm-title">${e(title)}</h2><p>${e(body)}</p><div class="alert" id="dialog-error" role="alert" hidden></div>${field('dialog-reason',label,{type:'textarea',required:true,max:500})}<div class="dialog-actions"><button class="btn btn-secondary" id="dialog-cancel" autofocus>Cancelar</button><button class="btn ${danger?'btn-danger':'btn-primary'}" id="dialog-confirm">${e(confirm)}</button></div>`;
  document.body.append(dialog); dialog.showModal();
  let busy=false;
  dialog.addEventListener('cancel',event=>{ if(busy) event.preventDefault(); });
  dialog.addEventListener('close',()=>dialog.remove());
  const reason=dialog.querySelector('#dialog-reason');
  reason.addEventListener('input',()=>reason.setCustomValidity(''));
  dialog.querySelector('#dialog-cancel').onclick=()=>dialog.close();
  dialog.querySelector('#dialog-confirm').onclick=async()=>{
    if(busy) return;
    reason.setCustomValidity(reason.value.trim() ? '' : `Indica el ${label.toLowerCase()}.`);
    if(!reason.reportValidity()) return;
    busy=true;
    dialog.querySelectorAll('button').forEach(b=>b.disabled=true);
    try {
      await action(reason.value.trim());
      if(owner!==revision) return;
      dialog.close(); await success();
    } catch(error) {
      if(owner===revision && !privateError(error)) { const alert=dialog.querySelector('#dialog-error'); alert.textContent=error.message; alert.hidden=false; }
    } finally { busy=false; dialog.querySelectorAll('button').forEach(b=>b.disabled=false); }
  };
}
// Confirmación simple para acciones definitivas. Devuelve true si la persona confirma.
function confirmDialog(title, body, confirm) {
  return new Promise(resolve => {
    const dialog=document.createElement('dialog');
    dialog.setAttribute('aria-labelledby','confirm-title');
    dialog.innerHTML=`<h2 id="confirm-title">${e(title)}</h2><p>${e(body)}</p><div class="dialog-actions"><button class="btn btn-secondary" value="no" autofocus>Revisar de nuevo</button><button class="btn btn-danger" value="yes">${e(confirm)}</button></div>`;
    document.body.append(dialog); dialog.showModal();
    dialog.querySelectorAll('button').forEach(b=>b.onclick=()=>dialog.close(b.value));
    dialog.addEventListener('close',()=>{ resolve(dialog.returnValue==='yes'); dialog.remove(); });
  });
}

function bindLogin() {
  document.querySelector('#show-password').addEventListener('click',event=>{
    const field=document.querySelector('#password');
    const visible=field.type === 'password'; field.type=visible?'text':'password';
    event.currentTarget.textContent=visible?'Ocultar':'Mostrar';
    event.currentTarget.setAttribute('aria-pressed',String(visible));
  });
  document.querySelectorAll('[data-demo]').forEach(button=>button.addEventListener('click',()=>{
    document.querySelector('#email').value=`${button.dataset.demo}@demo.local`;
    document.querySelector('#password').value='Demo12345';
    document.querySelector('#login-form [type="submit"]').focus();
  }));
  bindForm('login-form','login',form=>({email:text(form,'email').toLowerCase(),password:String(form.get('password') || '')}),api.login, result=>{
    user=result.usuario; document.querySelector('#password').value=''; loginMessage=''; go('animales');
  });
}

function deactivate(id,name) {
  reasonDialog({
    title:'¿Desactivar esta cuenta?', body:`${name} ya no podrá iniciar sesión. Su historial se conservará.`, label:'Motivo de desactivación', confirm:'Desactivar cuenta',
    action:motivo=>api.updateUser(id,{activo:false,motivo}),
    success:async()=>{
      if(Number(id)===user.id) { login('Tu cuenta fue desactivada. Contacta al administrador.'); return; }
      notify('Cuenta desactivada. El historial se conserva.'); await render();
    },
  });
}
async function toggleMilking(id, restore, after) {
  const m=await api.milking(Number(id));
  const what=`${animalLabel(m.animal)} · ${dateLabel(m.fecha)} · ${m.turno} · ${litersLabel(m.litros_producidos)}`;
  reasonDialog(restore ? {
    title:'¿Reactivar este ordeño?', body:`${what}. Volverá a sumar en los totales.`, label:'Motivo de la reactivación', confirm:'Reactivar ordeño', danger:false,
    action:motivo=>api.restoreMilking(m.id,{motivo,version:m.version}),
    success:async()=>{ notify('Ordeño reactivado. Vuelve a sumar en los totales.'); await after(); },
  } : {
    title:'¿Anular este ordeño?', body:`${what}. Dejará de sumar en los totales, pero se conserva en el historial y se puede reactivar.`, label:'Motivo de la anulación', confirm:'Anular ordeño',
    action:motivo=>api.voidMilking(m.id,{motivo,version:m.version}),
    success:async()=>{ notify('Ordeño anulado. Ya no suma en los totales.'); await after(); },
  });
}
function bindMilkingActions(after) {
  const owner=revision;
  document.querySelectorAll('[data-void],[data-restore]').forEach(button=>button.onclick=async()=>{
    button.disabled=true;
    try { await toggleMilking(button.dataset.void || button.dataset.restore, Boolean(button.dataset.restore), after); }
    catch(error) { if(owner===revision && !privateError(error)) notify(error.message); }
    finally { if(button.isConnected) button.disabled=false; }
  });
}
// Vista previa del volumen disponible (PB-09) mientras se escriben las cantidades.
function bindAvailability(form) {
  const out=form.querySelector('#available');
  const update=()=>{
    const p=parseLiters(form.elements.litros_producidos.value); const d=parseLiters(form.elements.litros_descartados.value);
    const ok=p.cl!=null && d.cl!=null && d.cl<=p.cl;
    out.textContent=ok?litersLabel(p.cl-d.cl):'—';
    out.closest('.availability').classList.toggle('is-ready',ok);
  };
  form.addEventListener('input',update); update();
}
const milkingValues = form => ({litros_producidos:text(form,'litros_producidos'),litros_descartados:text(form,'litros_descartados'),observaciones:text(form,'observaciones')||null});
const asPayload = values => ({...values,litros_producidos:litersText(parseLiters(values.litros_producidos).cl),litros_descartados:litersText(parseLiters(values.litros_descartados).cl)});

async function renderMilkingForm(main, query, owner) {
  const q=new URLSearchParams(query);
  const all=await api.animals({estado:'en_produccion',page:1,page_size:100});
  if(owner!==revision) return;
  const animals=all.items;
  main.innerHTML=milkingForm(animals,{animal_id:q.get('animal')});
  const form=document.querySelector('#milking-form');
  bindAvailability(form);
  form.addEventListener('change',event=>{ if(event.target.name==='turno') { document.getElementById('turno-group').removeAttribute('aria-invalid'); document.getElementById('turno-error').hidden=true; } });
  let pendingToken=0;
  const refreshPending=async()=>{
    const fecha=form.elements.fecha.value; const turno=form.elements.turno.value; const box=document.querySelector('#pending');
    if(!fecha || !turno) return;
    const token=++pendingToken;
    try {
      const data=await api.milkings({desde:fecha,hasta:fecha,turno,incluir_anulados:true,page:1,page_size:100});
      if(token!==pendingToken || owner!==revision) return;
      box.innerHTML=pendingList(animals,new Set(data.items.map(m=>m.animal.id)),fecha,turno);
      box.querySelectorAll('[data-pick]').forEach(b=>b.onclick=()=>{ form.elements.animal_id.value=b.dataset.pick; form.elements.litros_producidos.focus(); });
    } catch(error) { if(!privateError(error) && token===pendingToken) box.innerHTML=`<p>${e(error.message)}</p>`; }
  };
  form.elements.fecha.addEventListener('change',refreshPending);
  form.querySelectorAll('[name="turno"]').forEach(r=>r.addEventListener('change',refreshPending));
  refreshPending();
  bindForm('milking-form','milking',f=>({animal_id:Number.parseInt(text(f,'animal_id'),10)||null,fecha:text(f,'fecha'),turno:text(f,'turno'),...milkingValues(f)}),values=>api.createMilking(asPayload(values)),async(result,submitter)=>{
    notify(`Ordeño de ${result.animal.arete} guardado: ${litersLabel(result.litros_disponibles)} disponibles.`);
    if(submitter?.name==='next') {
      clearErrors(form);
      form.elements.animal_id.value=''; form.elements.litros_producidos.value=''; form.elements.litros_descartados.value='0'; form.elements.observaciones.value='';
      form.dispatchEvent(new Event('input')); await refreshPending();
      const pick=document.querySelector('#pending .pending-pick'); (pick || form.elements.animal_id).focus();
    } else go(`animales/${result.animal.id}`);
  });
}

async function renderProfile(main, animalId, owner) {
  const [animal,profile]=await Promise.all([api.animal(animalId),api.profile(animalId)]);
  if(owner!==revision) return;
  main.innerHTML=animalProfile({...animal,tipo_salida:animal.tipo_salida ?? profile.salida?.tipo ?? null},user,profile);
  const list=document.querySelector('#history-list');
  let filter='';
  const load=async(page=1)=>{
    const data=await api.history(animalId,{tipo:filter,page,page_size:20});
    if(owner!==revision) return;
    if(page===1) list.innerHTML=historyBlock(data,canManage(user));
    else { document.querySelector('#timeline').insertAdjacentHTML('beforeend',historyItems(data,true,canManage(user))); document.querySelector('#history-more')?.remove(); if(data.page*data.page_size<data.total) list.insertAdjacentHTML('beforeend',`<button class="btn btn-quiet load-more" id="history-more" data-next="${data.page+1}">Ver eventos anteriores</button>`); }
    const more=document.querySelector('#history-more');
    if(more) more.onclick=()=>{ more.disabled=true; load(Number(more.dataset.next)).catch(fail); };
  };
  const fail=error=>{ if(owner===revision && !privateError(error)) list.innerHTML=`<div class="alert" role="alert">${e(error.message)}</div>`; };
  document.querySelectorAll('[data-history]').forEach(chip=>chip.onclick=()=>{
    document.querySelectorAll('[data-history]').forEach(c=>c.setAttribute('aria-pressed',String(c===chip)));
    filter=chip.dataset.history; list.setAttribute('aria-busy','true');
    load().catch(fail).finally(()=>list.removeAttribute('aria-busy'));
  });
  await load().catch(fail);
  const audit=document.querySelector('#audit');
  audit?.addEventListener('toggle',async()=>{
    if(!audit.open || audit.dataset.loaded) return;
    audit.dataset.loaded='1';
    try { const data=await api.audit({entidad:'animal',entidad_id:animalId,page:1,page_size:50}); if(owner===revision) document.querySelector('#audit-list').innerHTML=auditTable(data); }
    catch(error) { delete audit.dataset.loaded; if(owner===revision && !privateError(error)) document.querySelector('#audit-list').innerHTML=`<div class="alert" role="alert">${e(error.message)}</div>`; }
  });
}

const restricted = (main, description='Esta función está disponible para el administrador.') => {
  main.innerHTML=`${heading('Acceso restringido',description)}<a class="btn btn-secondary" href="#/animales">Volver a animales</a>`;
};

async function render() {
  const owner=++revision;
  document.querySelector('dialog')?.remove();
  const full=location.hash.replace(/^#\/?/,'') || 'animales';
  const [route,query='']=full.split('?');
  if(!user || route==='login') {
    if(user) { go('animales'); return; }
    app.innerHTML=loginView(demo,loginMessage); document.title='Acceder · Ganadería lechera'; bindLogin(); return;
  }
  app.innerHTML=shell(user,route,demo);
  document.querySelector('#logout').onclick=async event=>{
    const button=event.currentTarget; button.disabled=true;
    try { await api.logout(); login('Sesión cerrada correctamente.'); }
    catch(error) { if(!privateError(error)) notify(error.message); }
    finally { if(button.isConnected) button.disabled=false; }
  };
  const main=document.querySelector('#main');
  const adminRoute=route.startsWith('usuarios') || route==='animales/nuevo' || /^animales\/\d+\/(estado|salida)$/.test(route) || /^ordenos\/\d+\/corregir$/.test(route);
  if(adminRoute && !canManage(user)) { restricted(main); return; }
  if(route==='ordenos/nuevo' && !canRecordMilking(user)) { restricted(main,'El registro de ordeños está disponible para el operario y el administrador.'); return; }
  try {
    if(route==='animales' || route==='usuarios') {
      const q=new URLSearchParams(query);
      const params={search:q.get('search') || '',estado:q.get('estado') || '',page:Math.max(1,Number.parseInt(q.get('page'),10)||1),page_size:20};
      const data=await (route==='animales'?api.animals(params):api.users(params));
      if(owner!==revision) return;
      main.innerHTML=listView(route,data,params,user);
      const navigate = values => go(`${route}?${new URLSearchParams(values)}`);
      document.querySelector('#filters').onsubmit=event=>{ event.preventDefault(); const form=new FormData(event.currentTarget); navigate({search:text(form,'search'),estado:text(form,'estado'),page:1}); };
      document.querySelector('#filter-state')?.addEventListener('change',()=>document.querySelector('#filters').requestSubmit());
      document.querySelectorAll('[data-page]').forEach(button=>button.onclick=()=>navigate({...params,page:button.dataset.page}));
      document.querySelectorAll('[data-deactivate]').forEach(button=>button.onclick=()=>deactivate(button.dataset.deactivate,button.dataset.name));
    } else if(route==='ordenos') {
      const q=new URLSearchParams(query);
      const has=key=>q.has(key);
      const params={animal_id:q.get('animal_id')||'',desde:has('desde')?q.get('desde'):addDays(today(),-6),hasta:has('hasta')?q.get('hasta'):today(),turno:q.get('turno')||'',incluir_anulados:q.get('incluir_anulados')==='true',page:Math.max(1,Number.parseInt(q.get('page'),10)||1),page_size:20};
      if(params.desde && params.hasta && params.desde>params.hasta) [params.desde,params.hasta]=[params.hasta,params.desde];
      let data;
      try { data=await api.milkings(params); }
      catch(error) {
        if(error.code!=='NO_DISPONIBLE') throw error;
        if(owner!==revision) return;
        main.innerHTML=milkingsUnavailable(error.message,user);
        document.title='Ordeños · Ganadería lechera'; main.querySelector('h1')?.focus({preventScroll:true});
        return;
      }
      const animals=await api.animals({page:1,page_size:100});
      if(owner!==revision) return;
      main.innerHTML=milkingList(data,params,animals.items,user);
      const navigate = values => go(`ordenos?${new URLSearchParams(Object.entries(values).filter(([,v])=>v!==false))}`);
      const filters=document.querySelector('#filters');
      filters.onsubmit=event=>{ event.preventDefault(); const form=new FormData(event.currentTarget); navigate({animal_id:text(form,'animal_id'),desde:text(form,'desde'),hasta:text(form,'hasta'),turno:text(form,'turno'),incluir_anulados:form.get('incluir_anulados')==='true',page:1}); };
      filters.querySelectorAll('select,[type="checkbox"]').forEach(el=>el.addEventListener('change',()=>filters.requestSubmit()));
      document.querySelectorAll('[data-page]').forEach(button=>button.onclick=()=>navigate({...params,page:button.dataset.page}));
      bindMilkingActions(render);
    } else if(route==='ordenos/nuevo') {
      await renderMilkingForm(main,query,owner);
    } else if(/^ordenos\/\d+\/corregir$/.test(route)) {
      const m=await api.milking(Number(route.split('/')[1]));
      if(owner!==revision) return;
      if(m.anulado) { main.innerHTML=voidedNotice(m); bindMilkingActions(render); }
      else {
        main.innerHTML=correctionForm(m);
        const form=document.querySelector('#correction-form');
        bindAvailability(form);
        bindForm('correction-form','correction',f=>({...milkingValues(f),motivo:text(f,'motivo'),version:m.version}),values=>api.correctMilking(m.id,asPayload(values)),result=>{
          notify(`Corrección guardada: ${litersLabel(result.litros_disponibles)} disponibles.`); go(`animales/${result.animal.id}`);
        });
        bindMilkingActions(()=>go(`animales/${m.animal.id}`));
      }
    } else if(/^animales\/\d+$/.test(route)) {
      await renderProfile(main,Number(route.split('/')[1]),owner);
    } else if(route==='animales/nuevo') {
      main.innerHTML=animalForm();
      document.querySelector('#age-mode').onchange=event=>{
        const byDate=event.target.value==='fecha';
        document.querySelector('#birth-field').hidden=!byDate;
        document.querySelector('#age-field').hidden=byDate;
        document.querySelector('#fecha_nacimiento').disabled=!byDate;
        document.querySelector('#edad_estimada_meses').disabled=byDate;
      };
      bindForm('animal-form','animal',form=>({arete:text(form,'arete').toUpperCase(),nombre:text(form,'nombre')||null,raza:text(form,'raza'),procedencia:text(form,'procedencia'),fecha_ingreso:text(form,'fecha_ingreso'),fecha_nacimiento:form.get('age-mode')==='fecha'?text(form,'fecha_nacimiento')||null:null,edad_estimada_meses:form.get('age-mode')==='edad'?(text(form,'edad_estimada_meses')===''?NaN:Number(form.get('edad_estimada_meses'))):null,estado_inicial:text(form,'estado_inicial')}),api.createAnimal,result=>{ notify(`${result.arete} se registró correctamente.`); go('animales'); });
    } else if(route==='usuarios/nuevo' || /^usuarios\/\d+\/editar$/.test(route)) {
      const record=route==='usuarios/nuevo'?null:await api.user(Number(route.split('/')[1]));
      if(owner!==revision) return;
      main.innerHTML=userForm(record);
      bindForm('user-form','user',form=>({...(record?{id:record.id}:{}),nombre:text(form,'nombre'),email:text(form,'email').toLowerCase(),rol:text(form,'rol'),...(!record?{password:String(form.get('password')||'')}:{})}),values=>{
        const {id,...payload}=values; return record?api.updateUser(id,payload):api.createUser(payload);
      },result=>{
        if(record?.id===user.id) { user=result; }
        notify(record?'Los datos del usuario se actualizaron.':'Usuario creado correctamente.'); go(canManage(user)?'usuarios':'animales');
      });
    } else if(/^animales\/\d+\/(estado|salida)$/.test(route)) {
      const exit=route.endsWith('salida');
      const animal=await api.animal(Number(route.split('/')[1]));
      if(owner!==revision) return;
      if(animal.estado_actual==='fuera_del_hato') {
        main.innerHTML=`${heading('Animal fuera del hato','Su historial se conserva. No puedes modificar su estado productivo.')}<a class="btn btn-secondary" href="#/animales/${animal.id}">Ver ficha de ${e(animal.arete)}</a>`; return;
      }
      if(exit) {
        main.innerHTML=exitForm(animal);
        document.querySelectorAll('[name="tipo"]').forEach(r=>r.addEventListener('change',()=>{ document.getElementById('tipo-group').removeAttribute('aria-invalid'); document.getElementById('tipo-error').hidden=true; }));
        bindForm('exit-form','exit',form=>({tipo:text(form,'tipo'),fecha_efectiva:text(form,'fecha_efectiva'),motivo:text(form,'motivo'),observaciones:text(form,'observaciones')||null,version:animal.version}),async values=>{
          const ok=await confirmDialog(`¿Registrar la salida de ${animal.arete}?`,`Quedará fuera del hato desde el ${dateLabel(values.fecha_efectiva)}. Esta acción es definitiva: no se podrán registrar ordeños ni cambios de estado posteriores.`,'Registrar salida');
          if(!ok) throw {silent:true};
          return api.registerExit(animal.id,values);
        },()=>{ notify(`La salida de ${animal.arete} quedó registrada. Su historial se conserva.`); go(`animales/${animal.id}`); });
      } else {
        main.innerHTML=stateForm(animal);
        bindForm('state-form','state',form=>({estado:text(form,'estado'),fecha_desde:text(form,'fecha_desde'),motivo:text(form,'motivo'),version:animal.version}),values=>api.changeState(animal.id,values),()=>{ notify(`El cambio de estado de ${animal.arete} se guardó.`); go(`animales/${animal.id}`); });
      }
    } else {
      main.innerHTML=`${heading('Esta página no existe','Regresa al listado para continuar.')}<a class="btn btn-secondary" href="#/animales">Volver a animales</a>`;
    }
    if(owner!==revision) return;
    document.title=`${main.querySelector('h1')?.textContent || 'Gestión'} · Ganadería lechera`;
    main.querySelector('h1')?.focus({preventScroll:true});
  } catch(error) {
    if(owner!==revision || privateError(error)) return;
    main.innerHTML=`<div class="empty"><h1>No pudimos cargar la información</h1><p class="mt-4" role="alert">${e(error.message)}</p><button class="btn btn-secondary" id="retry">Volver a intentar</button><a class="btn btn-quiet" href="#/animales">Volver a animales</a></div>`;
    document.querySelector('#retry').onclick=render;
  }
}

window.addEventListener('hashchange',render);
try { user=(await api.session()).usuario; }
catch(error) { if(error.status!==401) loginMessage=error.message; }
await render();
