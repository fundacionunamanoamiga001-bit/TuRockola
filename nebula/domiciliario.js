/* Botón SOLICITAR DOMICILIARIO del portal del negocio: elige un mensajero y solo a él le llega.
   El estado vive en el servidor; aquí solo se muestra y se consulta cada pocos segundos mientras la página está abierta. */
(function(){
var css='.doB{width:100%;min-height:64px;font-size:19px;font-weight:800;margin-top:14px;gap:10px}.doB svg{width:30px;height:30px}.doS{border:1px solid #28335e;border-radius:16px;padding:14px;margin-top:12px;background:#0c1228}.doS h3{margin:0;font-size:19px;line-height:1.25;overflow-wrap:anywhere}.doS p{margin:6px 0 0;overflow-wrap:anywhere}.doH{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}.doH>div{min-width:0}'
+'.doE{flex:none;border-radius:20px;padding:4px 12px;font-size:14px;font-weight:700;background:#854d0e;color:#fef3c7}.doE.aceptado{background:#1d4ed8;color:#fff}.doE.camino{background:#6d28d9;color:#fff}.doE.asignado{background:#46548f;color:#fff}.doE.recogido{background:#0e7490;color:#fff}.doE.entregado{background:#14532d;color:#dcfce7}.doE.cancelado{background:#7f1d1d;color:#fee2e2}.doM{color:#b4bfdf;font-size:14px}.doN{border-left:0;background:#1a2348;border-radius:12px;padding:9px 12px}.doA{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px}.doA button{flex:1 1 150px;min-height:52px;font-weight:800;color:#fff}.doA .si{background:#04784f}.doA .no{background:#3a2140}.doA .paso{background:#1d5fe0}.doX{color:#ffc857;font-weight:600}.doX:empty{display:none}'
+'.doF textarea{min-height:84px;resize:vertical}.doT{margin:18px 0 0;font-size:17px}.doW{background:#ffd166;color:#1b1300;border-radius:14px;padding:12px 16px;font-weight:700;margin-top:12px}.doW button{width:100%;background:#1b1300;color:#fff;margin-top:8px}';
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!==undefined)e.textContent=x;return e}
function boton(texto,c,f){var b=el('button',c,texto);b.type='button';b.onclick=f;return b}
function estilo(){if(!estilo.ya){estilo.ya=1;document.head.append(Object.assign(el('style'),{textContent:css}))}}
var Z={timeZone:'America/Bogota'},hora=function(t){return new Date(t*1000).toLocaleString('es-CO',{timeZone:Z.timeZone,day:'numeric',month:'short',hour:'numeric',minute:'2-digit',hour12:true})};
var clave=function(){return Date.now().toString(36)+Math.random().toString(36).slice(2,12)},abierta=function(x){return ['entregado','cancelado'].indexOf(x.status)<0};
function chip(x){return el('span','doE '+x.status,x.state)}
// Tiempos ya cumplidos de un servicio.
function pasos(x){return [x.accepted&&'Aceptado '+hora(x.accepted),x.picked&&'Recogido '+hora(x.picked),x.onway&&'En camino '+hora(x.onway),x.closed&&(x.status==='cancelado'?'Cancelado por '+x.cancelled_by+' ':'Entregado ')+hora(x.closed)].filter(Boolean).join(' · ')}
// ---- Sonido ----
var ctx=null;function despertar(){try{if(!ctx)ctx=new (window.AudioContext||window.webkitAudioContext)();if(ctx.state!=='running')ctx.resume().catch(function(){})}catch(e){}}
function suena(){return !!ctx&&ctx.state==='running'}
function timbre(){if(navigator.vibrate)try{navigator.vibrate([200,90,200,90,300])}catch(e){}if(!suena())return;[784,1047,1319,1047,1319].forEach(function(f,i){var t=ctx.currentTime+i*.18,s=ctx.createOscillator(),g=ctx.createGain();s.type='triangle';s.frequency.value=f;g.gain.setValueAtTime(.0001,t);g.gain.exponentialRampToValueAtTime(.4,t+.02);g.gain.exponentialRampToValueAtTime(.001,t+.32);s.connect(g);g.connect(ctx.destination);s.start(t);s.stop(t+.34)})}
var escuchando=false;function escuchar(){if(escuchando)return;escuchando=true;['click','keydown'].forEach(function(k){addEventListener(k,despertar,true)})}

