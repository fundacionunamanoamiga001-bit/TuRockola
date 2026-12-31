/* Alertas de pedidos nuevos: la misma barra para el POS y el panel del administrador.
   El pedido sigue en la alerta hasta que alguien lo acepta, lo atiende o toca «Ya lo vi»; eso lo guarda el servidor. */
(function(){
var css='.alP{position:fixed;left:0;right:0;top:0;z-index:8;display:flex;justify-content:center;padding:8px;pointer-events:none}.alC{box-sizing:border-box;pointer-events:auto;width:100%;max-width:620px;background:#0b1b45;color:#fff;border:3px solid #21d4fd;border-radius:18px;box-shadow:0 14px 44px #000a,0 0 22px #21d4fd66;font:16px/1.35 Montserrat,system-ui,sans-serif;overflow:hidden}'
+'.alC *{box-sizing:border-box}.alT{display:flex;align-items:center;gap:8px;padding:8px 10px;background:#21d4fd;color:#04122e;font-weight:800}.alT b{flex:1;font-size:18px}.alT button,.alB button,.alS{font:inherit;font-weight:700;min-height:46px;border:0;border-radius:12px;padding:8px 14px;cursor:pointer}.alT button{background:#04122e;color:#fff;min-width:46px;padding:6px 12px}'
+'.alL{max-height:min(56vh,520px);overflow:auto;overscroll-behavior:contain}.alI{padding:12px;border-bottom:1px solid #2b4a8f}.alI:last-child{border:0}.alI h3{margin:0;font-size:18px}.alI .alW{color:#b9d3ff;font-size:14px;margin:2px 0 6px}.alI ul{margin:0;padding:0;list-style:none}.alI li{display:flex;gap:10px;font-size:17px;padding:2px 0}.alI li b{min-width:44px;color:#21d4fd}.alV{font-size:20px;font-weight:800;margin:6px 0 10px}'
+'.alB{display:flex;gap:8px;flex-wrap:wrap}.alB button{flex:1 1 auto;color:#fff;background:#2b4a8f}.alB .ok{background:#04784f}.alB .done{background:#1d5fe0}.alB button:disabled{opacity:.6}.alE{color:#ffc857;margin:8px 0 0;font-weight:600}.alE:empty{display:none}.alS{display:block;width:100%;border-radius:0;background:#ffc857;color:#2a1500}.alM .alL,.alM .alS{display:none}'
+'.alQ{margin:0 0 8px;font-weight:800}.alQ+.alB{margin-bottom:10px}.alG{display:grid;grid-template-columns:repeat(auto-fill,minmax(92px,1fr));gap:8px;margin:8px 0}.alG button{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:0;font:inherit;font-weight:700;color:#fff;background:#04784f;border:0;border-radius:12px;min-height:56px;padding:6px;cursor:pointer}.alG button.oc{background:#a3264d}.alG small{display:block;font-weight:600}.alB .on{background:#fff;color:#04122e}'
+'@media(prefers-reduced-motion:no-preference){.alT span{animation:alR 1.1s infinite}@keyframes alR{0%,60%,100%{transform:rotate(0)}15%,45%{transform:rotate(-16deg)}30%{transform:rotate(16deg)}}}@media print{.alP{display:none}}';
var o=null,lista=[],clave='',cerrada=false,vistos={},caja=null,ctx=null,ultimo=0,fallas=0,ocupado=false,titulo=document.title,reloj=0,lugares=[],sitio={};
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!==undefined)e.textContent=x;return e}
function pref(v){try{if(v===undefined)return localStorage.getItem('nebula-alertas');localStorage.setItem('nebula-alertas',v)}catch(e){return null}}
// El equipo que pone la música no suena por los parlantes del bar, salvo que lo pidan con el botón.
function suena(){var p=pref();return p===null||p===undefined?!(o.callado&&o.callado()):p==='1'}
function despertar(){try{if(!ctx){ctx=new (window.AudioContext||window.webkitAudioContext)();ctx.onstatechange=pintar}if(ctx.state!=='running')ctx.resume().catch(function(){})}catch(e){}}
['click','keydown'].forEach(function(k){addEventListener(k,function(){if(o)despertar()},true)});
// Mientras el dedo está sobre un botón no se vuelve a dibujar: así no se pierde ni se cambia un toque.
var tocando=false;addEventListener('pointerdown',function(){tocando=true;setTimeout(function(){tocando=false},1500)},true);['pointerup','pointercancel'].forEach(function(k){addEventListener(k,function(){setTimeout(function(){tocando=false},60)},true)});
var listo=function(){return !!ctx&&ctx.state==='running'};
function timbre(){ultimo=Date.now();if(!suena())return;if(navigator.vibrate)try{navigator.vibrate([200,90,200,90,300])}catch(e){}
 if(!listo())return;[880,1175,1568,1175,1568].forEach(function(f,i){var t=ctx.currentTime+i*.17,s=ctx.createOscillator(),g=ctx.createGain();s.type='triangle';s.frequency.value=f;g.gain.setValueAtTime(.0001,t);g.gain.exponentialRampToValueAtTime(.4,t+.02);g.gain.exponentialRampToValueAtTime(.001,t+.3);s.connect(g);g.connect(ctx.destination);s.start(t);s.stop(t+.32)});window.Alertas.timbres++}
