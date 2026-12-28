"""Edición de perfiles para todos: superadministrador, administradores, propietarios, vendedores, empleados y clientes, y los datos de cada bar.
La cuenta sale SIEMPRE de la sesión, nunca de lo que envía el navegador. Solo se leen los campos de FIELDS: un rol, un permiso o un bar enviados se ignoran.
Las fotos quedan en la base (la de la plataforma o la del bar) y solo viajan dentro de la ficha de quien puede verla."""
import base64, re, sqlite3, time
import multibar, owners, vendedores
from multibar import Stop, clean

MAX_PHOTO=90000
USER=('username','Usuario','text',30)
# (campo, etiqueta, tipo, largo). El primero es el nombre y es obligatorio.
FIELDS={
 'super':(('name','Nombre y apellidos','text',50),('phone','Teléfono','tel',20),('email','Correo electrónico','email',80),USER),
 'admin':(('name','Nombre y apellidos','text',50),('phone','Teléfono','tel',20),('email','Correo electrónico','email',80),USER),
 'administrador':(('name','Nombre y apellidos','text',50),('phone','Teléfono','tel',20),('email','Correo electrónico','email',80),USER),
 'propietario':(('name','Nombre y apellidos','text',50),('phone','Teléfono','tel',20),('email','Correo electrónico','email',80),USER),
 'vendedor':(('name','Nombre y apellidos','text',60),('phone','Teléfono','tel',20),('email','Correo electrónico','email',80),('city','Ciudad','text',40),USER),
 'empleado':(('full_name','Nombre y apellidos','text',60),('phone','Teléfono','tel',20),('email','Correo electrónico','email',80),USER),
 'cliente':(('name','Nombre y apellidos','text',60),('phone','Número de celular','tel',20),('email','Correo electrónico (opcional)','email',80)),
}
BAR=(('name','Nombre del bar','text',40),('address','Dirección','text',80),('city','Ciudad','text',40),('department','Departamento','text',40),('category','Categoría del negocio','text',40),('phone','Teléfono','tel',20),('phone2','Otro teléfono o WhatsApp','tel',20),('email','Correo electrónico','email',80),
 ('hours','Horario de atención','text',120),('about','Información comercial','area',300),('welcome','Mensaje de bienvenida','text',140))
TITLE={'super':'Súper administrador','admin':'Administrador principal','administrador':'Administrador','propietario':'Propietario','vendedor':'Vendedor','empleado':'Empleado','cliente':'Cliente','bar':'Datos del bar'}
SHORTEST={'super':10,'admin':10,'administrador':8,'propietario':10,'vendedor':10,'empleado':8,'cliente':6}
TABLE={'administrador':'bar_admins','propietario':'owners','vendedor':'sellers','empleado':'pos_users','cliente':'customers'}

def columns(c,table,items):
 have=[r['name'] for r in c.execute('PRAGMA table_info(%s)'%table)]
 for name in items:
  if name not in have: c.execute("ALTER TABLE %s ADD COLUMN %s TEXT NOT NULL DEFAULT ''"%(table,name))
PHOTOS='CREATE TABLE IF NOT EXISTS profile_photos(kind TEXT NOT NULL,ref TEXT NOT NULL,data BLOB NOT NULL,PRIMARY KEY(kind,ref))'
def setup():
 with multibar.platform() as c:
  c.execute(PHOTOS)
  for table,items in (('bars',('phone2','hours','about','department','category')),('bar_admins',('phone','email')),('owners',('phone',)),('sellers',('email',))): columns(c,table,items)
def setup_bar(c):
 c.execute(PHOTOS); columns(c,'pos_users',('full_name','phone','email')); columns(c,'customers',('clave',))
 # De qué administrador es cada sesión: 0 la clave principal, -1 el superadministrador, o el número de su cuenta.
 c.execute('CREATE TABLE IF NOT EXISTS session_who(token TEXT PRIMARY KEY,who INTEGER NOT NULL)'); c.execute('DELETE FROM session_who WHERE token NOT IN (SELECT token FROM sessions)')

# ---------- fotos ----------
def picture(v,most=MAX_PHOTO):
 """Bytes de una imagen JPG o PNG. '' significa quitarla; None, no cambiarla."""
 if v is None: return None
 if v=='': return b''
 try: data=base64.b64decode(str(v).split(',')[-1],validate=True)
 except Exception: raise Stop('No se pudo leer la foto.')
 if len(data)>most or not (data[:4]==b'\x89PNG' or data[:3]==b'\xff\xd8\xff'): raise Stop('La foto debe ser una imagen JPG o PNG pequeña.')
 return data
