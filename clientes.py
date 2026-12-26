"""Panel de clientes del administrador y restricciones por cliente (se validan aquí, no en la pantalla)."""
import time
import perfiles

FUNCTIONS={'songs':'Solicitar canciones','games':'Juegos y ruleta','solos':'Solos y solas','messages':'Enviar mensajes y dedicatorias',
 'services':'Pedir atención (servicio, cuenta, limpieza)','orders':'Pedir de la carta y repetir tanda'}
ONLINE=45   # segundos sin señales para mostrarlo desconectado
ACTOR='Administrador'

def setup(c):
 columns=[r['name'] for r in c.execute('PRAGMA table_info(customers)')]
 for name,kind in (('seen','INTEGER NOT NULL DEFAULT 0'),('off',"TEXT NOT NULL DEFAULT ''")):
  if name not in columns: c.execute('ALTER TABLE customers ADD COLUMN %s %s'%(name,kind))
 c.execute('CREATE TABLE IF NOT EXISTS admin_log(id INTEGER PRIMARY KEY AUTOINCREMENT,actor TEXT NOT NULL,action TEXT NOT NULL,phone TEXT NOT NULL,detail TEXT NOT NULL,created INTEGER NOT NULL)')

def rows(c,sql,*a): return [dict(r) for r in c.execute(sql,a)]
def off(value): return [x for x in str(value or '').split(',') if x in FUNCTIONS]
def log(c,phone,action,detail=''): c.execute('INSERT INTO admin_log(actor,action,phone,detail,created) VALUES(?,?,?,?,?)',(ACTOR,action,phone,detail[:300],int(time.time())))
def touch(c,phone):
 now=int(time.time()); c.execute('UPDATE customers SET seen=? WHERE phone=? AND seen<?',(now,phone,now-10))

def needed(path,d):
 """Funciones que exige cada solicitud de un cliente."""
 if path.startswith('/api/parques/') and not path.startswith('/api/parques/admin') and path!='/api/parques/leave': return ['games']+(['messages'] if path=='/api/parques/chat' and str(d.get('text','')).strip() else [])
 if path=='/api/request': return ['songs']+(['messages'] if str(d.get('dedication','')).strip() else [])
 if path.startswith('/api/party/') and not path.startswith('/api/party/admin'): return ['games']
 if path=='/api/wheel' or (path.startswith('/api/wheel/') and not path.startswith('/api/wheel/admin')): return ['games']
 if path.startswith('/api/chat/') and not path.startswith('/api/chat/admin') and path!='/api/chat/leave': return ['solos']+(['messages'] if path=='/api/chat/send' else [])
 if path=='/api/service': return ['services']+(['messages'] if d.get('kind')=='otra' else [])
 if path in ('/api/menu/order','/api/repeat'): return ['orders']
 return []

def denied(c,device,path,d):
 want=needed(path,d)
 if not want or not device: return None
 u=c.execute('SELECT off FROM customers WHERE phone=?',(device['phone'],)).fetchone()
 for f in want:
  if u and f in off(u['off']): return 'El administrador deshabilitó esta función para tu cuenta: %s.'%FUNCTIONS[f].lower()
 return None

LIST='''SELECT u.phone,u.name,u.email,u.created,u.mesa,u.blocked,u.off,u.seen,u.clave!='' AS locked,
 (SELECT COALESCE(SUM(delta),0) FROM credits m WHERE m.phone=u.phone) AS credits,
 (SELECT COUNT(*) FROM requests r WHERE r.phone=u.phone AND r.status!='rejected') AS songs,
 (SELECT COUNT(*) FROM requests r WHERE r.phone=u.phone AND r.status IN ('pending','queued')) AS pending,
 EXISTS(SELECT 1 FROM devices x WHERE x.phone=u.phone AND x.active=1) AS session FROM customers u'''
def public(r):
 r=dict(r); r['off']=off(r['off']); r['online']=bool(r.pop('session') and not r['blocked'] and r.pop('seen')>time.time()-ONLINE); r.pop('seen',None); return r

def listing(c): return {'items':[public(r) for r in c.execute(LIST+' ORDER BY u.name COLLATE NOCASE,u.phone')],'functions':FUNCTIONS}

def detail(c,phone):
 r=c.execute(LIST+' WHERE u.phone=?',(phone,)).fetchone()
 if not r: return None
 pic=c.execute("SELECT data FROM profile_photos WHERE kind='cliente' AND ref=?",(phone,)).fetchone()
 return {'client':public(r),'photo':perfiles.url(bytes(pic[0])) if pic else '','functions':FUNCTIONS,
  'songs':rows(c,'SELECT title,status,created FROM requests WHERE phone=? ORDER BY id DESC LIMIT 30',phone),
  'movements':rows(c,'SELECT m.delta,m.reason,m.created,r.title FROM credits m LEFT JOIN requests r ON r.id=m.request WHERE m.phone=? ORDER BY m.id DESC LIMIT 100',phone),
  'log':rows(c,'SELECT actor,action,detail,created FROM admin_log WHERE phone=? ORDER BY id DESC LIMIT 50',phone)}

def set_functions(c,phone,disabled):
 before=c.execute('SELECT off FROM customers WHERE phone=?',(phone,)).fetchone()
 if not before: return False
 disabled=[f for f in FUNCTIONS if f in disabled]
 c.execute('UPDATE customers SET off=? WHERE phone=?',(','.join(disabled),phone))
 if 'solos' in disabled: c.execute('UPDATE chat_members SET inside=0 WHERE phone=?',(phone,))
 for f in FUNCTIONS:
  was=f in off(before['off']); now=f in disabled
  if was!=now: log(c,phone,'Deshabilitó' if now else 'Habilitó',FUNCTIONS[f])
 return True