async function pedir(url,datos){var r=await fetch(url,datos?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(datos)}:{}),j={};try{j=await r.json()}catch(e){}if(!r.ok){var x=Error(j.error||'No se pudo completar. Intenta otra vez.');x.estado=r.status;throw x}return j}
var plata=function(n){return '$'+(n||0).toLocaleString('es-CO')},hace=function(t){var m=Math.max(0,Math.floor((Date.now()/1000-t)/60));return m<1?'ahora':m<60?'hace '+m+' min':'hace '+Math.floor(m/60)+' h '+m%60+' min'};
function dejar(){if(caja)caja.remove();caja=null;document.title=titulo}
function pintar(){if(!o)return;var nombre=(document.title||'').replace(/^🔔 \d+ · /,'');titulo=nombre;
 if(!lista.length&&fallas<3)return dejar();
 var tope=caja&&caja.querySelector('.alL'),y=tope?tope.scrollTop:0;if(!caja){caja=el('div','alP');caja.setAttribute('role','alertdialog');caja.setAttribute('aria-label','Pedidos nuevos');document.body.append(caja)}
 if(!lista.length){var f=el('div','alC'),h=el('div','alT');h.append(el('b','','⚠ Sin conexión: no están entrando pedidos nuevos'));f.append(h);return caja.replaceChildren(f)}
 document.title='🔔 '+lista.length+' · '+nombre;
 var c=el('div','alC'+(cerrada?' alM':'')),t=el('div','alT'),on=suena(),s=el('button','',on?'🔊':'🔇'),m=el('button','',cerrada?'Ver':'Ocultar'),L=el('div','alL');
 s.type=m.type='button';s.setAttribute('aria-label',on?'Quitar el sonido en este equipo':'Activar el sonido en este equipo');s.onclick=function(){pref(on?'0':'1');despertar();if(!on)timbre();pintar()};m.onclick=function(){cerrada=!cerrada;pintar()};
 t.append(el('span','','🔔'),el('b','',lista.length===1?'1 pedido nuevo':lista.length+' pedidos nuevos'),s,m);c.append(t);
 if(on&&!listo()){var z=el('button','alS','🔊 Toca aquí para que suenen los pedidos');z.type='button';z.onclick=function(){despertar();setTimeout(timbre,150)};c.append(z)}
 lista.forEach(function(p){var d=el('div','alI'),u=el('ul'),b=el('div','alB'),er=el('p','alE');er.setAttribute('role','alert');d.dataset.id=p.id;
  d.append(el('h3','',(p.delivery?'🛵 ':'🍽️ ')+(p.name||'Cliente')+' · '+p.where),el('div','alW',['Pedido '+p.id,hace(p.created),p.delivery&&p.address,p.delivery&&p.contact&&'Tel. '+p.contact,p.note,p.remark&&'Observaciones: '+p.remark,p.pay&&'Paga con '+p.pay,p.fee&&'Domicilio '+plata(p.fee)].filter(Boolean).join(' · ')));
  p.items.forEach(function(i){var li=el('li');li.append(el('b','',i.qty+' ×'),el('span','',i.name));u.append(li)});d.append(u,el('div','alV','Total '+plata(p.total)));var falta=!p.delivery&&lugares.length>0&&!ubicar(p,d,er);
  [['✅ Aceptar','accept','ok'],['✔ Atendido','serve','done'],['Ya lo vi','seen','']].forEach(function(x){var k=el('button',x[2],x[0]);k.type='button';k.onclick=function(){hacer(p,x[1],d,er)};if(falta&&x[1]!=='seen'){k.disabled=true;k.dataset.falta='1'}b.append(k)});d.append(b,er);L.append(d)});
 c.append(L);caja.replaceChildren(c);L.scrollTop=y}
