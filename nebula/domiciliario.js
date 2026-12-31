/* Domiciliarios: el botón SOLICITAR DOMICILIARIO del portal del negocio y la sección de los empleados con rol MENSAJERO.
   El estado vive en el servidor; aquí solo se muestra y se consulta cada pocos segundos mientras la página está abierta. */
(function(){
var css='.doB{width:100%;min-height:64px;font-size:19px;font-weight:800;margin-top:14px;gap:10px}.doB svg{width:30px;height:30px}.doS{border:1px solid #28335e;border-radius:16px;padding:14px;margin-top:12px;background:#0c1228}.doS h3{margin:0;font-size:19px;line-height:1.25;overflow-wrap:anywhere}.doS p{margin:6px 0 0;overflow-wrap:anywhere}.doH{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}.doH>div{min-width:0}'
+'.doE{flex:none;border-radius:20px;padding:4px 12px;font-size:14px;font-weight:700;background:#854d0e;color:#fef3c7}.doE.aceptado{background:#1d4ed8;color:#fff}.doE.camino{background:#6d28d9;color:#fff}.doE.finalizado{background:#14532d;color:#dcfce7}.doE.cancelado{background:#7f1d1d;color:#fee2e2}.doM{color:#b4bfdf;font-size:14px}.doN{border-left:0;background:#1a2348;border-radius:12px;padding:9px 12px}.doA{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px}.doA button{flex:1 1 150px;min-height:52px;font-weight:800;color:#fff}.doA .si{background:#04784f}.doA .no{background:#3a2140}.doA .paso{background:#1d5fe0}.doX{color:#ffc857;font-weight:600}.doX:empty{display:none}'
+'.doF textarea{min-height:84px;resize:vertical}.doT{margin:18px 0 0;font-size:17px}.doW{background:#ffd166;color:#1b1300;border-radius:14px;padding:12px 16px;font-weight:700;margin-top:12px}.doW button{width:100%;background:#1b1300;color:#fff;margin-top:8px}';
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!==undefined)e.textContent=x;return e}
function boton(texto,c,f){var b=el('button',c,texto);b.type='button';b.onclick=f;return b}
function estilo(){if(!estilo.ya){estilo.ya=1;document.head.append(Object.assign(el('style'),{textContent:css}))}}
var Z={timeZone:'America/Bogota'},hora=function(t){return new Date(t*1000).toLocaleString('es-CO',{timeZone:Z.timeZone,day:'numeric',month:'short',hour:'numeric',minute:'2-digit',hour12:true})};
var hace=function(t){var m=Math.max(0,Math.floor((Date.now()/1000-t)/60));return m<1?'ahora':m<60?'hace '+m+' min':m<1440?'hace '+Math.floor(m/60)+' h':'hace '+Math.floor(m/1440)+' d'};
var clave=function(){return Date.now().toString(36)+Math.random().toString(36).slice(2,12)},abierta=function(x){return ['pendiente','aceptado','camino'].indexOf(x.status)>=0};
function chip(x){return el('span','doE '+x.status,x.state)}
// Tiempos ya cumplidos de un servicio.
function pasos(x){return [x.accepted&&'Aceptado '+hora(x.accepted),x.onway&&'En camino '+hora(x.onway),x.closed&&(x.status==='cancelado'?'Cancelado por '+x.cancelled_by+' ':'Finalizado ')+hora(x.closed)].filter(Boolean).join(' · ')}
// ---- Sonido ----
var ctx=null;function despertar(){try{if(!ctx)ctx=new (window.AudioContext||window.webkitAudioContext)();if(ctx.state!=='running')ctx.resume().catch(function(){})}catch(e){}}
function suena(){return !!ctx&&ctx.state==='running'}
function timbre(){if(navigator.vibrate)try{navigator.vibrate([200,90,200,90,300])}catch(e){}if(!suena())return;[784,1047,1319,1047,1319].forEach(function(f,i){var t=ctx.currentTime+i*.18,s=ctx.createOscillator(),g=ctx.createGain();s.type='triangle';s.frequency.value=f;g.gain.setValueAtTime(.0001,t);g.gain.exponentialRampToValueAtTime(.4,t+.02);g.gain.exponentialRampToValueAtTime(.001,t+.32);s.connect(g);g.connect(ctx.destination);s.start(t);s.stop(t+.34)})}
var escuchando=false;function escuchar(){if(escuchando)return;escuchando=true;['click','keydown'].forEach(function(k){addEventListener(k,despertar,true)})}

