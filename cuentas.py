"""Un solo directorio de usuarios para toda NEBULA: cada cuenta entra con su correo y su contraseña, desde cualquier página.
No copia las cuentas: siguen donde nacieron (principales, administradores, propietarios, vendedores y empleados de cada bar).
Aquí vive lo común: a quién pertenece cada correo, bloqueos, cambio obligatorio de contraseña y último acceso. Los clientes de los bares no están aquí."""
import contextlib, hmac, json, os, re, secrets, sqlite3, threading, time
import mensajeros, multibar, owners, vendedores, perfiles
from multibar import Stop

KINDS={'super':'Súper administrador','admin':'Administrador principal','administrador':'Administrador','propietario':'Propietario','empleado':'Empleado','vendedor':'Vendedor'}
MAIN=('super','admin'); MOVABLE=('propietario','administrador','empleado','vendedor')
# MENSAJERO se elige como un tipo más, pero es un empleado de UN bar con el rol Mensajero: así lo reconocen domicilios y geolocalización.
COURIER=mensajeros.ROLE; TYPES={**{k:KINDS[k] for k in MOVABLE},COURIER:'Mensajero'}
def type_of(kind,role=''): return TYPES[COURIER] if kind=='empleado' and role==COURIER else KINDS[kind]
# Cada acceso de la pantalla principal deja pasar solo a su tipo de cuenta.
DOORS={'bar':('ADMINISTRAR MI BAR',('propietario','administrador','admin')),'equipo':('EMPLEADOS',('empleado','vendedor')),'maestra':('Súper administrador',('super',))}
WRONG='Correo o contraseña incorrectos.'; WAIT='Demasiados intentos. Espera quince minutos o pide que desbloqueen tu cuenta.'
MIN=10; TRIES=8; WINDOW=900

def setup():
 """Crea el directorio. La primera vez guarda antes una copia de todas las bases que tienen cuentas."""
 with multibar.platform() as c: fresh=not c.execute("SELECT 1 FROM sqlite_master WHERE name='usuarios'").fetchone(); used=c.execute('SELECT (SELECT COUNT(*) FROM owners)+(SELECT COUNT(*) FROM bar_admins)+(SELECT COUNT(*) FROM sellers)+(SELECT COUNT(*) FROM main_accounts)+(SELECT COUNT(*) FROM bars)').fetchone()[0]
 if fresh and used>1 or fresh and os.path.getsize(multibar.path(1))>0: safe_copy()
 with multibar.platform() as c:
  c.executescript("""CREATE TABLE IF NOT EXISTS usuarios(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT NOT NULL,bar_id INTEGER NOT NULL,ref INTEGER NOT NULL,email TEXT NOT NULL DEFAULT '',must_change INTEGER NOT NULL DEFAULT 0,fails INTEGER NOT NULL DEFAULT 0,fail_at INTEGER NOT NULL DEFAULT 0,locked INTEGER NOT NULL DEFAULT 0,last_login INTEGER NOT NULL DEFAULT 0,UNIQUE(kind,bar_id,ref));
  CREATE UNIQUE INDEX IF NOT EXISTS usuarios_correo ON usuarios(email) WHERE email!='';
  CREATE TABLE IF NOT EXISTS super_recovery(id INTEGER PRIMARY KEY CHECK(id=1),code TEXT NOT NULL,created INTEGER NOT NULL);
  -- Cuentas pedidas desde CREAR NUEVA CUENTA. No dan acceso a nada hasta que alguien autorizado las aprueba.
  CREATE TABLE IF NOT EXISTS registros(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT NOT NULL CHECK(kind IN ('propietario','administrador','empleado','vendedor')),role TEXT NOT NULL DEFAULT '',name TEXT NOT NULL,email TEXT NOT NULL UNIQUE,phone TEXT NOT NULL DEFAULT '',bar_text TEXT NOT NULL DEFAULT '',bar_id INTEGER NOT NULL DEFAULT 0,password TEXT NOT NULL,created INTEGER NOT NULL);""")
 sync()
def safe_copy():
 folder=os.path.join(multibar.folder(),'backups','usuarios-'+time.strftime('%Y%m%d-%H%M%S')); os.makedirs(folder,exist_ok=True)
 for name,source in [('plataforma.db',os.path.join(multibar.folder(),'plataforma.db'))]+[('bar-%d.db'%b['id'],multibar.path(b['id'])) for b in multibar.all_bars()]:
  if not os.path.exists(source): continue
  a=sqlite3.connect(source,timeout=15); b=sqlite3.connect(os.path.join(folder,name))
  try: a.backup(b)
  finally: a.close(); b.close()
 print('Copia de seguridad de las cuentas:',folder,flush=True)
@contextlib.contextmanager
def bar_db(bar_id):
 c=sqlite3.connect(multibar.path(bar_id),timeout=15); c.row_factory=sqlite3.Row
 try:
  with multibar.use(bar_id), c: yield c
 finally: c.close()