// ¿El cliente sigue en esta mesa? Se responde aquí mismo, antes de aceptar. 'sitio' guarda por pedido en qué paso va este equipo.
function ubicar(p,d,er){var s=sitio[p.id]||(sitio[p.id]={}),c=p.account,sale=function(to){return c&&c.mesa!==to},fila=function(){var b=el('div','alB');[].forEach.call(arguments,function(x){if(!x)return;var k=el('button',x[1],x[0]);k.type='button';k.onclick=x[2];b.append(k)});return b},paso=function(x){return function(){for(var k in s)delete s[k];Object.assign(s,x);pintar()}};
 if(s.ok!==undefined&&s.ok===p.mesa){d.append(el('p','alQ','✔ '+p.where+' confirmada'));return true}
 if(s.ok!==undefined)delete s.ok;
 if(s.a){var ll=lugares.find(function(x){return x.key===s.a})||{key:s.a,name:p.where,state:'libre'};
  // Tiene la cuenta en otra parte: pasa completa, o solo se registra este pedido en la mesa elegida.
  if(sale(s.a)){var une=ll.state!=='libre',puede=!o.traslada||o.traslada();d.append(el('p','alQ','⚠ '+c.place+' tiene una cuenta abierta por '+plata(c.balance)+'. ¿Pasarla completa a '+ll.name+'?'));
   if(une)d.append(el('div','alW',ll.name+' ya tiene una cuenta de '+plata(ll.balance)+': quedarán unidas.'));if(!puede)d.append(el('div','alW','Tu usuario no puede trasladar cuentas: pídelo a un compañero con ese permiso.'));
   d.append(fila(puede&&['SÍ, PASAR TODA LA CUENTA','ok',function(){lugar(p,s.a,{sale:c.sale,from:c.mesa,merge:une},d,er)}],['No, solo este pedido','done',function(){s.a===p.mesa?paso({ok:p.mesa})():lugar(p,s.a,{},d,er)}],['Volver','',paso({})]));return false}
  s.a=''}
 if(s.elige){var tipos=[['mesa','Mesas'],['barra','Barras'],['otra','Otras']].filter(function(x){return lugares.some(function(l){return l.kind===x[0]})}),g=el('div','alG');
  d.append(el('p','alQ','¿Dónde está ahora el cliente?'),fila.apply(null,tipos.map(function(x){return [x[1],x[0]===s.elige?'on':'',paso({elige:x[0]})]}).concat([['Volver','',paso({})]])));
  lugares.forEach(function(l){if(l.kind!==s.elige||l.key===p.mesa)return;var k=el('button',l.state==='libre'?'':'oc',l.name);k.type='button';k.append(el('small','',l.state==='libre'?'Libre':plata(l.balance)));k.onclick=function(){if(sale(l.key))paso({a:l.key})();else lugar(p,l.key,{},d,er)};g.append(k)});d.append(g);return false}
 d.append(el('p','alQ','¿EL CLIENTE SIGUE EN ESTA MESA?'),fila(['CONFIRMAR MESA','ok',function(){paso(sale(p.mesa)?{a:p.mesa}:{ok:p.mesa})()}],['CAMBIAR MESA','done',paso({elige:/^barra /.test(p.mesa)?'barra':'mesa'})]));return false}
