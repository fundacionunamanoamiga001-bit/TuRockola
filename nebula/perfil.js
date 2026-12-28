/* EDITAR PERFIL: la misma ventana para clientes, empleados, administradores, propietarios, vendedores y el Control Central.
   Los campos los manda el servidor según la sesión; aquí solo se pintan y se envían los que cambiaron. */
(function(){
var css='.pfFondo{position:fixed;inset:0;z-index:60;background:#0b0420e6;overflow:auto;-webkit-overflow-scrolling:touch;padding:14px}.pf{box-sizing:border-box;max-width:560px;margin:0 auto;background:#0e142b;color:#fff;border:1px solid #3b4983;border-radius:22px;padding:18px;font:16px/1.4 Montserrat,system-ui,sans-serif}.pf *{box-sizing:border-box}.pf h2{margin:0 0 4px;font-size:21px}.pf h3{margin:20px 0 6px;font-size:17px}.pf p{margin:6px 0}.pf .pfNota{color:#cfc3ee;font-size:14px}'
+'.pf label{display:block;margin:12px 0 0;font-size:14px;font-weight:600;color:#e4dbfb}.pf input,.pf textarea{display:block;width:100%;min-height:50px;margin:5px 0 0;padding:12px 14px;font:inherit;font-weight:400;color:#fff;background:#12072e;border:1px solid #46548f;border-radius:14px}.pf textarea{min-height:92px;resize:vertical}.pf input[type=checkbox]{display:inline-block;width:22px;height:22px;min-height:0;margin:0 10px 0 0;vertical-align:middle}.pf input[type=file]{position:absolute;opacity:0;width:1px;height:1px;min-height:0;padding:0}'
+'.pf button,.pf .pfSube{font:inherit;font-weight:700;color:#fff;min-height:50px;padding:12px 16px;border:0;border-radius:14px;cursor:pointer;background:#2a3566;display:inline-flex;align-items:center;justify-content:center}.pf .pfSube{margin:0;font-size:15px;min-height:46px}.pf button.pfOk{background:linear-gradient(135deg,#8b3df0,#d62f92);flex:2}.pf button:disabled{opacity:.6}.pf :focus-visible,.pf input[type=file]:focus-visible+span{outline:3px solid #ffd166;outline-offset:2px}'
+'.pfFoto{display:flex;align-items:center;gap:14px;margin:14px 0 4px;flex-wrap:wrap}.pfFoto>div:last-child{display:flex;gap:8px;flex-wrap:wrap}.pfCara{width:92px;height:92px;border-radius:50%;object-fit:cover;background:#2a3566;display:flex;align-items:center;justify-content:center;font-size:38px;font-weight:800;color:#ffd166;flex:none}.pfCara.pfLogo{border-radius:18px}.pfFin{display:flex;gap:10px;position:sticky;bottom:-14px;background:#0e142b;padding:14px 0 6px;margin-top:10px}.pfFin button{flex:1}.pfError{color:#1b1300;background:#ffd166;border-radius:12px;padding:10px 12px;font-weight:600}.pfError:empty{display:none}'
+'.pfPestanas{display:flex;gap:8px;margin:0 0 14px}.pfPestanas button{flex:1;padding:10px}.pfPestanas button[aria-selected=true]{background:#f1f4ff;color:#0b1026}.pfBar{border-top:1px solid #3b4983;margin-top:18px;padding-top:6px}.pfBar img{width:100%;max-height:190px;object-fit:cover;border-radius:16px;margin-top:8px}'
+'.pfLogoBar{border:2px solid #ffd166;border-radius:18px;padding:4px 14px 12px;margin-top:14px}.pfLogoBar h3{margin-top:10px}.pfCara.pfLogo{object-fit:contain;background:#fff;color:#2a3566}.pfMini{width:34px;height:34px;border-radius:50%;object-fit:cover;margin:-4px 0}'
+'.pfBoton{display:inline-flex;align-items:center;gap:8px;font:inherit;font-weight:700;font-size:14px;color:#fff;background:#2a3566;border:1px solid #8f73e0;border-radius:14px;min-height:46px;padding:8px 14px;cursor:pointer;line-height:1.15}';
var fondo=null,previo=null,sucio=false,enviando=false;
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!==undefined)e.textContent=x;return e}
function atras(){if(window.Atras&&Atras.ajustar)Atras.ajustar()}
function quitar(){if(!fondo)return;fondo.remove();fondo=null;sucio=false;document.documentElement.style.overflow='';atras();if(previo&&previo.focus)previo.focus()}
function cerrar(){if(enviando)return;if(sucio&&!confirm('¿Salir sin guardar los cambios?'))return;quitar()}
async function pedir(url,datos){var r;try{r=await fetch(url,datos?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(datos)}:{})}catch(e){throw Error('Sin conexión. Intenta otra vez.')}
 var j={};try{j=await r.json()}catch(e){}if(!r.ok)throw Error(j.error||'No se pudo completar. Intenta otra vez.');return j}