# ---------- todas las cuentas ----------
def every(missing=None):
 """Cada cuenta de la plataforma, leída de su propia tabla. Con prioridad: si dos tienen el mismo correo, es de la primera."""
 out=[]
 for kind in MAIN:
  r=multibar.main_account(kind); out.append({'kind':kind,'bar_id':1 if kind=='admin' else 0,'ref':0,'name':r['name'],'email':r['email'].lower(),'phone':r['phone'],'username':r['username'],'active':True,'created':0,'last_login':0,'must':None,'role':'','perms':[],'hash':r['password']})
 with multibar.platform() as c:
  for r in c.execute('SELECT * FROM owners ORDER BY id'): out.append({'kind':'propietario','bar_id':r['bar_id'],'ref':r['id'],'name':r['name'],'email':r['email'].lower(),'phone':r['phone'],'username':r['username'],'active':bool(r['active']),'created':r['created'],'last_login':r['last_login'],'must':r['must_change'],'role':'','perms':owners.perms_of(r),'hash':r['password']})
  for r in c.execute('SELECT * FROM bar_admins ORDER BY id'): out.append({'kind':'administrador','bar_id':r['bar_id'],'ref':r['id'],'name':r['name'],'email':r['email'].lower(),'phone':r['phone'],'username':r['username'],'active':bool(r['active']),'created':r['created'],'last_login':0,'must':None,'role':'','perms':[],'hash':r['password']})
  for r in c.execute('SELECT * FROM sellers ORDER BY id'): out.append({'kind':'vendedor','bar_id':0,'ref':r['id'],'name':r['name'],'email':r['email'].lower(),'phone':r['phone'],'username':r['username'],'active':r['status']=='activo','created':r['created'],'last_login':r['last_login'],'must':r['must_change'],'role':'','perms':[],'hash':r['password']})
 for b in multibar.all_bars():
  try:
   with bar_db(b['id']) as c:
    for r in c.execute('SELECT * FROM pos_users ORDER BY id').fetchall(): out.append({'kind':'empleado','bar_id':b['id'],'ref':r['id'],'name':r['full_name'] or r['name'],'sign':r['name'],'email':r['email'].lower(),'phone':r['phone'],'username':r['username'],'active':bool(r['active']),'created':r['created'],'last_login':r['last_login'],'must':None,'role':r['role'],'perms':json.loads(r['perms']),'hash':r['password']})
  except sqlite3.Error as e:
   print('No se pudieron leer los empleados del bar',b['id'],type(e).__name__,flush=True)
   if missing is not None: missing.add(b['id'])
 return out
key=lambda a:(a['kind'],a['bar_id'],a['ref'])
def sync():
 """Pone el directorio al día con las cuentas reales. No duplica: un correo repetido queda solo en la primera cuenta."""
 lost=set(); found=every(lost); taken=set()
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); now={(r['kind'],r['bar_id'],r['ref']):dict(r) for r in c.execute('SELECT * FROM usuarios')}; real={key(a) for a in found}
  for k,r in now.items():
   if k not in real and not (k[0]=='empleado' and k[1] in lost): c.execute('DELETE FROM usuarios WHERE id=?',(r['id'],))
   elif k not in real and r['email']: taken.add(r['email'])
  # Quien ya tenía el correo lo conserva; el súper administrador va siempre primero.
  want={}
  for a in sorted(found,key=lambda a:(a['kind']!='super',not(a['email'] and now.get(key(a),{}).get('email')==a['email']))):
   mail=a['email'] if a['email'] and a['email'] not in taken else ''; want[key(a)]=mail
   if mail: taken.add(mail)
  changed=[k for k,m in want.items() if k not in now or now[k]['email']!=m]
  for k in changed:
   if k in now: c.execute("UPDATE usuarios SET email='' WHERE id=?",(now[k]['id'],))
  for k in changed:
   if k in now: c.execute('UPDATE usuarios SET email=? WHERE id=?',(want[k],now[k]['id']))
   else: c.execute('INSERT INTO usuarios(kind,bar_id,ref,email) VALUES(?,?,?,?)',(*k,want[k]))
  return {(r['kind'],r['bar_id'],r['ref']):dict(r) for r in c.execute('SELECT * FROM usuarios')},found
def check_free(email,kind='',bar_id=0,ref=-1):
 """El correo identifica a una sola cuenta en toda NEBULA."""
 for a in every() if email else []:
  if a['email']==email and key(a)!=(kind,bar_id,ref): raise Stop('Ese correo ya lo usa otra cuenta de NEBULA. Cada cuenta necesita su propio correo.',409)
def required(email):
 email=owners.email_of(email)
 if not email: raise Stop('Escribe el correo: es el usuario con el que se entra a NEBULA.')
 return email
def get(kind,bar_id,ref):
 book,found=sync(); a=next((a for a in found if key(a)==(kind,bar_id,ref)),None)
 if not a: raise Stop('Usuario no encontrado.',404)
 return {**a,'row':book[key(a)]}
def must(kind,bar_id,ref):
 with multibar.platform() as c: r=c.execute('SELECT must_change FROM usuarios WHERE kind=? AND bar_id=? AND ref=?',(kind,bar_id,ref)).fetchone()
 return bool(r and r['must_change'])
def mark(kind,bar_id,ref,on):
 with multibar.platform() as c: c.execute('INSERT INTO usuarios(kind,bar_id,ref,must_change) VALUES(?,?,?,?) ON CONFLICT(kind,bar_id,ref) DO UPDATE SET must_change=excluded.must_change',(kind,bar_id,ref,1 if on else 0))
def seen(kind,bar_id,ref):
 with multibar.platform() as c: c.execute('UPDATE usuarios SET last_login=?,fails=0,locked=0 WHERE kind=? AND bar_id=? AND ref=?',(int(time.time()),kind,bar_id,ref))

# ---------- entrar ----------
def right(a,password):
 import pos
 if a['kind'] in MAIN: return multibar.check_main(a['kind'],password)
 if a['kind']=='empleado':
  with bar_db(a['bar_id']) as c: return pos.right(c,c.execute('SELECT * FROM pos_users WHERE id=?',(a['ref'],)).fetchone(),password)
 return owners.matches(password,a['hash'])
