"""Autorregistro de bares desde la página comercial, con una prueba gratuita de 24 horas exactas.
No es un sistema aparte: crea el bar, el propietario y la suscripción con las mismas funciones del Control Central.
El vencimiento lo decide solo este servidor. Al terminar, el bar queda en pausa con todos sus datos y vuelve solo al pagar un plan."""
import re, secrets, struct, threading, time
import billing, cuentas, multibar, owners, perfiles
from multibar import Stop
HOURS=24; LENGTH=HOURS*3600; HOLD=7*86400   # HOLD: el plazo que da billing.manual_status al activar a mano
TYPES=('Bar','Discoteca','Gastrobar','Cantina','Licorera','Karaoke','Billar','Restaurante bar','Otro')
STATES={'activa':'En prueba','finalizada':'Prueba finalizada','contratada':'Plan contratado','suspendida':'Suspendida','archivada':'Archivada'}
WARN=((1800,'30 minutos'),(7200,'2 horas'),(21600,'6 horas'))
_lock=threading.Lock(); _ids=set()

def setup():
 with multibar.platform() as c:
  # Los datos personales viven donde siempre (bars y owners); aquí solo las horas y el estado de la prueba.
  c.execute("CREATE TABLE IF NOT EXISTS autorregistro(bar_id INTEGER PRIMARY KEY REFERENCES bars(id),owner_id INTEGER NOT NULL,registered INTEGER NOT NULL,starts INTEGER NOT NULL,ends INTEGER NOT NULL,state TEXT NOT NULL DEFAULT 'activa',finished INTEGER NOT NULL DEFAULT 0,warned TEXT NOT NULL DEFAULT '')")
  _ids.update(r[0] for r in c.execute('SELECT bar_id FROM autorregistro'))
 billing.own_trial=own; billing.trial_over=over
def own(bar_id): return bar_id in _ids
def over(s,now=None):
 """¿Terminó la prueba de este bar autorregistrado? Los demás bares conservan sus reglas de siempre."""
 now=now or int(time.time())
 if s['bar_id'] not in _ids or not s['trial'] or s['exempt'] or not s['plan_id'] or s['expires']>now: return False
 # Si el súper administrador la activó a mano después del vencimiento, se respeta ese plazo.
 return not (s['hold_until']>now and s['hold_until']-HOLD>=s['expires'])
def sub(c,bar_id): return c.execute('SELECT * FROM subscriptions WHERE bar_id=?',(bar_id,)).fetchone()

# ---------- vencimiento ----------
def expire(bar_id):
 """Pone en pausa el bar cuya prueba terminó. Nada se borra. Se puede llamar en cada solicitud: solo actúa una vez."""
 if bar_id not in _ids: return False
 with multibar.platform() as c:
  s=sub(c,bar_id)
  if not s or not over(s): return False
  c.execute('BEGIN IMMEDIATE'); s=sub(c,bar_id)
  if not over(s) or not c.execute("UPDATE bars SET status='suspended' WHERE id=? AND status='active'",(bar_id,)).rowcount: return False
  c.execute('UPDATE subscriptions SET suspended=1 WHERE bar_id=?',(bar_id,)); c.execute("UPDATE autorregistro SET state='finalizada',finished=? WHERE bar_id=?",(int(time.time()),bar_id)); multibar.audit(c,bar_id,'Prueba finalizada','terminaron las %d horas; sus datos se conservan'%HOURS)
 if billing.notify: billing.notify(bar_id,'Tu prueba gratuita terminó','Tu prueba gratuita de NEBULA CLUB terminó. Tu logo, productos, inventario y configuración siguen guardados. Entra a tu portal para contratar un plan y seguir donde ibas.')
 return True
def message(bar_id):
 """Texto para quien abre un bar en pausa porque terminó su prueba, o None."""
 if bar_id not in _ids: return None
 with multibar.platform() as c: s=sub(c,bar_id)
 return 'La prueba gratuita de este establecimiento terminó. Sus datos siguen guardados. Si eres el propietario, entra a tu portal para contratar un plan y continuar.' if s and over(s) and s['suspended'] else None
def state_of(status,s,paid,now=None):
 if status=='archived': return 'archivada'
 if s and over(s,now) and (s['suspended'] or status=='active'): return 'finalizada'
 if status!='active': return 'suspendida'
 return 'activa' if s and s['trial'] and not s['exempt'] else 'contratada'
