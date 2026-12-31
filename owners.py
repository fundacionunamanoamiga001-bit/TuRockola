"""Portal para propietarios: cuentas, sesiones, permisos y recuperación de contraseña.
Vive en plataforma.db. El bar de cada propietario sale SIEMPRE de su cuenta; nunca de lo que envía el navegador."""
import hashlib, hmac, html, json, os, re, secrets, sqlite3, threading, time, urllib.request
import billing, mensajeros, multibar, qr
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
 ('/api/admin/promo','tv','musica'),('/api/admin/orders','mensajes'),('/api/admin/alerts','mensajes'),('/api/admin/alert','mensajes'),('/api/admin/order','mensajes'),('/api/admin/attend','mensajes'),
 ('/api/admin/stats','estadisticas'),('/api/settings','configuracion'),('/api/geo/','configuracion'),
 ('/api/admin/clients','clientes'),('/api/admin/client_detail','clientes'),('/api/admin/client','clientes'),('/api/admin/history','clientes'),
 ('/api/admin/functions','clientes'),('/api/admin/unlock','clientes'),('/api/admin/enable','clientes'),('/api/admin/credits_set','clientes'),('/api/admin/mesa','clientes'),
 ('/api/admin/free','clientes'),('/api/admin/block','clientes'),('/api/credits','clientes'))
OPEN=('/api/state','/api/logout')
SESSION=43200; RESET=3600; VERIFY=86400; INVITE=604800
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
  r=c.execute('SELECT o.* FROM owner_sessions s JOIN owners o ON o.id=s.owner_id AND o.bar_id=s.bar_id JOIN bars b ON b.id=o.bar_id AND b.status NOT IN (\'archived\',\'deleted\') WHERE s.token=? AND s.expires>? AND o.active=1',(multibar.digest(token),int(time.time()))).fetchone()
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
USES={'credits':'ajustó créditos','credits_set':'fijó créditos','client':'registró un cliente','block':'bloqueó o desbloqueó un cliente','enable':'habilitó un cliente','functions':'cambió funciones de un cliente','unlock':'quitó la contraseña de un cliente','mesa':'cambió una mesa','free':'liberó una mesa',
 'control':'manejó la cola','play':'puso una canción','genre':'cambió la música automática','playlist':'cambió la lista del DJ','catalog':'cambió las populares','promo':'cambió promociones','attend':'atendió una solicitud','alert':'revisó un pedido','order':'anotó un pedido','settings':'cambió la configuración','logout':'salió','product':'guardó un producto','pay':'cobró una cuenta'}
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
 page='<div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;padding:24px;color:#1c1630"><h2 style="color:#5b21d6">NEBULA CLUB</h2><p>Hola, %s.</p><p>%s</p><p><a href="%s" style="background:#7c3aed;color:#fff;padding:14px 22px;border-radius:12px;text-decoration:none;font-weight:bold;display:inline-block">%s</a></p><p style="font-size:13px;color:#666">Si no fuiste tú, ignora este correo.</p></div>'%(html.escape(name),html.escape(text),html.escape(link),html.escape(button))
 body={'sender':{'name':'NEBULA CLUB','email':MAIL_FROM},'to':[{'email':to,'name':name}],'subject':subject,'htmlContent':page,'textContent':'Hola, %s.\n\n%s\n\n%s\n\nSi no fuiste tú, ignora este correo.'%(name,text,link)}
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
def username_for(slug):
 base=(re.sub(r'[^a-z0-9]','',slug) or 'bar')[:24]; base=base if len(base)>=3 else base+'bar'
 with multibar.platform() as c: used={r['username'] for r in c.execute('SELECT username FROM owners')}|{multibar.super_user()}
 return next(u for u in [base]+[base+str(i) for i in range(2,9999)] if u not in used)