def prove(d,ip,names=False):
 """Comprueba quién es, con límites de intentos. Devuelve la cuenta. Con names, una cuenta antigua sin correo se identifica con su usuario."""
 who=str(d.get('email') or '').strip().lower()[:80]; password=str(d.get('password') or '')[:100]; now=int(time.time())
 if owners.hit('cuentas-ip:'+ip,25,WINDOW): multibar.security_event('demasiados intentos de ingreso','',ip); raise Stop(WAIT,429)
 book,found=sync(); a=None
 if who and multibar.is_main('super',who): a=next(a for a in found if a['kind']=='super')   # su usuario de Railway también sirve: nunca se queda por fuera
 elif '@' in who: a=next((a for a in found if a['email']==who and book[key(a)]['email']==who),None)
 elif names and who:
  if owners.hit('cuentas-who:'+who,TRIES,WINDOW): raise Stop(WAIT,429)
  same=[x for x in found if x['username']==who and x['kind']!='super' and book[key(x)]['locked']<=now][:12]; good=[x for x in same if password and right(x,password)]
  if len(good)>1: raise Stop('Hay más de una cuenta con ese usuario. Pide a tu administrador que te asigne un correo.',409)
  a=good[0] if good else None
  if a: owners.forgive('cuentas-who:'+who)
 else: raise Stop('Escribe tu correo electrónico completo.')
 if not a:
  with multibar.platform() as c: asked=c.execute('SELECT password FROM registros WHERE email=?',(who,)).fetchone()
  mine=owners.matches(password,asked['password'] if asked else owners.DUMMY)
  if owners.hit('cuentas-who:'+who,TRIES,WINDOW): raise Stop(WAIT,429)
  if asked and mine: raise Stop('Tu cuenta ya está registrada y espera aprobación. Apenas la aprueben entras con este correo y esta contraseña.',403)
  multibar.security_event('ingreso fallido','correo sin cuenta',ip); raise Stop(WRONG,403)
 r=book[key(a)]
 if r['locked']>now and a['kind']!='super': raise Stop(WAIT,429)
 if not right(a,password):
  fails=r['fails']+1 if now-r['fail_at']<WINDOW else 1; lock=now+WINDOW if fails>=TRIES and a['kind']!='super' else 0
  with multibar.platform() as c: c.execute('UPDATE usuarios SET fails=?,fail_at=?,locked=? WHERE id=?',(0 if lock else fails,now,lock,r['id'])); multibar.security(c,'cuenta bloqueada por intentos' if lock else 'ingreso fallido',a['email'] or a['username'],ip)
  raise Stop(WRONG,403)
 if not a['active']: raise Stop('Tu cuenta está desactivada. Habla con quien administra tu acceso.',403)
 if a['kind'] in ('propietario','administrador','empleado','admin') and (multibar.get(a['bar_id']) or {}).get('status')=='archived': raise Stop('Este establecimiento está archivado. Comunícate con NEBULA.',403)
 return {**a,'row':r}
def login(d,ip):
 """Correo y contraseña, nada más: ni códigos ni mensajes. Devuelve la cuenta, o {'change':True} si debe crear su contraseña."""
 door=d.get('door')
 if door is not None and door not in list(DOORS): raise Stop('Acceso no válido.')
 a=prove(d,ip)
 if door is not None and a['kind'] not in DOORS[door][1]: raise Stop('Esta cuenta no entra por aquí. Vuelve y elige «%s».'%next(t for t,kinds in DOORS.values() if a['kind'] in kinds),403)
 r=a['row']; password=str(d.get('password') or '')[:100]
 if a['must'] or r['must_change']:
  if d.get('new') is None: return {'change':True,'min':MIN}
  fresh=str(d['new'])
  if fresh==password: raise Stop('La contraseña nueva debe ser distinta de la temporal.')
  set_password(a,fresh,False)
 owners.forgive('cuentas-ip:'+ip); seen(*key(a)); return a
def open_session(a):
 """Abre la sesión en la parte de NEBULA que le toca a esa cuenta. Devuelve (cookie, token, duración, dirección)."""
 token=secrets.token_urlsafe(32); digest=multibar.digest(token); now=int(time.time()); kind=a['kind']
 with multibar.platform() as c:
  if kind=='super': c.execute('DELETE FROM super_sessions WHERE expires<?',(now,)); c.execute('INSERT INTO super_sessions VALUES(?,?)',(digest,now+14400)); return 'superadmin',token,14400,'/super'
  if kind=='propietario': c.execute('UPDATE owners SET last_login=? WHERE id=?',(now,a['ref'])); token=owners.open_session(c,a['ref'],a['bar_id'])
  if kind=='vendedor': c.execute('UPDATE sellers SET last_login=? WHERE id=?',(now,a['ref'])); token=vendedores.open_session(c,a['ref']); vendedores.log(c,a['ref'],a['name'],'Inició sesión')
 if kind=='propietario': owners.log({'id':a['ref'],'bar_id':a['bar_id']},'Ingresó al portal'); return 'propietario',token,owners.SESSION,'/propietarios'
 if kind=='vendedor': return 'vendedor',token,vendedores.SESSION,'/vendedores'
 base='' if a['bar_id']==1 else '/bar/'+multibar.get(a['bar_id'])['slug']
 with bar_db(a['bar_id']) as c:
  if kind=='empleado':
   import pos
   c.execute('DELETE FROM pos_sessions WHERE expires<?',(now,)); c.execute('INSERT INTO pos_sessions VALUES(?,?,?)',(digest,a['ref'],now+43200)); c.execute('UPDATE pos_users SET last_login=? WHERE id=?',(now,a['ref'])); pos.log(c,{'name':a['sign']},'Inició sesión'); return 'pos',token,43200,base+'/pos'
  c.execute('DELETE FROM sessions WHERE expires<?',(now,)); c.execute('INSERT INTO sessions VALUES(?,?)',(digest,now+43200)); c.execute('INSERT OR REPLACE INTO session_who VALUES(?,?)',(digest,a['ref'])); return 'session',token,43200,base+'/admin'

# ---------- contraseñas y sesiones ----------
LETTERS='ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
def check_password(a,p):
 if not MIN<=len(p)<=100: raise Stop('La contraseña debe tener al menos %d caracteres.'%MIN)
 if a['email'] and (a['email'] in p.lower() or p.lower()==a['email'].split('@')[0]): raise Stop('La contraseña no puede ser tu correo.')
 if a['kind'] in MAIN and multibar.check_main('admin' if a['kind']=='super' else 'super',p): raise Stop('El Control Central y el panel del bar deben tener contraseñas distintas.')
