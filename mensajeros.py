"""Domiciliarios: un bar pide un servicio desde su portal y elige QUÉ mensajero lo hace, de su bar o de otro. Solo a ese mensajero le llega.
Vive en plataforma.db, aparte de los pedidos, la caja y las cuentas de cada bar. El bar sale SIEMPRE de la sesión, nunca del navegador."""
import sqlite3, time
import multibar
from multibar import Stop

ROLE='mensajero'
OPEN=('pendiente','aceptado','camino'); MOST=20   # solicitudes abiertas a la vez por bar
# Datos que se agregaron después. «picked» es cuándo recogió el pedido; «declined», quién dijo que no podía.
EXTRA=(('client',"TEXT NOT NULL DEFAULT ''"),('to_address',"TEXT NOT NULL DEFAULT ''"),('contact',"TEXT NOT NULL DEFAULT ''"),('to_lat','REAL'),('to_lng','REAL'),('from_lat','REAL'),('from_lng','REAL'),('assigned','INTEGER'),('picked','INTEGER'),('declined',"TEXT NOT NULL DEFAULT ''"))
# Lo que hace el mensajero, en orden: acción -> desde, hasta
STEPS={'accept':('asignado','aceptado'),'picked':('aceptado','recogido'),'onway':('recogido','camino'),'finish':('camino','entregado')}
NAMES={'pendiente':'Sin mensajero','asignado':'Asignado','aceptado':'Aceptado','recogido':'Recogido','camino':'En camino','entregado':'Entregado','cancelado':'Cancelado'}
def step_of(r):
 """En qué va un servicio, a partir de lo que guarda la base."""
 if r['status']=='pendiente': return 'asignado' if r['courier_id'] else 'pendiente'
 if r['status']=='aceptado': return 'recogido' if r['picked'] else 'aceptado'
 return {'finalizado':'entregado'}.get(r['status'],r['status'])