def invite(owner_id):
 """Credenciales iniciales: un enlace de un solo uso (7 días) para que el propietario cree su propia clave.
 Si sale por correo, abrirlo también demuestra que ese correo es suyo. Si no hay correo, se muestra para entregarlo."""
 with multibar.platform() as c:
  r=c.execute('SELECT o.*,b.name AS bar FROM owners o JOIN bars b ON b.id=o.bar_id WHERE o.id=? AND o.active=1',(owner_id,)).fetchone()
  if not r: raise Stop('Propietario no encontrado o suspendido.',404)
  c.execute("DELETE FROM owner_tokens WHERE owner_id=? AND kind IN ('invite','invite_mail')",(r['id'],))
  by_mail=mail_ready() and bool(r['email']); link=base_url()+'/propietarios#activar='+new_token(c,r,'invite_mail' if by_mail else 'invite',INVITE)
 if by_mail and send_mail(r['email'],r['name'],'Activa tu cuenta de NEBULA CLUB','Tu establecimiento %s ya está listo. Tu usuario es %s. Abre el enlace para crear tu contraseña y entrar a tu panel. Vence en 7 días y sirve una sola vez.'%(r['bar'],r['username']),'Crear mi contraseña',link):
  log(r,'Recibió su invitación por correo'); return {'sent':True,'email':r['email'],'username':r['username']}
 if by_mail:   # el correo falló: el enlace a mano no puede verificar el correo
  with multibar.platform() as c: link=base_url()+'/propietarios#activar='+new_token(c,r,'invite',INVITE); c.execute("DELETE FROM owner_tokens WHERE owner_id=? AND kind='invite_mail'",(r['id'],))
 return {'sent':False,'link':link,'username':r['username'],'name':r['name'],'phone':''}
def notify_bar(bar_id,subject,text):
 """Aviso por correo a los propietarios del bar, en segundo plano. Solo a correos verificados."""
 if not mail_ready(): return
 with multibar.platform() as c: to=[dict(r) for r in c.execute("SELECT name,email FROM owners WHERE bar_id=? AND active=1 AND email_verified=1 AND email!=''",(bar_id,))]
 def work():
  for r in to: send_mail(r['email'],r['name'],subject+' · NEBULA CLUB',text,'Abrir mi portal',base_url()+'/propietarios')
 if to: threading.Thread(target=work,daemon=True).start()
billing.notify=notify_bar
def recover(login):
 # Corre aparte: la respuesta tarda y dice lo mismo exista o no la cuenta.
 try:
  with multibar.platform() as c:
   r=c.execute("SELECT * FROM owners WHERE (email=? OR username=?) AND email!='' AND email_verified=1 AND active=1",(login,login)).fetchone()
   if not r: return
   token=new_token(c,r,'reset',RESET)
  if send_mail(r['email'],r['name'],'Cambia tu contraseña de NEBULA CLUB','Recibimos una solicitud para cambiar la contraseña de tu portal. El enlace sirve una sola vez y vence en 1 hora.','Crear contraseña nueva',base_url()+'/propietarios#restablecer='+token): log(r,'Pidió recuperar la contraseña')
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
 import autorregistro
 autorregistro.expire(owner['bar_id']); bar=multibar.get(owner['bar_id'])
 out={'owner':{k:owner[k] for k in ('name','username','email','role')},'verified':bool(owner['email_verified']),'must_change':bool(owner['must_change']),'mail':mail_ready()}
 if owner['must_change']: return out   # hasta crear su clave no ve datos del bar
 out['bar']={'id':bar['id'],'name':bar['name'],'slug':bar['slug'],'city':bar['city'],'active':bar['status']=='active'}
 out['modules']=modules(owner,bar); out['perms']=owner['perms']
 out['subscription']=billing.summary(bar['id']); out['pay_ready']=billing.ready(); out['pay_sandbox']=billing.SANDBOX; out['bill']=billing.bill(bar['id'])
 out['plans']=[{k:p[k] for k in ('id','name','tagline','price','benefits')} for p in billing.payable(bar['id'])]; out['support']={k:v for k,v in billing.settings().items() if k in ('whatsapp','email')}
 if bar['status']=='active': link=base_url()+'/bar/'+bar['slug']; out['link']=link; out['qr']=qr.svg(link)
 if 'configuracion' in owner['perms']: out['brand']={k:bar[k] for k in ('welcome','color1','color2','address','city','phone')}
 trial=autorregistro.info(bar['id'])
 if trial: out['trial']=trial
 out['summary']=summary(bar['id'],[m['key'] for m in out['modules'] if m['state']=='on'])
 return out