def set_password(a,p,force):
 """Solo se guarda la huella. Cierra las sesiones abiertas y quita bloqueos."""
 check_password(a,p); hashed=multibar.hash_password(p); kind=a['kind']; flag=1 if force else 0
 if kind=='empleado':
  with bar_db(a['bar_id']) as c: c.execute('UPDATE pos_users SET password=?,pin=? WHERE id=?',(hashed,'-'+secrets.token_hex(16),a['ref']))
 with multibar.platform() as c:
  if kind in MAIN: multibar.save_main(c,kind,{},p)
  elif kind=='administrador': c.execute('UPDATE bar_admins SET password=? WHERE id=?',(hashed,a['ref']))
  elif kind=='propietario': c.execute('UPDATE owners SET password=?,must_change=? WHERE id=?',(hashed,flag,a['ref']))
  elif kind=='vendedor': c.execute('UPDATE sellers SET password=?,must_change=? WHERE id=?',(hashed,flag,a['ref']))
 mark(kind,a['bar_id'],a['ref'],force and kind not in ('propietario','vendedor')); revoke(a); unlock(a)
def revoke(a):
 kind=a['kind']
 if kind in ('super','propietario','vendedor'):
  with multibar.platform() as c:
   if kind=='super': c.execute('DELETE FROM super_sessions')
   elif kind=='propietario': c.execute('DELETE FROM owner_sessions WHERE owner_id=?',(a['ref'],)); c.execute('DELETE FROM owner_tokens WHERE owner_id=?',(a['ref'],))
   else: c.execute('DELETE FROM seller_sessions WHERE seller=?',(a['ref'],))
  return
 with bar_db(a['bar_id']) as c:
  if kind=='empleado': c.execute('DELETE FROM pos_sessions WHERE user=?',(a['ref'],))
  else: c.execute('DELETE FROM sessions WHERE token IN (SELECT token FROM session_who WHERE who=?) OR token NOT IN (SELECT token FROM session_who)',(a['ref'],)); c.execute('DELETE FROM session_who WHERE who=?',(a['ref'],))
def unlock(a):
 import pos
 with multibar.platform() as c: c.execute('UPDATE usuarios SET fails=0,locked=0 WHERE kind=? AND bar_id=? AND ref=?',key(a))
 for who in {a['email'],a['username']}-{''}:
  owners.forgive('cuentas-who:'+who,'who:'+who,'vend:'+who); pos.denied.pop((a['bar_id'],'ingreso',who),None)

# ---------- gestión general (la sesión del súper administrador ya se validó) ----------
def listing():
 import pos
 book,found=sync(); now=int(time.time()); places={b['id']:b for b in multibar.all_bars()}; bars={i:b['name'] for i,b in places.items()}; out=[]
 with multibar.platform() as c: towns={r['id']:(r['city'],r['status']) for r in c.execute('SELECT id,city,status FROM sellers')}
 for a in found:
  r=book[key(a)]
  perms=['Control total de NEBULA'] if a['kind']=='super' else ['Panel completo de su bar'] if a['kind'] in ('admin','administrador') else [owners.PERMS[p] for p in a['perms']] if a['kind']=='propietario' else [pos.PERMS[p] for p in a['perms'] if p in pos.PERMS] if a['kind']=='empleado' else ['Portal de vendedores']
  if a['role']==COURIER and not perms: perms=['Solo domicilios']
  out.append({'kind':a['kind'],'bar_id':a['bar_id'],'ref':a['ref'],'type':type_of(a['kind'],a['role']),'name':a['name'],'email':a['email'],'phone':a['phone'],'username':a['username'],'role':a['role'],'perms':a['perms'],'perm_names':perms,'bar':bars.get(a['bar_id'],''),'active':a['active'],'locked':r['locked']>now,
   'must_change':bool(a['must'] or r['must_change']),'created':a['created'],'last_login':max(a['last_login'],r['last_login']),'repeated':bool(a['email']) and not r['email'],'fixed':a['kind'] in MAIN,'sign':a.get('sign',''),'demo':bool(r['demo']),'city':towns.get(a['ref'],('',))[0] if a['kind']=='vendedor' else places.get(a['bar_id'],{}).get('city','')})
 with multibar.platform() as c:
  history=[dict(x) for x in c.execute("SELECT a.action,a.detail,a.created,b.name AS bar FROM audit a LEFT JOIN bars b ON b.id=a.bar_id WHERE a.action LIKE '%ontraseña%' OR a.action LIKE '%usuario%' ORDER BY a.id DESC LIMIT 60")]; code=c.execute('SELECT created FROM super_recovery').fetchone()
 return {'items':out,'registros':requests(),'kinds':TYPES,'roles':list(pos.ROLES),'role_perms':pos.ROLES,'pos_perms':pos.PERMS,'owner_perms':owners.PERMS,'history':history,'recovery':code['created'] if code else 0}
def number(v): return v if type(v) is int and v>=0 else -1
def bar_of(v):
 b=multibar.get(v) if type(v) is int else None
 if not b: raise Stop('Elige el bar.',404)
 if b['status']=='archived': raise Stop('Ese bar está archivado. Reactívalo primero.',409)
 return b
def free_username(c,table,email,where='',args=()):
 base=re.sub(r'[^a-z0-9._-]','',email.split('@')[0])[:24]; base=base if len(base)>=3 else 'usuario'
 used={r[0] for r in c.execute('SELECT username FROM %s %s'%(table,where),args)}|{multibar.super_user(),multibar.main_account('admin')['username']}
 return next(u for u in [base]+[base+str(i) for i in range(2,9999)] if u not in used)
def username_for(kind,email,bar_id=0,c=None):
 """Usuario interno de una cuenta nueva: nadie lo escribe, se entra con el correo."""
 if kind=='empleado': return free_username(c,'pos_users',email)
 if kind=='administrador': return free_username(c,'bar_admins',email,'WHERE bar_id=?',(bar_id,))
 return free_username(c,'owners' if kind=='propietario' else 'sellers',email)