def url(data): return '' if not data else 'data:image/%s;base64,%s'%('png' if data[:4]==b'\x89PNG' else 'jpeg',base64.b64encode(data).decode())
def photo(c,kind,ref):
 r=c.execute('SELECT data FROM profile_photos WHERE kind=? AND ref=?',(kind,str(ref))).fetchone(); return url(bytes(r[0])) if r else ''
def set_photo(c,kind,ref,data):
 if data is None: return False
 if data: c.execute('INSERT OR REPLACE INTO profile_photos VALUES(?,?,?)',(kind,str(ref),data))
 else: c.execute('DELETE FROM profile_photos WHERE kind=? AND ref=?',(kind,str(ref)))
 return True

# ---------- validación ----------
def phone_of(v):
 v=clean(v,20)
 if v and not (re.fullmatch(r'\+?[0-9 ()-]+',v) and 7<=len(re.sub(r'\D','',v))<=15): raise Stop('Escribe un teléfono válido, solo con números.')
 return v
def user_of(v):
 v=str(v or '').strip().lower()
 if not re.fullmatch(r'[a-z0-9._-]{3,30}',v): raise Stop('El usuario debe tener de 3 a 30 letras o números, sin espacios ni tildes.')
 return v
def read(kind,d,old):
 """Solo los campos permitidos y solo los que llegaron."""
 out={}
 for i,(k,label,type_,most) in enumerate(FIELDS[kind]):
  if k not in d: continue
  v=user_of(d[k]) if k=='username' and (d[k] or old[k]) else phone_of(d[k]) if k=='phone' and kind!='cliente' else owners.email_of(d[k]) if k=='email' else clean(d[k],most)
  if i==0 and len(v)<3: raise Stop('Escribe el nombre y los apellidos.')
  if v!=old[k]: out[k]=v
 return out
def new_secret(kind,v,username):
 p=str(v or '')
 if not SHORTEST[kind]<=len(p)<=100: raise Stop('La contraseña nueva debe tener al menos %d caracteres.'%SHORTEST[kind])
 if username and username in p.lower(): raise Stop('La contraseña no puede contener el usuario.')
 return p

# ---------- ficha ----------
def row(c,kind,ref):
 if kind in ('super','admin'): return multibar.main_account(kind)
 r=c.execute('SELECT * FROM %s WHERE %s=?'%(TABLE[kind],'phone' if kind=='cliente' else 'id'),(ref,)).fetchone()
 if not r: raise Stop('Esa cuenta ya no existe.',404)
 return dict(r)
def view(c,kind,ref,own=True):
 r=row(c,kind,ref); notes=[]
 if kind=='empleado':
  r['full_name']=r['full_name'] or r['name']
  if own: notes.append('Puedes entrar con tu usuario o con tu correo.')
  if own: notes.append('En las ventas firmas como «%s». Ese nombre, tu rol y tus permisos los cambia el administrador.'%r['name'])
 if own and kind=='super': notes.append('Puedes entrar con tu usuario o con tu correo. Si olvidas la contraseña, cambia SUPERADMIN_PASSWORD en Railway: la de Railway vuelve a mandar.')
 if own and kind=='admin': notes.append('Puedes entrar solo con la contraseña, como siempre, o también con tu usuario o tu correo. Si la olvidas, cambia ADMIN_PASSWORD en Railway.')
 if own and kind=='cliente': notes.append('Tu usuario es tu número de celular. '+('Tu cuenta pide contraseña al entrar.' if r['clave'] else 'Si pones una contraseña, nadie más podrá entrar con tu número.')+(' Al cambiar el número conservas tus créditos e historial.'))
 if own and kind=='propietario': notes.append('Si cambias el correo tendrás que confirmarlo de nuevo.')
 locked=bool(r['clave']) if kind=='cliente' else True
 return {'kind':kind,'title':TITLE[kind],'fields':[{'k':k,'label':label,'type':t,'max':m,'value':r[k],'required':i==0 or (k=='username' and kind!='admin') or (kind=='cliente' and k=='phone')} for i,(k,label,t,m) in enumerate(FIELDS[kind])],
  'photo':photo(c,kind,ref),'password':{'min':SHORTEST[kind],'current':locked} if own else None,'guard':guarded(kind,r) if own else [],'notes':notes}