// Cambia la mesa del pedido, que sigue por aceptar. Si se repite por una falla de conexión, no cambia nada más.
async function lugar(p,a,mas,d,er){if(ocupado)return;ocupado=true;d.querySelectorAll('button').forEach(function(b){b.disabled=true});er.textContent='';
 try{await pedir(o.hacer,Object.assign({id:p.id,do:'place',to:a},mas));var l=lugares.find(function(x){return x.key===a});sitio[p.id]={ok:a};p.mesa=a;if(l)p.where=l.name;if(mas.sale)p.account=null;clave='';if(o.alCambiar)o.alCambiar(p,'place');pintar()}
 catch(e){if(e.estado===409&&/Otra persona/.test(e.message))quitar(p.id);else{er.textContent=e.estado?e.message:'Sin conexión. El pedido sigue aquí: intenta otra vez.';activar(d)}}
 finally{ocupado=false}}
function activar(d){d.querySelectorAll('button').forEach(function(b){b.disabled=!!b.dataset.falta})}
async function hacer(p,que,d,er,fuerza){if(ocupado)return;ocupado=true;d.querySelectorAll('button').forEach(function(b){b.disabled=true});er.textContent='';
 try{await pedir(o.hacer,{id:p.id,do:que,force:!!fuerza,mesa:p.delivery||!sitio[p.id]?undefined:sitio[p.id].ok});quitar(p.id);if(o.alCambiar)o.alCambiar(p,que)}
 catch(e){if(e.estado===409&&/Otra persona/.test(e.message))quitar(p.id);else if(!fuerza&&/existencias/.test(e.message)&&o.negativo&&o.negativo()&&confirm(e.message+' ¿Registrar de todas formas?')){ocupado=false;return hacer(p,que,d,er,true)}else{er.textContent=e.estado?e.message:'Sin conexión. El pedido sigue aquí: intenta otra vez.';activar(d)}}
 finally{ocupado=false}}
function quitar(id){delete sitio[id];lista=lista.filter(function(x){return x.id!==id});clave='';pintar()}
async function mirar(){if(!o||ocupado||tocando)return;if(!o.puede()){lista=[];fallas=0;clave='';return dejar()}
 try{var r=await pedir(o.ver);if(ocupado||tocando)return;fallas=0;var nuevos=r.items.filter(function(x){return !vistos[x.id]});nuevos.forEach(function(x){vistos[x.id]=1});lista=r.items;lugares=r.places||[];if(nuevos.length)cerrada=false;
  var k=JSON.stringify([lista,lista.some(function(x){var s=sitio[x.id];return s&&(s.elige||s.a)})?lugares:0,Math.floor(Date.now()/60000),listo(),suena()]);if(k!==clave){clave=k;pintar()}
  if(lista.length&&(nuevos.length||Date.now()-ultimo>7000))timbre()}
 catch(e){if(e.estado===401||e.estado===403||e.estado===404){lista=[];fallas=0;return dejar()}fallas++;if(fallas===3)pintar()}}
// Dentro del panel del administrador ya avisa la página de afuera.
function repetida(){try{return window.top!==window&&window.top.Alertas&&window.top.Alertas.activa()}catch(e){return false}}
window.Alertas={timbres:0,activa:function(){return !!o},mirar:mirar,iniciar:function(x){if(o||repetida())return;o=x;document.head.append(Object.assign(el('style'),{textContent:css}));mirar();reloj=setInterval(mirar,4000);document.addEventListener('visibilitychange',function(){if(!document.hidden)mirar()})}};
})();