// ================= Portal del negocio =================
function portal(sitio,api,activo){
 if(portal.mirar)return portal.mirar(true);
 estilo();escuchar();var datos=null,abierto=false,antes={},ocupado=false,llave=clave(),aviso='',error='',previo='',form=null,punto=null,mapa=null;
 var pedir=boton('','doB',function(){abierto=!abierto;error='';if(!abierto)form=null;pintar();if(abierto)sitio.scrollIntoView({block:'nearest',behavior:'smooth'})}),i=el('i','','🛵');if(window.icono)icono(i);pedir.append(i,el('span','','SOLICITAR DOMICILIARIO'));
 var caja=el('div');sitio.replaceChildren(pedir,caja);
 async function hacer(f){if(ocupado)return;ocupado=true;error='';caja.querySelectorAll('button').forEach(function(b){b.disabled=true});try{await f()}catch(e){error=e.message}finally{ocupado=false;caja.querySelectorAll('button').forEach(function(b){b.disabled=false})}await mirar(true)}
 function selector(){var s=el('select');s.setAttribute('aria-label','Mensajero');s.append(new Option(datos.couriers.length?'Elige un mensajero':'No hay mensajeros activos',''));datos.couriers.forEach(function(m){s.append(new Option(m.name+' · '+m.bar_name,m.bar+':'+m.id))});return s}
 function elegido(s){if(!s.value)throw Error('Elige un mensajero.');var v=s.value.split(':');return {bar:Number(v[0]),id:Number(v[1])}}
 function campo(t,n){var l=el('label','',t);l.append(n);return l}
 // El formulario se crea una sola vez: actualizar la lista no borra lo que se está escribiendo.
 function crear(){var b=datos.bar,f=el('form','card doF'),s=selector(),c=el('input'),d=el('input'),p=el('input'),n=el('textarea'),m=el('div'),q=el('p','doM'),falta=[!b.address&&'la dirección',!b.city&&'la ciudad'].filter(Boolean).join(' y ');punto=null;mapa=null;
  c.maxLength=60;d.maxLength=120;d.required=true;d.placeholder='Ej.: Carrera 5 # 10-20, apto 302';p.maxLength=20;p.type='tel';n.maxLength=200;n.placeholder='Ej.: llevar datáfono, son 2 paquetes';m.hidden=true;m.style.cssText='height:300px;margin-top:10px';[c,d,p,n].forEach(function(x){x.oninput=function(){llave=clave()}});s.onchange=function(){llave=clave()};
  var ver=boton('📍 Marcar la entrega en el mapa (opcional)','alt',function(){m.hidden=!m.hidden;if(m.hidden){punto=null;q.textContent='';mapa=null;m.replaceChildren();return ver.textContent='📍 Marcar la entrega en el mapa (opcional)'}ver.textContent='Quitar el mapa';q.textContent='Toca el punto de entrega.';mapa=Mapa(m,{lat:4.6,lng:-74.1,zoom:5,elegir:function(la,ln){llave=clave();punto={lat:la,lng:ln};q.textContent='✅ Punto de entrega marcado.';mapa.puntos([{lat:la,lng:ln,color:'#04784f',letra:'E',titulo:'Entrega',lineas:[d.value]}])}});if(navigator.geolocation&&window.isSecureContext)navigator.geolocation.getCurrentPosition(function(g){if(mapa&&!punto)mapa.centrar(g.coords.latitude,g.coords.longitude,14)},function(){},{timeout:10000})});
  f.append(el('h2','','Solicitar domiciliario'),el('p','','Recoge en: '+b.name+' · '+(b.address||'Sin dirección registrada')+' · '+(b.city||'Sin ciudad registrada')));if(falta)f.append(el('p','doX','Falta '+falta+' de tu negocio: complétala en EDITAR PERFIL para que sepa a dónde llegar.'));
  f.append(campo('Mensajero',s),campo('Nombre del cliente',c),campo('Dirección de entrega',d),campo('Teléfono de contacto (opcional; el mensajero lo verá)',p),campo('Observaciones (opcional)',n),ver,m,q,el('button','','ENVIAR AL MENSAJERO'),boton('Cerrar','alt',function(){abierto=false;form=null;pintar()}));
  f.onsubmit=function(e){e.preventDefault();hacer(async function(){var quien=elegido(s),nombre=s.selectedOptions[0].textContent;await api('domiciliario',Object.assign({key:llave,courier:quien,client:c.value,address:d.value,phone:p.value,note:n.value},punto||{}));llave=clave();abierto=false;form=null;aviso='✅ Enviado a '+nombre+'. Aquí verás cuando lo acepte.'})};return f}
 function fila(x){var d=el('div','doS'),h=el('div','doH'),t=el('div'),quien=x.courier?'🛵 '+x.courier+(x.courier_bar?' · '+x.courier_bar:''):'Sin mensajero';d.dataset.id=x.id;t.append(el('h3','',quien),el('p','doM','Domicilio S-'+x.id+' · '+hora(x.created)));h.append(t,chip(x));d.append(h);if(x.address)d.append(el('p','','📍 '+(x.client?x.client+' · ':'')+x.address));if(x.note)d.append(el('p','doN',x.note));var p=pasos(x);if(p)d.append(el('p','doM',p));if(x.status==='pendiente'&&x.declined)d.append(el('p','doX',x.declined+' no puede hacerlo. Elige otro mensajero.'));
  if(abierta(x)){var a=el('div','doA');if(x.status==='pendiente'||x.status==='asignado'){var s=selector();s.style.flex='1 1 100%';a.append(s,boton(x.status==='pendiente'?'Asignar':'Cambiar mensajero','paso',function(){hacer(async function(){await api('domiciliario_asignar',{id:x.id,courier:elegido(s)});aviso='✅ Domicilio S-'+x.id+' enviado a '+s.selectedOptions[0].textContent+'.'})}))}
   a.append(boton('Cancelar solicitud','no',function(){if(confirm(x.courier?'¿Cancelar el domicilio de '+x.courier+'?':'¿Cancelar esta solicitud?'))hacer(async function(){await api('domiciliario_cancelar',{id:x.id});aviso='Cancelaste el domicilio S-'+x.id+'.'})}));d.append(a)}return d}
 function pintar(){sitio.hidden=!activo();var c=[],n=datos?datos.items:[],va=n.filter(abierta),ya=n.filter(function(x){return !abierta(x)});
  if(aviso){var w=el('div','doW',aviso);w.setAttribute('role','status');w.append(boton('Entendido','',function(){aviso='';pintar()}));c.push(w)}
  if(abierto&&datos){form=form||crear();c.push(form)}
  var er=el('p','doX',error);er.setAttribute('role','alert');c.push(er);if(va.length){c.push(el('h2','doT','Tus domicilios'));va.forEach(function(x){c.push(fila(x))})}
  if(ya.length){var d=el('details','card'),s=el('summary','','Solicitudes anteriores');d.open=!!(caja.querySelector('details')||{}).open;d.append(s);ya.forEach(function(x){d.append(fila(x))});c.push(d)}caja.replaceChildren.apply(caja,c);if(mapa)mapa.pintar()}
 var DICE={aceptado:' aceptó el domicilio S-',recogido:' recogió el domicilio S-',camino:' va en camino con el domicilio S-',entregado:' entregó el domicilio S-'};
 async function mirar(ya){if(ocupado||!activo()||document.hidden&&!ya)return;try{var r=await api('domiciliario')}catch(e){if(e.status===401)return;if(ya)pintar();return}if(ocupado)return;
  r.items.forEach(function(x){var a=antes[x.id];antes[x.id]=x.status;if(!a||a===x.status)return;if(DICE[x.status])aviso='🛵 '+x.courier+DICE[x.status]+x.id+'.';else if(x.status==='pendiente'&&x.declined)aviso='⚠ '+x.declined+' no puede hacer el domicilio S-'+x.id+'. Elige otro mensajero.';else return;timbre()});
  datos=r;var foco=document.activeElement,k=JSON.stringify([r,aviso,error]);if(ya||k!==previo&&!(sitio.contains(foco)&&/TEXTAREA|INPUT|SELECT/.test(foco.tagName))){previo=k;pintar()}}
 portal.mirar=mirar;pintar();mirar(true);setInterval(function(){sitio.hidden=!activo();if(datos&&datos.items.some(abierta))mirar()},6000);
}
window.Domiciliario={portal:portal};
document.addEventListener('visibilitychange',function(){if(!document.hidden&&portal.mirar)portal.mirar()});
})();
