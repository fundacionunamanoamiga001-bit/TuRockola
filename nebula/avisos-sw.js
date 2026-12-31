/* Avisos de domicilios con la pantalla apagada. Este archivo solo atiende notificaciones: no guarda páginas ni cambia cómo carga NEBULA.
   El aviso llega vacío y aquí se le pregunta al servidor qué mostrar. */
self.addEventListener('install',function(){self.skipWaiting()});
self.addEventListener('activate',function(e){e.waitUntil(self.clients.claim())});
var DIBUJO={icon:'/nebula/icono-192.png',badge:'/nebula/icono-aviso.png'},PATRON=[400,150,400,150,400,300,700];
async function mostrar(){
 var casa=new URL(self.registration.scope).pathname,r=null;
 try{var s=await self.registration.pushManager.getSubscription(),q=await fetch('/api/avisos',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({endpoint:s&&s.endpoint})});if(q.ok)r=await q.json();else if(q.status===404)r={items:[]}}catch(e){}
 // Sin conexión para preguntar: se avisa igual.
 if(!r)r={items:[{tag:'nebula',title:'NEBULA CLUB – NUEVA SOLICITUD DE DOMICILIO',body:'Abre NEBULA para verla.',quiet:false,vibrate:true}]};
 if(!r.items.length){if((await self.registration.getNotifications()).length)return;r.items=[{tag:'nebula',title:'NEBULA CLUB',body:'No hay domicilios nuevos.',quiet:true}]}
 var abiertas=await self.clients.matchAll({type:'window',includeUncontrolled:true});abiertas.forEach(function(c){c.postMessage('domicilios')});
 return Promise.all(r.items.map(function(x){var callado=!!x.quiet,o={body:x.body,tag:x.tag,renotify:!callado,requireInteraction:!x.quiet,silent:callado,icon:DIBUJO.icon,badge:DIBUJO.badge,lang:'es',data:{url:r.url||casa}};if(!callado&&x.vibrate)o.vibrate=PATRON;return self.registration.showNotification(x.title,o)}))}
self.addEventListener('push',function(e){e.waitUntil(mostrar())});
self.addEventListener('notificationclick',function(e){e.notification.close();var url=new URL((e.notification.data||{}).url||self.registration.scope,self.location.origin);if(url.origin!==self.location.origin)return;
 e.waitUntil(self.clients.matchAll({type:'window',includeUncontrolled:true}).then(function(v){var c=v.find(function(c){return new URL(c.url).pathname===url.pathname});if(c){c.postMessage('domicilios');return c.focus()}return self.clients.openWindow(url.href)}))});
