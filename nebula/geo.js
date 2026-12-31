/* Ubicación en NEBULA: entrada y salida del personal, domicilios del mensajero y ubicación que comparte el cliente.
   Solo se pide al tocar un botón. Lo que no se pudo enviar se guarda en este equipo con su hora original y sale solo al volver internet. */
(function(){
var css='.geT{display:flex;align-items:center;gap:10px;flex-wrap:wrap;background:#0c1228;border:1px solid #28335e;border-radius:14px;padding:8px 8px 8px 14px;margin:0 0 12px;font-size:15px}.geT>span{flex:1 1 130px;line-height:1.3}.geT small{display:block;color:#b4bfdf;font-size:13px}.geT button{min-height:46px;font-weight:700}.geT.ok{border-color:#1c8a57}.geT.ojo{border-color:#ffc857}.selling .geT.fija{display:none}'
+'.geU{margin:12px 0}.geU button{width:100%;min-height:50px}.geU p{margin:6px 0 0}';
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!==undefined)e.textContent=x;return e}
function boton(x,c,f){var b=el('button',c,x);b.type='button';b.onclick=f;return b}
function estilo(){if(!estilo.ya){estilo.ya=1;document.head.append(Object.assign(el('style'),{textContent:css}))}}
var base=(location.pathname.match(/^\/bar\/[^\/]+/)||[''])[0],desfase=0,ahora=function(){return Math.round((Date.now()+desfase)/1000)},clave=function(){return Date.now().toString(36)+Math.random().toString(36).slice(2,12)};
var hora=function(t){return new Date(t*1000).toLocaleTimeString('es-CO',{timeZone:'America/Bogota',hour:'numeric',minute:'2-digit',hour12:true})};
async function pedir(que,datos){var r=await fetch(base+'/api/geo/'+que,datos?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(datos)}:{}),j={};try{j=await r.json()}catch(e){}if(!r.ok){var x=Error(j.error||'No se pudo completar. Intenta otra vez.');x.estado=r.status;throw x}if(j.clock)desfase=j.clock*1000-Date.now();return j}
// Pide la ubicación una sola vez. Siempre responde: si no se puede, dice por qué y todo sigue.
function ubicar(){return new Promise(function(ok){if(!navigator.geolocation||!window.isSecureContext)return ok({state:'no_disponible'});var fin=setTimeout(function(){ok({state:'sin_senal'})},40000),ya=function(x){clearTimeout(fin);ok(x)};
 try{navigator.geolocation.getCurrentPosition(function(p){ya({lat:p.coords.latitude,lng:p.coords.longitude,acc:Math.round(p.coords.accuracy||0),state:'ok'})},function(e){ya({state:e.code===1?'denegado':e.code===3?'sin_senal':'no_disponible'})},{enableHighAccuracy:true,timeout:15000,maximumAge:0})}catch(e){ya({state:'no_disponible'})}})}
var PORQUE={denegado:'no diste permiso de ubicación',sin_senal:'no hubo señal de GPS',no_disponible:'este equipo no dio la ubicación'};

// ---- Pendientes de enviar: por bar y por empleado ----
var quien=0,memoria={},enviando=false,alEnviar=function(){},alFallar=function(){};
function caja(){return 'nebula-geo:'+base+':'+quien}
function leer(){try{var v=JSON.parse(localStorage.getItem(caja())||'[]');return Array.isArray(v)?v:[]}catch(e){return memoria[caja()]||[]}}
function escribir(v){try{v.length?localStorage.setItem(caja(),JSON.stringify(v)):localStorage.removeItem(caja())}catch(e){memoria[caja()]=v}}
function guardar(que,datos){escribir(leer().concat({que:que,datos:datos}))}
async function enviar(){if(enviando||!quien)return;enviando=true;try{for(var v=leer();v.length;v=leer()){var x=v[0];try{await pedir(x.que,x.datos)}catch(e){if(!e.estado||e.estado===401||e.estado>=500||e.estado===429)return;alFallar(e.message,x.que)}escribir(leer().filter(function(y){return y.datos.key!==x.datos.key}));alEnviar()}}finally{enviando=false}}
addEventListener('online',enviar);setInterval(function(){if(quien&&leer().length)enviar()},15000);