def tick():
 """Repaso periódico: cierra las que vencieron, avisa por correo y deja al día el estado guardado."""
 now=int(time.time())
 for i in list(_ids): expire(i)
 with multibar.platform() as c:
  for r in c.execute("SELECT a.*,b.status FROM autorregistro a JOIN bars b ON b.id=a.bar_id WHERE b.status!='deleted'").fetchall():
   s=sub(c,r['bar_id'])
   if not s: continue
   new=state_of(r['status'],s,False,now); ends=s['expires'] if s['trial'] else r['ends']; left=ends-now
   if new!=r['state'] or ends!=r['ends']: c.execute('UPDATE autorregistro SET state=?,ends=? WHERE bar_id=?',(new,ends,r['bar_id']))
   step=next((t for t in WARN if 0<left<=t[0]),None) if new=='activa' else None; key='%d:%d'%(ends,step[0]) if step else ''
   if step and key!=r['warned']:
    c.execute('UPDATE autorregistro SET warned=? WHERE bar_id=?',(key,r['bar_id']))
    if billing.notify: billing.notify(r['bar_id'],'Tu prueba gratuita termina en menos de '+step[1],'A tu prueba gratuita de NEBULA CLUB le quedan menos de %s. Entra a tu portal para contratar un plan y no parar. Tus datos no se borran.'%step[1])
def start():
 def work():
  while True:
   time.sleep(20)
   try: tick()
   except Exception as e: print('Revisión de pruebas gratuitas:',type(e).__name__,flush=True)
 threading.Thread(target=work,daemon=True).start()

# ---------- lo que ven el propietario y el panel de su bar ----------
def info(bar_id):
 """Prueba en curso o terminada, con la hora del servidor. None: no es autorregistrado o ya contrató."""
 if bar_id not in _ids: return None
 now=time.time()
 with multibar.platform() as c: s=sub(c,bar_id); b=c.execute('SELECT status FROM bars WHERE id=?',(bar_id,)).fetchone()
 if not s or not s['trial'] or s['exempt']: return None
 state=state_of(b['status'],s,False,int(now))
 return {'state':state,'starts':s['starts'],'ends':s['expires'],'left':max(0,round(s['expires']-now,1))} if state in ('activa','finalizada') else None
def tag(bar_id):
 """Se agrega a las páginas del bar solo mientras dura su prueba; en los demás bares no cambia ni un byte."""
 t=info(bar_id)
 return '<script>window.PRUEBA={"left":%s,"ends":%d}</script><script src="/nebula/prueba.js?v=1" defer></script>'%(t['left'],t['ends']) if t and t['state']=='activa' else ''

# ---------- registro ----------
def whole_image(data):
 """Además de la firma: que sea una imagen completa y de tamaño razonable, no un archivo disfrazado."""
 try:
  if data[:8]==b'\x89PNG\r\n\x1a\n': w,h=struct.unpack('>II',data[16:24]); return data[12:16]==b'IHDR' and b'IEND' in data[-16:] and 1<=w<=5000 and 1<=h<=5000
  i=2
  while i<len(data)-9:
   if data[i]!=0xFF: return False
   m=data[i+1]
   if m==0xFF: i+=1; continue
   if 0xC0<=m<=0xCF and m not in (0xC4,0xC8,0xCC): h,w=struct.unpack('>HH',data[i+5:i+9]); return b'\xff\xd9' in data[-64:] and 1<=w<=5000 and 1<=h<=5000
   i+=2+struct.unpack('>H',data[i+2:i+4])[0]
 except (struct.error,IndexError): pass
 return False
def same(v): return multibar.slugify(str(v or ''))
def free_slug(name):
 base=multibar.slugify(name)
 if len(base)<3: base=('bar-'+base).strip('-')
 if len(base)<4: base='bar-nuevo'
 with multibar.platform() as c: used={r[0] for r in c.execute('SELECT slug FROM bars')}
 return next(s for s in [base]+['%s-%d'%(base[:25].strip('-'),i) for i in range(2,9999)] if s not in used)