def add(kind,bar_id,v,hashed,force,by='Súper administrador'):
 """Crea la cuenta en su tabla y devuelve su número."""
 import pos
 now=int(time.time()); flag=1 if force else 0
 if kind=='empleado':
  role=v.get('role') if v.get('role') in pos.ROLES else 'mesero'; perms=v['perms'] if isinstance(v.get('perms'),list) else pos.ROLES[role]
  with bar_db(bar_id) as c:
   sign=v['name'][:40]
   if sign.lower() in ('administrador','sistema') or any(r['name'].lower()==sign.lower() for r in c.execute('SELECT name FROM pos_users')): raise Stop('Ya hay un empleado con ese nombre en ese bar. Agrega un apellido.',409)
   ref=c.execute('INSERT INTO pos_users(name,full_name,username,role,perms,pin,password,created,phone,email) VALUES(?,?,?,?,?,?,?,?,?,?)',(sign,v['name'],v.get('login') or username_for(kind,v['email'],bar_id,c),role,json.dumps([p for p in pos.PERMS if p in perms]),'-'+secrets.token_hex(16),hashed,now,v['phone'],v['email'])).lastrowid
   pos.log(c,{'name':by},'Creó empleado','%s · %s'%(sign,role))
 else:
  if kind=='propietario': perfiles.free_name(bar_id,v['name'])
  with multibar.platform() as c:
   user=v.get('login') or username_for(kind,v['email'],bar_id,c)
   if kind=='administrador': ref=c.execute('INSERT INTO bar_admins(bar_id,name,username,password,created,phone,email) VALUES(?,?,?,?,?,?,?)',(bar_id,v['name'],user,hashed,now,v['phone'],v['email'])).lastrowid
   elif kind=='propietario':
    perms=v['perms'] if isinstance(v.get('perms'),list) else list(owners.PERMS)
    ref=c.execute('INSERT INTO owners(bar_id,name,username,email,password,perms,must_change,created,phone) VALUES(?,?,?,?,?,?,?,?,?)',(bar_id,v['name'],user,v['email'],hashed,','.join(p for p in owners.PERMS if p in perms),flag,now,v['phone'])).lastrowid
   else: ref=c.execute('INSERT INTO sellers(name,username,phone,email,password,must_change,created) VALUES(?,?,?,?,?,?,?)',(v['name'],user,v['phone'],v['email'],hashed,flag,now)).lastrowid
 mark(kind,bar_id,ref,force and kind in ('administrador','empleado')); return ref
def busy_seller(c,ref): return any(c.execute('SELECT 1 FROM %s WHERE seller=?'%t,(ref,)).fetchone() for t in ('seller_prospects','seller_affiliations','seller_commissions','seller_payouts'))
def remove(a):
 """Borra solo la cuenta. Las ventas, los registros y el historial que firmó se conservan."""
 kind,ref=a['kind'],a['ref']
 if kind in MAIN: raise Stop('La cuenta principal no se puede eliminar.',409)
 if kind=='vendedor':
  with multibar.platform() as c:
   if busy_seller(c,ref): raise Stop('Ese vendedor tiene bares o comisiones registradas. Desactívalo: así no se pierde el historial.',409)
 revoke(a)
 if kind=='empleado':
  with bar_db(a['bar_id']) as c: c.execute('DELETE FROM pos_users WHERE id=?',(ref,)); c.execute("DELETE FROM profile_photos WHERE kind='empleado' AND ref=?",(str(ref),))
  return
 with multibar.platform() as c: c.execute('DELETE FROM %s WHERE id=?'%perfiles.TABLE[kind],(ref,)); c.execute('DELETE FROM profile_photos WHERE kind=? AND ref=?',(kind,str(ref)))