// La foto se recorta cuadrada y se reduce en el celular antes de enviarla. El logo conserva su forma y su transparencia.
function imagen(f,lado,cuadrada,tope){return new Promise(function(ok,no){var u=URL.createObjectURL(f),i=new Image();i.onerror=function(){URL.revokeObjectURL(u);no(Error('No se pudo abrir esa imagen.'))};
 i.onload=function(){var c=document.createElement('canvas'),x=c.getContext('2d'),w=i.width,h=i.height,s=Math.min(w,h),k,d;
  if(cuadrada){c.width=c.height=Math.min(lado,s);x.fillStyle='#fff';x.fillRect(0,0,c.width,c.height);x.drawImage(i,(w-s)/2,(h-s)/2,s,s,0,0,c.width,c.height)}
  else{k=Math.min(1,lado/Math.max(w,h));c.width=Math.max(1,Math.round(w*k));c.height=Math.max(1,Math.round(h*k));if(f.type==='image/png'){x.drawImage(i,0,0,c.width,c.height);d=c.toDataURL('image/png');if(d.length<tope){URL.revokeObjectURL(u);return ok(d)}x.globalCompositeOperation='destination-over'}x.fillStyle='#fff';x.fillRect(0,0,c.width,c.height);if(f.type!=='image/png')x.drawImage(i,0,0,c.width,c.height)}
  URL.revokeObjectURL(u);for(var q=.85;q>.2;q-=.12){d=c.toDataURL('image/jpeg',q);if(d.length<tope)break}ok(d)};i.src=u})}
function elegirFoto(titulo,actual,letra,logo,cambia){var caja=el('div','pfFoto'),cara=el('div','pfCara'+(logo?' pfLogo':'')),botones=el('div'),sube=el('label','pfSube'),file=el('input'),txt=el('span','',''),quita=el('button','','Quitar');
 function pinta(v){var n;if(v){n=el('img','pfCara'+(logo?' pfLogo':''));n.src=v;n.alt=titulo}else n=el('div','pfCara'+(logo?' pfLogo':''),letra);cara.replaceWith(n);cara=n;txt.textContent=(v?'Cambiar ':'Agregar ')+titulo.toLowerCase();quita.hidden=!v||logo;quita.style.display=quita.hidden?'none':''}
 file.type='file';file.accept='image/*';file.setAttribute('aria-label',titulo);quita.type='button';sube.append(file,txt);botones.append(sube,quita);caja.append(cara,botones);pinta(actual);
 file.onchange=async function(){var f=file.files[0];file.value='';if(!f)return;try{var v=logo?await Logos.subir(f):await imagen(f,titulo==='Foto del bar'?700:360,titulo!=='Foto del bar',titulo==='Foto del bar'?200000:110000);pinta(v);sucio=true;cambia(v)}catch(e){error(e.message)}};
 quita.onclick=function(){pinta('');sucio=true;cambia('')};return caja}