def register(d,ip,init_bar):
 """Crea de una vez el propietario, el bar y su prueba. Todo se valida antes; si algo falla, no queda nada a medias. Devuelve (datos, sesión)."""
 if d.get('web'): raise Stop('No se pudo completar el registro.')   # campo trampa: solo lo llenan los robots
 if owners.hit('auto:'+ip,30,3600): raise Stop('Demasiados intentos desde esta conexión. Intenta en una hora.',429)
 if d.get('terms') is not True: raise Stop('Para crear tu cuenta debes aceptar los términos y condiciones.')
 who=cuentas.person({'name':d.get('name'),'email':d.get('email'),'phone':d.get('phone')}); digits=re.sub(r'\D','',who['phone']); digits=digits[2:] if len(digits)==12 and digits.startswith('57') else digits
 if not 10<=len(digits)<=15: raise Stop('Escribe un número de teléfono válido, por ejemplo 300 123 4567.')
 password=str(d.get('password') or ''); cuentas.check_password({'kind':'propietario','email':who['email']},password)
 if password!=str(d.get('confirm') or ''): raise Stop('Las dos contraseñas no coinciden.')
 city=multibar.clean(d.get('city'),40)
 bar={'name':d.get('bar'),'city':city,'address':d.get('address') or '','phone':who['phone'],'email':who['email'],'category':d.get('type'),'logo':d.get('logo')}
 if len(multibar.clean(bar['name'],40))<3: raise Stop('Escribe el nombre comercial de tu bar.')
 if len(city)<2: raise Stop('Escribe la ciudad.')
 if d.get('type') not in TYPES: raise Stop('Elige el tipo de establecimiento.')
 if not isinstance(bar['logo'],str) or not bar['logo']: raise Stop('Sube el logo de tu establecimiento.')
 if not whole_image(multibar.fields(bar)['logo']): raise Stop('Ese logo no se puede leer. Usa una imagen JPG o PNG.')
 hashed=multibar.hash_password(password)
 with _lock:   # uno a la vez: dos toques seguidos no crean dos bares
  cuentas.check_free(who['email'])
  with multibar.platform() as c:
   phones={re.sub(r'\D','',r[0])[-10:] for r in c.execute("SELECT phone FROM owners WHERE phone!=''")}
   if digits[-10:] in phones: raise Stop('Ese teléfono ya tiene un establecimiento registrado. Entra por «Acceso propietarios».',409)
   for r in c.execute("SELECT name,city FROM bars WHERE status!='deleted'"):
    if same(r['name'])==same(bar['name']) and same(r['city'])==same(city): raise Stop('Ya hay un establecimiento con ese nombre en esa ciudad. Si es tuyo, entra por «Acceso propietarios».',409)
  if owners.hit('auto-ok:'+ip,5,86400) or owners.hit('auto-dia',100,86400): raise Stop('Hoy ya se hicieron muchos registros. Intenta mañana o escríbenos por WhatsApp.',429)
  with multibar.platform() as c:
   plan=c.execute("SELECT id FROM plans WHERE code='premium'").fetchone() or c.execute('SELECT id FROM plans ORDER BY length(modules) DESC,id LIMIT 1').fetchone()
  slug=multibar.create_bar({**bar,'slug':free_slug(multibar.clean(bar['name'],40))},init_bar,admin=False); row=multibar.get(slug); i=row['id']
  try:
   user=owners.username_for(slug)
   with multibar.platform() as c:
    c.execute('BEGIN IMMEDIATE'); now=int(time.time())
    owner=c.execute('INSERT INTO owners(bar_id,name,username,email,password,perms,must_change,phone,created,last_login) VALUES(?,?,?,?,?,?,0,?,?,?)',(i,who['name'],user,who['email'],hashed,','.join(owners.PERMS),who['phone'],now,now)).lastrowid
    c.execute('INSERT INTO subscriptions(bar_id,plan_id,cycle,trial,starts,expires) VALUES(?,?,?,1,?,?)',(i,plan['id'],'mensual',now,now+LENGTH))
    c.execute('INSERT INTO autorregistro(bar_id,owner_id,registered,starts,ends) VALUES(?,?,?,?,?)',(i,owner,now,now,now+LENGTH))
    multibar.audit(c,i,'Se registró solo','%s · prueba gratuita de %d horas · aceptó los términos'%(row['name'],HOURS)); token=owners.open_session(c,owner,i)
   _ids.add(i)
  except BaseException:
   with multibar.platform() as c:
    for t in ('owner_sessions','owners','subscriptions','autorregistro'): c.execute('DELETE FROM %s WHERE bar_id=?'%t,(i,))
    c.execute('DELETE FROM bars WHERE id=?',(i,))
   raise
 owners.log({'id':owner,'bar_id':i},'Creó su cuenta y su bar','desde la página comercial')
 if owners.mail_ready():
  def welcome():
   with multibar.platform() as c: link=owners.base_url()+'/propietarios#verificar='+owners.new_token(c,{'id':owner,'email':who['email']},'verify',owners.VERIFY)
   owners.send_mail(who['email'],who['name'],'Te damos la bienvenida a NEBULA CLUB','%s ya tiene su espacio y su prueba gratuita de %d horas está corriendo. Confirma este correo para poder recuperar tu contraseña cuando la necesites.'%(row['name'],HOURS),'Confirmar correo',link)
  threading.Thread(target=welcome,daemon=True).start()
 return {'ok':True,'bar':row['name'],'url':'/propietarios#bienvenida'},token

