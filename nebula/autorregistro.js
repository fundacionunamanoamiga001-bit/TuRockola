/* Sección AUTORREGISTRO del Control Central: bares que se registraron solos. Usa las funciones de super.html ($, el, btn, api, run, msg, when). */
(function(){
var caja=document.getElementById('autoBox'),D=null,desde=0,filtro='';
var css='.arR{display:flex;gap:14px;align-items:flex-start}.arL{width:64px;height:64px;flex:none;border-radius:14px;object-fit:contain;background:#0b1026;display:grid;place-items:center;font-size:26px;font-weight:800;color:#ffd166}.arR>div:last-child{flex:1;min-width:0}.arF{display:grid;grid-template-columns:auto 1fr;gap:3px 12px;margin:8px 0 0;font-size:15px}.arF dt{color:#b4bfdf}.arF dd{margin:0;overflow-wrap:anywhere}@media(max-width:560px){.arF{display:block}.arF dt{font-size:13px;margin-top:6px}.arL{width:52px;height:52px}}.arQ{font-variant-numeric:tabular-nums;font-weight:700}';
var s=el('style');s.textContent=css;document.head.append(s);
var CL={activa:' soft',finalizada:' off',contratada:'',suspendida:' off',archivada:' off'},VER=[['','Todos'],['activa','En prueba'],['finalizada','Prueba finalizada'],['contratada','Contrataron']];
function falta(x){var n=Math.max(0,Math.round(x.left-(performance.now()-desde)/1000)),h=Math.floor(n/3600);return h+' h '+String(Math.floor(n/60)%60).padStart(2,'0')+' min'}
function hecho(t){return async function(){await load();await traer();msg(t)}}
function dar(x,dias,t){return btn(t,async function(){if(!confirm('¿Ampliar la prueba de '+x.name+'? '+t+'.'))return;await api('sub_extend',{bar:x.bar,days:dias});await hecho('✅ Prueba ampliada.')()},'alt small')}
function fila(x){var r=el('div','row'),f=el('div','arR'),c=el('div'),g;
 if(x.logo){g=el('img','arL');g.alt='Logo de '+x.name;g.loading='lazy';g.src='/api/super/autorregistro_logo?bar='+x.bar}else g=el('div','arL',x.name.charAt(0));
 var dl=el('dl','arF'),d=function(k,v,cl){if(v)dl.append(el('dt','',k),el('dd',cl||'',v))};
 d('Propietario',x.owner);d('Correo',x.email);d('Teléfono',x.phone);d('Ciudad',x.city+(x.type?' · '+x.type:''));d('Registro',when(x.registered));d('Inicio de la prueba',when(x.starts));d('Vencimiento',when(x.ends));
 if(x.state==='activa'){var q=el('dd','arQ',falta(x));q.dataset.bar=x.bar;dl.append(el('dt','','Tiempo restante'),q)}
 if(x.contracted)d('Plan contratado',x.plan+(x.until?' · hasta el '+day(x.until):''));
 c.append(el('b','',x.name+' '),el('span','badge'+CL[x.state],x.state_name),dl);f.append(g,c);
 var a=el('div','acts');a.append(btn('Consultar',function(){return openBar(x.bar)},'small'));
 if(x.state!=='archivada'){a.append(x.active?btn('Suspender',async function(){if(!confirm('¿Suspender '+x.name+'? Nadie podrá usarlo hasta que lo actives. No se borra nada.'))return;await api('status',{bar:x.bar,active:false});await hecho(x.name+' quedó suspendido.')()},'alt small'):btn('Activar',async function(){if(!confirm('¿Activar '+x.name+'?'+(x.state==='finalizada'?' Tendrá 7 días de plazo para contratar.':'')))return;await api('status',{bar:x.bar,active:true});await hecho('✅ '+x.name+' quedó activo.')()},'small'));
  if(!x.contracted)a.append(dar(x,1,'Ampliar 24 horas'),dar(x,3,'Ampliar 3 días'))}
 r.append(f,a);return r}
function pintar(){var L=D.items.filter(function(x){return !filtro||(filtro==='contratada'?x.contracted:x.state===filtro)}),n=function(k){return D.items.filter(function(x){return k==='contratada'?x.contracted:x.state===k}).length};
 var st=el('div','stats');st.append(stat('Registrados',D.items.length),stat('En prueba',n('activa')),stat('Prueba finalizada',n('finalizada')),stat('Contrataron',n('contratada')));
 var fs=el('div','acts');VER.forEach(function(v){var b=btn(v[1],function(){filtro=v[0];pintar()},(v[0]===filtro?'':'alt ')+'small');b.setAttribute('aria-pressed',v[0]===filtro);fs.append(b)});
 var li=el('div');li.append.apply(li,L.length?L.map(fila):[el('p','muted',D.items.length?'Ningún establecimiento en este estado.':'Todavía nadie se ha registrado desde la página comercial.')]);caja.replaceChildren(st,fs,li)}
async function traer(){D=await api('autorregistros');desde=performance.now();pintar()}
setInterval(function(){if(!D||!caja.offsetParent)return;caja.querySelectorAll('.arQ').forEach(function(q){var x=D.items.find(function(i){return String(i.bar)===q.dataset.bar});if(x)q.textContent=falta(x)})},15000);
window.Autorregistro={abrir:traer};
})();
