/* Logos de los bares: al tocar uno se abre en grande, siempre completo y con sus proporciones, y se puede ampliar a pantalla completa.
   Usa el mismo archivo que cargó cada bar; si no ha cargado ninguno, lo dice. */
(function(){
var caja=null,previo=null,pantalla=false;
var LOGO='img[src*="/logo.jpg"],img.pfLogo';
var css='.lgF{position:fixed;inset:0;z-index:10000;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;padding:18px;background:#04060fd9;-webkit-backdrop-filter:blur(7px);backdrop-filter:blur(7px);opacity:0;transition:opacity .22s ease;font-family:Montserrat,system-ui,sans-serif;color:#fff}'
+'.lgF.lgV{opacity:1}.lgF h2{margin:0;font-size:19px;line-height:1.25;text-align:center;overflow-wrap:anywhere;max-width:92vw}.lgM{display:grid;place-items:center;width:min(88vw,600px);height:min(62vh,600px);padding:14px;border:1px solid #33406f;border-radius:24px;background:#0c1226;box-shadow:0 24px 80px #000b;transform:scale(.9);transition:transform .26s cubic-bezier(.2,.8,.3,1);min-height:0}.lgV .lgM{transform:none}'
+'.lgF .lgM img{display:block;width:100%;height:100%;min-width:0;min-height:0;object-fit:contain;border-radius:0;box-shadow:none;cursor:zoom-in;animation:none}.lgN{display:grid;place-items:center;width:100%;height:100%;padding:20px;border:2px dashed #46548f;border-radius:16px;text-align:center;font-size:17px;line-height:1.45;color:#c3cdea}'
+'.lgB{display:flex;flex-wrap:wrap;justify-content:center;gap:10px}.lgF button{min-height:48px;padding:10px 20px;border:1px solid #46548f;border-radius:14px;background:#1d2750;color:#fff;font:700 15px Montserrat,system-ui,sans-serif;cursor:pointer}.lgF .lgA{border:0;background:linear-gradient(135deg,#6d4aff,#2f62ea)}.lgF button:focus-visible{outline:3px solid #f6c768;outline-offset:2px}'
+'.lgF.lgP{padding:0;background:#04060f;gap:0}.lgP h2,.lgP .lgA{display:none}.lgP .lgM{width:100vw;height:100vh;height:100dvh;max-height:none;padding:0;border:0;border-radius:0;background:none;box-shadow:none}.lgP .lgM img{cursor:zoom-out}.lgP .lgB{position:absolute;right:max(12px,env(safe-area-inset-right));top:max(12px,env(safe-area-inset-top))}'
+'img.lgT{cursor:pointer}img.lgT:focus-visible{outline:3px solid #f6c768;outline-offset:3px}@media(prefers-reduced-motion:reduce){.lgF,.lgM{transition:none!important}}@media print{.lgF{display:none}}';
function el(t,c,x){var n=document.createElement(t);if(c)n.className=c;if(x)n.textContent=x;return n}
function boton(t,c,f){var b=el('button',c,t);b.type='button';b.onclick=f;return b}
function esLogo(n){return n&&n.matches&&n.matches(LOGO)&&n.id!=='hub'&&!n.closest('.lgF')&&!n.closest('a[href]')&&!n.closest('button,label')}
// Se puede llegar con el teclado o un lector de pantalla, no solo con el dedo.
function preparar(n){if(!esLogo(n)||n.classList.contains('lgT'))return;n.classList.add('lgT');n.tabIndex=0;n.setAttribute('role','button');n.setAttribute('aria-label','Ver el logo en grande')}
function todos(){document.querySelectorAll(LOGO).forEach(preparar)}
function completa(si){pantalla=si;if(!caja)return;caja.classList.toggle('lgP',si);caja.cerrar.textContent=si?'✕ Salir de pantalla completa':'Cerrar';caja.cerrar.focus({preventScroll:true})}
function ampliar(){if(!caja||pantalla)return;completa(true);
 // En los iPhone el navegador no presta la pantalla completa: ahí el logo llena toda la ventana.
 var f=caja.requestFullscreen||caja.webkitRequestFullscreen;if(f)try{var p=f.call(caja);if(p&&p.catch)p.catch(function(){})}catch(e){}}
function enCompleta(){return document.fullscreenElement||document.webkitFullscreenElement}
function reducir(){if(enCompleta()){var f=document.exitFullscreen||document.webkitExitFullscreen;try{var p=f.call(document);if(p&&p.catch)p.catch(function(){})}catch(e){}}if(pantalla)completa(false)}
function cambio(){if(!enCompleta()&&pantalla)completa(false)}
function atras(){if(pantalla)reducir();else cerrar()}
function cerrar(){if(!caja)return;reducir();var c=caja;caja=null;c.classList.remove('lgV');document.documentElement.style.overflow=c.antes;setTimeout(function(){c.remove()},230);if(window.Atras&&Atras.quitar)Atras.quitar(atras);if(previo&&previo.isConnected)previo.focus({preventScroll:true});previo=null}
function vacio(c,nombre){c.marco.replaceChildren(el('div','lgN',(nombre||'Este bar')+' todavía no ha cargado su logo.'));c.mas.hidden=true}
async function abrir(img){if(caja)return;var src=img.currentSrc||img.src,ruta=src.split('?')[0],c=el('div','lgF'),foto=el('img');
 previo=img;caja=c;c.antes=document.documentElement.style.overflow;c.setAttribute('role','dialog');c.setAttribute('aria-modal','true');c.setAttribute('aria-label','Logo del bar');
 c.titulo=el('h2');c.marco=el('div','lgM');c.mas=boton('Ver en pantalla completa','lgA',ampliar);c.cerrar=boton('Cerrar','',atras);var b=el('div','lgB');b.append(c.mas,c.cerrar);c.append(c.titulo,c.marco,b);
 c.mas.hidden=true;foto.alt='';foto.onclick=function(){pantalla?reducir():ampliar()};c.onclick=function(e){if(e.target===c)atras()};
 document.body.append(c);document.documentElement.style.overflow='hidden';c.cerrar.focus({preventScroll:true});requestAnimationFrame(function(){requestAnimationFrame(function(){c.classList.add('lgV')})});
 if(window.Atras&&Atras.poner)Atras.poner(atras);
 var info={};if(/\/logo\.jpg$/.test(ruta))try{var r=await fetch(ruta.replace(/logo\.jpg$/,'api/logo'));if(r.ok)info=await r.json()}catch(e){}
 if(caja!==c)return;c.titulo.textContent=info.name||'';
 if(info.has===false)return vacio(c,info.name);
 foto.onerror=function(){c.marco.replaceChildren(el('div','lgN','No se pudo abrir el logo. Revisa tu conexión e intenta otra vez.'));c.mas.hidden=true};
 foto.onload=function(){c.mas.hidden=false};foto.alt='Logo de '+(info.name||'este bar');foto.src=src;c.marco.replaceChildren(foto)}
addEventListener('click',function(e){if(!esLogo(e.target))return;e.preventDefault();abrir(e.target)});
// Con el logo abierto, el teclado es solo de esta ventana: no escribe en la pantalla que quedó detrás.
addEventListener('keydown',function(e){
 if(!caja){if((e.key==='Enter'||e.key===' ')&&esLogo(e.target)){e.preventDefault();e.stopImmediatePropagation();abrir(e.target)}return}
 e.stopImmediatePropagation();
 if(e.key==='Escape'){e.preventDefault();atras()}
 else if(e.key==='Tab'){e.preventDefault();var b=[caja.mas,caja.cerrar].filter(function(x){return x.offsetParent});var i=b.indexOf(document.activeElement);b[(i+1)%b.length].focus()}
},true);
document.addEventListener('fullscreenchange',cambio);document.addEventListener('webkitfullscreenchange',cambio);
document.addEventListener('load',function(e){if(e.target&&e.target.tagName==='IMG')preparar(e.target)},true);
var s=el('style');s.textContent=css;document.head.append(s);if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',todos);else todos();

// ---- Subir un logo sin perder calidad ----
// Si el archivo cabe, se guarda tal cual. Si pesa demasiado, se reduce lo mínimo, sin recortar y sin quitarle la transparencia.
var TOPE=300000;
function leer(f){return new Promise(function(ok,no){var r=new FileReader();r.onload=function(){ok(r.result)};r.onerror=function(){no(Error('No se pudo leer la imagen.'))};r.readAsDataURL(f)})}
async function subir(f){var u=URL.createObjectURL(f),i=new Image();
 try{await new Promise(function(ok,no){i.onload=ok;i.onerror=function(){no(Error('No se pudo leer la imagen.'))};i.src=u});
  var w=i.naturalWidth,h=i.naturalHeight,png=f.type==='image/png',lados=[1600,1200,1000,800,640,512,400,320];
  if((png||f.type==='image/jpeg')&&f.size<=TOPE&&Math.max(w,h)<=2400)return await leer(f);
  for(var n=0;n<lados.length;n++){var k=Math.min(1,lados[n]/Math.max(w,h)),c=document.createElement('canvas');c.width=Math.max(1,Math.round(w*k));c.height=Math.max(1,Math.round(h*k));var x=c.getContext('2d');x.imageSmoothingQuality='high';x.drawImage(i,0,0,c.width,c.height);
   // PNG, WebP y otros formatos pueden traer transparencia; las fotos JPG no.
   var clara=false;if(f.type!=='image/jpeg'){var d=x.getImageData(0,0,c.width,c.height).data;for(var p=3;p<d.length;p+=4)if(d[p]<250){clara=true;break}}
   var pasos=clara?[['image/png']]:[['image/png'],['image/jpeg',.92],['image/jpeg',.84]];if(f.type==='image/jpeg')pasos.shift();
   for(var q=0;q<pasos.length;q++){var v=c.toDataURL(pasos[q][0],pasos[q][1]);if((v.length-v.indexOf(',')-1)*3/4<=TOPE)return v}}
  throw Error('Ese logo pesa demasiado. Prueba con una imagen más liviana.')}
 finally{URL.revokeObjectURL(u)}}
window.Logos={subir:subir,cerrar:cerrar};
})();