def post(action,d,token,ip):
 """Devuelve (datos, token de sesión nuevo | '' para cerrar | None, bar_id)."""
 if action=='login':
  who=login_of(d.get('login')); password=str(d.get('password',''))[:100]; keys=('ip:'+ip,'who:'+who)
  if hit(keys[0],15,900) or hit(keys[1],10,900): multibar.security_event('demasiados intentos de propietario','',ip); raise Stop('Demasiados intentos. Espera quince minutos.',429)
  with multibar.platform() as c: r=c.execute("SELECT * FROM owners WHERE username=? OR (email!='' AND email=?)",(who,who)).fetchone()
  if not matches(password,r['password'] if r else DUMMY) or not r:
   if r: log(r,'Intento fallido de ingreso')
   multibar.security_event('ingreso fallido de propietario','cuenta existente' if r else 'cuenta inexistente',ip)
   raise Stop('Usuario o contraseña incorrectos.',403)
  if not r['active']: raise Stop('Tu acceso está suspendido. Comunícate con el administrador de NEBULA CLUB.',403)
  forgive(*keys)
  with multibar.platform() as c:
   new=open_session(c,r['id'],r['bar_id']); now=int(time.time())
   c.execute('UPDATE owners SET last_login=? WHERE id=?',(now,r['id'])); c.execute('DELETE FROM owner_log WHERE created<?',(now-15552000,))
  log(r,'Ingresó al portal'); return {'ok':True},new,r['bar_id']
 if action=='forgot':
  who=login_of(d.get('login'))
  if not mail_ready(): raise Stop('La recuperación por correo todavía no está activada. Pide al administrador de NEBULA CLUB que restablezca tu contraseña.',503)
  if len(who)<3: raise Stop('Escribe tu correo o usuario.')
  if hit('forgot:'+ip,8,3600): raise Stop('Demasiadas solicitudes. Intenta más tarde.',429)
  if not hit('forgot-who:'+who,3,3600): threading.Thread(target=recover,args=(who,),daemon=True).start()
  return {'ok':True},None,None
 if action in ('reset','verify'):
  if hit('token:'+ip,20,3600): raise Stop('Demasiados intentos. Intenta más tarde.',429)
  if action=='verify':
   with multibar.platform() as c: r=use_token(c,d.get('token',''),'verify'); c.execute('UPDATE owners SET email_verified=1 WHERE id=?',(r['id'],))
   log(r,'Verificó su correo'); return {'ok':True},None,None
  hashed=multibar.hash_password(new_password(d)); kind='reset'
  with multibar.platform() as c:
   if d.get('invite') is True: kind='invite_mail' if c.execute("SELECT 1 FROM owner_tokens WHERE token=? AND kind='invite_mail'",(multibar.digest(str(d.get('token',''))[:100]),)).fetchone() else 'invite'
   r=use_token(c,d.get('token',''),kind); c.execute('UPDATE owners SET password=?,must_change=0,email_verified=MAX(email_verified,?) WHERE id=?',(hashed,1 if kind=='invite_mail' else 0,r['id']))
  forgive('who:'+r['username'],'who:'+r['email']); log(r,'Creó su contraseña con la invitación' if kind!='reset' else 'Cambió la contraseña por correo'); return {'ok':True,'username':r['username']},None,None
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
   import cuentas
   cuentas.note_change('propietario',owner['bar_id'],owner['email'] or owner['username'],['contraseña'],ip)
   forgive('own:%d'%owner['id']); log(owner,'Cambió su contraseña'); return {'ok':True},new,owner['bar_id']
  mail=email_of(d.get('email'))
  if not mail: raise Stop('Escribe un correo.')
  import cuentas
  cuentas.check_free(mail,'propietario',owner['bar_id'],owner['id'])
  try:
   with multibar.platform() as c: c.execute('UPDATE owners SET email=?,email_verified=0 WHERE id=?',(mail,owner['id'])); c.execute('DELETE FROM owner_tokens WHERE owner_id=?',(owner['id'],))
  except sqlite3.IntegrityError: raise Stop('No se puede usar ese correo.',409)
  log(owner,'Cambió su correo'); cuentas.note_change('propietario',owner['bar_id'],mail,['email'],ip); return {'ok':True},None,None
 if owner['must_change']: raise Stop('Primero crea tu contraseña.',403)
 if action in ('domiciliario','domiciliario_cancelar','domiciliario_asignar'):
  if hit('courier:%d'%owner['bar_id'],40,3600): raise Stop('Demasiadas solicitudes. Espera unos minutos.',429)
  out={'domiciliario':mensajeros.ask,'domiciliario_cancelar':mensajeros.withdraw,'domiciliario_asignar':mensajeros.assign}[action](owner,d); log(owner,{'domiciliario':'Solicitó un domiciliario','domiciliario_cancelar':'Canceló una solicitud de domiciliario','domiciliario_asignar':'Asignó un domiciliario'}[action]); return out,None,None
 if action=='pay':
  if hit('pay:%d'%owner['bar_id'],12,3600): raise Stop('Demasiados intentos de pago. Espera una hora.',429)
  out=billing.checkout(owner['bar_id'],d.get('plan'),d.get('cycle'),owner['email'],base_url()+'/propietarios'); log(owner,'Inició un pago',out['reference']); return out,None,None
 if action=='pay_nequi':
  if hit('pay:%d'%owner['bar_id'],12,3600): raise Stop('Demasiados intentos de pago. Espera una hora.',429)
  out=billing.nequi_start(owner['bar_id'],d.get('phone'),d.get('amount')); log(owner,'Pidió pagar con Nequi',out['reference']); return out,None,None
 if action=='pay_nequi_state': return billing.nequi_state(owner['bar_id'],d.get('reference')),None,None
 if action=='pay_nequi_cancel':
  if hit('paycheck:%d'%owner['bar_id'],30,3600): raise Stop('Espera unos minutos para intentar de nuevo.',429)
  out=billing.nequi_cancel(owner['bar_id'],d.get('reference')); log(owner,'Pidió cancelar un cobro de Nequi',out['reference']); return out,None,None
 if action=='pay_check':
  if hit('paycheck:%d'%owner['bar_id'],30,3600): raise Stop('Espera unos minutos para consultar de nuevo.',429)
  return billing.returned(owner['bar_id'],str(d.get('id',''))),None,None
 if action=='brand':
  if 'configuracion' not in owner['perms']: raise Stop('Tu cuenta no tiene permiso para cambiar la configuración.',403)
  bar=multibar.get(owner['bar_id']); data=multibar.fields({k:d[k] for k in ('name','welcome','address','city','phone','color1','color2','logo') if k in d},bar)   # el bar sale de la sesión
  with multibar.platform() as c: c.execute('UPDATE bars SET %s WHERE id=?'%','.join(k+'=?' for k in data),list(data.values())+[bar['id']]); multibar.audit(c,bar['id'],'El propietario cambió la marca',data['name'])
  multibar.renamed(bar['id'],bar['name'],data['name'])
  log(owner,'Cambió nombre, logo o datos del bar'); return {'ok':True},None,None
 if action=='verify_send':
  if not owner['email']: raise Stop('Primero registra tu correo.')
  if owner['email_verified']: return {'ok':True},None,None
  if not mail_ready(): raise Stop('El envío de correos todavía no está activado en NEBULA CLUB.',503)
  if hit('verify:%d'%owner['id'],4,3600): raise Stop('Ya enviamos varios correos. Intenta en una hora.',429)
  with multibar.platform() as c: link=base_url()+'/propietarios#verificar='+new_token(c,owner,'verify',VERIFY)
  if not send_mail(owner['email'],owner['name'],'Confirma tu correo en NEBULA CLUB','Confirma este correo para poder recuperar tu contraseña cuando lo necesites. El enlace vence en 24 horas.','Confirmar correo',link): raise Stop('No se pudo enviar el correo. Intenta más tarde.',502)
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
def data_of(d,old=None):
 bar=multibar.get(d['bar']) if type(d.get('bar')) is int else None
 if not bar: raise Stop('Elige el establecimiento.',404)
 name=multibar.clean(d.get('name'),50); user=login_of(d.get('username')) or (old['username'] if old else username_for(login_of(d.get('email')).split('@')[0]))
 if len(name)<3: raise Stop('Escribe el nombre del propietario.')
 if not re.fullmatch(r'[a-z0-9._-]{3,30}',user) or user==multibar.super_user(): raise Stop('El usuario debe tener de 3 a 30 letras o números, sin espacios, y no puede ser el del superadministrador.')
 if not isinstance(d.get('perms'),list): raise Stop('Elige los permisos.')
 import cuentas
 mail=email_of(d.get('email')) if old and not old['email'] else cuentas.required(d.get('email')); cuentas.check_free(mail,'propietario',old['bar_id'] if old else 0,old['id'] if old else -1)
 return bar,{'bar_id':bar['id'],'name':name,'username':user,'email':mail,'perms':','.join(p for p in PERMS if p in d['perms'])}
