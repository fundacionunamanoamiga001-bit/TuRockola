/* Mover los botones del panel del bar y los de «Administrar mi bar» en el portal del propietario. Es independiente del panel: solo cambia la posición en que se ven (propiedad CSS "order"),
   sin quitar, cambiar ni volver a crear ningún botón. Si este archivo falla o no carga, el panel queda como siempre. */
(function(){
var portal=false,CACHE='botones:'+location.pathname,menu,admin,barra,abrir,orden=[],moviendo=false,antes=null,pedido=false;
function hacer(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x)e.textContent=x;return e}
function nombre(t){var s=t.querySelector('span');return s?s.textContent:''}
function botones(){return [].slice.call(menu.children).filter(function(t){return t.classList.contains('tile')})}
// Los guardados primero, en su orden; los que no estén en la lista conservan su orden original al final.
function vista(lista){var n=lista.length;return botones().map(function(t,i){var p=lista.indexOf(nombre(t));return [p<0?n+i:p,t]}).sort(function(a,b){return a[0]-b[0]}).map(function(x){return x[1]})}
function aplicar(lista){var suyo=lista.length>0;menu.classList.toggle('ordenado',suyo);if(!suyo)botones().forEach(function(t){t.style.order=''});else vista(lista).forEach(function(t,i){t.style.order=i+1})}
function recordar(){try{orden.length?localStorage.setItem(CACHE,JSON.stringify(orden)):localStorage.removeItem(CACHE)}catch(e){}}
// En el portal, la dirección del bar es la misma de sus botones.
function direccion(){var a=portal?menu.querySelector('a[href^="/bar/"]'):null,m=(portal?a?a.getAttribute('href'):'':location.pathname).match(/^\/bar\/[^\/]+/);return (m?m[0]:'')+'/api/panel/botones'}
async function llamar(d){var r;if(portal&&d)d.panel='portal';try{r=await fetch(direccion()+(portal&&!d?'?panel=portal':''),d?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)}:undefined)}catch(e){throw Error('Sin conexión. Revisa tu internet e intenta de nuevo.')}var j=await r.json().catch(function(){return {}});if(!r.ok)throw Error(j.error||'No se pudo guardar.');return j}
async function traer(){if(pedido)return;pedido=true;try{var j=await llamar();if(moviendo)return;orden=j.orden;recordar();aplicar(orden)}catch(e){pedido=false}}
function decir(t){barra.querySelector('p').textContent=t}
var AYUDA='Mantén presionado un botón y arrástralo a su lugar.';
function empezar(){moviendo=true;antes=orden.slice();orden=vista(orden).map(nombre);aplicar(orden);decir(AYUDA);barra.hidden=false;abrir.hidden=true;menu.classList.add('moviendo');if(window.Atras)Atras.poner(cancelar);if(portal)admin.scrollIntoView({block:'start'});else scrollTo(0,0)}
function terminar(){soltar();moviendo=false;barra.hidden=true;abrir.hidden=false;menu.classList.remove('moviendo');if(window.Atras)Atras.quitar(cancelar)}
function cancelar(){if(!moviendo)return;orden=antes;aplicar(orden);terminar()}
async function guardar(lista){var b=[].slice.call(barra.querySelectorAll('button'));b.forEach(function(x){x.disabled=true});decir('Guardando…');try{await llamar({orden:lista});orden=lista;recordar();aplicar(orden);terminar()}catch(e){decir(e.message)}finally{b.forEach(function(x){x.disabled=false})}}
// ---- Arrastrar ----
var toque=null,espera=0,copia=null,ultimo=null,giro=0;
function correr(t,destino){var a=nombre(t),i=orden.indexOf(a),j=orden.indexOf(nombre(destino));if(i<0||j<0||i===j)return;orden.splice(i,1);orden.splice(j,0,a);aplicar(orden)}
function tomar(){clearTimeout(espera);if(!toque||copia)return;var r=toque.t.getBoundingClientRect();copia=toque.t.cloneNode(true);copia.classList.add('copiaTile');copia.setAttribute('aria-hidden','true');copia.style.cssText+=';left:'+r.left+'px;top:'+r.top+'px;width:'+r.width+'px;height:'+r.height+'px';toque.dx=toque.x-r.left;toque.dy=toque.y-r.top;(portal?document.body:admin).append(copia);toque.t.classList.add('tomado');ultimo=null;if(navigator.vibrate)try{navigator.vibrate(15)}catch(e){}cancelAnimationFrame(giro);giro=requestAnimationFrame(paso)}
function sobre(){if(!copia)return;var d=null,m=1e9;botones().forEach(function(t){if(t.hidden)return;var r=t.getBoundingClientRect(),x=Math.max(r.left-toque.x,0,toque.x-r.right),y=Math.max(r.top-toque.y,0,toque.y-r.bottom),l=x*x+y*y;if(l<m){m=l;d=t}});if(!d||d===toque.t){ultimo=null;return}if(d===ultimo)return;ultimo=d;correr(toque.t,d)}
// Cerca del borde, la pantalla se desplaza sola.
function paso(){if(!copia)return;var y=toque.y,h=innerHeight,v=y<180?(y-180)/10:y>h-90?(y-h+90)/7:0;if(v){scrollBy(0,v);sobre()}giro=requestAnimationFrame(paso)}
function mover(x,y){toque.x=x;toque.y=y;copia.style.left=x-toque.dx+'px';copia.style.top=y-toque.dy+'px';sobre()}
function soltar(){clearTimeout(espera);cancelAnimationFrame(giro);if(copia)copia.remove();if(toque)toque.t.classList.remove('tomado');copia=toque=ultimo=null}
function escuchar(){
 menu.addEventListener('click',function(e){if(moviendo){e.preventDefault();e.stopImmediatePropagation()}},true);   // al organizar, un toque no abre nada
 menu.addEventListener('contextmenu',function(e){if(moviendo)e.preventDefault()});menu.addEventListener('dragstart',function(e){if(moviendo)e.preventDefault()});
 menu.addEventListener('pointerdown',function(e){if(!moviendo||toque||e.button)return;var t=e.target.closest('.tile');if(!t)return;toque={t:t,x:e.clientX,y:e.clientY,x0:e.clientX,y0:e.clientY,id:e.pointerId,raton:e.pointerType==='mouse'};if(!toque.raton)espera=setTimeout(tomar,220)});
 addEventListener('pointermove',function(e){if(!toque||e.pointerId!==toque.id)return;if(copia)return mover(e.clientX,e.clientY);if(Math.hypot(e.clientX-toque.x0,e.clientY-toque.y0)<8)return;if(toque.raton){tomar();mover(e.clientX,e.clientY)}else soltar()});   // si el dedo se mueve antes, es para bajar por la pantalla
 addEventListener('pointerup',function(e){if(toque&&e.pointerId===toque.id)soltar()});addEventListener('pointercancel',function(e){if(toque&&e.pointerId===toque.id)soltar()});
 menu.addEventListener('touchmove',function(e){if(copia)e.preventDefault()},{passive:false});
 menu.addEventListener('keydown',function(e){var d={ArrowLeft:-1,ArrowUp:-1,ArrowRight:1,ArrowDown:1}[e.key],t=moviendo&&d&&e.target.closest('.tile');if(!t)return;e.preventDefault();var v=vista(orden).filter(function(x){return !x.hidden}),o=v[v.indexOf(t)+d];if(o)correr(t,o);t.focus()});
}
// El portal vuelve a dibujar sus botones cada tanto: se les pone otra vez su lugar, también si uno se está arrastrando.
function redibujado(){if(orden.length)aplicar(orden);if(toque&&!menu.contains(toque.t)){var n=nombre(toque.t),t=botones().filter(function(x){return nombre(x)===n})[0];if(!t)soltar();else{toque.t=t;ultimo=null;if(copia)t.classList.add('tomado')}}revisar()}
function revisar(){var fuera=portal&&document.getElementById('panel').hidden;if(admin.hidden||fuera){if(moviendo)cancelar();var l=document.getElementById(portal?'gate':'login');if(l&&!l.hidden){pedido=false}return}if(portal){var hay=botones().length>1;if(!moviendo)abrir.hidden=!hay;if(!menu.querySelector('a[href^="/bar/"]'))return}traer()}
function iniciar(){
 menu=document.getElementById('adminMenu');admin=document.getElementById('admin');if(!menu&&document.getElementById('tiles')){portal=true;menu=document.getElementById('tiles');admin=document.getElementById('access')}if(!menu||!admin)return;menu.classList.add('ordenable');
 var s=hacer('style');s.textContent='.ordenable.ordenado{grid-auto-flow:row dense}.ordenable.moviendo .tile{user-select:none;-webkit-user-select:none;-webkit-touch-callout:none;cursor:grab;border-style:dashed;border-color:#7d8bd0}.ordenable.moviendo .tile *{pointer-events:none}.ordenable .tile.tomado{opacity:.3}.copiaTile{position:fixed!important;z-index:50;margin:0!important;pointer-events:none;transform:scale(1.04);box-shadow:0 18px 44px #000c!important;border-color:#a9bcff!important}#ordenarBarra{scroll-margin-top:8px;position:sticky;top:8px;z-index:20;margin:0 0 12px;padding:12px 14px;border-radius:16px;background:#1a2350;border:1px solid #46509a;box-shadow:0 10px 30px #0009}#ordenarBarra p{margin:0 0 10px;font-weight:600}#ordenarBarra div{display:flex;flex-wrap:wrap;gap:8px}#ordenarBarra button{flex:1 1 auto;min-height:48px;margin:0}#ordenarAbrir{width:100%;margin:4px 0 0}';document.head.append(s);
 barra=hacer('div');barra.id='ordenarBarra';barra.hidden=true;var p=hacer('p');p.setAttribute('role','status');var f=hacer('div');
 [['Guardar orden','',function(){guardar(orden.slice())}],['Cancelar','alt',cancelar],['Orden original','alt',function(){guardar([])}]].forEach(function(x){var b=hacer('button',x[1],x[0]);b.type='button';b.onclick=x[2];f.append(b)});
 barra.append(p,f);menu.before(barra);abrir=hacer('button','alt','Organizar botones');abrir.type='button';abrir.id='ordenarAbrir';abrir.onclick=empezar;menu.after(abrir);
 try{var g=JSON.parse(localStorage.getItem(CACHE)||'[]');if(Array.isArray(g)){orden=g;aplicar(orden)}}catch(e){}
 escuchar();new MutationObserver(redibujado).observe(menu,{childList:true});
 [admin,portal?document.getElementById('panel'):null].forEach(function(x){if(x)new MutationObserver(revisar).observe(x,{attributes:true,attributeFilter:['hidden']})});revisar();
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',iniciar);else iniciar();
})();