# ---------- Control Central ----------
def listing():
 now=int(time.time()); out=[]
 with multibar.platform() as c:
  for r in c.execute("SELECT a.*,b.name,b.slug,b.city,b.category,b.logo,b.status,o.name AS owner,o.email,o.phone,o.active FROM autorregistro a JOIN bars b ON b.id=a.bar_id LEFT JOIN owners o ON o.id=a.owner_id WHERE b.status!='deleted' ORDER BY a.registered DESC,a.bar_id DESC").fetchall():
   s=sub(c,r['bar_id']); paid=c.execute("SELECT COUNT(*) FROM payments WHERE bar_id=? AND status='aprobado' AND method!='Nequi pruebas'",(r['bar_id'],)).fetchone()[0]; plan=c.execute('SELECT name FROM plans WHERE id=?',(s['plan_id'],)).fetchone() if s else None
   state=state_of(r['status'],s,paid,now); ends=s['expires'] if s and s['trial'] else r['ends']
   out.append({'bar':r['bar_id'],'name':r['name'],'slug':r['slug'],'city':r['city'],'type':r['category'],'logo':bool(r['logo']),'owner':r['owner'] or '','email':r['email'] or '','phone':r['phone'] or '','registered':r['registered'],'starts':r['starts'],'ends':ends,
    'left':max(0,ends-now) if state=='activa' else 0,'state':state,'state_name':STATES[state],'active':r['status']=='active','contracted':bool(paid) or bool(s and (s['exempt'] or not s['trial'])),'plan':plan['name'] if plan else '','until':s['expires'] if s and not s['trial'] and not s['exempt'] else 0})
 return {'items':out,'states':STATES}
def logo(bar_id):
 b=multibar.get(bar_id) if bar_id in _ids else None
 return bytes(b['logo']) if b and b['logo'] else None

TERMS='''<h1>Términos y condiciones</h1><p>Aplican a los establecimientos que usan NEBULA CLUB. Los puntos sobre la prueba gratuita aplican a quienes se registran por su cuenta. La sección «Música y YouTube» aplica también a su personal y a sus clientes.</p>
<h2>La prueba</h2><ul><li>Dura %d horas desde que terminas el registro. Es una sola por establecimiento.</li><li>No tiene costo, no pide tarjeta y no se convierte sola en un plan pago.</li><li>Usas los módulos reales de NEBULA CLUB, con la información que tú cargues.</li></ul>
<h2>Cuando termina</h2><ul><li>El acceso a los módulos queda en pausa y tus clientes no pueden pedir desde su celular.</li><li>Tu logo, productos, inventario y configuración se conservan. No se borran por haber terminado la prueba.</li><li>Para seguir, contratas un plan desde tu portal y continúas donde ibas, sin registrarte otra vez.</li></ul>
<h2>Tu compromiso</h2><ul><li>Dar datos verdaderos y tener autorización para registrar el establecimiento y usar su logo.</li><li>Cuidar tu contraseña y las de tus empleados.</li><li>Tener al día los permisos de tu negocio, incluidos los de ejecución pública de música. NEBULA CLUB no los incluye.</li><li>No usar el servicio para actividades ilegales ni para suplantar a otro negocio.</li></ul>
<h2>Ten en cuenta</h2><ul><li>El punto de venta entrega comprobantes internos. No es factura electrónica.</li><li>La música viene de YouTube y depende de su disponibilidad.</li><li>NEBULA CLUB puede suspender un registro con datos falsos o mal uso.</li></ul>
<h2>Música y YouTube</h2><ul><li>La música usa los Servicios de API de YouTube. Al usar NEBULA CLUB, el establecimiento, su personal y sus clientes aceptan los <a href="https://www.youtube.com/t/terms">Términos del Servicio de YouTube</a>.</li><li>Los créditos de canciones son gratuitos y solo reparten los turnos. Está prohibido venderlos o cobrar por ver o escuchar videos de YouTube.</li><li>No se permite tapar, modificar ni descargar los videos, ni quitar la marca de YouTube.</li><li>Google explica cómo trata los datos en su <a href="https://policies.google.com/privacy">Política de Privacidad</a>.</li></ul>
<h2>Tus datos</h2><p>Los tratamos según la <a href="/privacidad">política de tratamiento de datos</a>. Cada establecimiento tiene su propia base de datos.</p>'''%HOURS
