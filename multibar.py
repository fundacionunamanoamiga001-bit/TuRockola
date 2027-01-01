"""Plataforma multibar. Cada bar tiene su propia base de datos: es imposible mezclar datos entre establecimientos.
La base de la plataforma (plataforma.db) guarda los bares, sus administradores (con bar_id) y la auditoría."""
import base64, contextlib, hashlib, hmac, html, json, os, re, secrets, sqlite3, threading, time, unicodedata

MODULES={'songs':'Solicitudes de canciones de clientes','games':'Juegos y ruleta','parques':'Parqués','solos':'Solos y solas',
 'services':'Pedir atención','orders':'Carta y repetir tanda','pos':'Punto de venta (POS)','tv':'Pantalla de televisión'}
PATHS={'songs':('/api/request',),'games':('/api/party','/api/wheel'),'parques':('/parques','/api/parques'),'solos':('/api/chat',),
 'services':('/api/service',),'orders':('/api/repeat',),'pos':('/pos','/api/pos'),'tv':('/tv','/api/tv')}
FIRST='nebula'
MAIN_DB=''; _local=threading.local()

def init(main_db):
 global MAIN_DB
 MAIN_DB=main_db
 with platform() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS bars(id INTEGER PRIMARY KEY AUTOINCREMENT,slug TEXT UNIQUE NOT NULL,name TEXT NOT NULL,address TEXT NOT NULL DEFAULT '',city TEXT NOT NULL DEFAULT '',phone TEXT NOT NULL DEFAULT '',email TEXT NOT NULL DEFAULT '',welcome TEXT NOT NULL DEFAULT '',color1 TEXT NOT NULL DEFAULT '',color2 TEXT NOT NULL DEFAULT '',logo BLOB,off TEXT NOT NULL DEFAULT '',status TEXT NOT NULL DEFAULT 'active',created INTEGER NOT NULL);
  CREATE TABLE IF NOT EXISTS bar_admins(id INTEGER PRIMARY KEY AUTOINCREMENT,bar_id INTEGER NOT NULL REFERENCES bars(id),name TEXT NOT NULL,username TEXT NOT NULL,password TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1,created INTEGER NOT NULL,UNIQUE(bar_id,username));
  CREATE TABLE IF NOT EXISTS main_accounts(kind TEXT PRIMARY KEY,name TEXT NOT NULL DEFAULT '',username TEXT NOT NULL DEFAULT '',phone TEXT NOT NULL DEFAULT '',email TEXT NOT NULL DEFAULT '',password TEXT NOT NULL DEFAULT '',env TEXT NOT NULL DEFAULT '');
  CREATE TABLE IF NOT EXISTS super_sessions(token TEXT PRIMARY KEY,expires INTEGER NOT NULL);
  CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,bar_id INTEGER,action TEXT NOT NULL,detail TEXT NOT NULL,created INTEGER NOT NULL);
  CREATE TABLE IF NOT EXISTS security_log(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT NOT NULL,detail TEXT NOT NULL,ip TEXT NOT NULL DEFAULT '',created INTEGER NOT NULL);''')
  if 'carta' not in {r['name'] for r in c.execute('PRAGMA table_info(bars)')}: c.execute('ALTER TABLE bars ADD COLUMN carta INTEGER NOT NULL DEFAULT 1')   # PERMITIR VER CARTA
  c.execute("INSERT OR IGNORE INTO bars(id,slug,name,created) VALUES(1,?,'NEBULA CLUB BAR',?)",(FIRST,int(time.time())))

def folder(): return os.path.dirname(os.path.abspath(MAIN_DB))
@contextlib.contextmanager
def platform():
 c=sqlite3.connect(os.path.join(folder(),'plataforma.db'),timeout=15); c.row_factory=sqlite3.Row
 try:
  with c: yield c
 finally: c.close()

def get(key):
 with platform() as c:
  r=c.execute("SELECT * FROM bars WHERE %s=? AND status!='deleted'"%('id' if isinstance(key,int) else 'slug'),(key,)).fetchone()   # de un bar eliminado solo queda el nombre, para el historial
 return dict(r) if r else None
def all_bars():
 with platform() as c: return [dict(r) for r in c.execute("SELECT * FROM bars WHERE status!='deleted' ORDER BY id")]

# ---------- contexto de la solicitud ----------
def current_id(): return getattr(_local,'bar',1)
def path(bar_id=None):
 i=bar_id or current_id()
 if i==1: return MAIN_DB   # el primer bar sigue usando su base de siempre
 d=os.path.join(folder(),'bares',str(i)); os.makedirs(d,exist_ok=True); return os.path.join(d,'rockola.db')
def enter(bar_id,prefix=''): _local.bar=bar_id; _local.prefix=prefix
@contextlib.contextmanager
def use(bar_id):
 before=(current_id(),getattr(_local,'prefix','')); enter(bar_id)
 try: yield
 finally: enter(*before)
def cookie_name(name): return name if current_id()==1 else '%s_b%d'%(name,current_id())
def cookie_header(value):
 name,rest=value.split('=',1); return cookie_name(name)+'='+rest
def switched_off(bar): return [m for m in str(bar['off']).split(',') if m in MODULES]   # apagados a mano
def plan_off(bar_id):
 """Módulos que el plan del bar no incluye. Sin plan, o de cortesía, los incluye todos."""
 with platform() as c: r=c.execute('SELECT p.modules FROM subscriptions s JOIN plans p ON p.id=s.plan_id WHERE s.bar_id=? AND s.exempt=0',(bar_id,)).fetchone()
 return [m for m in MODULES if m not in r['modules'].split(',')] if r else []
def disabled(bar):
 off=set(switched_off(bar))|set(plan_off(bar['id'])); return [m for m in MODULES if m in off]
def menu_open(bar):
 """Si los clientes pueden ver la carta. 0: el súper administrador la ocultó; 2: la permitió, y eso manda; 1: no ha decidido y sigue a su módulo y su plan."""
 return bar['carta']==2 or bar['carta']==1 and 'orders' not in disabled(bar)
def module_off(bar,p):
 for m in disabled(bar):
  if any(p==x or p.startswith(x+'/') for x in PATHS[m]): return MODULES[m]
 return ''

# ---------- marca de cada bar ----------
def render(raw):
 """Pone en la página el nombre, los colores y el enlace propio del bar."""
 bar=get(current_id()); prefix=getattr(_local,'prefix','')
 text=raw.decode('utf-8')
 if prefix: text=re.sub(r'''(["'`])/(api/|logo\.jpg|admin\b|cliente\b|pos\b|parques\b|tv\b|player\b)''',lambda m:m[1]+prefix+'/'+m[2],text)
 name=html.escape(bar['name'])
 if bar['id']!=1: text=re.sub(r'/\*S\*/.*?/\*/S\*/','',text,flags=re.S)   # solo el primer bar (el del propietario) enlaza al panel de la plataforma
 text=text.replace('NEBULA CLUB BAR',name).replace('Nebula Club Bar',name)
 if bar['welcome']: text=text.replace('Pide música, juega y pide atención desde tu mesa.',html.escape(bar['welcome']))
 extra=''
 if bar['color1'] and bar['color2']:
  a,b=bar['color1'],bar['color2']
  extra+='<style>:root{--a:%s;--b:%s}</style>'%(a,b)
 off=disabled(bar)
 if off: extra+='<script>window.OFF_MODULES=%s</script>'%json.dumps(off)
 import autorregistro
 extra+=autorregistro.tag(bar['id'])
 return text.replace('</head>',extra+'</head>',1).encode()

def logo():
 bar=get(current_id())
 if bar['logo']:
  data=bytes(bar['logo']); return data,'image/png' if data[:4]==b'\x89PNG' else 'image/jpeg'
 if bar['id']==1: return None
 letter=html.escape(bar['name'][:1].upper())
 return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200"><rect width="200" height="200" fill="%s"/><text x="100" y="138" font-family="sans-serif" font-size="110" font-weight="700" text-anchor="middle" fill="#fff">%s</text></svg>'%(bar['color1'] or '#8b3df0',letter)).encode(),'image/svg+xml'

# ---------- claves ----------
def hash_password(password,salt=None):
 salt=salt or secrets.token_bytes(16)
 return salt.hex()+':'+hashlib.pbkdf2_hmac('sha256',password.encode(),salt,200000).hex()
def find_admin(username,password):
 """Número de la cuenta que entra con ese usuario o correo. El bar sale de la dirección y la cuenta solo vale en el bar donde fue creada."""
 who=str(username).strip().lower()
 with platform() as c: found=c.execute("SELECT id,password FROM bar_admins WHERE bar_id=? AND active=1 AND (username=? OR (email!='' AND lower(email)=?)) ORDER BY username=? DESC,id LIMIT 5",(current_id(),who,who,who)).fetchall() if who else []
 good=0
 for r in found or [{'id':0,'password':'00'*16+':'+'0'*64}]:
  if _same(password,r['password']) and r['id'] and not good: good=r['id']
 return good
def is_main(kind,who):
 """¿Ese usuario o correo es el de la cuenta principal?"""
 r=main_account(kind); who=str(who or '').strip().lower().encode()
 return bool(who) and any(v and hmac.compare_digest(who,v.lower().encode()) for v in (r['username'],r['email']))

# ---------- superadministrador ----------
SUPER_USER=os.environ.get('SUPERADMIN_USER','superadmin').strip().lower()
SUPER_PASSWORD=os.environ.get('SUPERADMIN_PASSWORD','')
ADMIN_PASSWORD=os.environ.get('ADMIN_PASSWORD','')
SUPER_EMAIL=os.environ.get('SUPERADMIN_EMAIL','').strip().lower()   # opcional: correo del súper administrador mientras no guarde otro
# Las dos cuentas principales nacen en las variables de Railway. Si su dueño cambia el usuario o la contraseña desde EDITAR PERFIL, manda lo guardado (solo su huella);
# y si después se cambia la variable en Railway, vuelve a mandar Railway: así nunca se pierde el acceso.
_env={}
def _same(password,stored): return hmac.compare_digest(hash_password(password,bytes.fromhex(stored.split(':')[0])),stored)
def _env_secret(kind): return SUPER_USER+'\n'+SUPER_PASSWORD if kind=='super' else ADMIN_PASSWORD
def main_account(kind):
 with platform() as c: r=c.execute('SELECT * FROM main_accounts WHERE kind=?',(kind,)).fetchone()
 out=dict(r) if r else {'kind':kind,'name':'','username':'','phone':'','email':'','password':'','env':''}
 if out['env']:
  if out['env'] not in _env: _env[out['env']]=_same(_env_secret(kind),out['env'])
  if not _env[out['env']]: out['password']=out['env']=''; out['username']=''
 if kind=='super': out['username']=out['username'] or SUPER_USER; out['email']=out['email'] or SUPER_EMAIL
 out['name']=out['name'] or ('Súper administrador' if kind=='super' else 'Administrador'); return out
def super_user(): return main_account('super')['username']
def check_main(kind,password):
 r=main_account(kind)
 if r['password']: return _same(password,r['password'])
 real=SUPER_PASSWORD if kind=='super' else ADMIN_PASSWORD
 return bool(real) and hmac.compare_digest(password.encode(),real.encode())
def save_main(c,kind,data,secret):
 r=main_account(kind); r.update(data)
 if secret: r['password']=hash_password(secret)
 if secret or 'username' in data: r['env']=r['env'] or hash_password(_env_secret(kind))
 c.execute('INSERT OR REPLACE INTO main_accounts(kind,name,username,phone,email,password,env) VALUES(?,?,?,?,?,?,?)',tuple(r[k] for k in ('kind','name','username','phone','email','password','env')))
def configured(admin_password): return len(SUPER_PASSWORD)>=10 and SUPER_PASSWORD!=admin_password
def digest(t): return hashlib.sha256(t.encode()).hexdigest()
def is_super(token,admin_password):
 if not token or not configured(admin_password): return False
 with platform() as c: return bool(c.execute('SELECT 1 FROM super_sessions WHERE token=? AND expires>?',(digest(token),int(time.time()))).fetchone())
def security(c,kind,detail='',ip=''):
 c.execute('INSERT INTO security_log(kind,detail,ip,created) VALUES(?,?,?,?)',(kind[:80],str(detail)[:160],str(ip)[:60],int(time.time())))
 c.execute('DELETE FROM security_log WHERE id<=(SELECT MAX(id) FROM security_log)-5000')
def security_event(kind,detail='',ip=''):
 with platform() as c: security(c,kind,detail,ip)
def security_items():
 with platform() as c: return [dict(r) for r in c.execute('SELECT kind,detail,ip,created FROM security_log ORDER BY id DESC LIMIT 100')]
def audit(c,bar_id,action,detail=''): c.execute('INSERT INTO audit(bar_id,action,detail,created) VALUES(?,?,?,?)',(bar_id,action,str(detail)[:300],int(time.time())))

class Stop(Exception):
 def __init__(self,message,status=400): super().__init__(message); self.status=status

def clean(v,most=60): return ' '.join(re.sub(r'[<>"\'`\\{}$]','',str(v or '')).split())[:most]
def slugify(name):
 s=unicodedata.normalize('NFKD',name).encode('ascii','ignore').decode().lower()
 return re.sub(r'[^a-z0-9]+','-',s).strip('-')[:30]
def fields(d,old=None):
 out={k:clean(d[k],n) if k in d else (old or {}).get(k,'') for k,n in (('name',40),('address',80),('city',40),('phone',20),('email',80),('welcome',140),('phone2',20),('hours',120),('about',300),('department',40),('category',40))}
 if len(out['name'])<3: raise Stop('Escribe el nombre del bar (mínimo 3 letras).')
 if out['email'] and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',out['email']): raise Stop('El correo no es válido.')
 for k in ('color1','color2'):
  v=str(d.get(k,(old or {}).get(k,'')) or '')
  if v and not re.fullmatch(r'#[0-9a-fA-F]{6}',v): raise Stop('Color no válido.')
  out[k]=v
 if d.get('logo'):
  try: data=base64.b64decode(str(d['logo']).split(',')[-1],validate=True)
  except Exception: raise Stop('No se pudo leer el logo.')
  if len(data)>300000 or not (data[:4]==b'\x89PNG' or data[:3]==b'\xff\xd8\xff'): raise Stop('El logo debe ser una imagen JPG o PNG pequeña.')
  out['logo']=data
 return out
def renamed(bar_id,old,new,skip=()):
 """El nombre del bar también está en sus recibos y en la pantalla de los clientes: se cambia ahí si era el mismo. Lo que ya se vendió no se toca."""
 if old==new or not os.path.exists(path(bar_id)): return
 db=sqlite3.connect(path(bar_id),timeout=15)
 try:
  with db:
   for k in ('room','pos_name'):
    if k not in skip: db.execute('UPDATE settings SET value=? WHERE key=? AND lower(value)=lower(?)',(new,k,old))
 finally: db.close()
def credentials(d,bar_id=0):
 import cuentas
 name=clean(d.get('admin_name'),50); mail=cuentas.required(d.get('email')); cuentas.check_free(mail); password=str(d.get('password',''))
 with platform() as c: user=str(d.get('username') or '').strip().lower() or cuentas.username_for('administrador',mail,bar_id,c)
 if len(name)<3: raise Stop('Escribe el nombre del administrador.')
 if not re.fullmatch(r'[a-z0-9._-]{3,30}',user) or user==super_user(): raise Stop('El usuario debe tener de 3 a 30 letras o números, sin espacios, y no puede ser el del superadministrador.')
 check_password(password)
 return name,user,password,mail
def check_password(p):
 if not 8<=len(p)<=100: raise Stop('La contraseña debe tener al menos 8 caracteres.')

def create_bar(d,init_bar,admin=True):
 data=fields(d)
 if admin: name,user,password,mail=credentials(d)
 slug=slugify(str(d.get('slug') or data['name']))
 if len(slug)<3: raise Stop('Elige un enlace de al menos 3 letras.')
 data.update(slug=slug,created=int(time.time()))
 with platform() as c:
  if c.execute('SELECT 1 FROM bars WHERE slug=?',(slug,)).fetchone(): raise Stop('Ya existe un bar con ese enlace.',409)
  bar=c.execute('INSERT INTO bars(%s) VALUES(%s)'%(','.join(data),','.join('?'*len(data))),list(data.values())).lastrowid
  if admin: c.execute('INSERT INTO bar_admins(bar_id,name,username,password,created,email) VALUES(?,?,?,?,?,?)',(bar,name,user,hash_password(password),int(time.time()),mail))
  audit(c,bar,'Creó el bar',data['name'])
 try: init_bar(bar)
 except Exception:
  with platform() as c: c.execute('DELETE FROM bar_admins WHERE bar_id=?',(bar,)); c.execute('DELETE FROM bars WHERE id=?',(bar,))
  raise
 return slug

def bar_stats(bar_id):
 import pos
 db=sqlite3.connect(path(bar_id),timeout=15)
 try:
  local=int(time.time())-18000; day=local-local%86400+18000
  def one(sql,*a):
   try: return db.execute(sql,a).fetchone()[0] or 0
   except sqlite3.OperationalError: return 0
  return {'clients':one('SELECT COUNT(*) FROM customers'),'credits':one('SELECT SUM(delta) FROM credits'),
   'songs_today':one("SELECT COUNT(*) FROM requests WHERE created>=? AND mesa!='DJ'",day),'songs':one("SELECT COUNT(*) FROM requests WHERE mesa!='DJ'"),
   'sold':{k:pos.sold(db,pos.span_of(k)) for k in pos.PERIODS},'open':dict(zip(('count','total'),db.execute("SELECT COUNT(DISTINCT CASE WHEN mesa='' THEN '#'||id ELSE mesa END),COALESCE(SUM(t),0) FROM (SELECT s.id AS id,s.mesa AS mesa,MAX(0,(SELECT SUM(qty*price) FROM pos_items WHERE sale=s.id)-s.discount)-(SELECT COALESCE(SUM(amount),0) FROM pos_payments WHERE sale=s.id) AS t FROM pos_sales s WHERE s.status='open' AND EXISTS(SELECT 1 FROM pos_items WHERE sale=s.id AND qty>0))").fetchone())),
   'cash_open':bool(one('SELECT COUNT(*) FROM pos_cash WHERE closed IS NULL')),
   'sales_today':one("SELECT COUNT(*) FROM pos_sales WHERE status='paid' AND paid_at>=?",day),
   'money_today':one("SELECT SUM(p.amount) FROM pos_payments p WHERE p.created>=?",day),
   'last':max(one('SELECT MAX(created) FROM requests'),one('SELECT MAX(created) FROM customers'),one('SELECT MAX(seen) FROM customers'))}
 finally: db.close()

def overview():
 import despachos
 bars=[]
 with platform() as c:
  admins=[dict(r) for r in c.execute('SELECT id,bar_id,name,username,email,active FROM bar_admins ORDER BY id')]
  log=[dict(r) for r in c.execute('SELECT a.action,a.detail,a.created,b.name AS bar FROM audit a LEFT JOIN bars b ON b.id=a.bar_id ORDER BY a.id DESC LIMIT 40')]
 for b in all_bars():
  b.pop('logo'); b['menu']=menu_open(b); b['off']=switched_off(b); b['plan_off']=plan_off(b['id']); b['delivery']=despachos.module(b['id']); b['stats']=bar_stats(b['id']); b['admins']=[a for a in admins if a['bar_id']==b['id']]; bars.append(b)
 everything=bars; bars=[b for b in bars if b['status']!='archived']   # los archivados no cuentan como establecimientos en operación
 total=lambda k:sum(b['stats'][k] for b in bars)
 return {'bars':everything,'modules':MODULES,'audit':log,'totals':{'bars':len(bars),'active':sum(b['status']=='active' for b in bars),'suspended':sum(b['status']!='active' for b in bars),'archived':len(everything)-len(bars),
  'clients':total('clients'),'songs_today':total('songs_today'),'songs':total('songs'),'sales_today':total('sales_today'),'money_today':total('money_today'),'sold':{k:{x:sum(b['stats']['sold'][k][x] for b in bars) for x in ('count','total')} for k in ('dia','semana','mes')}}}

def end_sessions(bar_id):
 """Al cambiar una clave se cierran las sesiones de administrador de ese bar."""
 db=sqlite3.connect(path(bar_id),timeout=15)
 with db: db.execute('DELETE FROM sessions')
 db.close()

def action(name,d,init_bar):
 """Operaciones del superadministrador (la sesión ya se validó)."""
 if name=='create': return {'slug':create_bar(d,init_bar)}
 bar=get(d.get('bar')) if type(d.get('bar')) is int else None
 if not bar: raise Stop('Bar no encontrado.',404)
 if name=='update':
  data=fields(d,bar)
  with platform() as c:
   c.execute('UPDATE bars SET %s WHERE id=?'%','.join(k+'=?' for k in data),list(data.values())+[bar['id']]); audit(c,bar['id'],'Editó el bar',data['name'])
  renamed(bar['id'],bar['name'],data['name'])
 elif name=='status':
  import bajas
  return bajas.toggle(bar,d.get('active') is True)
 elif name=='modules':
  if not isinstance(d.get('off'),list): raise Stop('Solicitud no válida.')
  off=[m for m in MODULES if m in d['off']]
  with platform() as c:
   c.execute('UPDATE bars SET off=? WHERE id=?',(','.join(off),bar['id']))
   if 'orders' in off and 'orders' not in switched_off(bar): c.execute('UPDATE bars SET carta=1 WHERE id=? AND carta=2',(bar['id'],))   # apagar el módulo también oculta la carta
   audit(c,bar['id'],'Cambió los módulos','apagados: '+(', '.join(off) or 'ninguno'))
 elif name=='carta':
  if type(d.get('on')) is not bool: raise Stop('Solicitud no válida.')
  with platform() as c: c.execute('UPDATE bars SET carta=? WHERE id=?',(2 if d['on'] else 0,bar['id'])); audit(c,bar['id'],'Permitió ver la carta' if d['on'] else 'Ocultó la carta a los clientes','')
 elif name=='admin_create':
  who,user,password,mail=credentials(d,bar['id'])
  with platform() as c:
   if c.execute('SELECT 1 FROM bar_admins WHERE bar_id=? AND username=?',(bar['id'],user)).fetchone(): raise Stop('Ese usuario ya existe en este bar.',409)
   c.execute('INSERT INTO bar_admins(bar_id,name,username,password,created,email) VALUES(?,?,?,?,?,?)',(bar['id'],who,user,hash_password(password),int(time.time()),mail)); audit(c,bar['id'],'Creó administrador',user)
 elif name in ('admin_reset','admin_toggle'):
  with platform() as c:
   a=c.execute('SELECT * FROM bar_admins WHERE id=? AND bar_id=?',(d.get('admin') if type(d.get('admin')) is int else 0,bar['id'])).fetchone()
   if not a: raise Stop('Administrador no encontrado.',404)
   if name=='admin_reset':
    password=str(d.get('password','')); check_password(password)
    c.execute('UPDATE bar_admins SET password=? WHERE id=?',(hash_password(password),a['id'])); audit(c,bar['id'],'Restableció contraseña','%s · por %s'%(a['username'],super_user()))
   else:
    c.execute('UPDATE bar_admins SET active=1-active WHERE id=?',(a['id'],)); audit(c,bar['id'],'Desactivó administrador' if a['active'] else 'Activó administrador',a['username'])
  end_sessions(bar['id'])
 else: raise Stop('No encontrado.',404)
 return {'ok':True}