// ================= Entrada y salida =================
var sitio=null,abierto=null,trabajando='',nota='',ojo=false;
function delServidor(r){abierto=r.open;leer().forEach(function(x){if(x.que==='turno')abierto=x.datos.kind==='in'?{key:x.datos.key,at:x.datos.at,espera:true}:null})}
function pintar(){if(!sitio)return;var d=el('div','geT'+(abierto?' ok':'')+(ojo?' ojo':'')+(abierto&&!nota&&!trabajando?' fija':'')),s=el('span'),espera=leer().some(function(x){return x.que==='turno'});
 s.setAttribute('role','status');if(trabajando){s.textContent=trabajando;d.append(s);return sitio.replaceChildren(d)}
 s.textContent=nota||(abierto?'🟢 Entrada: '+hora(abierto.at):'Registra tu entrada');if(espera)s.append(el('small','','Guardado en este equipo: se enviará solo al volver internet.'));else if(!abierto&&!nota)s.append(el('small','','Se guardan la hora y tu ubicación de este momento. No te seguimos después.'));
 d.append(s,abierto?boton('REGISTRAR SALIDA','alt',function(){if(confirm('¿Registrar tu salida ahora? Se guardan la hora y tu ubicación de este momento.'))registrar('out')}):boton('REGISTRAR ENTRADA','',function(){registrar('in')}));sitio.replaceChildren(d)}
async function registrar(tipo){if(trabajando)return;var at=ahora(),k=clave(),entrada=abierto&&abierto.key;trabajando='📍 Obteniendo tu ubicación… Puedes seguir trabajando.';nota='';ojo=false;pintar();
 var u=await ubicar(),datos=Object.assign({kind:tipo,key:k,at:at},u);if(tipo==='out')datos.entry=entrada;guardar('turno',datos);abierto=tipo==='in'?{key:k,at:at}:null;trabajando='';
 var bien=u.state==='ok';ojo=!bien;nota=(bien?'✅ ':'⚠ ')+(tipo==='in'?'Entrada':'Salida')+' registrada a las '+hora(at)+(bien?' con tu ubicación.':' No fue posible verificar tu ubicación: '+PORQUE[u.state]+'.');pintar();await enviar();pintar();
 var esta=nota;setTimeout(function(){if(nota===esta){nota='';ojo=false;pintar()}},12000)}
async function turno(donde,op){estilo();sitio=donde;nota='';var r=null;quien=op.id;try{r=await pedir('mio')}catch(e){if(e.estado)return}if(r&&!r.staff)return;delServidor(r||{open:null});
 alFallar=function(t,que){if(que!=='turno')return;nota='⚠ '+t;ojo=true};alEnviar=function(){if(!trabajando)pintar()};pintar();await enviar();if(r)try{delServidor(await pedir('mio'))}catch(e){}pintar();if(op.auto&&!abierto&&!leer().length)registrar('in')}
function salir(){if(sitio)sitio.replaceChildren();sitio=null;quien=0;abierto=null;nota='';trabajando=''}

// ================= Cliente: compartir ubicación con su domicilio =================
var compartida=null,cli=null;
function cliente(donde,t){if(!donde)return;estilo();cli=donde;donde.className='geU';donde.replaceChildren(compartida?boton('✅ Ubicación agregada · Quitar','alt',function(){compartida=null;cliente(donde)}):boton('📍 COMPARTIR MI UBICACIÓN (opcional)','alt',async function(){donde.querySelector('button').disabled=true;donde.querySelector('p').textContent='Obteniendo tu ubicación…';var u=await ubicar();compartida=u.state==='ok'?{lat:u.lat,lng:u.lng,acc:u.acc}:null;cliente(donde,compartida?'':'No se pudo obtener: '+PORQUE[u.state]+'. No hay problema: con tu dirección basta.')}),el('p','muted',t||(compartida?'Se enviará solo con este pedido, para que te encuentren más fácil.':'Ayuda al mensajero a encontrarte. Solo la ve este bar.')))}
window.Geo={ubicar:ubicar,pedir:pedir,turno:turno,salir:salir,guardar:guardar,pendientes:leer,enviar:enviar,clave:clave,ahora:ahora,cliente:cliente,compartida:function(){return compartida},usada:function(){compartida=null;if(cli)cliente(cli)},PORQUE:PORQUE,estilo:estilo,hora:hora};
})();