def guarded(kind,r):
 """Datos con los que se entra o se recupera la cuenta: cambiarlos exige la contraseña actual."""
 if kind=='cliente': return ['phone','email'] if r['clave'] else []
 return ['username','email']

# ---------- guardar ----------
def right(c,kind,r,password):
 if kind in ('super','admin'): return multibar.check_main(kind,password)
 if kind=='empleado':
  import pos; return pos.right(c,r,password)
 return owners.matches(password,r['clave' if kind=='cliente' else 'password'])
def free_name(bar_id,name):
 """El propietario firma en el POS con su nombre: no puede ser el de un empleado."""
 if name.lower() in ('administrador','sistema'): raise Stop('Ese nombre está reservado.')
 db=sqlite3.connect(multibar.path(bar_id),timeout=15)
 try: taken=[r[0].lower() for r in db.execute('SELECT name FROM pos_users')]
 finally: db.close()
 if name.lower() in taken: raise Stop('Un empleado de tu bar ya firma con ese nombre. Agrega un apellido.',409)
def save(c,kind,ref,d,own=True,number=None):
 """Guarda todo o nada. Devuelve la ficha, lo que cambió y el número (el cliente puede cambiarlo)."""
 r=row(c,kind,ref); shown={**r,'full_name':r.get('full_name') or r['name']} if kind=='empleado' else r
 data=read(kind,d,shown); image=picture(d.get('photo')); secret=str(d.get('password') or '') if own else ''
 if kind=='cliente' and 'phone' in data:
  data['phone']=number(d['phone'])
  if not data['phone']: raise Stop('Escribe un número de celular válido, por ejemplo 300 123 4567.')
  if data['phone']==r['phone']: del data['phone']
 if 'email' in data and kind!='cliente':
  import cuentas
  if not data['email']: raise Stop('El correo es tu usuario para entrar: no puede quedar vacío.')
  cuentas.check_free(data['email'],kind,{'super':0,'vendedor':0,'admin':1,'empleado':multibar.current_id()}.get(kind,r.get('bar_id')),0 if kind in ('super','admin') else ref)
 if own and (secret and (kind!='cliente' or r['clave']) or any(k in data for k in guarded(kind,r))):
  key='perfil:%s:%s:%s'%(multibar.current_id() if kind in ('empleado','cliente') else 0,kind,ref)
  if owners.hit(key,8,900): raise Stop('Demasiados intentos. Espera quince minutos.',429)
  if not right(c,kind,r,str(d.get('current') or '')[:100]): raise Stop('Escribe tu contraseña actual para guardar ese cambio.' if not d.get('current') else 'La contraseña actual no es correcta.',403)
  owners.forgive(key)
 name=data.get('username',r.get('username',''))
 if secret:
  new_secret(kind,secret,name)
  if secret==str(d.get('current') or ''): raise Stop('La contraseña nueva debe ser distinta de la actual.')
  if kind in ('super','admin') and multibar.check_main('admin' if kind=='super' else 'super',secret): raise Stop('El Control Central y el panel del bar deben tener contraseñas distintas.')
 if 'username' in data and data['username']:
  u=data['username']
  if kind!='super' and u==multibar.super_user(): raise Stop('Ese usuario no está disponible.',409)
  table={'super':'','admin':'bar_admins WHERE bar_id=1 AND','administrador':'bar_admins WHERE bar_id=%d AND id!=%d AND'%(r.get('bar_id') or 0,r.get('id') or 0) if kind=='administrador' else '','propietario':'owners WHERE id!=%d AND'%(r.get('id') or 0),'vendedor':'sellers WHERE id!=%d AND'%(r.get('id') or 0),'empleado':'pos_users WHERE id!=%d AND'%(r.get('id') or 0)}.get(kind)
  if table and c.execute('SELECT 1 FROM '+table+' username=?',(u,)).fetchone() or kind=='administrador' and r['bar_id']==1 and multibar.main_account('admin')['username']==u: raise Stop('Ese usuario ya está en uso.',409)
 if kind=='propietario' and 'name' in data: free_name(r['bar_id'],data['name'])
 changed=sorted(data)
 if kind in ('super','admin'): multibar.save_main(c,kind,data,secret)
 else:
  if kind=='propietario' and 'email' in data: data['email_verified']=0; c.execute('DELETE FROM owner_tokens WHERE owner_id=?',(ref,))
  if secret:
   data['clave' if kind=='cliente' else 'password']=multibar.hash_password(secret)
   if kind in ('propietario','vendedor'): data['must_change']=0
   if kind=='empleado':
    import secrets; data['pin']='-'+secrets.token_hex(16)
  elif own and kind=='cliente' and d.get('unlock') is True and r['clave']:
   if not right(c,kind,r,str(d.get('current') or '')[:100]): raise Stop('Escribe tu contraseña actual para quitarla.',403)
   data['clave']=''; changed.append('contraseña')
  fresh=data.pop('phone',None) if kind=='cliente' else None
  try:
   if data: c.execute('UPDATE %s SET %s WHERE %s=?'%(TABLE[kind],','.join(k+'=?' for k in data),'phone' if kind=='cliente' else 'id'),list(data.values())+[ref])
   if fresh: move(c,ref,fresh); ref=fresh
  except sqlite3.IntegrityError: raise Stop('Ese correo o usuario ya está en uso.',409)
 if set_photo(c,kind,ref,image): changed.append('foto')
 if secret: changed.append('contraseña')
 return ref,changed