// ================= Portal del negocio =================
function portal(sitio,api,activo){
 if(portal.mirar)return portal.mirar(true);
 estilo();escuchar();var datos=null,abierto=false,antes={},ocupado=false,llave=clave(),aviso='',texto='',error='',previo='';
 var pedir=boton('','doB',function(){abierto=!abierto;error='';pintar();if(abierto)sitio.scrollIntoView({block:'nearest',behavior:'smooth'})}),i=el('i','','🛵');if(window.icono)icono(i);pedir.append(i,el('span','','SOLICITAR DOMICILIARIO'));
 var caja=el('div');sitio.replaceChildren(pedir,caja);
 async function hacer(f){if(ocupado)return;ocupado=true;error='';caja.querySelectorAll('button').forEach(function(b){b.disabled=true});try{await f()}catch(e){error=e.message}finally{ocupado=false}await mirar(true)}
 function fila(x){var d=el('div','doS'),h=el('div','doH'),t=el('div');d.dataset.id=x.id;t.append(el('h3','',x.courier?'🛵 '+x.courier:x.status==='cancelado'?'Sin mensajero':'Buscando mensajero…'),el('p','doM','Solicitud '+x.id+' · '+hora(x.created)));h.append(t,chip(x));d.append(h);if(x.note)d.append(el('p','doN',x.note));var p=pasos(x);if(p)d.append(el('p','doM',p));
  if(abierta(x)){var a=el('div','doA');a.append(boton('Cancelar solicitud','no',function(){if(confirm(x.courier?x.courier+' ya aceptó. ¿Cancelar este servicio?':'¿Cancelar esta solicitud?'))hacer(async function(){await api('domiciliario_cancelar',{id:x.id});aviso='Cancelaste la solicitud '+x.id+'.'})}));d.append(a)}return d}
 function pintar(){sitio.hidden=!activo();var c=[],b=datos&&datos.bar,n=datos?datos.items:[],va=n.filter(abierta),ya=n.filter(function(x){return !abierta(x)});
  if(aviso){var w=el('div','doW',aviso);w.setAttribute('role','status');w.append(boton('Entendido','',function(){aviso='';pintar()}));c.push(w)}
  if(abierto&&b){var f=el('form','card doF'),l=el('label','','Observación para el mensajero (opcional)'),t=el('textarea');t.maxLength=200;t.value=texto;t.placeholder='Ej.: llevar datáfono, son 2 paquetes';t.oninput=function(){texto=t.value;llave=clave()};l.append(t);var g=el('button','','ENVIAR SOLICITUD'),falta=[!b.address&&'la dirección',!b.city&&'la ciudad'].filter(Boolean).join(' y ');
   f.append(el('h2','','Los mensajeros verán'),el('p','',b.name+' · '+(b.address||'Sin dirección registrada')+' · '+(b.city||'Sin ciudad registrada')));if(falta)f.append(el('p','doX','Falta '+falta+' de tu negocio: complétala en EDITAR PERFIL para que sepan a dónde llegar.'));
   f.append(l,g,boton('Cerrar','alt',function(){abierto=false;pintar()}));f.onsubmit=function(e){e.preventDefault();hacer(async function(){var r=await api('domiciliario',{key:llave,note:texto});llave=clave();texto='';abierto=false;aviso=r.couriers?'✅ Solicitud enviada a '+(r.couriers===1?'1 mensajero':r.couriers+' mensajeros')+'. Aquí verás quién la acepta.':'Tu solicitud quedó guardada, pero ahora no hay mensajeros activos en NEBULA. La verán cuando se registre alguno.'})};c.push(f)}
  var er=el('p','doX',error);er.setAttribute('role','alert');c.push(er);if(va.length){c.push(el('h2','doT','Tus domiciliarios'));va.forEach(function(x){c.push(fila(x))})}
  if(ya.length){var d=el('details','card'),s=el('summary','','Solicitudes anteriores');d.open=!!(caja.querySelector('details')||{}).open;d.append(s);ya.forEach(function(x){d.append(fila(x))});c.push(d)}caja.replaceChildren.apply(caja,c)}
 async function mirar(ya){if(ocupado||!activo()||document.hidden&&!ya)return;try{var r=await api('domiciliario')}catch(e){if(e.status===401)return;if(ya)pintar();return}if(ocupado)return;
  r.items.forEach(function(x){var a=antes[x.id];if(a&&a!==x.status){if(x.status==='aceptado')aviso='🛵 '+x.courier+' aceptó tu solicitud '+x.id+'.';else if(x.status==='camino')aviso='🛵 '+x.courier+' va en camino.';else if(x.status==='finalizado')aviso='✅ '+x.courier+' finalizó el servicio '+x.id+'.';else if(x.cancelled_by==='el mensajero')aviso='⚠ '+x.courier+' canceló el servicio '+x.id+'. Puedes solicitar otro domiciliario.';else return antes[x.id]=x.status;timbre()}antes[x.id]=x.status});
  datos=r;var k=JSON.stringify([r,aviso,error,Math.floor(Date.now()/60000)]);if(ya||k!==previo&&!sitio.contains(document.activeElement&&document.activeElement.tagName==='TEXTAREA'?document.activeElement:null)){previo=k;pintar()}}
 portal.mirar=mirar;pintar();mirar(true);setInterval(function(){sitio.hidden=!activo();if(datos&&datos.items.some(abierta))mirar()},6000);
}

