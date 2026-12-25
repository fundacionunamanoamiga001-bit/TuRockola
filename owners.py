"""Portal para propietarios: cuentas, sesiones, permisos y recuperación de contraseña.
Vive en plataforma.db. El bar de cada propietario sale SIEMPRE de su cuenta; nunca de lo que envía el navegador."""
import hashlib, hmac, html, json, os, re, secrets, sqlite3, threading, time, urllib.request
import multibar
from multibar import Stop

# Permisos que el superadministrador puede dar o quitar, con el módulo del bar del que dependen.
PERMS={'clientes':'Clientes y créditos','musica':'Música','juegos':'Juegos','parques':'Parqués','solos':'Solos y Solas',
 'mensajes':'Mensajes y pedidos de las mesas','pos':'Sistema POS','productos':'Productos','tv':'Pantalla de televisión',
 'estadisticas':'Estadísticas','configuracion':'Configuración'}
MODULE={'juegos':'games','parques':'parques','solos':'solos','pos':'pos','productos':'pos','tv':'tv'}
# Dirección administrativa -> permisos que la abren (basta uno). Lo que no esté aquí queda cerrado para propietarios.
RULES=(('/api/pos/','pos','productos'),('/api/parques/admin','parques'),('/api/chat/admin','solos'),
 ('/api/party/admin','juegos'),('/api/wheel/admin','juegos'),
 ('/api/admin/genre','musica'),('/api/admin/music','musica'),('/api/admin/catalog','musica'),('/api/admin/playlist','musica'),('/api/admin/play','musica'),('/api/control','musica'),
 ('/api/admin/promo','tv','musica'),('/api/admin/orders','mensajes'),('/api/admin/order','mensajes'),('/api/admin/attend','mensajes'),
 ('/api/admin/stats','estadisticas'),('/api/settings','configuracion'),
 ('/api/admin/clients','clientes'),('/api/admin/client_detail','clientes'),('/api/admin/client','clientes'),('/api/admin/history','clientes'),
 ('/api/admin/functions','clientes'),('/api/admin/enable','clientes'),('/api/admin/credits_set','clientes'),('/api/admin/mesa','clientes'),
 ('/api/admin/free','clientes'),('/api/admin/block','clientes'),('/api/credits','clientes'))
OPEN=('/api/state','/api/logout')
SESSION=43200; RESET=3600; VERIFY=86400
MAIL_KEY=os.environ.get('BREVO_API_KEY',''); MAIL_FROM=os.environ.get('MAIL_FROM','')
MAIL_URL=os.environ.get('MAIL_API_URL','https://api.brevo.com/v3/smtp/email')
def mail_ready(): return bool(MAIL_KEY and MAIL_FROM)

