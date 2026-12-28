/* Contador de la prueba gratuita de 24 horas. Solo se usa en bares que se registraron solos y siguen en prueba.
   El tiempo que queda lo dice el servidor; aquí solo se descuenta, sin mirar el reloj del equipo. */
(function(){
var fin=0,cero=null,avisado='',LIMITES=[[1800,'30 minutos'],[7200,'2 horas'],[21600,'6 horas']];
var css='.prB{display:flex;align-items:center;justify-content:center;flex-wrap:wrap;gap:4px 14px;padding:9px 16px;background:#1a2350;color:#fff;font:600 15px/1.35 Montserrat,system-ui,sans-serif;text-align:center}.prB b{font-variant-numeric:tabular-nums;font-size:17px}.prB a{color:#ffd166;font-weight:700}.prB.pronto{background:#ffd166;color:#1b1300}.prB.pronto a{color:#1b1300}'
+'.prC{padding:18px;border-radius:20px;border:1px solid #46509a;background:radial-gradient(120% 90% at 100% 0,#3a2a8a80 0,#3a2a8a00 60%),#141b3c;margin:14px 0}.prC h2{margin:0 0 4px}.prC p{margin:0}.prC .prT{margin:12px 0 2px;font-size:clamp(38px,12vw,56px);font-weight:800;line-height:1.05;letter-spacing:-.02em;font-variant-numeric:tabular-nums}.prC.pronto{border-color:#ffd166}.prC .prA{margin-top:12px;font-weight:700;color:#ffd166}.prC .prA:empty{display:none}.prW{display:flex;align-items:center;gap:14px;margin-bottom:14px}.prW img{width:72px;height:72px;object-fit:contain;border-radius:16px;background:#0b1026;flex:none}.prC button,.prC a.btn{margin-top:14px}';
function el(t,c,x){var n=document.createElement(t);if(c)n.className=c;if(x)n.textContent=x;return n}
function estilo(){if(!document.getElementById('prCss')){var s=el('style');s.id='prCss';s.textContent=css;document.head.append(s)}}
function quedan(){return Math.max(0,fin-performance.now()/1000)}
function poner(left){fin=performance.now()/1000+left}
function reloj(s){s=Math.ceil(s);var d=function(n){return String(n).padStart(2,'0')};return d(Math.floor(s/3600))+':'+d(Math.floor(s/60)%60)+':'+d(s%60)}
function limite(s){for(var i=0;i<LIMITES.length;i++)if(s<=LIMITES[i][0])return LIMITES[i];return null}
// Al volver de estar guardado el celular, el contador interno pudo quedarse quieto: el servidor lo corrige.
var pintar=null;setInterval(function(){if(!pintar)return;var s=quedan();pintar(s);if(s<=0&&cero){var f=cero;cero=null;setTimeout(f,1200)}},500);
var NOTA=function(l){return 'A tu prueba le quedan menos de '+l[1]+'. Contrata un plan para no parar; tus datos no se borran.'};

// ---- Panel del bar y POS: una franja arriba ----
if(window.PRUEBA&&/\/(admin|pos)\/?$/.test(location.pathname)&&window.top===window){
 estilo();var b=el('div','prB'),t=el('b'),n=el('span','','Prueba gratuita:'),x=el('span');b.setAttribute('role','status');b.setAttribute('aria-live','off');b.append(n,t,x);if(/admin\/?$/.test(location.pathname)){var a=el('a','','Contratar un plan');a.href='/propietarios';b.append(a)}
 document.body.prepend(b);poner(PRUEBA.left);cero=function(){location.reload()};
 pintar=function(s){t.textContent=reloj(s);var l=limite(s),k=l?l[1]:'';b.classList.toggle('pronto',!!l);if(k!==avisado){avisado=k;x.textContent=l?'Quedan menos de '+l[1]+'.':'';b.setAttribute('aria-live',l?'polite':'off')}};pintar(quedan());
 addEventListener('pageshow',function(e){if(e.persisted)location.reload()});var ido=0;document.addEventListener('visibilitychange',function(){if(document.hidden)ido=Date.now();else if(ido&&Date.now()-ido>3e5)fetch('/api/owner/state').then(function(r){return r.ok?r.json():null}).then(function(d){if(d&&d.trial)poner(d.trial.left)}).catch(function(){})})
}

// ---- Portal del propietario: tarjeta con bienvenida, tiempo y cierre ----
var c=null,partes=null,estado='',nueva=location.hash==='#bienvenida';if(nueva)history.replaceState(null,'',location.pathname);
function contratar(d){var p=document.getElementById('payNow');
 if(p&&!p.hidden){p.click();return}
 var b=document.getElementById(d.pay_ready&&d.plans.length?'plan':'billBox');if(b.hidden)b=document.getElementById('plan');b.scrollIntoView({behavior:'smooth'})}
function portal(d){var t=d.trial,p=document.getElementById('payNow');
 if(!t){if(c){c.remove();c=null;pintar=null;cero=null;p.textContent='PAGAR MI MENSUALIDAD'}return}
 estilo();p.textContent='CONTRATAR MI PLAN';document.getElementById('due').hidden=document.getElementById('paused').hidden=true;
 if(!c||estado!==t.state){estado=t.state;avisado='';var viejo=c;c=el('section','prC');c.id='prueba';partes={t:el('p','prT'),a:el('p','prA')};partes.a.setAttribute('role','status');
  if(t.state==='activa'){
   if(nueva){var w=el('div','prW'),im=el('img'),tx=el('div');im.alt='Logo de '+d.bar.name;im.src='/bar/'+d.bar.slug+'/logo.jpg';tx.append(el('h2','','¡Te damos la bienvenida, '+d.owner.name.split(' ')[0]+'!'),el('p','muted',d.bar.name+' ya tiene su espacio en NEBULA CLUB. Empieza por cargar tus productos en el Sistema POS.'));w.append(im,tx);c.append(w)}
   c.append(el('h2','','Tu prueba gratuita'),partes.t,el('p','muted','Termina el '+new Date(t.ends*1000).toLocaleString('es-CO',{timeZone:'America/Bogota',weekday:'long',day:'numeric',month:'long',hour:'numeric',minute:'2-digit'})+' Tienes todos los módulos para probar.'),partes.a)}
  else{c.classList.add('pronto');c.append(el('h2','','Prueba finalizada'),el('p','','Tu prueba gratuita de 24 horas terminó. Contrata un plan y sigues donde ibas, sin registrarte otra vez.'),el('p','muted','Tu logo, productos, inventario y configuración están guardados.'));
   var b=el('button','','VER CÓMO CONTRATAR');b.type='button';b.onclick=function(){contratar(d)};c.append(b);
   if(d.support&&d.support.whatsapp){var a=el('a','btn alt','Escribir por WhatsApp');a.href='https://wa.me/'+d.support.whatsapp+'?text='+encodeURIComponent('Hola, terminó la prueba gratuita de '+d.bar.name+' y quiero contratar un plan de NEBULA CLUB.');a.target='_blank';a.rel='noopener';a.style.marginLeft='8px';c.append(a)}}
  if(viejo)viejo.replaceWith(c);else document.getElementById('profileActs').after(c)}
 if(t.state!=='activa'){pintar=null;return}
 poner(t.left);cero=function(){load().catch(function(){})};
 pintar=function(s){partes.t.textContent=reloj(s);var l=limite(s),k=l?l[1]:'';c.classList.toggle('pronto',!!l);if(k!==avisado){avisado=k;partes.a.textContent=l?NOTA(l):''}};pintar(quedan())}
window.Prueba={portal:portal};
})();
