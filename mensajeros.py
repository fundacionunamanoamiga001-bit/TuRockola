"""Domiciliarios: un bar pide un servicio desde su portal y les llega a TODOS los mensajeros activos de NEBULA; el primero que acepta se lo queda.
Mientras está disponible solo muestra a dónde recoger y entregar; el cliente, su teléfono y las observaciones los ve únicamente quien lo aceptó.
Vive en plataforma.db, aparte de los pedidos, la caja y las cuentas de cada bar. El bar sale SIEMPRE de la sesión, nunca del navegador."""
import math, sqlite3, threading, time
import avisos, despachos, multibar
from multibar import Stop

ROLE='mensajero'
OPEN=('pendiente','aceptado','camino'); MOST=20   # solicitudes abiertas a la vez por bar
# Datos que se agregaron después. «picked» es cuándo recogió el pedido; «declined», quién dijo que no podía.
EXTRA=(('client',"TEXT NOT NULL DEFAULT ''"),('to_address',"TEXT NOT NULL DEFAULT ''"),('contact',"TEXT NOT NULL DEFAULT ''"),('to_lat','REAL'),('to_lng','REAL'),('from_lat','REAL'),('from_lng','REAL'),('assigned','INTEGER'),('picked','INTEGER'),('declined',"TEXT NOT NULL DEFAULT ''"),('notified','INTEGER NOT NULL DEFAULT 0'),('notices','INTEGER NOT NULL DEFAULT 0'),('order_id','INTEGER NOT NULL DEFAULT 0'))
TRY={'every':(2,1,60),'times':(10,0,100)}   # reintentos: cada cuántos minutos y cuántas veces (valor inicial, mínimo, máximo)
NEW='NEBULA CLUB – NUEVA SOLICITUD DE DOMICILIO'; TAKEN='DOMICILIO YA ASIGNADO'
# Lo que hace el mensajero, en orden: acción -> desde, hasta
STEPS={'accept':('asignado','aceptado'),'picked':('aceptado','recogido'),'onway':('recogido','camino'),'finish':('camino','entregado')}
NAMES={'pendiente':'Buscando mensajero','asignado':'Asignado','aceptado':'Aceptado','recogido':'Recogido','camino':'En camino','entregado':'Entregado','cancelado':'Cancelado'}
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
  c.execute('CREATE TABLE IF NOT EXISTS courier_config(key TEXT PRIMARY KEY,value INTEGER NOT NULL)')
  have={r['name'] for r in c.execute('PRAGMA table_info(courier_requests)')}
  for k,kind in EXTRA:
   if k not in have: c.execute('ALTER TABLE courier_requests ADD COLUMN %s %s'%(k,kind))
  c.execute("CREATE UNIQUE INDEX IF NOT EXISTS courier_order ON courier_requests(bar_id,order_id) WHERE order_id!=0 AND status IN ('pendiente','aceptado','camino')")   # un pedido no pide dos mensajeros a la vez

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
def roster():
 """Mensajeros activos de los bares activos. Es la única lista de quién recibe solicitudes."""
 out=[]
 for b in multibar.all_bars():
  if b['status']!='active' or 'pos' in multibar.disabled(b): continue
  try:
   db=sqlite3.connect(multibar.path(b['id']),timeout=5)
   try: out+=[{'bar':b['id'],'id':i,'name':n,'bar_name':b['name']} for i,n in db.execute("SELECT id,COALESCE(NULLIF(full_name,''),name) FROM pos_users WHERE role=? AND active=1 ORDER BY 2",(ROLE,))]
   finally: db.close()
  except sqlite3.Error: pass
 return out