// ================= Mensajero =================
var o=null,lista=null,vistas={},pagina=null,ocup=false,falla='',visto='',reloj=0,ultimo=0,caida=0,titulo=document.title;
function iniciar(x){o=x;escuchar()}
async function hacer(x,que,pregunta){if(ocup||pregunta&&!confirm(pregunta))return;ocup=true;falla='';if(pagina)pagina.querySelectorAll('.doS button').forEach(function(b){b.disabled=true});
 try{await o.api({id:x.id,do:que})}catch(e){falla=e instanceof TypeError?'Sin conexión. Intenta otra vez.':e.message}finally{ocup=false}await mirar(true)}
function tarjeta(x){var d=el('div','doS'),h=el('div','doH'),t=el('div');d.dataset.id=x.id;t.append(el('h3','','🏪 '+x.business),el('p','','📍 '+(x.address||'Sin dirección registrada')),el('p','','Ciudad: '+(x.city||'sin registrar')),el('p','doM','Solicitud '+x.id+' · '+hora(x.created)+' · '+hace(x.created)));h.append(t,chip(x));d.append(h);if(x.note)d.append(el('p','doN','Observación: '+x.note));var p=pasos(x);if(p)d.append(el('p','doM',p));
 var a=el('div','doA');if(x.status==='pendiente')a.append(boton('ACEPTAR SERVICIO','si',function(){hacer(x,'accept')}),boton('RECHAZAR SERVICIO','no',function(){hacer(x,'reject','¿Rechazar el servicio de '+x.business+'? Ya no te aparecerá.')}));
 if(x.status==='aceptado')a.append(boton('VOY EN CAMINO','paso',function(){hacer(x,'onway')}));if(x.status==='camino')a.append(boton('FINALIZAR SERVICIO','si',function(){hacer(x,'finish','¿Terminaste el servicio de '+x.business+'?')}));
 if(x.status==='aceptado'||x.status==='camino')a.append(boton('Cancelar servicio','no',function(){hacer(x,'cancel','¿Cancelar el servicio de '+x.business+'? Se le avisará al negocio.')}));if(a.children.length)d.append(a);return d}
function pintar(){if(!pagina||!o.viendo())return;var c=[],s=function(t,v,vacio){c.push(el('h2','doT',t));if(v.length)v.forEach(function(x){c.push(tarjeta(x))});else if(vacio)c.push(el('p','doM',vacio))};
 if(caida>2)c.push(el('p','doX','⚠ Sin conexión: no están entrando solicitudes nuevas.'));if(!suena()){var w=el('div','doW','Toca para que suenen las solicitudes nuevas. Deja esta página abierta mientras trabajas.');w.append(boton('🔊 ACTIVAR SONIDO','',function(){despertar();setTimeout(function(){timbre();pintar()},200)}));c.push(w)}
 var e=el('p','doX',falla);e.setAttribute('role','alert');c.push(e);if(!lista)c.push(el('p','doM','Cargando…'));else{var va=lista.mine.filter(abierta);if(va.length)s('Mis servicios',va);s('Solicitudes pendientes'+(lista.pending.length?' ('+lista.pending.length+')':''),lista.pending,'No hay solicitudes pendientes. Cuando un negocio pida un domiciliario, aparece aquí.');var ya=lista.mine.filter(function(x){return !abierta(x)});if(ya.length)s('Servicios anteriores',ya)}
 pagina.replaceChildren.apply(pagina,c)}
async function mirar(ya){if(!o||!o.puede()){if(titulo)document.title=titulo;return}if(ocup)return;
 try{var r=await o.api();if(ocup)return;caida=0;var nuevas=r.pending.filter(function(x){return !vistas[x.id]});nuevas.forEach(function(x){vistas[x.id]=1});
  // El negocio canceló un servicio que este mensajero ya tenía.
  if(lista)r.mine.forEach(function(x){var a=lista.mine.find(function(y){return y.id===x.id});if(a&&abierta(a)&&x.status==='cancelado'&&x.cancelled_by==='el negocio'){falla='⚠ '+x.business+' canceló el servicio '+x.id+'.';timbre();if(!o.viendo())o.aviso(falla,true)}});
  lista=r;document.title=(r.pending.length?'🔔 '+r.pending.length+' · ':'')+titulo;if(r.pending.length&&(nuevas.length||Date.now()-ultimo>15000)){ultimo=Date.now();timbre()}if(nuevas.length&&!o.viendo())o.aviso('🛵 '+nuevas[0].business+' solicita un domiciliario')}
 catch(e){caida++;if(/mensajeros/.test(e.message)){lista=null;falla=e.message}}
 var k=JSON.stringify([lista,falla,caida>2,suena(),Math.floor(Date.now()/60000)]);if(ya||k!==visto){visto=k;pintar()}}
window.Domiciliario={portal:portal,iniciar:iniciar,mirar:mirar,vigilar:function(){if(!reloj)reloj=setInterval(mirar,5000)},mensajero:async function(p){estilo();pagina=p;p.replaceChildren();pintar();await mirar(true)}};
document.addEventListener('visibilitychange',function(){if(!document.hidden){if(o&&reloj)mirar();if(portal.mirar)portal.mirar()}});
})();
