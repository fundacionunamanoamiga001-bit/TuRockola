"""Página comercial de NEBULA CLUB, política de datos y solicitudes de contacto. Pública: no toca datos de ningún bar."""
import html, json, os, re, threading, time
from pathlib import Path
import billing, multibar
from multibar import Stop
ROOT=Path(__file__).resolve().parent
# Dominios donde la portada «/» es la página comercial. En los demás, «/» sigue siendo la de los clientes del primer bar.
HOST=os.environ.get('COMMERCIAL_HOST','').strip().lower()
HOSTS={h.strip() for h in HOST.split(',') if h.strip()}
TYPES={'.css':'text/css; charset=utf-8','.js':'text/javascript; charset=utf-8','.svg':'image/svg+xml','.webp':'image/webp','.woff':'font/woff','.png':'image/png'}
KINDS={'demo':'Solicita demostración','contratar':'Quiere contratar'}; LEAD={'nueva':'Nueva','contactada':'Contactada','cliente':'Ya es cliente','descartada':'Descartada'}
_lock=threading.Lock(); _hits={}
def setup():
 with multibar.platform() as c:
  c.execute('CREATE TABLE IF NOT EXISTS leads(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT NOT NULL,name TEXT NOT NULL,bar TEXT NOT NULL,city TEXT NOT NULL,phone TEXT NOT NULL,email TEXT NOT NULL,plan TEXT NOT NULL,message TEXT NOT NULL,consent INTEGER NOT NULL,status TEXT NOT NULL,created INTEGER NOT NULL)')
def owns(p,host):
 return p in ('/nebula-club','/nebula-club/','/privacidad','/manual','/api/sitio/solicitud','/api/sitio/registro','/terminos') or p.startswith('/nebula/') or (p=='/' and host.split(':')[0].lower() in HOSTS)
def open_form(conf):
 # La ley pide identificar a quien recibe los datos: sin esa información el formulario no se muestra ni recibe.
 return bool(conf['legal_name'] and conf['email'])
def get(p):
 text='text/html; charset=utf-8'
 if p.startswith('/nebula/'):
  name=p[8:]; f=ROOT/'nebula'/name
  if not re.fullmatch(r'[a-z0-9-]+\.[a-z]+',name) or f.suffix not in TYPES or not f.is_file(): return 404,{'error':'No encontrado'},'application/json; charset=utf-8','no-store'
  return 200,f.read_bytes(),TYPES[f.suffix],'public, max-age=86400'
 if p=='/manual': return 200,manual('MANUAL-PROPIETARIOS','/propietarios'),text,'no-store'
 conf=billing.settings()
 if p=='/terminos':
  import autorregistro
  return 200,(HEAD%'Términos y condiciones'+autorregistro.TERMS+'</main></body></html>').encode(),text,'no-store'
 if p=='/privacidad': return 200,privacy(conf).encode(),text,'no-store'
 data={'plans':billing.offered(),'prices':conf['public_prices']=='1','whatsapp':conf['whatsapp'],'email':conf['email'],'form':open_form(conf)}
 page=(ROOT/'comercial.html').read_text(encoding='utf-8').replace('/*DATOS*/null',json.dumps(data,ensure_ascii=False).replace('<','\\u003c'),1)
 return 200,page.encode(),text,'no-store'
def manual(name,back):
 """Muestra un manual de docs/ (títulos, listas, negritas y código)."""
 out=[]; mode=''
 def close():
  nonlocal mode
  if mode: out.append('</%s>'%mode); mode=''
 for line in (ROOT/'docs'/(name+'.md')).read_text(encoding='utf-8').splitlines():
  t=re.sub(r'`(.+?)`',r'<code>\1</code>',re.sub(r'\*\*(.+?)\*\*',r'<strong>\1</strong>',html.escape(line.strip(),quote=False))); m=re.match(r'(#+|-|\d+\.)\s+(.*)',t)
  want={'-':'ul'}.get(m[1],'' if m[1][0]=='#' else 'ol') if m else ''
  if want!=mode: close()
  if want and not mode: out.append('<%s>'%want); mode=want
  if want: out.append('<li>%s</li>'%m[2])
  elif m: out.append('<h%d>%s</h%d>'%(len(m[1]),m[2],len(m[1])))
  elif t: out.append('<p>%s</p>'%t)
 close()
 return (HEAD%'Manual'+'<p><a href="%s">Volver</a></p>'%back+''.join(out)+'</main></body></html>').encode()