def setup():
 with multibar.platform() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS owners(id INTEGER PRIMARY KEY AUTOINCREMENT,bar_id INTEGER NOT NULL REFERENCES bars(id),name TEXT NOT NULL,username TEXT NOT NULL UNIQUE,email TEXT NOT NULL DEFAULT '',email_verified INTEGER NOT NULL DEFAULT 0,password TEXT NOT NULL,role TEXT NOT NULL DEFAULT 'propietario' CHECK(role='propietario'),perms TEXT NOT NULL DEFAULT '',active INTEGER NOT NULL DEFAULT 1,must_change INTEGER NOT NULL DEFAULT 1,created INTEGER NOT NULL,last_login INTEGER NOT NULL DEFAULT 0);
  CREATE UNIQUE INDEX IF NOT EXISTS owners_email ON owners(email) WHERE email!='';
  CREATE TABLE IF NOT EXISTS owner_sessions(token TEXT PRIMARY KEY,owner_id INTEGER NOT NULL,bar_id INTEGER NOT NULL,expires INTEGER NOT NULL);
  CREATE TABLE IF NOT EXISTS owner_tokens(token TEXT PRIMARY KEY,owner_id INTEGER NOT NULL,kind TEXT NOT NULL,email TEXT NOT NULL,expires INTEGER NOT NULL);
  CREATE TABLE IF NOT EXISTS owner_log(id INTEGER PRIMARY KEY AUTOINCREMENT,owner_id INTEGER NOT NULL,bar_id INTEGER NOT NULL,action TEXT NOT NULL,detail TEXT NOT NULL,created INTEGER NOT NULL);
  CREATE INDEX IF NOT EXISTS owner_log_owner ON owner_log(owner_id,id);
  -- La propia base impide cuentas sin bar y sesiones de un bar ajeno, y cierra sesiones al cambiar algo sensible.
  CREATE TRIGGER IF NOT EXISTS owners_bar_new BEFORE INSERT ON owners WHEN NOT EXISTS(SELECT 1 FROM bars WHERE id=NEW.bar_id) BEGIN SELECT RAISE(ABORT,'bar inexistente'); END;
  CREATE TRIGGER IF NOT EXISTS owners_bar_change BEFORE UPDATE OF bar_id ON owners WHEN NOT EXISTS(SELECT 1 FROM bars WHERE id=NEW.bar_id) BEGIN SELECT RAISE(ABORT,'bar inexistente'); END;
  CREATE TRIGGER IF NOT EXISTS owner_session_bar BEFORE INSERT ON owner_sessions WHEN NOT EXISTS(SELECT 1 FROM owners WHERE id=NEW.owner_id AND bar_id=NEW.bar_id AND active=1) BEGIN SELECT RAISE(ABORT,'sesion no permitida'); END;
  CREATE TRIGGER IF NOT EXISTS owner_session_fixed BEFORE UPDATE ON owner_sessions BEGIN SELECT RAISE(ABORT,'sesion inmutable'); END;
  CREATE TRIGGER IF NOT EXISTS owners_revoke AFTER UPDATE OF bar_id,active,password ON owners WHEN NEW.bar_id!=OLD.bar_id OR NEW.active!=OLD.active OR NEW.password!=OLD.password BEGIN DELETE FROM owner_sessions WHERE owner_id=NEW.id; DELETE FROM owner_tokens WHERE owner_id=NEW.id; END;''')

# ---------- límites de intentos ----------
_lock=threading.Lock(); _hits={}
def hit(key,most,seconds):
 """Cuenta un intento. True si ya se pasó del límite."""
 now=time.time()
 with _lock:
  if len(_hits)>5000:
   for k in [k for k,v in _hits.items() if now-v[-1]>3600]: del _hits[k]
  found=[t for t in _hits.get(key,[]) if now-t<seconds]
  if len(found)>=most: _hits[key]=found; return True
  _hits[key]=found+[now]; return False
def forgive(*keys):
 with _lock:
  for k in keys: _hits.pop(k,None)

# ---------- sesiones y permisos ----------
def perms_of(row): return [p for p in str(row['perms']).split(',') if p in PERMS]
def find(token):
 """Propietario dueño de la sesión, o None. Se consulta en cada solicitud: suspender o reasignar es inmediato."""
 if not token: return None
 with multibar.platform() as c:
  r=c.execute('SELECT o.* FROM owner_sessions s JOIN owners o ON o.id=s.owner_id AND o.bar_id=s.bar_id WHERE s.token=? AND s.expires>? AND o.active=1',(multibar.digest(token),int(time.time()))).fetchone()
 if not r: return None
 r=dict(r); r.pop('password'); r['perms']=perms_of(r); return r
def required(path):
 """Permisos que abren una dirección administrativa. None: no es administrativa o es común."""
 if path in OPEN: return None
 if path=='/api/pos/backup': return 'todos'   # la copia contiene toda la base del bar
 for prefix,*need in RULES:
  if path==prefix or path.startswith(prefix if prefix.endswith('/') else prefix+'/'): return need
 return ('nadie',) if path.startswith('/api/admin/') else None
def allowed(owner,path):
 need=required(path)
 if need is None: return True
 if need=='todos': return set(owner['perms'])==set(PERMS)
 return any(p in owner['perms'] for p in need)
def log(owner,action,detail=''):
 with multibar.platform() as c: c.execute('INSERT INTO owner_log(owner_id,bar_id,action,detail,created) VALUES(?,?,?,?,?)',(owner['id'],owner['bar_id'],action[:80],str(detail)[:200],int(time.time())))
USES={'credits':'ajustó créditos','credits_set':'fijó créditos','client':'registró un cliente','block':'bloqueó o desbloqueó un cliente','enable':'habilitó un cliente','functions':'cambió funciones de un cliente','mesa':'cambió una mesa','free':'liberó una mesa',
 'control':'manejó la cola','play':'puso una canción','genre':'cambió la música automática','playlist':'cambió la lista del DJ','catalog':'cambió las populares','promo':'cambió promociones','attend':'atendió una solicitud','order':'anotó un pedido','settings':'cambió la configuración','logout':'salió','product':'guardó un producto','pay':'cobró una cuenta'}
def log_use(owner,path,body):
 """Actividad del propietario en su panel. Sin datos personales ni claves."""
 need=required(path) or (); name=PERMS.get(need[0],'Panel') if type(need) is list else 'Panel'
 detail=' · '.join(str(body[k])[:30] for k in ('action','kind','mode','amount','total') if type(body.get(k)) in (str,int))
 log(owner,name,' · '.join(x for x in (USES.get(path.rsplit('/',1)[1],path.rsplit('/',1)[1]),detail) if x))

# ---------- correo ----------
def base_url():
 # Nunca se usa la cabecera Host: permitiría enviar enlaces hacia un sitio ajeno.
 u=os.environ.get('PUBLIC_URL','').rstrip('/')
 if u: return u
 d=os.environ.get('RAILWAY_PUBLIC_DOMAIN','')
 return 'https://'+d if d else 'http://localhost:'+os.environ.get('PORT','8000')
def send_mail(to,name,subject,text,button,link):
 page='<div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;padding:24px;color:#1c1630"><h2 style="color:#7c3aed">TuRockola</h2><p>Hola, %s.</p><p>%s</p><p><a href="%s" style="background:#7c3aed;color:#fff;padding:14px 22px;border-radius:12px;text-decoration:none;font-weight:bold;display:inline-block">%s</a></p><p style="font-size:13px;color:#666">Si no fuiste tú, ignora este correo.</p></div>'%(html.escape(name),html.escape(text),html.escape(link),html.escape(button))
 body={'sender':{'name':'TuRockola','email':MAIL_FROM},'to':[{'email':to,'name':name}],'subject':subject,'htmlContent':page,'textContent':'Hola, %s.\n\n%s\n\n%s\n\nSi no fuiste tú, ignora este correo.'%(name,text,link)}
 req=urllib.request.Request(MAIL_URL,json.dumps(body).encode(),{'Content-Type':'application/json','Accept':'application/json','api-key':MAIL_KEY})
 try:
  with urllib.request.urlopen(req,timeout=15): return True
 except Exception as e: print('No se pudo enviar un correo:',type(e).__name__,getattr(e,'code',''),flush=True); return False
def new_token(c,owner,kind,seconds):
 token=secrets.token_urlsafe(32)
 c.execute('DELETE FROM owner_tokens WHERE (owner_id=? AND kind=?) OR expires<?',(owner['id'],kind,int(time.time())))
 c.execute('INSERT INTO owner_tokens VALUES(?,?,?,?,?)',(multibar.digest(token),owner['id'],kind,owner['email'],int(time.time())+seconds)); return token
def use_token(c,token,kind):
 """Un solo uso, con vencimiento y solo para el correo al que se envió."""
 r=c.execute('SELECT o.*,t.email AS sent FROM owner_tokens t JOIN owners o ON o.id=t.owner_id WHERE t.token=? AND t.kind=? AND t.expires>? AND o.active=1',(multibar.digest(str(token)[:100]),kind,int(time.time()))).fetchone()
 if not r or r['sent']!=r['email']: raise Stop('Este enlace ya se usó o venció. Pide uno nuevo.',410)
 c.execute('DELETE FROM owner_tokens WHERE owner_id=? AND kind=?',(r['id'],kind)); return r
def recover(login):
 # Corre aparte: la respuesta tarda y dice lo mismo exista o no la cuenta.
 try:
  with multibar.platform() as c:
   r=c.execute("SELECT * FROM owners WHERE (email=? OR username=?) AND email!='' AND email_verified=1 AND active=1",(login,login)).fetchone()
   if not r: return
   token=new_token(c,r,'reset',RESET)
  if send_mail(r['email'],r['name'],'Cambia tu contraseña de TuRockola','Recibimos una solicitud para cambiar la contraseña de tu portal. El enlace sirve una sola vez y vence en 1 hora.','Crear contraseña nueva',base_url()+'/propietarios#restablecer='+token): log(r,'Pidió recuperar la contraseña')
 except Exception as e: print('Recuperación de contraseña:',type(e).__name__,flush=True)

# ---------- portal ----------
DUMMY='00'*16+':'+'0'*64
def matches(password,stored): return hmac.compare_digest(multibar.hash_password(password,bytes.fromhex(stored.split(':')[0])),stored)
def login_of(v): return str(v or '').strip().lower()[:80]
def new_password(d):
 p=str(d.get('password',''))
 if not 10<=len(p)<=100: raise Stop('La contraseña nueva debe tener al menos 10 caracteres.')
 return p
def open_session(c,owner_id,bar_id):
 token=secrets.token_urlsafe(32); now=int(time.time())
 c.execute('DELETE FROM owner_sessions WHERE expires<?',(now,)); c.execute('INSERT INTO owner_sessions VALUES(?,?,?,?)',(multibar.digest(token),owner_id,bar_id,now+SESSION)); return token

def modules(owner,bar):
 off=multibar.disabled(bar)
 return [{'key':k,'name':t,'state':'off' if MODULE.get(k) in off else 'on'} for k,t in PERMS.items() if k in owner['perms']]
def state(owner,summary):
 bar=multibar.get(owner['bar_id'])
 out={'owner':{k:owner[k] for k in ('name','username','email','role')},'verified':bool(owner['email_verified']),'must_change':bool(owner['must_change']),'mail':mail_ready()}
 if owner['must_change']: return out   # hasta crear su clave no ve datos del bar
 out['bar']={'id':bar['id'],'name':bar['name'],'slug':bar['slug'],'city':bar['city'],'active':bar['status']=='active'}
 out['modules']=modules(owner,bar); out['perms']=owner['perms']
 out['summary']=summary(bar['id'],[m['key'] for m in out['modules'] if m['state']=='on'])
 return out

def post(action,d,token,ip):
 """Devuelve (datos, token de sesión nuevo | '' para cerrar | None, bar_id)."""
 if action=='login':
  who=login_of(d.get('login')); password=str(d.get('password',''))[:100]; keys=('ip:'+ip,'who:'+who)
  if hit(keys[0],15,900) or hit(keys[1],10,900): raise Stop('Demasiados intentos. Espera quince minutos.',429)
  with multibar.platform() as c: r=c.execute("SELECT * FROM owners WHERE username=? OR (email!='' AND email=?)",(who,who)).fetchone()
  if not matches(password,r['password'] if r else DUMMY) or not r:
   if r: log(r,'Intento fallido de ingreso')
   raise Stop('Usuario o contraseña incorrectos.',403)
  if not r['active']: raise Stop('Tu acceso está suspendido. Comunícate con el administrador de TuRockola.',403)
  forgive(*keys)
  with multibar.platform() as c:
   new=open_session(c,r['id'],r['bar_id']); now=int(time.time())
   c.execute('UPDATE owners SET last_login=? WHERE id=?',(now,r['id'])); c.execute('DELETE FROM owner_log WHERE created<?',(now-15552000,))
  log(r,'Ingresó al portal'); return {'ok':True},new,r['bar_id']
 if action=='forgot':
  who=login_of(d.get('login'))
  if not mail_ready(): raise Stop('La recuperación por correo todavía no está activada. Pide al administrador de TuRockola que restablezca tu contraseña.',503)
  if len(who)<3: raise Stop('Escribe tu correo o usuario.')
  if hit('forgot:'+ip,8,3600): raise Stop('Demasiadas solicitudes. Intenta más tarde.',429)
  if not hit('forgot-who:'+who,3,3600): threading.Thread(target=recover,args=(who,),daemon=True).start()
  return {'ok':True},None,None
 if action in ('reset','verify'):
  if hit('token:'+ip,20,3600): raise Stop('Demasiados intentos. Intenta más tarde.',429)
  if action=='verify':
   with multibar.platform() as c: r=use_token(c,d.get('token',''),'verify'); c.execute('UPDATE owners SET email_verified=1 WHERE id=?',(r['id'],))
   log(r,'Verificó su correo'); return {'ok':True},None,None
  hashed=multibar.hash_password(new_password(d))
  with multibar.platform() as c: r=use_token(c,d.get('token',''),'reset'); c.execute('UPDATE owners SET password=?,must_change=0 WHERE id=?',(hashed,r['id']))
  forgive('who:'+r['username'],'who:'+r['email']); log(r,'Cambió la contraseña por correo'); return {'ok':True},None,None
 owner=find(token)
 if not owner: raise Stop('Tu sesión terminó. Vuelve a ingresar.',401)
 if action=='logout':
  close(token); log(owner,'Salió del portal'); return {'ok':True},'',owner['bar_id']
 if action in ('password','email'):
  if hit('own:%d'%owner['id'],8,900): raise Stop('Demasiados intentos. Espera quince minutos.',429)
  with multibar.platform() as c: stored=c.execute('SELECT password FROM owners WHERE id=?',(owner['id'],)).fetchone()['password']
  if not matches(str(d.get('current',''))[:100],stored): raise Stop('La contraseña actual no es correcta.',403)
  if action=='password':
   fresh=new_password(d)
   if matches(fresh,stored): raise Stop('Elige una contraseña distinta de la actual.')
   hashed=multibar.hash_password(fresh)
   with multibar.platform() as c:
    c.execute('UPDATE owners SET password=?,must_change=0 WHERE id=?',(hashed,owner['id'])); new=open_session(c,owner['id'],owner['bar_id'])
   forgive('own:%d'%owner['id']); log(owner,'Cambió su contraseña'); return {'ok':True},new,owner['bar_id']
  mail=email_of(d.get('email'))
  if not mail: raise Stop('Escribe un correo.')
  try:
   with multibar.platform() as c: c.execute('UPDATE owners SET email=?,email_verified=0 WHERE id=?',(mail,owner['id'])); c.execute('DELETE FROM owner_tokens WHERE owner_id=?',(owner['id'],))
  except sqlite3.IntegrityError: raise Stop('No se puede usar ese correo.',409)
  log(owner,'Cambió su correo'); return {'ok':True},None,None
 if action=='verify_send':
  if not owner['email']: raise Stop('Primero registra tu correo.')
  if owner['email_verified']: return {'ok':True},None,None
  if not mail_ready(): raise Stop('El envío de correos todavía no está activado en TuRockola.',503)
  if hit('verify:%d'%owner['id'],4,3600): raise Stop('Ya enviamos varios correos. Intenta en una hora.',429)
  with multibar.platform() as c: link=base_url()+'/propietarios#verificar='+new_token(c,owner,'verify',VERIFY)
  if not send_mail(owner['email'],owner['name'],'Confirma tu correo en TuRockola','Confirma este correo para poder recuperar tu contraseña cuando lo necesites. El enlace vence en 24 horas.','Confirmar correo',link): raise Stop('No se pudo enviar el correo. Intenta más tarde.',502)
  return {'ok':True},None,None
 raise Stop('No encontrado.',404)
def close(token):
 with multibar.platform() as c: c.execute('DELETE FROM owner_sessions WHERE token=?',(multibar.digest(token),))

# ---------- control del superadministrador ----------
def email_of(v):
 v=str(v or '').strip().lower()
 if v and (len(v)>80 or not re.fullmatch(r'[^@\s<>"\']+@[^@\s<>"\']+\.[^@\s<>"\']+',v)): raise Stop('El correo no es válido.')
 return v
def listing():
 with multibar.platform() as c:
  out=[dict(r) for r in c.execute('SELECT id,bar_id,name,username,email,email_verified,perms,active,must_change,created,last_login FROM owners ORDER BY name COLLATE NOCASE')]
 for r in out: r['perms']=perms_of(r)
 return out
def history(owner_id):
 with multibar.platform() as c: return [dict(r) for r in c.execute('SELECT l.action,l.detail,l.created,b.name AS bar FROM owner_log l LEFT JOIN bars b ON b.id=l.bar_id WHERE l.owner_id=? ORDER BY l.id DESC LIMIT 100',(owner_id,))]
def data_of(d):
 bar=multibar.get(d['bar']) if type(d.get('bar')) is int else None
 if not bar: raise Stop('Elige el establecimiento.',404)
 name=multibar.clean(d.get('name'),50); user=login_of(d.get('username'))
 if len(name)<3: raise Stop('Escribe el nombre del propietario.')
 if not re.fullmatch(r'[a-z0-9._-]{3,30}',user) or user==multibar.SUPER_USER: raise Stop('El usuario debe tener de 3 a 30 letras o números, sin espacios, y no puede ser el del superadministrador.')
 if not isinstance(d.get('perms'),list): raise Stop('Elige los permisos.')
 return bar,{'bar_id':bar['id'],'name':name,'username':user,'email':email_of(d.get('email')),'perms':','.join(p for p in PERMS if p in d['perms'])}
def manage(name,d):
 """Operaciones owner_* del panel /super (la sesión ya se validó)."""
 try:
  if name=='owner_create':
   bar,data=data_of(d); data.update(password=multibar.hash_password(new_password(d)),created=int(time.time()))
   with multibar.platform() as c:
    c.execute('INSERT INTO owners(%s) VALUES(%s)'%(','.join(data),','.join('?'*len(data))),list(data.values())); multibar.audit(c,bar['id'],'Creó propietario',data['username'])
   return {'ok':True}
  with multibar.platform() as c: r=c.execute('SELECT * FROM owners WHERE id=?',(d.get('owner') if type(d.get('owner')) is int else 0,)).fetchone()
  if not r: raise Stop('Propietario no encontrado.',404)
  if name=='owner_update':
   bar,data=data_of(d); data['email_verified']=r['email_verified'] if data['email']==r['email'] else 0
   with multibar.platform() as c:
    c.execute('UPDATE owners SET %s WHERE id=?'%','.join(k+'=?' for k in data),list(data.values())+[r['id']])
    if data['email']!=r['email']: c.execute('DELETE FROM owner_tokens WHERE owner_id=?',(r['id'],))
    multibar.audit(c,bar['id'],'Asignó propietario' if bar['id']!=r['bar_id'] else 'Editó propietario',data['username'])
  elif name=='owner_password':
   hashed=multibar.hash_password(new_password(d))
   with multibar.platform() as c: c.execute('UPDATE owners SET password=?,must_change=1 WHERE id=?',(hashed,r['id'])); multibar.audit(c,r['bar_id'],'Restableció contraseña de propietario',r['username'])
   forgive('who:'+r['username'],'who:'+r['email'])
  elif name=='owner_active':
   on=1 if d.get('active') is True else 0
   with multibar.platform() as c: c.execute('UPDATE owners SET active=? WHERE id=?',(on,r['id'])); multibar.audit(c,r['bar_id'],'Activó propietario' if on else 'Suspendió propietario',r['username'])
  else: raise Stop('No encontrado.',404)
 except sqlite3.IntegrityError: raise Stop('Ese usuario o correo ya está en uso por otro propietario.',409)
 return {'ok':True}