def photo_db(kind,bar_id): return bar_db(bar_id) if kind=='empleado' else multibar.platform()
def temporary(): return owners.temporary()
def manage(action,d,ip=''):
 by=' · por %s%s'%(multibar.super_user(),' · IP '+ip if ip else '')
 def note(bar_id,text,detail):
  with multibar.platform() as c: multibar.audit(c,bar_id or 0,text,detail+by)
 if action in ('usuario_crear','usuario_aprobar') and d.get('kind')==COURIER: d={**d,'kind':'empleado','role':COURIER,'perms':None}
 if action=='usuario_codigo':
  code='-'.join(''.join(secrets.choice(LETTERS) for _ in range(4)) for _ in range(5))
  with multibar.platform() as c: c.execute('INSERT OR REPLACE INTO super_recovery VALUES(1,?,?)',(multibar.digest(code),int(time.time())))
  note(0,'Generó código de recuperación del superusuario','código nuevo'); return {'ok':True,'code':code}
 if action=='usuario_crear':
  kind=d.get('kind')
  if kind not in MOVABLE: raise Stop('Elige el tipo de usuario.')
  bar_id=0 if kind=='vendedor' else bar_of(d.get('bar'))['id']; v=person(d); check_free(v['email'])
  v.update(role=d.get('role'),perms=d.get('perms')); p=temporary() if d.get('generate') is True else str(d.get('password') or ''); check_password({'kind':kind,'email':v['email']},p)
  ref=add(kind,bar_id,v,multibar.hash_password(p),d.get('force') is not False); sync(); note(bar_id,'Creó usuario','%s · %s'%(v['email'],type_of(kind,v['role']))); return {'ok':True,'kind':kind,'ref':ref,'bar':bar_id,**({'password':p} if d.get('generate') is True else {})}
 if action=='usuario_aprobar': return approve(d,multibar.super_user(),ip)
 if action=='usuario_rechazar': return reject(d.get('id'),multibar.super_user(),ip)
 a=get(str(d.get('kind')),number(d.get('bar')),number(d.get('ref'))); kind=a['kind']; label=a['email'] or a['username']
 if kind=='super' and action not in ('usuario_sesiones','usuario_desbloquear'): raise Stop('Tu propia cuenta se cambia en EDITAR PERFIL, con tu contraseña actual.',409)
 if action=='usuario_editar':
  v=person(d,a); check_free(v['email'],*key(a)); fields={'full_name' if kind=='empleado' else 'name':v['name'],'phone':v['phone'],'email':v['email']}
  if kind=='empleado':
   import pos
   role=d.get('role') if d.get('role') in pos.ROLES else a['role']; perms=d['perms'] if isinstance(d.get('perms'),list) else a['perms']
   with bar_db(a['bar_id']) as c: perfiles.save(c,kind,a['ref'],fields,own=False); c.execute('UPDATE pos_users SET role=?,perms=? WHERE id=?',(role,json.dumps([p for p in pos.PERMS if p in perms]),a['ref']))
  else:
   with multibar.platform() as c:
    perfiles.save(c,kind,0 if kind=='admin' else a['ref'],fields,own=False)
    if kind=='propietario' and isinstance(d.get('perms'),list): c.execute('UPDATE owners SET perms=? WHERE id=?',(','.join(p for p in owners.PERMS if p in d['perms']),a['ref']))
  sync(); note(a['bar_id'],'Editó usuario','%s%s'%(v['email'],' (antes %s)'%label if label!=v['email'] else '')); return {'ok':True}
 if action=='usuario_clave':
  if not a['row']['email']: raise Stop('Primero asígnale un correo que no use otra cuenta: con él va a entrar.',409)
  p=temporary() if d.get('generate') is True else str(d.get('password') or ''); force=d.get('force') is not False; set_password(a,p,force)
  note(a['bar_id'],'Generó contraseña temporal' if d.get('generate') is True else 'Restableció contraseña',label+(' · debe cambiarla al entrar' if force else ''))
  if kind=='propietario': owners.log({'id':a['ref'],'bar_id':a['bar_id']},'Contraseña restablecida','por '+multibar.super_user())
  return {'ok':True,**({'password':p} if d.get('generate') is True else {})}
 if action=='usuario_forzar':
  if not a['row']['email']: raise Stop('Primero asígnale un correo.',409)
  on=d.get('on') is True
  if kind in ('propietario','vendedor'):
   with multibar.platform() as c: c.execute('UPDATE %s SET must_change=? WHERE id=?'%perfiles.TABLE[kind],(1 if on else 0,a['ref']))
  else: mark(*key(a),on)
  if on: revoke(a)
  note(a['bar_id'],'Pidió cambiar la contraseña' if on else 'Quitó el cambio de contraseña obligatorio',label); return {'ok':True}
 if action=='usuario_sesiones': revoke(a); note(a['bar_id'],'Cerró las sesiones de un usuario',label); return {'ok':True}
 if action=='usuario_desbloquear': unlock(a); note(a['bar_id'],'Desbloqueó usuario',label); return {'ok':True}
 if kind in MAIN: raise Stop('La cuenta principal no se puede desactivar, mover ni eliminar.',409)
 if action=='usuario_estado':
  on=d.get('active') is True
  if kind=='empleado':
   with bar_db(a['bar_id']) as c: c.execute('UPDATE pos_users SET active=? WHERE id=?',(1 if on else 0,a['ref']))
  else:
   with multibar.platform() as c: c.execute('UPDATE %s SET %s=? WHERE id=?'%(perfiles.TABLE[kind],'status' if kind=='vendedor' else 'active'),(('activo' if on else 'inactivo') if kind=='vendedor' else 1 if on else 0,a['ref']))
  if on: unlock(a)
  else: revoke(a)
  note(a['bar_id'],'Reactivó usuario' if on else 'Desactivó usuario',label); return {'ok':True}
 if action=='usuario_eliminar': remove(a); sync(); note(a['bar_id'],'Eliminó usuario','%s · %s · %s'%(a['name'],label,KINDS[kind])); return {'ok':True}
 if action=='usuario_mover':
  import pos
  to=d.get('to_kind') or kind; role=COURIER if to==COURIER else d.get('role') if to==kind=='empleado' and a['role']==COURIER and d.get('role') in pos.ROLES else ''
  if to==COURIER: to='empleado'
  if to not in MOVABLE: raise Stop('Elige el tipo de usuario.')
  bar_id=0 if to=='vendedor' else bar_of(d.get('to_bar'))['id']
  if role==a['role']: role=''
  if (to,bar_id)==(kind,a['bar_id']) and role:   # mismo empleado y mismo bar: solo entra o sale del rol Mensajero
   with bar_db(bar_id) as c: c.execute('UPDATE pos_users SET role=?,perms=? WHERE id=?',(role,json.dumps(pos.ROLES[role]),a['ref'])); pos.log(c,{'name':multibar.super_user()},'Cambió el rol de un empleado','%s · %s'%(a.get('sign') or a['name'],role))
   revoke(a); note(bar_id,'Cambió tipo o bar de un usuario','%s: %s → %s'%(label,type_of(kind,a['role']),type_of(to,role))); return {'ok':True,'kind':to,'bar':bar_id,'ref':a['ref'],'role':role}
  if (to,bar_id)==(kind,a['bar_id']): raise Stop('Ya tiene ese tipo y ese bar.')
  if not a['email']: raise Stop('Primero asígnale un correo.',409)
  if not a['hash']: raise Stop('Primero genérale una contraseña: la que tiene es de un sistema anterior.',409)
  if to==kind=='administrador':   # mismo tipo: la cuenta conserva su número, solo cambia de bar
   with multibar.platform() as c:
    user=a['username'] if not c.execute('SELECT 1 FROM bar_admins WHERE bar_id=? AND username=?',(bar_id,a['username'])).fetchone() else free_username(c,'bar_admins',a['email'],'WHERE bar_id=?',(bar_id,))
    c.execute('UPDATE bar_admins SET bar_id=?,username=? WHERE id=?',(bar_id,user,a['ref']))
   revoke(a); ref=a['ref']
  elif to==kind=='propietario':
   perfiles.free_name(bar_id,a['name'])
   with multibar.platform() as c: c.execute('UPDATE owners SET bar_id=? WHERE id=?',(bar_id,a['ref']))
   ref=a['ref']
  else:
   if kind=='vendedor':
    with multibar.platform() as c:
     if busy_seller(c,a['ref']): raise Stop('Ese vendedor tiene bares o comisiones registradas: conserva su cuenta y crea otra con otro correo.',409)
   with photo_db(kind,a['bar_id']) as c: pic=c.execute('SELECT data FROM profile_photos WHERE kind=? AND ref=?',(kind,str(a['ref']))).fetchone()
   same=to==kind and not role; ref=add(to,bar_id,{**a,'role':a['role'] if same else role or d.get('role'),'perms':a['perms'] if same else None},a['hash'],bool(a['must'] or a['row']['must_change']))
   if pic:
    with photo_db(to,bar_id) as c: perfiles.set_photo(c,to,ref,bytes(pic['data']))
   if not a['active']:
    with photo_db(to,bar_id) as c: c.execute('UPDATE %s SET %s WHERE id=?'%(perfiles.TABLE[to],"status='inactivo'" if to=='vendedor' else 'active=0'),(ref,))
   remove(a)
  # El número de la cuenta en el directorio de NEBULA es el mismo antes y después, con su último acceso y sus marcas.
  with multibar.platform() as c: c.execute('DELETE FROM usuarios WHERE kind=? AND bar_id=? AND ref=? AND id!=?',(to,bar_id,ref,a['row']['id'])); c.execute('INSERT OR REPLACE INTO usuarios(id,kind,bar_id,ref,email,must_change,last_login,demo) VALUES(?,?,?,?,?,?,?,?)',(a['row']['id'],to,bar_id,ref,'',1 if to in ('administrador','empleado') and (a['must'] or a['row']['must_change']) else 0,a['row']['last_login'],a['row']['demo']))
  sync(); now=get(to,bar_id,ref)['role']; name=lambda k,b,r:type_of(k,r)+(' de '+multibar.get(b)['name'] if b else ''); note(bar_id,'Cambió tipo o bar de un usuario','%s: %s → %s'%(label,name(kind,a['bar_id'],a['role']),name(to,bar_id,now))); return {'ok':True,'kind':to,'bar':bar_id,'ref':ref,'role':now}
 raise Stop('No encontrado.',404)