def setup():
 with multibar.platform() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS courier_requests(id INTEGER PRIMARY KEY AUTOINCREMENT,bar_id INTEGER NOT NULL REFERENCES bars(id),key TEXT NOT NULL,bar_name TEXT NOT NULL,address TEXT NOT NULL DEFAULT '',city TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',asked_by TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'pendiente' CHECK(status IN ('pendiente','aceptado','camino','finalizado','cancelado')),courier_bar INTEGER NOT NULL DEFAULT 0,courier_id INTEGER NOT NULL DEFAULT 0,courier_name TEXT NOT NULL DEFAULT '',cancelled_by TEXT NOT NULL DEFAULT '',created INTEGER NOT NULL,accepted INTEGER,onway INTEGER,closed INTEGER,UNIQUE(bar_id,key));
  CREATE INDEX IF NOT EXISTS courier_status ON courier_requests(status,id); CREATE INDEX IF NOT EXISTS courier_mine ON courier_requests(courier_bar,courier_id,id);
  CREATE TABLE IF NOT EXISTS courier_rejects(request INTEGER NOT NULL,courier_bar INTEGER NOT NULL,courier_id INTEGER NOT NULL,created INTEGER NOT NULL,PRIMARY KEY(request,courier_bar,courier_id));
  CREATE TABLE IF NOT EXISTS courier_log(id INTEGER PRIMARY KEY AUTOINCREMENT,request INTEGER NOT NULL,actor TEXT NOT NULL,action TEXT NOT NULL,created INTEGER NOT NULL);
  CREATE TRIGGER IF NOT EXISTS courier_bar_fixed BEFORE UPDATE OF bar_id ON courier_requests WHEN NEW.bar_id!=OLD.bar_id BEGIN SELECT RAISE(ABORT,'una solicitud no cambia de bar'); END;''')
  have={r['name'] for r in c.execute('PRAGMA table_info(courier_requests)')}
  for k,kind in EXTRA:
   if k not in have: c.execute('ALTER TABLE courier_requests ADD COLUMN %s %s'%(k,kind))

def log(c,rid,actor,action): c.execute('INSERT INTO courier_log(request,actor,action,created) VALUES(?,?,?,?)',(rid,actor[:60],action,int(time.time())))
def number(v):
 if type(v) is not int or not 0<v<10**12: raise Stop('Solicitud no válida.')
 return v
def shown(r): return {**{k:r[k] for k in ('id','note','created','assigned','accepted','picked','onway','closed')},'status':step_of(r),'state':NAMES[step_of(r)]}
def card(src,number_,business,pick,client,drop,contact,r):
 """Lo único que recibe un mensajero de un domicilio suyo. Al terminar ya no lleva el teléfono ni las ubicaciones."""
 live=r['status'] not in ('entregado','cancelado')
 return {'src':src,'id':r['id'],'number':number_,'business':business,'pickup':pick if live else {**pick,'lat':None,'lng':None},'client':client,'delivery':drop if live else {**drop,'lat':None,'lng':None},'contact':contact if live else '',**{k:r[k] for k in ('note','status','state','created','assigned','accepted','picked','onway','closed')},'cancelled_by':r.get('cancelled_by','')}

# ---------- portal del bar ----------
def roster(first=0):
 """Mensajeros activos de los bares activos: solo su nombre y su bar. Los del bar que pregunta van primero."""
 out=[]
 for b in multibar.all_bars():
  if b['status']!='active' or 'pos' in multibar.disabled(b): continue
  try:
   db=sqlite3.connect(multibar.path(b['id']),timeout=5)
   try: out+=[{'bar':b['id'],'id':i,'name':n,'bar_name':b['name']} for i,n in db.execute("SELECT id,COALESCE(NULLIF(full_name,''),name) FROM pos_users WHERE role=? AND active=1 ORDER BY 2",(ROLE,))]
   finally: db.close()
  except sqlite3.Error: pass
 return sorted(out,key=lambda x:x['bar']!=first)
def chosen(d,bar_id):
 """El mensajero que eligió el negocio, comprobado en su propio bar."""
 who=d.get('courier'); who=who if isinstance(who,dict) else {}
 x=next((x for x in roster(bar_id) if (x['bar'],x['id'])==(who.get('bar'),who.get('id'))),None)
 if not x: raise Stop('Elige un mensajero activo de la lista.',409)
 return x
def of_bar(bar_id):
 import cuentas, geo
 with cuentas.bar_db(bar_id) as c: bar=geo.site(c)
 names={b['id']:b['name'] for b in multibar.all_bars()}
 with multibar.platform() as c: found=c.execute("SELECT * FROM courier_requests WHERE bar_id=? ORDER BY status IN ('pendiente','aceptado','camino') DESC,id DESC LIMIT 30",(bar_id,)).fetchall()
 return {'bar':{k:bar[k] for k in ('name','address','city')},'couriers':roster(bar_id),'items':[{**shown(r),'courier':r['courier_name'],'courier_bar':names.get(r['courier_bar'],'') if r['courier_bar']!=bar_id else '','client':r['client'],'address':r['to_address'],'declined':r['declined'],'cancelled_by':r['cancelled_by']} for r in found]}
def forget(before,bar_id=0):
 """Quita teléfono, cliente y punto de entrega de los servicios ya cerrados."""
 with multibar.platform() as c: c.execute("UPDATE courier_requests SET to_lat=NULL,to_lng=NULL,contact='',client='' WHERE status IN ('finalizado','cancelado') AND closed<? AND (?=0 OR bar_id=?)",(before,bar_id,bar_id))
def ask(owner,d):
 import cuentas, geo, perfiles
 bar=multibar.get(owner['bar_id'])
 if not bar or bar['status']!='active': raise Stop('Tu establecimiento no está activo.',403)
 key=multibar.clean(d.get('key'),40)
 if len(key)<8: raise Stop('Solicitud no válida.')
 with multibar.platform() as c: old=c.execute('SELECT id FROM courier_requests WHERE bar_id=? AND key=?',(bar['id'],key)).fetchone()
 if old: return {'ok':True,'id':old['id']}   # el mismo envío repetido por una falla de conexión
 who=chosen(d,bar['id']); address=multibar.clean(d.get('address'),120); client=multibar.clean(d.get('client'),60); phone=perfiles.phone_of(d.get('phone'))
 if len(address)<6: raise Stop('Escribe la dirección de entrega.')
 try: lat,lng,_=geo.spot(d)
 except geo.Stop as e: raise Stop(str(e))
 with cuentas.bar_db(bar['id']) as c: site=geo.site(c)
 now=int(time.time())
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE')
  old=c.execute('SELECT id FROM courier_requests WHERE bar_id=? AND key=?',(bar['id'],key)).fetchone()
  if old: return {'ok':True,'id':old['id']}
  if c.execute("SELECT COUNT(*) FROM courier_requests WHERE bar_id=? AND status IN ('pendiente','aceptado','camino')",(bar['id'],)).fetchone()[0]>=MOST: raise Stop('Ya tienes %d solicitudes abiertas. Cancela o espera a que termine una.'%MOST,409)
  rid=c.execute('INSERT INTO courier_requests(bar_id,key,bar_name,address,city,note,asked_by,created,client,to_address,contact,to_lat,to_lng,from_lat,from_lng,courier_bar,courier_id,courier_name,assigned) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(bar['id'],key,bar['name'],site['address'],site['city'],multibar.clean(d.get('note'),200),owner['name'],now,client,address,phone,lat,lng,site['lat'],site['lng'],who['bar'],who['id'],who['name'][:60],now)).lastrowid
  log(c,rid,owner['name'],'Asignó el domicilio a '+who['name'])
 return {'ok':True,'id':rid}
def assign(owner,d):
 """Pasa a otro mensajero un servicio que todavía nadie aceptó."""
 rid=number(d.get('id')); who=chosen(d,owner['bar_id']); now=int(time.time())
 with multibar.platform() as c:
  if not c.execute("UPDATE courier_requests SET courier_bar=?,courier_id=?,courier_name=?,assigned=?,declined='' WHERE id=? AND bar_id=? AND status='pendiente'",(who['bar'],who['id'],who['name'][:60],now,rid,owner['bar_id'])).rowcount: raise Stop('Esa solicitud ya no se puede cambiar de mensajero.',409)
  log(c,rid,owner['name'],'Asignó el domicilio a '+who['name'])
 return {'ok':True}
def withdraw(owner,d):
 with multibar.platform() as c:
  r=c.execute('SELECT * FROM courier_requests WHERE id=? AND bar_id=?',(number(d.get('id')),owner['bar_id'])).fetchone()
  if not r: raise Stop('Solicitud no encontrada.',404)
  if r['status']=='cancelado': return {'ok':True}
  if not c.execute("UPDATE courier_requests SET status='cancelado',cancelled_by=?,closed=? WHERE id=? AND status IN ('pendiente','aceptado','camino')",('el negocio',int(time.time()),r['id'])).rowcount: raise Stop('Ese servicio ya terminó.',409)
  log(c,r['id'],owner['name'],'Canceló la solicitud')
 return {'ok':True}

# ---------- mensajero ----------
def courier(user):
 """Solo un empleado con ese rol: ni otros empleados ni el administrador. La sesión ya comprobó que la cuenta está activa."""
 if user['admin'] or user['role']!=ROLE: raise Stop('Esta sección es solo para mensajeros.',403)
 return multibar.current_id(),user['id']
def board(user):
 """Únicamente los servicios asignados a este mensajero: los abiertos y los que cerró en el último día."""
 me=courier(user)
 with multibar.platform() as c: mine=c.execute("SELECT * FROM courier_requests WHERE courier_bar=? AND courier_id=? AND (status IN ('pendiente','aceptado','camino') OR closed>?) ORDER BY id DESC LIMIT 60",(*me,int(time.time())-86400)).fetchall()
 return {'items':[card('red','S-%d'%r['id'],r['bar_name'],{'address':r['address'],'city':r['city'],'lat':r['from_lat'],'lng':r['from_lng']},r['client'],{'address':r['to_address'],'lat':r['to_lat'],'lng':r['to_lng']},r['contact'],{**shown(r),'cancelled_by':r['cancelled_by']}) for r in mine]}
def act(user,name,d):
 """Cambia SOLO el estado, y solo de un servicio asignado a quien tiene la sesión."""
 me=courier(user); do=d.get('do'); rid=number(d.get('id')); now=int(time.time())
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT * FROM courier_requests WHERE id=? AND courier_bar=? AND courier_id=?',(rid,*me)).fetchone()
  if not r: raise Stop('Este domicilio no está a tu nombre.',404)
  at=step_of(r)
  if do=='release':
   if at not in ('asignado','aceptado','recogido','camino'): raise Stop('Este domicilio está %s.'%NAMES[at].lower(),409)
   c.execute("UPDATE courier_requests SET status='pendiente',courier_bar=0,courier_id=0,courier_name='',assigned=NULL,accepted=NULL,picked=NULL,onway=NULL,declined=? WHERE id=?",(name[:60],rid)); log(c,rid,name,'No puede hacerlo'); return {'ok':True}
  if do not in STEPS: raise Stop('Acción no válida.')
  since,to=STEPS[do]
  if at==to: return {'ok':True}
  if at!=since: raise Stop('Este domicilio está %s.'%NAMES[at].lower(),409)
  c.execute({'accept':"UPDATE courier_requests SET status='aceptado',accepted=? WHERE id=?",'picked':'UPDATE courier_requests SET picked=? WHERE id=?','onway':"UPDATE courier_requests SET status='camino',onway=? WHERE id=?",'finish':"UPDATE courier_requests SET status='finalizado',closed=? WHERE id=?"}[do],(now,rid)); log(c,rid,name,NAMES[to]); return {'ok':True}