function error(t){var e=fondo&&fondo.querySelector('.pfError');if(e){e.textContent=t;if(t)e.scrollIntoView({block:'center'})}}
function campo(x){var l=el('label','',x.label),i=el(x.type==='area'?'textarea':'input');if(x.type!=='area')i.type=x.type;i.name=x.k;i.maxLength=x.max;i.required=!!x.required;i.value=x.value||'';if(x.k==='username'){i.autocapitalize='none';i.spellcheck=false;i.autocomplete='username'}l.append(i);return l}
function clave(nombre,texto,min,auto){var l=el('label','',texto),i=el('input');i.type='password';i.name=nombre;i.maxLength=100;if(min)i.minLength=min;i.autocomplete=auto;l.append(i);return l}
async function abrir(o){
 // o: {pestanas:[{t,url,extra}],alGuardar(kind)}
 if(fondo)return;previo=document.activeElement;var caja=el('div','pf');caja.setAttribute('role','dialog');caja.setAttribute('aria-modal','true');caja.setAttribute('aria-label','Editar perfil');
 fondo=el('div','pfFondo');fondo.append(caja);document.body.append(fondo);document.documentElement.style.overflow='hidden';atras();
 var pasada=false,ver=async function(n){var p=o.pestanas[n];sucio=false;caja.replaceChildren();
  if(o.pestanas.length>1){var b=el('div','pfPestanas');b.setAttribute('role','tablist');o.pestanas.forEach(function(q,i){var t=el('button','',q.t);t.type='button';t.setAttribute('role','tab');t.setAttribute('aria-selected',i===n);t.onclick=function(){if(i===n||enviando||sucio&&!confirm('¿Cambiar sin guardar?'))return;ver(i)};b.append(t)});caja.append(b)}
  var espera=el('p','pfNota','Cargando…');caja.append(espera);var d;
  try{d=await pedir(p.url)}catch(e){if(!fondo)return;if(n===0&&o.pestanas.length>1&&!pasada){pasada=true;return ver(1)}espera.textContent=e.message;var c=el('button','','Cerrar');c.type='button';c.onclick=quitar;caja.append(c);c.focus();return}
  if(!fondo)return;espera.remove();pintar(caja,d,p,o)};
 await ver(0)}