def person(d,old=None):
 old=old or {}; name=multibar.clean(d.get('name',old.get('name','')),50)
 if len(name)<3: raise Stop('Escribe el nombre completo.')
 return {'name':name,'email':required(d.get('email',old.get('email',''))),'phone':perfiles.phone_of(d.get('phone',old.get('phone','')))}
def recover_super(d,ip):
 """Recuperación del súper administrador sin entrar a Railway: con el código de un solo uso que él mismo guardó."""
 if owners.hit('recuperar:'+ip,5,WINDOW): raise Stop('Demasiados intentos. Espera quince minutos.',429)
 code=str(d.get('code') or '').strip().upper()[:40]
 with multibar.platform() as c: r=c.execute('SELECT code FROM super_recovery').fetchone()
 if not hmac.compare_digest(multibar.digest(code),r['code'] if r else '0'*64): multibar.security_event('código de recuperación incorrecto','',ip); raise Stop('Ese código no es válido o ya se usó.',403)
 set_password(get('super',0,0),str(d.get('password') or ''),False)
 with multibar.platform() as c: c.execute('DELETE FROM super_recovery'); multibar.security(c,'recuperó el acceso del superadministrador','con código',ip); multibar.audit(c,0,'Restableció contraseña del súper administrador','con código de recuperación · IP '+ip)
 owners.forgive('recuperar:'+ip); return {'ok':True}

# ---------- crear cuenta nueva: la persona la pide y alguien autorizado la aprueba ----------
def bar_named(text):
 """El bar que escribió la persona, si coincide exacto con uno. Nunca se le dice si existe."""
 slug=multibar.slugify(text); return next((b['id'] for b in multibar.all_bars() if b['status']!='archived' and slug and slug in (b['slug'],multibar.slugify(b['name']))),0)
def register(d,ip):
 """Guarda la solicitud con la huella de la contraseña. El tipo pedido es solo una petición: no da permisos y nunca puede ser súper administrador."""
 import pos
 kind=d.get('kind')
 if kind not in MOVABLE:
  if kind in MAIN: multibar.security_event('intento de registro como súper administrador','',ip)
  raise Stop('Elige el tipo de usuario.',403 if kind in MAIN else 400)
 v=person(d); password=str(d.get('password') or ''); check_password({'kind':kind,'email':v['email']},password)
 if password!=str(d.get('confirm') or ''): raise Stop('Las dos contraseñas no coinciden.')
 text='' if kind=='vendedor' else multibar.clean(d.get('bar'),60); role=(d.get('role') if d.get('role') in pos.ROLES and d.get('role')!='administrador' else 'mesero') if kind=='empleado' else ''
 if kind!='vendedor' and len(text)<3: raise Stop('Escribe el nombre del bar.')
 if owners.hit('registro:'+ip,10,3600): raise Stop('Demasiados registros desde esta conexión. Intenta en una hora.',429)
 check_free(v['email']); now=int(time.time()); hashed=multibar.hash_password(password)
 try:
  with multibar.platform() as c:
   c.execute('DELETE FROM registros WHERE created<?',(now-7776000,))
   if c.execute('SELECT COUNT(*) FROM registros').fetchone()[0]>=1000: raise Stop('Hay muchas solicitudes pendientes. Intenta más tarde.',429)
   c.execute('INSERT INTO registros(kind,role,name,email,phone,bar_text,bar_id,password,created) VALUES(?,?,?,?,?,?,?,?,?)',(kind,role,v['name'],v['email'],v['phone'],text,bar_named(text) if text else 0,hashed,now))
 except sqlite3.IntegrityError: raise Stop('Ya hay una solicitud con ese correo y espera aprobación.',409)
 return {'ok':True}