def onboard(d,init_bar):
 """Alta completa de un establecimiento: bar, plan, propietario e invitación. Todo se valida antes de crear."""
 name=multibar.clean(d.get('owner_name'),50); mail=email_of(d.get('owner_email')); user=login_of(d.get('owner_username')); info=multibar.fields(d)
 if len(name)<3: raise Stop('Escribe el nombre del propietario.')
 if user and (not re.fullmatch(r'[a-z0-9._-]{3,30}',user) or user==multibar.super_user()): raise Stop('El usuario debe tener de 3 a 30 letras o números, sin espacios.')
 if d.get('cycle','mensual') not in billing.CYCLES: raise Stop('Elige mensual o anual.')
 with multibar.platform() as c:
  billing.plan_row(c,d.get('plan'))
  if c.execute("SELECT 1 FROM owners WHERE (username=? AND ?!='') OR (email=? AND ?!='')",(user,user,mail,mail)).fetchone(): raise Stop('Ese usuario o correo ya está en uso por otro propietario.',409)
 import cuentas
 cuentas.check_free(mail); asked=next((r for r in cuentas.requests() if r['id']==d['registro']),None) if type(d.get('registro')) is int else None
 if 'registro' in d and (not asked or asked['email']!=mail or asked['kind']!='propietario'): raise Stop('Esa solicitud ya no está pendiente, o cambiaste su correo.',409)
 got=cuentas.claim(asked['id']) if asked else None
 try: slug=multibar.create_bar(d,init_bar,admin=False)
 except BaseException:
  if got: cuentas.give_back(got)
  raise
 bar=multibar.get(slug); user=user or username_for(slug)
 billing.assign(bar['id'],d['plan'],d.get('cycle','mensual'),d.get('trial') is not False)
 with multibar.platform() as c:
  owner=c.execute('INSERT INTO owners(bar_id,name,username,email,password,perms,created) VALUES(?,?,?,?,?,?,?)',(bar['id'],name,user,mail,multibar.hash_password(secrets.token_urlsafe(32)),','.join(PERMS),int(time.time()))).lastrowid
  multibar.audit(c,bar['id'],'Creó propietario',user)
  if type(d.get('lead')) is int: c.execute("UPDATE leads SET status='cliente' WHERE id=?",(d['lead'],))
 if got:   # ya creó su contraseña al registrarse: entra de una vez, sin invitación
  with multibar.platform() as c: c.execute('UPDATE owners SET password=?,must_change=0,phone=? WHERE id=?',(got['password'],got['phone'],owner)); multibar.audit(c,bar['id'],'Aprobó usuario nuevo','%s · Propietario · por %s'%(mail,multibar.super_user()))
  return {'ok':True,'slug':slug,'bar':bar['id'],'bar_name':info['name'],'ready':True,'email':mail}
 return {'ok':True,'slug':slug,'bar':bar['id'],'bar_name':info['name'],**invite(owner)}