def of_bar(bar_id):
 import cuentas, geo
 with cuentas.bar_db(bar_id) as c: bar=geo.site(c)
 names={b['id']:b['name'] for b in multibar.all_bars()}
 with multibar.platform() as c: found=c.execute("SELECT * FROM courier_requests WHERE bar_id=? ORDER BY status IN ('pendiente','aceptado','camino') DESC,id DESC LIMIT 30",(bar_id,)).fetchall()
 return {'bar':{k:bar[k] for k in ('name','address','city')},'blocked':despachos.blocked(bar_id),'items':[{**shown(r),'courier':r['courier_name'],'courier_bar':names.get(r['courier_bar'],'') if r['courier_bar']!=bar_id else '','client':r['client'],'address':r['to_address'],'declined':r['declined'],'cancelled_by':r['cancelled_by']} for r in found]}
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
 with multibar.platform() as c: despachos.allowed(c,bar['id'])
 address=multibar.clean(d.get('address'),120); client=multibar.clean(d.get('client'),60); phone=perfiles.phone_of(d.get('phone'))
 if len(address)<6: raise Stop('Escribe la dirección de entrega.')
 try: lat,lng,_=geo.spot(d)
 except geo.Stop as e: raise Stop(str(e))
 with cuentas.bar_db(bar['id']) as c: site=geo.site(c)
 now=int(time.time()); order=number(d['order']) if d.get('order') else 0   # pedido del POS al que pertenece
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE')
  old=c.execute('SELECT id FROM courier_requests WHERE bar_id=? AND key=?',(bar['id'],key)).fetchone()
  if old: return {'ok':True,'id':old['id']}
  despachos.allowed(c,bar['id'])   # otra vez, ya con la base tomada: apagarlo rige de inmediato
  if c.execute("SELECT COUNT(*) FROM courier_requests WHERE bar_id=? AND status IN ('pendiente','aceptado','camino')",(bar['id'],)).fetchone()[0]>=MOST: raise Stop('Ya tienes %d solicitudes abiertas. Cancela o espera a que termine una.'%MOST,409)
  rid=c.execute('INSERT INTO courier_requests(bar_id,key,bar_name,address,city,note,asked_by,created,client,to_address,contact,to_lat,to_lng,from_lat,from_lng,order_id,notified) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(bar['id'],key,bar['name'],site['address'],site['city'],multibar.clean(d.get('note'),200),owner['name'],now,client,address,phone,lat,lng,site['lat'],site['lng'],order,now)).lastrowid
  log(c,rid,owner['name'],'Solicitó domiciliario')
 offer(rid); return {'ok':True,'id':rid,'couriers':len(roster())}

# ---------- avisos ----------
def policy():
 with multibar.platform() as c: have={r['key']:r['value'] for r in c.execute('SELECT * FROM courier_config')}
 return {k:have.get(k,v[0]) for k,v in TRY.items()}
def configure(d):
 for k,(_,low,high) in TRY.items():
  if type(d.get(k)) is not int or not low<=d[k]<=high: raise Stop('Escribe un número entre %d y %d.'%(low,high))
 with multibar.platform() as c: c.executemany('INSERT OR REPLACE INTO courier_config VALUES(?,?)',[(k,d[k]) for k in TRY]); multibar.audit(c,0,'Cambió los reintentos de domicilios','cada %d min · %d veces'%(d['every'],d['times']))
 return {'ok':True}
def far(r):
 """Kilómetros en línea recta entre recogida y entrega, si se conocen los dos puntos."""
 if None in (r['from_lat'],r['from_lng'],r['to_lat'],r['to_lng']): return None
 a,b,c,d=(math.radians(r[k]) for k in ('from_lat','from_lng','to_lat','to_lng')); h=math.sin((c-a)/2)**2+math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2; return round(12742*math.asin(min(1,math.sqrt(h))),1)
def km(v): return ('%s km en línea recta'%str(v).replace('.',',')) if v is not None else ''
def refused(c,rid): return {(x['courier_bar'],x['courier_id']) for x in c.execute('SELECT * FROM courier_rejects WHERE request=?',(rid,))}
def offer(rid,first=True):
 """Avisa a todos los mensajeros habilitados que no la hayan rechazado. Solo cuenta como intento si había algún celular para avisar."""
 with multibar.platform() as c:
  r=c.execute("SELECT * FROM courier_requests WHERE id=? AND status='pendiente' AND courier_id=0",(rid,)).fetchone(); out=refused(c,rid)
 if not r: return 0
 n=avisos.notify({(x['bar'],x['id']) for x in roster()}-out,'S-%d'%rid,NEW,' · '.join(x for x in ('Recoger: %s'%r['bar_name']+(', '+r['address'] if r['address'] else ''),'Entregar: '+(r['to_address'] or 'por confirmar'),km(far(r))) if x))
 with multibar.platform() as c: c.execute('UPDATE courier_requests SET notified=?,notices=notices+? WHERE id=?',(int(time.time()),1 if n and not first else 0,rid))
 return n
def settle(rid,title,but=None):
 """Reemplaza el aviso en los celulares de los demás, sin sonido."""
 with multibar.platform() as c: r=c.execute('SELECT * FROM courier_requests WHERE id=?',(rid,)).fetchone(); out=refused(c,rid)
 avisos.notify({(x['bar'],x['id']) for x in roster()}-out-{but},'S-%d'%rid,title,'Solicitud de '+r['bar_name'],quiet=True)
def assigned(who,tag,business,address):
 """El bar le asignó directamente un domicilio a uno de sus mensajeros (módulo Geolocalización)."""
 avisos.notify([who],tag,'NEBULA CLUB – TE ASIGNARON UN DOMICILIO','Recoger: %s · Entregar: %s'%(business,address))
def again():
 """Vuelve a avisar de lo que nadie ha aceptado, según los reintentos configurados."""
 p=policy(); now=int(time.time())
 with multibar.platform() as c: due=[r[0] for r in c.execute("SELECT r.id FROM courier_requests r JOIN bars b ON b.id=r.bar_id AND b.status='active' WHERE r.status='pendiente' AND r.courier_id=0 AND r.notices<? AND r.notified<=? ORDER BY r.id LIMIT 50",(p['times'],now-p['every']*60))]
 for rid in due: offer(rid,False)
def start():
 def work():
  while True:
   time.sleep(5)
   try: again()
   except Exception as e: print('Reintentos de domicilios:',type(e).__name__,flush=True)
 threading.Thread(target=work,daemon=True).start()

# ---------- cancelar, desde el portal ----------
def withdraw(owner,d):
 with multibar.platform() as c:
  r=c.execute('SELECT * FROM courier_requests WHERE id=? AND bar_id=?',(number(d.get('id')),owner['bar_id'])).fetchone()
  if not r: raise Stop('Solicitud no encontrada.',404)
  if r['status']=='cancelado': return {'ok':True}
  if not c.execute("UPDATE courier_requests SET status='cancelado',cancelled_by=?,closed=? WHERE id=? AND status IN ('pendiente','aceptado','camino')",('el negocio',int(time.time()),r['id'])).rowcount: raise Stop('Ese servicio ya terminó.',409)
  log(c,r['id'],owner['name'],'Canceló la solicitud')
 if r['courier_id']: avisos.notify([(r['courier_bar'],r['courier_id'])],'S-%d'%r['id'],'DOMICILIO CANCELADO',r['bar_name']+' canceló el domicilio.')
 else: settle(r['id'],'SOLICITUD CANCELADA')
 return {'ok':True}

# ---------- mensajero ----------
def courier(user):
 """Solo un empleado con ese rol: ni otros empleados ni el administrador. La sesión ya comprobó que la cuenta está activa."""
 if user['admin'] or user['role']!=ROLE: raise Stop('Esta sección es solo para mensajeros.',403)
 return multibar.current_id(),user['id']
def board(user):
 """Lo suyo, lo que está disponible para todos y lo que dejó de estarlo hace un momento."""
 me=courier(user); now=int(time.time())
 with multibar.platform() as c:
  mine=c.execute("SELECT * FROM courier_requests WHERE courier_bar=? AND courier_id=? AND (status IN ('pendiente','aceptado','camino') OR closed>?) ORDER BY id DESC LIMIT 60",(*me,now-86400)).fetchall()
  free=c.execute("SELECT r.* FROM courier_requests r JOIN bars b ON b.id=r.bar_id AND b.status='active' WHERE r.status='pendiente' AND r.courier_id=0 AND NOT EXISTS(SELECT 1 FROM courier_rejects x WHERE x.request=r.id AND x.courier_bar=? AND x.courier_id=?) ORDER BY r.id LIMIT 100",me).fetchall()
  gone=c.execute("SELECT id,status FROM courier_requests WHERE (courier_id!=0 OR status='cancelado') AND NOT (courier_bar=? AND courier_id=?) AND MAX(COALESCE(assigned,0),COALESCE(closed,0))>? ORDER BY id DESC LIMIT 100",(*me,now-300)).fetchall()
 return {'items':[card('red','S-%d'%r['id'],r['bar_name'],{'address':r['address'],'city':r['city'],'lat':r['from_lat'],'lng':r['from_lng']},r['client'],{'address':r['to_address'],'lat':r['to_lat'],'lng':r['to_lng']},r['contact'],{**shown(r),'cancelled_by':r['cancelled_by']}) for r in mine],
  'offers':[{'id':r['id'],'number':'S-%d'%r['id'],'business':r['bar_name'],'pickup':{'address':r['address'],'city':r['city']},'delivery':r['to_address'],'far':km(far(r)),'created':r['created']} for r in free],'gone':{r['id']:'cancelado' if r['status']=='cancelado' else 'asignado' for r in gone}}
def take(me,name,rid):
 """Un solo UPDATE condicionado decide quién se queda con el domicilio: aunque varios acepten a la vez, gana uno."""
 now=int(time.time())
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute("UPDATE courier_requests SET status='aceptado',courier_bar=?,courier_id=?,courier_name=?,assigned=?,accepted=?,declined='' WHERE id=? AND status='pendiente' AND courier_id=0 AND EXISTS(SELECT 1 FROM bars b WHERE b.id=bar_id AND b.status='active')",(*me,name[:60],now,now,rid)).rowcount:
   r=c.execute('SELECT status,courier_id FROM courier_requests WHERE id=?',(rid,)).fetchone()
   if not r: raise Stop('Solicitud no encontrada.',404)
   raise Stop(TAKEN if r['courier_id'] else 'El negocio canceló esta solicitud.' if r['status']=='cancelado' else 'Esta solicitud ya no está disponible.',409)
  log(c,rid,name,'Aceptó el domicilio (mensajero %d del bar %d)'%(me[1],me[0]))
 settle(rid,TAKEN,me); return {'ok':True}
def act(user,name,d):
 """Acepta o rechaza una solicitud disponible, o cambia SOLO el estado de un domicilio suyo."""
 me=courier(user); do=d.get('do'); rid=number(d.get('id')); now=int(time.time())
 with multibar.platform() as c: r=c.execute('SELECT courier_bar,courier_id FROM courier_requests WHERE id=?',(rid,)).fetchone()
 if not r: raise Stop('Solicitud no encontrada.',404)
 if (r['courier_bar'],r['courier_id'])!=me:
  if do=='accept': return take(me,name,rid)
  if do!='reject': raise Stop('Este domicilio no está a tu nombre.',404)
  with multibar.platform() as c:
   if c.execute('INSERT OR IGNORE INTO courier_rejects VALUES(?,?,?,?)',(rid,*me,now)).rowcount: log(c,rid,name,'Rechazó la solicitud')
  return {'ok':True}   # los demás la siguen viendo
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT * FROM courier_requests WHERE id=? AND courier_bar=? AND courier_id=?',(rid,*me)).fetchone()
  if not r: raise Stop('Este domicilio no está a tu nombre.',404)
  at=step_of(r)
  if do=='release':
   if at not in ('asignado','aceptado','recogido','camino'): raise Stop('Este domicilio está %s.'%NAMES[at].lower(),409)
   c.execute("UPDATE courier_requests SET status='pendiente',courier_bar=0,courier_id=0,courier_name='',assigned=NULL,accepted=NULL,picked=NULL,onway=NULL,declined=?,notified=?,notices=0 WHERE id=?",(name[:60],now,rid)); c.execute('INSERT OR IGNORE INTO courier_rejects VALUES(?,?,?,?)',(rid,*me,now)); log(c,rid,name,'No puede hacerlo')
  elif do not in STEPS: raise Stop('Acción no válida.')
  else:
   since,to=STEPS[do]
   if at==to: return {'ok':True}
   if at!=since: raise Stop('Este domicilio está %s.'%NAMES[at].lower(),409)
   c.execute({'accept':"UPDATE courier_requests SET status='aceptado',accepted=? WHERE id=?",'picked':'UPDATE courier_requests SET picked=? WHERE id=?','onway':"UPDATE courier_requests SET status='camino',onway=? WHERE id=?",'finish':"UPDATE courier_requests SET status='finalizado',closed=? WHERE id=?"}[do],(now,rid)); log(c,rid,name,NAMES[to])
 if do=='release': offer(rid)   # vuelve a estar disponible para los demás
 return {'ok':True}