def requests(bar_id=None):
 """Solicitudes pendientes, sin la huella. Con bar_id, solo los empleados que pidieron entrar a ese bar."""
 with multibar.platform() as c: return [{k:r[k] for k in ('id','kind','role','name','email','phone','bar_text','bar_id','created')}|{'type':KINDS[r['kind']]} for r in c.execute('SELECT * FROM registros ORDER BY id') if bar_id is None or r['kind']=='empleado' and r['bar_id']==bar_id]
def claim(ref,bar_id=None):
 """Toma la solicitud una sola vez: dos aprobaciones a la vez no crean dos cuentas."""
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT * FROM registros WHERE id=?',(number(ref),)).fetchone()
  if not r or bar_id is not None and (r['kind']!='empleado' or r['bar_id']!=bar_id): raise Stop('Esa solicitud ya no está pendiente.',404)
  c.execute('DELETE FROM registros WHERE id=?',(r['id'],)); return dict(r)
def give_back(r):
 with multibar.platform() as c: c.execute('INSERT OR IGNORE INTO registros(%s) VALUES(%s)'%(','.join(r),','.join('?'*len(r))),list(r.values()))
def approve(d,by,ip='',bar_id=None,boss=True):
 """Crea la cuenta con el tipo y el bar que decide quien aprueba. Con bar_id, solo empleados de ese bar; boss dice si puede nombrar administradores del POS."""
 import pos
 r=claim(d.get('id'),bar_id)
 try:
  kind='empleado' if bar_id is not None else d.get('kind') or r['kind']
  if kind not in MOVABLE: raise Stop('Elige el tipo de usuario.')
  bar=bar_id if bar_id is not None else 0 if kind=='vendedor' else bar_of(d.get('bar'))['id']; role=d.get('role') or r['role'] or 'mesero'
  if kind=='empleado' and role not in pos.ROLES: raise Stop('Elige el rol.')
  if role=='administrador' and not boss: raise Stop('Solo el propietario nombra administradores.',403)
  v=person({'name':d.get('name') or r['name'],'email':r['email'],'phone':r['phone']}); check_free(v['email']); v.update(role=role,perms=None)
  ref=add(kind,bar,v,r['password'],False,by)
 except BaseException: give_back(r); raise
 sync()
 with multibar.platform() as c: multibar.audit(c,bar,'Aprobó usuario nuevo','%s · %s · por %s%s'%(v['email'],KINDS[kind],by,' · IP '+ip if ip else ''))
 if owners.mail_ready(): threading.Thread(target=owners.send_mail,args=(v['email'],v['name'],'Tu cuenta de NEBULA CLUB está lista','Aprobamos tu cuenta. Entra con este correo y la contraseña que creaste.','Entrar',owners.base_url()+'/entrar'),daemon=True).start()
 return {'ok':True,'kind':kind,'ref':ref,'bar':bar}
def reject(ref,by,ip='',bar_id=None):
 r=claim(ref,bar_id)
 with multibar.platform() as c: multibar.audit(c,r['bar_id'],'Rechazó usuario nuevo','%s · %s · por %s%s'%(r['email'],KINDS[r['kind']],by,' · IP '+ip if ip else ''))
 return {'ok':True}

# ---------- nuevas credenciales para una cuenta que ya existe ----------
def note_change(kind,bar_id,label,changed,ip=''):
 """Deja constancia de un cambio de acceso hecho por el dueño de la cuenta. Nunca guarda contraseñas."""
 what=[{'email':'correo','username':'usuario'}.get(x,x) for x in changed if x in ('email','username','contraseña')]
 if not what: return
 with multibar.platform() as c: multibar.audit(c,bar_id or 0,'Cambió su correo o contraseña','%s · %s · %s%s'%(label,KINDS[kind],', '.join(what),' · IP '+ip if ip else ''))
def renew(d,ip):
 """Correo nuevo, contraseña nueva o ambos, con la contraseña actual. Cambia la misma cuenta: bar, permisos, ventas e historial no se tocan."""
 a=prove(d,ip,names=True); kind,bar_id,ref=key(a); mail=owners.email_of(d.get('new_email')); fresh=str(d.get('new_password') or '')
 if mail==a['email']: mail=''
 if not mail and not a['row']['email']: raise Stop('Escribe un correo que no use otra cuenta: con él vas a entrar.')
 if not mail and not fresh: raise Stop('Escribe un correo nuevo, una contraseña nueva o los dos.')
 if fresh!=str(d.get('confirm') or ''): raise Stop('Las dos contraseñas no coinciden.')
 if fresh: check_password({**a,'email':mail or a['email']},fresh)
 data={'current':str(d.get('password') or '')[:100],**({'email':mail} if mail else {}),**({'password':fresh} if fresh else {})}
 with (bar_db(bar_id) if kind=='empleado' else multibar.platform()) as c: _,changed=perfiles.save(c,kind,ref,data)
 if fresh and kind not in ('propietario','vendedor'): mark(kind,bar_id,ref,False)
 revoke(a); unlock(a); sync(); owners.forgive('cuentas-ip:'+ip); note_change(kind,bar_id,(mail or a['email'])+(' (antes %s)'%(a['email'] or a['username']) if mail else ''),changed,ip)
 if kind=='super': multibar.security_event('cambió el acceso del superadministrador','desde la página de entrada',ip)
 if kind=='propietario': owners.log({'id':ref,'bar_id':bar_id},'Cambió sus datos de acceso')
 return {'ok':True,'email':mail or a['email']}