LETTERS='abcdefghjkmnpqrstuvwxyz23456789'   # sin letras ni números que se confundan al dictarlos
def temporary(): return '-'.join(''.join(secrets.choice(LETTERS) for _ in range(4)) for _ in range(3))
def manage(name,d,ip=''):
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
   bar,data=data_of(d,r); data['email_verified']=r['email_verified'] if data['email']==r['email'] else 0
   with multibar.platform() as c:
    c.execute('UPDATE owners SET %s WHERE id=?'%','.join(k+'=?' for k in data),list(data.values())+[r['id']])
    if data['email']!=r['email']: c.execute('DELETE FROM owner_tokens WHERE owner_id=?',(r['id'],))
    multibar.audit(c,bar['id'],'Asignó propietario' if bar['id']!=r['bar_id'] else 'Editó propietario',data['username'])
  elif name in ('owner_password','owner_temp'):
   # Solo se guarda la huella. La clave temporal generada viaja una vez en esta respuesta y no se puede volver a consultar.
   if 'bar' in d and d['bar']!=r['bar_id']: raise Stop('Ese propietario no es de este establecimiento.',409)
   fresh=temporary() if name=='owner_temp' else new_password(d); hashed=multibar.hash_password(fresh)
   with multibar.platform() as c:
    c.execute('UPDATE owners SET password=?,must_change=1 WHERE id=?',(hashed,r['id']))
    multibar.audit(c,r['bar_id'],'Generó contraseña temporal' if name=='owner_temp' else 'Restableció contraseña de propietario','%s · por %s%s'%(r['username'],multibar.super_user(),' · IP '+ip if ip else ''))
   log(r,'Contraseña restablecida','por '+multibar.super_user()); forgive('who:'+r['username'],'who:'+r['email'])
   if name=='owner_temp': return {'ok':True,'password':fresh}
  elif name=='owner_invite': return {'ok':True,**invite(r['id'])}
  elif name=='owner_active':
   on=1 if d.get('active') is True else 0
   with multibar.platform() as c: c.execute('UPDATE owners SET active=? WHERE id=?',(on,r['id'])); multibar.audit(c,r['bar_id'],'Activó propietario' if on else 'Suspendió propietario',r['username'])
  else: raise Stop('No encontrado.',404)
 except sqlite3.IntegrityError: raise Stop('Ese usuario o correo ya está en uso por otro propietario.',409)
 return {'ok':True}