function pintar(caja,d,p,o){
 var f=el('form'),cambios={},bar=d.kind==='bar',nombre=(d.fields[0].value||d.title).trim();
 f.append(el('h2','',bar?'Datos del bar':'Editar perfil'),el('p','pfNota',bar?nombre:d.title));
 if('logo' in d){var L=el('div','pfLogoBar');L.append(el('h3','','🖼️ LOGO DEL BAR'),el('p','pfNota','Es el que ven todos en las pantallas de '+(d.bar_name||nombre)+'. Cámbialo cuando quieras.'),elegirFoto('Logo',d.logo,(d.bar_name||nombre)[0]||'N',true,function(v){cambios.logo=v}));f.append(L)}
 if(!bar)f.append(el('h3','','👤 '+(d.kind==='super'||d.password?'MI FOTO':'FOTO DE PERFIL')));
 f.append(elegirFoto(bar?'Foto del bar':'Foto de perfil',d.photo,(nombre[0]||'N').toUpperCase(),false,function(v){cambios.photo=v}));
 d.fields.forEach(function(x){f.append(campo(x))});
 if(d.password){var h=el('h3','',d.password.current?'Cambiar contraseña':'Poner una contraseña');f.append(h,el('p','pfNota',d.password.current?'Déjala en blanco si no la vas a cambiar.':'Es opcional.'),clave('password','Contraseña nueva (mínimo '+d.password.min+')',d.password.min,'new-password'),clave('again','Repite la contraseña nueva',0,'new-password'));
  if(d.password.current)f.append(clave('current','Contraseña actual'+(d.guard.length?' (para cambiar '+d.guard.map(function(k){return {username:'el usuario',email:'el correo',phone:'el número'}[k]}).concat('la contraseña').join(', ').replace(/, ([^,]*)$/,' o $1')+')':''),0,'current-password'));
  if(d.kind==='cliente'&&d.password.current){var q=el('label'),k=el('input');k.type='checkbox';k.name='unlock';q.append(k,'Quitar la contraseña de mi cuenta');f.append(q)}}
 d.notes.forEach(function(t){f.append(el('p','pfNota',t))});
 var fin=el('div','pfFin'),ok=el('button','pfOk','Guardar cambios'),no=el('button','','Cancelar');no.type='button';no.onclick=cerrar;fin.append(ok,no);var er=el('p','pfError');er.setAttribute('role','alert');f.append(er,fin);
 if(d.bar){var b=el('div','pfBar'),m=d.bar;b.append(el('h3','',m.name));if(m.photo){var im=el('img');im.src=m.photo;im.alt='Foto de '+m.name;b.append(im)}[m.about,[m.address,m.city].filter(Boolean).join(', '),[m.phone,m.phone2].filter(Boolean).join(' · '),m.hours].filter(Boolean).forEach(function(t){b.append(el('p','pfNota',t))});if(m.photo||m.about||m.address||m.phone||m.phone2||m.hours)f.append(b)}
 f.oninput=function(){sucio=true;er.textContent=''};
 f.onsubmit=async function(e){e.preventDefault();if(enviando)return;var v={},E=f.elements;
  d.fields.forEach(function(x){if(E[x.k].value!==(x.value||''))v[x.k]=E[x.k].value});for(var k in cambios)v[k]=cambios[k];
  if(d.password){if(E.password.value!==E.again.value)return error('Las dos contraseñas nuevas no coinciden.');if(E.password.value)v.password=E.password.value;if(E.unlock&&E.unlock.checked)v.unlock=true}
  if(!Object.keys(v).length){sucio=false;return quitar()}
  if(d.password&&d.password.current)v.current=E.current.value;
  enviando=true;ok.disabled=no.disabled=true;ok.textContent='Guardando…';
  try{var datos={};for(var a in p.extra||{})datos[a]=p.extra[a];for(a in v)datos[a]=v[a];await pedir(p.url.split('?')[0],datos);enviando=false;quitar();if(v.logo)nuevoLogo();caras.forEach(function(g){g()});if(o.alGuardar)await o.alGuardar(d.kind,v)}
  catch(x){enviando=false;if(fondo){ok.disabled=no.disabled=false;ok.textContent='Guardar cambios';error(x.message)}else throw x}};
 caja.append(f)}
addEventListener('keydown',function(e){if(e.key==='Escape'&&fondo)cerrar()});
document.head.append(Object.assign(el('style'),{textContent:css}));
// El botón atrás del celular cierra primero esta ventana.
if(window.Atras&&Atras.iniciar){var ini=Atras.iniciar;Atras.iniciar=function(nivel,volver){return ini(function(){return nivel()+(fondo?1:0)},function(){return fondo?cerrar():volver()})}}
var caras=[];
// Todos los logos que están a la vista se cambian al momento, sin recargar.
function nuevoLogo(){document.querySelectorAll('img[src*="logo.jpg"]').forEach(function(i){i.src=i.getAttribute('src').split('?')[0]+'?v='+Date.now()})}
// El botón muestra la foto de perfil guardada, cuando ya hay sesión y se ve en pantalla.
function boton(texto,fn,url){var b=el('button','pfBoton'),t=el('span','',texto),cara=null,lista=false;b.type='button';b.onclick=fn;b.append(t);
 if(url&&window.IntersectionObserver){var leer=function(){pedir(url).then(function(d){lista=true;if(cara)cara.remove();cara=null;if(d.photo){cara=el('img','pfMini');cara.src=d.photo;cara.alt='';b.prepend(cara)}},function(){lista=false})};
  caras.push(leer);new IntersectionObserver(function(x){if(x[x.length-1].isIntersecting){if(!lista)leer()}else lista=false}).observe(b)}return b}
window.Perfil={abrir:abrir,boton:boton,imagen:imagen};
})();