def move(c,old,new):
 """El celular es la identidad del cliente: se cambia en todas las tablas del bar a la vez, sin tocar saldos ni historial."""
 if c.execute('SELECT 1 FROM customers WHERE phone=?',(new,)).fetchone(): raise Stop('Ese número ya está registrado en este bar.',409)
 if c.execute("SELECT 1 FROM pq_rooms WHERE status!='finished' AND instr(state,?)",('"%s"'%old,)).fetchone(): raise Stop('Termina o sal de tu partida de Parqués antes de cambiar el número.',409)
 for t in [r['name'] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]:
  if t in ('pos_suppliers','pos_users'): continue   # esos teléfonos son de otras personas
  if 'phone' in [r['name'] for r in c.execute('PRAGMA table_info(%s)'%t)]: c.execute('UPDATE %s SET phone=? WHERE phone=?'%t,(new,old))
 c.execute("UPDATE profile_photos SET ref=? WHERE kind='cliente' AND ref=?",(new,old))

# ---------- datos del bar ----------
def logo_of(b): return url(bytes(b['logo'])) if b['logo'] else '/logo.jpg' if b['id']==1 else ''
def with_logo(data,bar_id):
 """Quien puede cambiar el bar ve el logo en su propio perfil, separado de su foto."""
 b=multibar.get(bar_id); return {**data,'logo':logo_of(b),'bar_name':b['name']}
def take_logo(d):
 """Saca el logo del envío y lo revisa antes de guardar nada."""
 v=d.pop('logo',None)
 if v: picture(v,300000)
 return v or None
def bar_view(bar_id):
 b=multibar.get(bar_id)
 with multibar.platform() as c: pic=photo(c,'bar',bar_id)
 return {'kind':'bar','title':TITLE['bar'],'fields':[{'k':k,'label':label,'type':t,'max':m,'value':b[k],'required':k=='name'} for k,label,t,m in BAR],'photo':pic,'logo':logo_of(b),'password':None,'guard':[],'notes':['El logo sale en todas las pantallas del bar. La foto, la dirección, los teléfonos y el horario los ven tus clientes en su perfil.']}
def bar_save(bar_id,d,who):
 b=multibar.get(bar_id); data=multibar.fields({k:d[k] for k,*_ in BAR if k in d}|({'logo':d['logo']} if d.get('logo') else {}),b)
 for k in ('phone','phone2'):
  if k in d: data[k]=phone_of(d[k])
 image=picture(d.get('photo'),160000); changed=[k for k in data if data[k]!=b.get(k)]+(['foto'] if image is not None else [])
 with multibar.platform() as c:
  c.execute('UPDATE bars SET %s WHERE id=?'%','.join(k+'=?' for k in data),list(data.values())+[bar_id]); set_photo(c,'bar',bar_id,image)
  if changed: multibar.audit(c,bar_id,'Editó los datos del bar','%s · %s'%(who,', '.join(changed)))
 if 'name' in changed: multibar.renamed(bar_id,b['name'],data['name'])
 return changed
def bar_card():
 """Lo que un cliente ve del bar donde está."""
 b=multibar.get(multibar.current_id())
 with multibar.platform() as c: pic=photo(c,'bar',b['id'])
 return {**{k:b[k] for k in ('name','address','city','department','category','phone','phone2','hours','about')},'photo':pic}