HEAD='''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>%s · NEBULA CLUB</title><link rel="icon" href="/nebula/favicon.svg?v=2" type="image/svg+xml"><style>
@font-face{font-family:Montserrat;src:url(/nebula/montserrat.woff) format("woff");font-weight:100 900;font-display:swap}
body{margin:0;background:#f4edff;color:#22104f;font:17px/1.6 Montserrat,system-ui,sans-serif}main{max-width:44rem;margin:auto;padding:28px 20px 72px}img{height:44px;max-width:100%%}h1{font-size:32px;line-height:1.15;margin:28px 0 8px}h2{font-size:20px;margin:32px 0 6px}a{color:#5b21d6}li{margin:6px 0}code{overflow-wrap:anywhere;font-size:15px;background:#e2d3fb;border-radius:5px;padding:1px 5px}</style></head><body><main>
<a href="/nebula-club"><img src="/nebula/logo-oscuro.svg?v=2" alt="NEBULA CLUB"></a>'''
def post(p,d,ip):
 if p!='/api/sitio/solicitud': raise Stop('No encontrado.',404)
 if d.get('web'): return {'ok':True}   # campo trampa: solo lo llenan los robots
 if not open_form(billing.settings()): raise Stop('El formulario todavía no está activo.',503)
 if d.get('consent') is not True: raise Stop('Para contactarte necesitamos tu autorización de datos.')
 name=multibar.clean(d.get('name'),60); bar=multibar.clean(d.get('bar'),60); phone=re.sub(r'\D','',str(d.get('phone','')))[:15]; email=str(d.get('email','')).strip().lower()[:80]
 if len(name)<3 or len(bar)<2: raise Stop('Escribe tu nombre y el de tu establecimiento.')
 if not 10<=len(phone)<=15: raise Stop('Escribe un celular válido, por ejemplo 300 123 4567.')
 if email and not re.fullmatch(r'[^@\s<>"\']+@[^@\s<>"\']+\.[^@\s<>"\']+',email): raise Stop('El correo no es válido.')
 now=time.time()
 with _lock:
  if len(_hits)>5000: _hits.clear()
  found=[t for t in _hits.get(ip,[]) if now-t<3600]
  if len(found)>=5: raise Stop('Ya recibimos varias solicitudes tuyas. Te contactaremos pronto.',429)
  _hits[ip]=found+[now]
 with multibar.platform() as c:
  c.execute('INSERT INTO leads(kind,name,bar,city,phone,email,plan,message,consent,status,created) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(d.get('kind') if d.get('kind') in KINDS else 'demo',name,bar,multibar.clean(d.get('city'),40),phone,email,multibar.clean(d.get('plan'),30),multibar.clean(d.get('message'),400),int(now),'nueva',int(now)))
 return {'ok':True}
def leads():
 with multibar.platform() as c: out=[dict(r) for r in c.execute('SELECT * FROM leads ORDER BY id DESC LIMIT 200')]
 for x in out: x['kind_name']=KINDS[x['kind']]; x['status_name']=LEAD[x['status']]
 return out
def lead_status(d):
 with multibar.platform() as c:
  if d.get('delete') is True: n=c.execute('DELETE FROM leads WHERE id=?',(d.get('lead') if type(d.get('lead')) is int else 0,)).rowcount
  elif d.get('status') in LEAD: n=c.execute('UPDATE leads SET status=? WHERE id=?',(d['status'],d.get('lead') if type(d.get('lead')) is int else 0)).rowcount
  else: raise Stop('Estado no válido.')
  if not n: raise Stop('Solicitud no encontrada.',404)
 return {'ok':True}
def privacy(conf):
 e=lambda k:html.escape(conf[k]); ok=open_form(conf)
 who=('<p><strong>%s</strong>%s%s. Correo para ejercer tus derechos: <a href="mailto:%s">%s</a>%s.</p>'%(e('legal_name'),', identificación '+e('legal_id') if conf['legal_id'] else '',', '+e('legal_address') if conf['legal_address'] else '',e('email'),e('email'),'. WhatsApp: +'+e('whatsapp') if conf['whatsapp'] else '')) if ok else '<p><strong>Los datos del responsable se están completando.</strong> Mientras tanto, el formulario de contacto de esta página permanece cerrado.</p>'
 return HEAD%'Tratamiento de datos personales'+'''<h1>Política de tratamiento de datos personales</h1><p>Aplica la Ley 1581 de 2012 y el Decreto 1377 de 2013, compilado en el Decreto 1074 de 2015.</p>
<h2>Quién responde por tus datos</h2>'''+who+'''
<p>Si eres cliente de un bar que usa NEBULA CLUB, el responsable de tus datos es ese bar, que decide para qué los usa. NEBULA CLUB los trata por encargo suyo. Puedes escribirle al bar o a nosotros.</p>
<h2>Qué datos usamos y para qué</h2><ul>
<li><strong>Interesados en contratar:</strong> nombre, establecimiento, ciudad, celular, correo y mensaje. Los usamos para responder tu solicitud y presentarte el servicio.</li>
<li><strong>Propietarios y personal:</strong> nombre, usuario, correo, teléfono y foto de perfil si los agregas, celular de la cuenta Nequi si pagas por ese medio y registro de actividad. Los usamos para dar acceso, proteger las cuentas y cobrar la suscripción.</li>
<li><strong>Clientes de los bares:</strong> celular, nombre, correo y foto si los agregas, mesa, canciones, créditos, juegos y pedidos. Los usamos para atender tu mesa dentro de ese bar.</li>
<li><strong>Solos y Solas:</strong> es voluntario y solo para mayores de 18 años. Los demás ven tu apodo; el administrador del bar puede leer y moderar los mensajes, que se borran a las 24 horas.</li>
<li><strong>Registro de empleados por enlace:</strong> nombres, documento, teléfono, correo si lo das y usuario. Solo los ve NEBULA CLUB para aprobar o rechazar la cuenta. Las solicitudes no aprobadas se borran al año.</li>
<li><strong>Alertas de los mensajeros:</strong> si las activan, guardamos la dirección de notificaciones de su celular. El aviso pasa vacío por Google, Apple o Mozilla: no lleva datos de clientes.</li>
<li><strong>Ubicación:</strong> solo cuando tocas un botón para compartirla y tu celular lo permite. Del personal, el punto al registrar entrada o salida y al actualizar un domicilio; de los clientes, el punto de entrega si quieren enviarlo. No hacemos seguimiento. La ven únicamente los administradores de ese bar y, para entregar, su personal y el mensajero asignado. Las coordenadas se borran solas en el plazo que fija el bar: 90 días si no lo cambia, y máximo un año. Las copias de seguridad diarias pueden conservarlas unos días más.</li></ul>
<h2>Lo que no hacemos</h2><p>No vendemos tus datos, no mezclamos la información de un bar con la de otro y no guardamos números de tarjeta: los pagos se aprueban en tu app Nequi o en la página de Wompi.</p>
<h2>Con quién se comparten</h2><p>Con los proveedores que hacen funcionar el servicio: alojamiento (Railway, en Estados Unidos), música (YouTube), pagos (Nequi y Wompi), correo (Brevo) y mapas (OpenStreetMap recibe la zona del mapa que se mira, sin nombres; Google Maps, el punto que alguien decida abrir). La televisión muestra solo el número de mesa y la dedicatoria que escribas.</p>
<h2 id="youtube">Música y servicios de YouTube</h2><p>NEBULA CLUB usa los <strong>Servicios de API de YouTube</strong> para buscar canciones y el reproductor de YouTube para mostrarlas. Al usar la música aceptas los <a href="https://www.youtube.com/t/terms">Términos del Servicio de YouTube</a>. Google trata los datos según su <a href="https://policies.google.com/privacy">Política de Privacidad</a>.</p><ul>
<li><strong>Qué le enviamos a YouTube:</strong> el texto de la búsqueda y el código de cada video. No le enviamos tu nombre, tu celular ni tu mesa.</li>
<li><strong>Qué guardamos de YouTube:</strong> código, título, canal, miniatura y duración de las canciones buscadas, pedidas o elegidas por el bar. Los volvemos a consultar o los borramos antes de 30 días.</li>
<li><strong>Tu cuenta de Google:</strong> no te pedimos entrar con ella y no accedemos a sus datos. Los permisos que hayas dado a otras aplicaciones se revisan y se quitan en <a href="https://security.google.com/settings/security/permissions">la configuración de seguridad de Google</a>.</li>
<li><strong>En tu equipo:</strong> guardamos una cookie para mantener tu sesión. En la pantalla del bar, el reproductor de YouTube puede guardar o leer sus propias cookies.</li>
<li><strong>Borrar tus canciones:</strong> puedes quitar canciones de tu lista cuando quieras, o pedirnos que borremos tu historial de música. Lo hacemos en máximo 7 días calendario.</li></ul>
<h2>Tus derechos</h2><ul><li>Conocer, actualizar y corregir tus datos.</li><li>Pedir prueba de tu autorización y saber qué uso les hemos dado.</li><li>Revocar la autorización o pedir que los borremos, salvo que una ley obligue a conservarlos.</li><li>Presentar una queja ante la Superintendencia de Industria y Comercio.</li><li>Consultarlos gratis.</li></ul>
<h2>Cómo pedirlo</h2><p>Escribe al correo indicado con tu nombre, tu celular y lo que necesitas. Las consultas se responden en máximo 10 días hábiles y los reclamos en máximo 15 días hábiles.</p>
<h2>Seguridad y vigencia</h2><p>Las contraseñas se guardan cifradas, cada bar tiene su propia base de datos y se hacen copias diarias. Conservamos los datos mientras exista la relación con el bar o con nosotros, y luego solo el tiempo que exija la ley.</p>
</main></body></html>'''
