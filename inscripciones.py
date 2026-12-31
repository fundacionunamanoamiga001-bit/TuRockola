"""Autorregistro de empleados: lo maneja SOLO el súper administrador desde el Control Central.
Genera enlaces; quien los abre deja una solicitud. El tipo que pide es apenas una petición: la cuenta nace cuando el súper administrador
la aprueba y decide el tipo, el rol y el bar. Vive en plataforma.db, en tablas propias; las cuentas aprobadas son las de siempre."""
import functools, re, secrets, sqlite3, time
import cuentas, multibar, owners, perfiles, qr
from multibar import Stop

DONE={'pendiente':'Pendiente de aprobación','creando':'Pendiente de aprobación','aprobada':'Aprobada','rechazada':'Rechazada'}
OFF='Este enlace no está activo. Pide uno nuevo a quien te lo envió.'
MOST=500; KEPT=365*86400   # solicitudes pendientes a la vez · cuánto se guardan las que no terminaron en cuenta

def setup():
 with multibar.platform() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS inscripcion_enlaces(id INTEGER PRIMARY KEY AUTOINCREMENT,token TEXT NOT NULL UNIQUE,name TEXT NOT NULL,bar_id INTEGER NOT NULL DEFAULT 0,active INTEGER NOT NULL DEFAULT 1,created INTEGER NOT NULL);
  CREATE TABLE IF NOT EXISTS inscripciones(id INTEGER PRIMARY KEY AUTOINCREMENT,enlace INTEGER NOT NULL,ticket TEXT NOT NULL UNIQUE,status TEXT NOT NULL DEFAULT 'pendiente' CHECK(status IN ('pendiente','creando','aprobada','rechazada')),
   names TEXT NOT NULL,surnames TEXT NOT NULL,document TEXT NOT NULL,phone TEXT NOT NULL,email TEXT NOT NULL DEFAULT '',username TEXT NOT NULL,password TEXT NOT NULL,asked TEXT NOT NULL,bar_id INTEGER NOT NULL DEFAULT 0,created INTEGER NOT NULL,
   decided INTEGER NOT NULL DEFAULT 0,actor TEXT NOT NULL DEFAULT '',result TEXT NOT NULL DEFAULT '',reason TEXT NOT NULL DEFAULT '',usuario INTEGER NOT NULL DEFAULT 0);
  -- La propia base impide dos solicitudes pendientes con el mismo documento, usuario o correo.
  CREATE UNIQUE INDEX IF NOT EXISTS inscripciones_doc ON inscripciones(document) WHERE status IN ('pendiente','creando');
  CREATE UNIQUE INDEX IF NOT EXISTS inscripciones_user ON inscripciones(username) WHERE status IN ('pendiente','creando');
  CREATE UNIQUE INDEX IF NOT EXISTS inscripciones_mail ON inscripciones(email) WHERE status IN ('pendiente','creando') AND email!='';''')
  c.execute("UPDATE inscripciones SET status='pendiente' WHERE status='creando'"); c.execute("DELETE FROM inscripciones WHERE status IN ('pendiente','rechazada') AND created<?",(int(time.time())-KEPT,))   # si el servidor se reinició a mitad de una aprobación
def link(c,token):
 token=str(token or '')
 return c.execute('SELECT * FROM inscripcion_enlaces WHERE token=?',(token,)).fetchone() if re.fullmatch(r'[A-Za-z0-9_-]{16,40}',token) else None
picture=functools.lru_cache(maxsize=256)(qr.svg)
def bar_name(i):
 b=multibar.get(i) if i else None; return b['name'] if b and b['status']!='archived' else ''

# ---------- la persona que se registra ----------
def public(token):
 with multibar.platform() as c: r=link(c,token)
 if not r or not r['active']: raise Stop(OFF,404)
 return {'bar':bar_name(r['bar_id']),'types':[[k,v] for k,v in cuentas.TYPES.items()],'min':cuentas.MIN}
def words(v,label):
 v=re.sub(r'\s+',' ',multibar.clean(v,40)).strip()
 if len(v)<2 or not re.fullmatch(r"[^\W\d_]+(?:[ .'’-]+[^\W\d_]+)*\.?",v): raise Stop('Escribe tus %s, solo con letras.'%label)
 return v
def taken(username,email,found):
 """Usuario y correo no pueden ser de otra cuenta de NEBULA."""
 if username in (multibar.super_user(),multibar.main_account('admin')['username'],'admin','administrador','superadmin','nebula') or any(a['username']==username for a in found): raise Stop('Ese usuario ya está en uso. Elige otro.',409)
 if email and any(a['email']==email for a in found): raise Stop('Ese correo ya lo usa otra cuenta de NEBULA.',409)
def apply(d,ip):
 """Guarda la solicitud con la huella de la contraseña. No crea ninguna cuenta."""
 with multibar.platform() as c: r=link(c,d.get('token'))
 if not r or not r['active']: raise Stop(OFF,404)
 if owners.hit('inscripcion:'+ip,40,3600): raise Stop('Demasiados intentos desde esta conexión. Intenta en una hora.',429)
 asked=d.get('type')
 if asked not in cuentas.TYPES: raise Stop('Elige el tipo de usuario.')
 names,surnames=words(d.get('names'),'nombres'),words(d.get('surnames'),'apellidos')
 document=re.sub(r'[\s.,-]','',str(d.get('document') or '')).upper()
 if not re.fullmatch(r'[A-Z0-9]{5,15}',document) or not re.search(r'\d{4}',document): raise Stop('Escribe un número de documento válido.')
 phone=perfiles.phone_of(d.get('phone'))
 if not phone: raise Stop('Escribe tu teléfono.')
 email=owners.email_of(d.get('email')); username=perfiles.user_of(d.get('username')); password=str(d.get('password') or '')
 cuentas.check_password({'kind':'empleado','email':email},password)
 if password.lower() in (username,document.lower()): raise Stop('La contraseña no puede ser tu usuario ni tu documento.')
 if password!=str(d.get('confirm') or ''): raise Stop('Las dos contraseñas no coinciden.')
 book,found=cuentas.sync(); taken(username,email,found); alive={x['id'] for x in book.values()}; ticket=secrets.token_urlsafe(24); now=int(time.time()); hashed=multibar.hash_password(password)
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); r=link(c,d.get('token'))
  if not r or not r['active']: raise Stop(OFF,404)
  c.execute("DELETE FROM inscripciones WHERE status IN ('pendiente','rechazada') AND created<?",(now-KEPT,))
  if c.execute("SELECT COUNT(*) FROM inscripciones WHERE status='pendiente'").fetchone()[0]>=MOST: raise Stop('Hay muchas solicitudes pendientes. Intenta más tarde.',429)
  same=c.execute("SELECT status,usuario FROM inscripciones WHERE document=? AND status!='rechazada'",(document,)).fetchall()
  if any(x['status']!='aprobada' or x['usuario'] in alive for x in same): raise Stop('Ya hay un registro con ese documento.',409)
  if c.execute("SELECT 1 FROM registros WHERE email=? AND ?!=''",(email,email)).fetchone(): raise Stop('Ya hay una solicitud con ese correo y espera aprobación.',409)
  try: c.execute('INSERT INTO inscripciones(enlace,ticket,names,surnames,document,phone,email,username,password,asked,bar_id,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(r['id'],multibar.digest(ticket),names,surnames,document,phone,email,username,hashed,asked,r['bar_id'],now))
  except sqlite3.IntegrityError: raise Stop('Ya hay una solicitud pendiente con ese documento, usuario o correo.',409)
 return {'ok':True,'ticket':ticket}
def follow(d):
 """Estado de una solicitud, solo para el celular que la envió."""
 with multibar.platform() as c: r=c.execute('SELECT * FROM inscripciones WHERE ticket=?',(multibar.digest(str(d.get('ticket') or '')[:80]),)).fetchone()
 if not r: raise Stop('Solicitud no encontrada.',404)
 out={'status':r['status'] if r['status']!='creando' else 'pendiente','state':DONE[r['status']],'username':r['username'],'email':r['email']}
 if r['status']=='aprobada':
  a=account(r['usuario'])
  if a: out.update(username=a['username'],email=a['email'],enter=door(a),bar=bar_name(a['bar_id']),active=a['active'])
 return out
def account(uid,data=None):
 book,found=data or cuentas.sync(); k=next((k for k,x in book.items() if x['id']==uid),None) if uid else None
 return next((a for a in found if cuentas.key(a)==k),None) if k else None
def door(a):
 """Dónde entra esa cuenta con su usuario, aunque no tenga correo."""
 base='' if a['bar_id']==1 else '/bar/'+multibar.get(a['bar_id'])['slug'] if a['bar_id'] else ''
 return {'propietario':'/propietarios','vendedor':'/vendedores','administrador':base+'/admin','empleado':base+'/pos'}[a['kind']]

# ---------- el súper administrador (su sesión ya se validó) ----------
def waiting():
 with multibar.platform() as c: return c.execute("SELECT COUNT(*) FROM inscripciones WHERE status='pendiente'").fetchone()[0]
def listing():
 import pos
 data=cuentas.sync(); out=[]
 with multibar.platform() as c: links=[dict(r) for r in c.execute('SELECT l.*,(SELECT COUNT(*) FROM inscripciones WHERE enlace=l.id) AS used FROM inscripcion_enlaces l ORDER BY l.active DESC,l.id DESC')]; rows=c.execute("SELECT * FROM inscripciones ORDER BY status='pendiente' DESC,CASE WHEN status='pendiente' THEN created ELSE -decided END LIMIT 500").fetchall()
 for l in links: l['url']=owners.base_url()+'/unirse/'+l['token']; l['qr']=picture(l['url']); l['bar']=bar_name(l['bar_id'])
 titles={l['id']:l['name'] for l in links}
 for r in rows:
  a=account(r['usuario'],data) if r['usuario'] else None
  out.append({**{k:r[k] for k in ('id','status','names','surnames','document','phone','email','username','asked','bar_id','created','decided','actor','result','reason')},'state':DONE[r['status']],'asked_name':cuentas.TYPES.get(r['asked'],r['asked']),'link':titles.get(r['enlace'],'Enlace eliminado'),
   'account':{'kind':a['kind'],'bar':a['bar_id'],'ref':a['ref'],'active':a['active'],'type':cuentas.type_of(a['kind'],a['role']),'bar_name':bar_name(a['bar_id'])} if a else None})
 return {'links':links,'items':out,'types':cuentas.TYPES,'roles':list(pos.ROLES)}
def manage(action,d,ip=''):
 by=multibar.super_user(); tail=' · por %s%s'%(by,' · IP '+ip if ip else ''); now=int(time.time())
 def note(c,bar,text,detail): multibar.audit(c,bar,text,detail+tail)
 if action=='inscripcion_enlace':
  name=multibar.clean(d.get('name'),40); bar=cuentas.bar_of(d['bar'])['id'] if d.get('bar') else 0
  if len(name)<3: raise Stop('Ponle un nombre al enlace.')
  with multibar.platform() as c:
   if c.execute('SELECT COUNT(*) FROM inscripcion_enlaces').fetchone()[0]>=200: raise Stop('Ya hay 200 enlaces. Usa uno de los que tienes.',409)
   i=c.execute('INSERT INTO inscripcion_enlaces(token,name,bar_id,created) VALUES(?,?,?,?)',(secrets.token_urlsafe(15),name,bar,now)).lastrowid; note(c,bar,'Generó enlace de autorregistro de empleados',name)
  return {'ok':True,'id':i}
 if action=='inscripcion_activar':
  on=d.get('active') is True
  with multibar.platform() as c:
   r=c.execute('SELECT * FROM inscripcion_enlaces WHERE id=?',(cuentas.number(d.get('id')),)).fetchone()
   if not r: raise Stop('Enlace no encontrado.',404)
   c.execute('UPDATE inscripcion_enlaces SET active=? WHERE id=?',(1 if on else 0,r['id'])); note(c,r['bar_id'],('Activó' if on else 'Desactivó')+' enlace de autorregistro de empleados',r['name'])
  return {'ok':True}
 if action=='inscripcion_rechazar':
  with multibar.platform() as c:
   c.execute('BEGIN IMMEDIATE'); r=c.execute("SELECT * FROM inscripciones WHERE id=? AND status='pendiente'",(cuentas.number(d.get('id')),)).fetchone()
   if not r: raise Stop('Esa solicitud ya no está pendiente.',404)
   c.execute("UPDATE inscripciones SET status='rechazada',password='',decided=?,actor=?,reason=? WHERE id=?",(now,by,multibar.clean(d.get('reason'),160),r['id'])); note(c,r['bar_id'],'Rechazó usuario por autorregistro','%s %s · %s'%(r['names'],r['surnames'],r['username']))
  return {'ok':True}
 if action=='inscripcion_aprobar': return approve(d,by,note,now)
 raise Stop('No encontrado.',404)
def approve(d,by,note,now):
 """El tipo, el rol y el bar salen SOLO de lo que decide el súper administrador."""
 import pos
 kind=d.get('type'); role=''
 if kind not in cuentas.TYPES: raise Stop('Elige el tipo de usuario.')
 if kind==cuentas.COURIER: kind,role='empleado',cuentas.COURIER
 elif kind=='empleado':
  role=d.get('role')
  if role not in pos.ROLES: raise Stop('Elige el rol.')
 bar=0 if kind=='vendedor' else cuentas.bar_of(d.get('bar'))['id']; name=multibar.clean(d.get('name'),50); username=perfiles.user_of(d.get('username'))
 if len(name)<3: raise Stop('Escribe el nombre completo.')
 with multibar.platform() as c:   # se toma una sola vez: dos aprobaciones a la vez no crean dos cuentas
  c.execute('BEGIN IMMEDIATE'); r=c.execute("SELECT * FROM inscripciones WHERE id=? AND status='pendiente'",(cuentas.number(d.get('id')),)).fetchone()
  if not r: raise Stop('Esa solicitud ya no está pendiente.',404)
  c.execute("UPDATE inscripciones SET status='creando' WHERE id=?",(r['id'],)); r=dict(r)
 try:
  _,found=cuentas.sync(); taken(username,r['email'],found)
  ref=cuentas.add(kind,bar,{'name':name,'email':r['email'],'phone':r['phone'],'role':role,'perms':None,'login':username},r['password'],False,by)
  book,_=cuentas.sync(); uid=book[(kind,bar,ref)]['id']; label=cuentas.type_of(kind,role)+(' · '+role if role and role!=cuentas.COURIER else '')+(' · '+bar_name(bar) if bar else '')
  with multibar.platform() as c: c.execute("UPDATE inscripciones SET status='aprobada',password='',bar_id=?,decided=?,actor=?,result=?,usuario=? WHERE id=?",(bar,now,by,label,uid,r['id'])); note(c,bar,'Aprobó usuario por autorregistro','%s · %s · pidió %s'%(username,label,cuentas.TYPES.get(r['asked'],r['asked'])))
 except BaseException as e:
  with multibar.platform() as c: c.execute("UPDATE inscripciones SET status='pendiente' WHERE id=? AND status='creando'",(r['id'],))
  if isinstance(e,sqlite3.IntegrityError): raise Stop('Ese usuario ya está en uso. Escribe otro.',409)
  raise
 return {'ok':True,'kind':kind,'bar':bar,'ref':ref}
