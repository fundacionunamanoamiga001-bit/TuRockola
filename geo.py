"""Geolocalización: entradas y salidas del personal, domicilios, ubicación de clientes y del establecimiento.
Vive en la base de CADA bar, en tablas propias: no cambia las que ya existían ni las cuentas, la caja o los pedidos.
Una ubicación solo entra cuando la persona toca un botón y su equipo se lo permite. No hay seguimiento."""
import calendar, json, math, sqlite3, threading, time
import mensajeros, multibar, pos
from pos import Stop

DAYS=(30,60,90,180,365); KEEP=90                 # días que se conservan las coordenadas
LATE=120; OLDEST=7*86400; FORGOT=16*3600         # sincronizado después · lo más viejo que se recibe · ingreso sin salida
STATES={'pendiente':'Pendiente','asignado':'Asignado','aceptado':'Aceptado','recogido':'Recogido','camino':'En camino','entregado':'Entregado','cancelado':'Cancelado'}
OPEN=('pendiente','asignado','camino'); WHY=('denegado','sin_senal','no_disponible')   # por qué un registro no trae ubicación

def setup(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS geo_turnos(id INTEGER PRIMARY KEY AUTOINCREMENT,user INTEGER NOT NULL,name TEXT NOT NULL,role TEXT NOT NULL,
  in_key TEXT NOT NULL UNIQUE,in_at INTEGER NOT NULL,in_lat REAL,in_lng REAL,in_acc INTEGER,in_state TEXT NOT NULL,in_got INTEGER NOT NULL,
  out_key TEXT UNIQUE,out_at INTEGER,out_lat REAL,out_lng REAL,out_acc INTEGER,out_state TEXT NOT NULL DEFAULT '',out_got INTEGER);
 CREATE INDEX IF NOT EXISTS geo_turnos_at ON geo_turnos(in_at); CREATE INDEX IF NOT EXISTS geo_turnos_user ON geo_turnos(user,id);
 CREATE TABLE IF NOT EXISTS geo_pedidos(order_id INTEGER PRIMARY KEY,lat REAL NOT NULL,lng REAL NOT NULL,acc INTEGER,created INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS geo_entregas(id INTEGER PRIMARY KEY AUTOINCREMENT,key TEXT NOT NULL UNIQUE,order_id INTEGER UNIQUE,client TEXT NOT NULL DEFAULT '',contact TEXT NOT NULL DEFAULT '',address TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',lat REAL,lng REAL,
  from_address TEXT NOT NULL DEFAULT '',from_lat REAL,from_lng REAL,courier INTEGER NOT NULL DEFAULT 0,courier_name TEXT NOT NULL DEFAULT '',status TEXT NOT NULL DEFAULT 'pendiente' CHECK(status IN ('pendiente','asignado','camino','entregado','cancelado')),actor TEXT NOT NULL,created INTEGER NOT NULL,assigned INTEGER,onway INTEGER,closed INTEGER);
 CREATE INDEX IF NOT EXISTS geo_entregas_courier ON geo_entregas(courier,id);
 CREATE TABLE IF NOT EXISTS geo_eventos(id INTEGER PRIMARY KEY AUTOINCREMENT,key TEXT NOT NULL UNIQUE,entrega INTEGER NOT NULL,user INTEGER NOT NULL,actor TEXT NOT NULL,action TEXT NOT NULL,lat REAL,lng REAL,acc INTEGER,at INTEGER NOT NULL,got INTEGER NOT NULL);
 CREATE INDEX IF NOT EXISTS geo_eventos_entrega ON geo_eventos(entrega,id);
 CREATE TABLE IF NOT EXISTS geo_accesos(id INTEGER PRIMARY KEY AUTOINCREMENT,who TEXT NOT NULL,what TEXT NOT NULL,created INTEGER NOT NULL);''')
 have={r['name'] for r in c.execute('PRAGMA table_info(geo_entregas)')}
 for k,kind in (('accepted','INTEGER'),('picked','INTEGER'),('show_phone','INTEGER NOT NULL DEFAULT 1')):
  if k not in have: c.execute('ALTER TABLE geo_entregas ADD COLUMN %s %s'%(k,kind))
 c.execute("INSERT OR IGNORE INTO settings VALUES('geo_dias',?)",(str(KEEP),)); c.execute("INSERT OR IGNORE INTO settings VALUES('geo_sitio','{}')")
def start():
 """Borra las coordenadas vencidas aunque nadie abra el módulo."""
 def work():
  while True:
   try: mensajeros.forget(int(time.time())-KEEP*86400)
   except sqlite3.Error as e: print('Domicilios:',type(e).__name__,flush=True)
   for b in multibar.all_bars():
    if b['status']=='archived': continue
    try:
     c=sqlite3.connect(multibar.path(b['id']),timeout=15); c.row_factory=sqlite3.Row
     try:
      with c: purge(c)
     finally: c.close()
    except sqlite3.Error as e: print('Geolocalización:',type(e).__name__,flush=True)
   time.sleep(6*3600)
 threading.Thread(target=work,daemon=True).start()
def keep(c): return int(pos.setting(c,'geo_dias') or KEEP)
def purge(c):
 """Vencido el plazo se borran las coordenadas; la fecha y la hora del registro quedan."""
 old=int(time.time())-keep(c)*86400
 c.execute("UPDATE geo_turnos SET in_lat=NULL,in_lng=NULL,in_acc=NULL,in_state='eliminada' WHERE in_at<? AND in_lat IS NOT NULL",(old,)); c.execute("UPDATE geo_turnos SET out_lat=NULL,out_lng=NULL,out_acc=NULL,out_state='eliminada' WHERE out_at<? AND out_lat IS NOT NULL",(old,))
 c.execute('DELETE FROM geo_pedidos WHERE created<?',(old,)); c.execute('UPDATE geo_eventos SET lat=NULL,lng=NULL,acc=NULL WHERE at<? AND lat IS NOT NULL',(old,)); c.execute('UPDATE geo_entregas SET lat=NULL,lng=NULL WHERE created<? AND lat IS NOT NULL',(old,))
 c.execute('DELETE FROM geo_accesos WHERE created<?',(int(time.time())-365*86400,))

# ---------- datos que llegan ----------
def spot(d,must=False):
 """(latitud, longitud, precisión) o tres vacíos. Nunca se inventa una ubicación."""
 lat,lng,acc=(d.get(k) for k in ('lat','lng','acc')); real=lambda v:type(v) in (int,float) and math.isfinite(v)
 if not (real(lat) and real(lng) and -90<=lat<=90 and -180<=lng<=180) or (lat==0 and lng==0):
  if must or lat is not None or lng is not None: raise Stop('Ubicación no válida.')
  return None,None,None
 return round(lat,6),round(lng,6),min(int(acc),100000) if real(acc) and acc>=0 else None
def key_of(d):
 k=pos.words(d.get('key'),60)
 if len(k)<8: raise Stop('Solicitud no válida.')
 return k
def when_of(d):
 """La hora original del registro, aunque llegue después de recuperar la conexión."""
 now=int(time.time()); at=d.get('at')
 if type(at) is not int: raise Stop('Hora no válida.')
 if at<now-OLDEST: raise Stop('Ese registro es de hace más de 7 días.',410)
 return min(at,now),now
def number(v):
 if type(v) is not int or not 0<v<10**12: raise Stop('Registro no válido.')
 return v

# ---------- entrada y salida ----------
def staff(user):
 if user['admin'] or not user['id']: raise Stop('La entrada y la salida son de los empleados.',403)
 return user
def current(c,user): return pos.one(c,"SELECT * FROM geo_turnos WHERE user=? AND out_at IS NULL AND in_at>? ORDER BY id DESC LIMIT 1",user['id'],int(time.time())-FORGOT)
def mine(c,user):
 if user['admin']: return {'staff':False}
 r=current(c,user); return {'staff':True,'id':user['id'],'courier':user['role']==mensajeros.ROLE,'open':{'key':r['in_key'],'at':r['in_at'],'place':r['in_lat'] is not None} if r else None,'days':keep(c)}
def clock(c,user,d):
 """Registra la entrada o la salida. La misma clave dos veces es el mismo registro."""
 staff(user); key=key_of(d); at,now=when_of(d); lat,lng,acc=spot(d); state='ok' if lat is not None else d.get('state') if d.get('state') in WHY else 'no_disponible'
 if d.get('kind')=='in':
  old=pos.one(c,'SELECT * FROM geo_turnos WHERE in_key=?',key)
  if old and old['user']!=user['id']: raise Stop('Registro no válido.')
  if not old:
   live=pos.one(c,'SELECT * FROM geo_turnos WHERE user=? AND out_at IS NULL AND in_at BETWEEN ? AND ?',user['id'],at-FORGOT,at+FORGOT)
   if live: return {'ok':True,'at':live['in_at'],'key':live['in_key'],'already':True}   # ya tenía entrada: no se duplica
   c.execute('INSERT INTO geo_turnos(user,name,role,in_key,in_at,in_lat,in_lng,in_acc,in_state,in_got) VALUES(?,?,?,?,?,?,?,?,?,?)',(user['id'],user['name'],user['role'],key,at,lat,lng,acc,state,now))
  return {'ok':True,'at':old['in_at'] if old else at,'key':key}
 if d.get('kind')!='out': raise Stop('Registro no válido.')
 old=pos.one(c,'SELECT user,out_at FROM geo_turnos WHERE out_key=?',key)
 if old: return {'ok':True,'at':old['out_at']}
 r=pos.one(c,'SELECT * FROM geo_turnos WHERE in_key=? AND user=?',pos.words(d.get('entry'),60),user['id'])
 if not r: raise Stop('Primero registra tu entrada.',409)
 if r['out_at'] is not None: return {'ok':True,'at':r['out_at']}   # la salida ya quedó desde otro equipo
 if at<r['in_at']: raise Stop('La salida no puede ser antes de la entrada.')
 c.execute('UPDATE geo_turnos SET out_key=?,out_at=?,out_lat=?,out_lng=?,out_acc=?,out_state=?,out_got=? WHERE id=?',(key,at,lat,lng,acc,state,now,r['id']))
 return {'ok':True,'at':at}

# ---------- clientes ----------
def from_order(c,d):
 """Guarda la ubicación que el cliente decidió compartir con el domicilio que acaba de crear. Si no sirve, el pedido sigue igual."""
 try: lat,lng,acc=spot(d) if isinstance(d,dict) else (None,None,None)
 except Stop: return
 oid=c.execute('SELECT last_insert_rowid()').fetchone()[0]
 if lat is not None and pos.one(c,'SELECT 1 FROM orders WHERE id=? AND delivery=1',oid): c.execute('INSERT OR IGNORE INTO geo_pedidos VALUES(?,?,?,?,?)',(oid,lat,lng,acc,int(time.time())))
def of_order(c,oid):
 r=pos.one(c,'SELECT lat,lng FROM geo_pedidos WHERE order_id=?',oid); return dict(r) if r else None

# ---------- establecimiento ----------
def site(c):
 bar=multibar.get(multibar.current_id())
 try: s=json.loads(pos.setting(c,'geo_sitio') or '{}')
 except ValueError: s={}
 return {'name':bar['name'],'address':s.get('address') or bar['address'],'city':s.get('city') or bar['city'],'lat':s.get('lat'),'lng':s.get('lng'),'by':s.get('by',''),'at':s.get('at')}
def save(c,key,value): c.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(key,value))

# ---------- domicilios ----------
def sync(c):
 """Si en el POS cancelaron o entregaron el pedido, su domicilio queda igual. Al revés no se toca el POS."""
 now=int(time.time())
 for was,to in (('rejected','cancelado'),('served','entregado')): c.execute("UPDATE geo_entregas SET status=?,closed=? WHERE status IN ('pendiente','asignado','camino') AND order_id IN (SELECT id FROM orders WHERE status=?)",(to,now,was))
def couriers(c): return pos.rows(c,"SELECT id,COALESCE(NULLIF(full_name,''),name) AS name FROM pos_users WHERE role=? AND active=1 ORDER BY 2",mensajeros.ROLE)
def step_of(r): return r['status'] if r['status']!='asignado' else 'recogido' if r['picked'] else 'aceptado' if r['accepted'] else 'asignado'
def shown(r):
 return {**{k:r[k] for k in ('id','order_id','client','contact','address','note','lat','lng','courier','courier_name','status','created','assigned','accepted','picked','onway','closed','show_phone')},'state':STATES[step_of(r)]}
def waiting(c):
 """Pedidos a domicilio del POS que todavía no tienen mensajero."""
 import servicio
 busy={k for k,r in servicio.runs().items() if r['step']!='cancelado'}   # ya los lleva un mensajero de NEBULA
 found=pos.rows(c,"SELECT o.id AS order_id,o.address,o.note,o.contact,o.phone,o.created,COALESCE(u.name,'') AS client,g.lat,g.lng FROM orders o LEFT JOIN customers u ON u.phone=o.phone LEFT JOIN geo_pedidos g ON g.order_id=o.id WHERE o.delivery=1 AND o.status IN ('pending','accepted') AND NOT EXISTS(SELECT 1 FROM geo_entregas e WHERE e.order_id=o.id) ORDER BY o.id LIMIT 100")
 return [x for x in found if x['order_id'] not in busy]
def deliver(c,user,d):
 """Lo que hace el negocio: crear, ubicar, asignar o cancelar un domicilio."""
 do=d.get('do'); now=int(time.time()); sync(c); s=site(c)
 if do=='create':
  key=key_of(d); old=pos.one(c,'SELECT id FROM geo_entregas WHERE key=?',key)
  if old: return {'ok':True,'id':old['id']}
  if d.get('order'):
   o=next((x for x in waiting(c) if x['order_id']==number(d['order'])),None)
   if not o:
    same=pos.one(c,'SELECT id FROM geo_entregas WHERE order_id=?',d['order'])
    if same: eid=same['id']
    else: raise Stop('Ese pedido ya no está pendiente.',409)
   else: eid=c.execute('INSERT INTO geo_entregas(key,order_id,client,contact,address,note,lat,lng,from_address,from_lat,from_lng,actor,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(key,o['order_id'],o['client'],o['contact'] or '+'+str(o['phone']),o['address'],o['note'] or '',o['lat'],o['lng'],s['address'],s['lat'],s['lng'],user['name'],now)).lastrowid
  else:
   address=pos.words(d.get('address'),120)
   if len(address)<6: raise Stop('Escribe la dirección de entrega.')
   lat,lng,_=spot(d); eid=c.execute('INSERT INTO geo_entregas(key,client,contact,address,note,lat,lng,from_address,from_lat,from_lng,actor,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(key,pos.words(d.get('client'),60),pos.words(d.get('contact'),20),address,pos.words(d.get('note'),160),lat,lng,s['address'],s['lat'],s['lng'],user['name'],now)).lastrowid
  if d.get('courier'): deliver(c,user,{'do':'assign','id':eid,'courier':d['courier'],'phone':d.get('phone')})
  return {'ok':True,'id':eid}
 e=pos.one(c,'SELECT * FROM geo_entregas WHERE id=?',number(d.get('id')))
 if not e: raise Stop('Domicilio no encontrado.',404)
 if e['status'] not in OPEN: raise Stop('Ese domicilio ya está %s.'%STATES[e['status']].lower(),409)
 if do=='assign':
  who=next((x for x in couriers(c) if x['id']==number(d.get('courier'))),None)
  if not who: raise Stop('Elige un mensajero activo.',409)
  if type(d.get('phone')) is bool: c.execute('UPDATE geo_entregas SET show_phone=? WHERE id=?',(1 if d['phone'] else 0,e['id']))
  if e['courier']!=who['id']: c.execute("UPDATE geo_entregas SET courier=?,courier_name=?,status='asignado',assigned=?,accepted=NULL,picked=NULL,onway=NULL WHERE id=?",(who['id'],who['name'],now,e['id'])); event(c,e['id'],user,'Asignado a '+who['name'],'n%d-%d-%d'%(e['id'],who['id'],time.time_ns()),now,now); mensajeros.assigned((multibar.current_id(),who['id']),'D-%d'%e['id'],s['name'],e['address'])
 elif do=='cancel': c.execute("UPDATE geo_entregas SET status='cancelado',closed=? WHERE id=?",(now,e['id'])); event(c,e['id'],user,'Cancelado','c%d'%e['id'],now,now)
 elif do=='place': lat,lng,_=spot(d,True); c.execute('UPDATE geo_entregas SET lat=?,lng=? WHERE id=?',(lat,lng,e['id']))
 else: raise Stop('Acción no válida.')
 return {'ok':True,'id':e['id']}
def event(c,eid,user,action,key,at,now,place=(None,None,None)): c.execute('INSERT INTO geo_eventos(key,entrega,user,actor,action,lat,lng,acc,at,got) VALUES(?,?,?,?,?,?,?,?,?,?)',(key,eid,user['id'],user['name'],action,*place,at,now))
def carrier(user):
 if user['admin'] or user['role']!=mensajeros.ROLE: raise Stop('Esta sección es solo para mensajeros.',403)
def bag(c,user):
 """Solo los domicilios que este mensajero tiene asignados en su propio bar."""
 carrier(user); sync(c); s=site(c)
 return {'items':[mensajeros.card('geo','D-%d'%r['id'],s['name'],{'address':r['from_address'] or s['address'],'city':s['city'],'lat':s['lat'] if r['from_lat'] is None else r['from_lat'],'lng':s['lng'] if r['from_lat'] is None else r['from_lng']},r['client'],{'address':r['address'],'lat':r['lat'],'lng':r['lng']},r['contact'] if r['show_phone'] else '',{**shown(r),'status':step_of(r)}) for r in c.execute("SELECT * FROM geo_entregas WHERE courier=? AND (status IN ('asignado','camino') OR closed>?) ORDER BY id DESC LIMIT 60",(user['id'],int(time.time())-86400))]}
MOVING=('asignado','aceptado','recogido','camino')   # el orden que sigue el mensajero: acción -> (título, desde, hasta)
STEPS={'accept':('Aceptado',('asignado',),'aceptado'),'picked':('Recogió el pedido',('aceptado',),'recogido'),'onway':('En camino',('recogido',),'camino'),'delivered':('Entregado',('camino',),'entregado'),'release':('No puede hacerlo',MOVING,'pendiente'),'share':('Compartió su ubicación',MOVING,'')}
def advance(c,user,d):
 """El mensajero actualiza su domicilio. La ubicación va solo si la quiso enviar con esa acción."""
 carrier(user); key=key_of(d); at,now=when_of(d); place=spot(d); step=STEPS.get(d.get('do'))
 if not step: raise Stop('Acción no válida.')
 if pos.one(c,'SELECT 1 FROM geo_eventos WHERE key=?',key): return {'ok':True}
 sync(c); e=pos.one(c,'SELECT * FROM geo_entregas WHERE id=?',number(d.get('id')))
 if not e or e['courier']!=user['id']: raise Stop('Este domicilio ya no está a tu nombre.',409)
 title,since,to=step; now_in=step_of(e)
 if now_in==to: return {'ok':True}
 if now_in not in since: raise Stop('Este domicilio está %s.'%STATES[now_in].lower(),409)
 if not to and place[0] is None: raise Stop('No llegó la ubicación.')
 if to in ('aceptado','recogido'): c.execute('UPDATE geo_entregas SET %s=? WHERE id=?'%{'aceptado':'accepted','recogido':'picked'}[to],(at,e['id']))
 elif to=='camino': c.execute("UPDATE geo_entregas SET status='camino',onway=? WHERE id=?",(at,e['id']))
 elif to=='entregado': c.execute("UPDATE geo_entregas SET status='entregado',closed=? WHERE id=?",(at,e['id']))
 elif to=='pendiente': c.execute("UPDATE geo_entregas SET status='pendiente',courier=0,courier_name='',assigned=NULL,accepted=NULL,picked=NULL,onway=NULL WHERE id=?",(e['id'],))
 event(c,e['id'],user,title,key,at,now,place); return {'ok':True}

# ---------- panel del negocio ----------
def boss(user):
 if user['role']!='administrador': raise Stop('Solo el administrador puede consultar las ubicaciones.',403)
 return user
def seen(c,user,what):
 """Queda quién consultó. La misma consulta repetida en 10 minutos cuenta una vez."""
 now=int(time.time())
 if not pos.one(c,'SELECT 1 FROM geo_accesos WHERE who=? AND what=? AND created>?',user['name'],what,now-600): c.execute('INSERT INTO geo_accesos(who,what,created) VALUES(?,?,?)',(user['name'],what,now))
def day(v):
 """'2026-12-31' en hora de Colombia -> segundos."""
 try: return calendar.timegm(time.strptime(v,'%Y-%m-%d'))+18000
 except (TypeError,ValueError): raise Stop('Fecha no válida.')
def panel(c,user,q):
 boss(user); purge(c); sync(c); a,b=day(q.get('from')),day(q.get('to'))+86400; who=int(q['user']) if str(q.get('user') or '').isdigit() else 0
 if not a<b<=a+367*86400: raise Stop('Elige un rango de hasta un año.')
 names=pos.rows(c,'SELECT DISTINCT user AS id,name FROM geo_turnos UNION SELECT id,name FROM pos_users WHERE active=1 ORDER BY 2'); people={}
 for n in names: people.setdefault(n['id'],n['name'])
 seen(c,user,'Ubicaciones del %s al %s%s'%(q['from'],q['to'],' · '+people.get(who,'') if who else ''))
 now=int(time.time()); turns=pos.rows(c,'SELECT id,user,name,role,in_at,in_lat,in_lng,in_acc,in_state,in_got,out_at,out_lat,out_lng,out_acc,out_state,out_got FROM geo_turnos WHERE in_at>=? AND in_at<? AND (?=0 OR user=?) ORDER BY in_at DESC LIMIT 500',a,b,who,who)
 for t in turns: t['late_in']=t.pop('in_got')-t['in_at']>LATE; got=t.pop('out_got'); t['late_out']=bool(got) and got-t['out_at']>LATE; t['forgot']=t['out_at'] is None and t['in_at']<now-FORGOT
 jobs=[shown(r) for r in c.execute("SELECT * FROM geo_entregas WHERE ((created>=? AND created<?) OR status IN ('pendiente','asignado','camino')) AND (?=0 OR courier=?) ORDER BY status IN ('pendiente','asignado','camino') DESC,id DESC LIMIT 300",(a,b,who,who))]
 for j in jobs: j['events']=pos.rows(c,'SELECT actor,action,lat,lng,at FROM geo_eventos WHERE entrega=? ORDER BY id',j['id'])
 return {'site':site(c),'people':[{'id':k,'name':v} for k,v in people.items()],'turns':turns,'waiting':[] if who else waiting(c),'jobs':jobs,'couriers':couriers(c),
  'where':pos.rows(c,'SELECT e.user,u.name,e.action,e.lat,e.lng,e.acc,e.at FROM geo_eventos e JOIN pos_users u ON u.id=e.user WHERE e.id IN (SELECT MAX(id) FROM geo_eventos WHERE lat IS NOT NULL AND at>=? AND at<? AND (?=0 OR user=?) GROUP BY user)',a,b,who,who),
  'clients':[] if who else pos.rows(c,"SELECT g.order_id,g.lat,g.lng,g.acc,g.created,o.address,COALESCE(u.name,'') AS client FROM geo_pedidos g JOIN orders o ON o.id=g.order_id LEFT JOIN customers u ON u.phone=o.phone WHERE g.created>=? AND g.created<? ORDER BY g.order_id DESC LIMIT 300",a,b),
  'days':keep(c),'choices':DAYS,'log':pos.rows(c,'SELECT who,what,created FROM geo_accesos ORDER BY id DESC LIMIT 50')}
def write(c,user,action,d):
 if action=='turno': return clock(c,user,d)
 if action=='entrega': return advance(c,user,d)
 boss(user); now=int(time.time())
 if action=='domicilio': return deliver(c,user,d)
 if action=='sitio':
  address,city=pos.words(d.get('address'),120),pos.words(d.get('city'),40); lat,lng,_=spot(d); save(c,'geo_sitio',json.dumps({'address':address,'city':city,'lat':lat,'lng':lng,'by':user['name'],'at':now},ensure_ascii=False)); seen(c,user,'Cambió la ubicación del establecimiento'); return {'ok':True}
 if action=='plazo':
  if d.get('days') not in DAYS: raise Stop('Elige un plazo de la lista.')
  save(c,'geo_dias',str(d['days'])); purge(c); seen(c,user,'Cambió el plazo de conservación a %d días'%d['days']); return {'ok':True}
 if action=='borrar':
  # Elimina las coordenadas de un registro, o todas las que hay. La hora de entrada y salida queda.
  if d.get('all') is True:
   c.execute("UPDATE geo_turnos SET in_lat=NULL,in_lng=NULL,in_acc=NULL,in_state='eliminada' WHERE in_lat IS NOT NULL"); c.execute("UPDATE geo_turnos SET out_lat=NULL,out_lng=NULL,out_acc=NULL,out_state='eliminada' WHERE out_lat IS NOT NULL"); c.execute('DELETE FROM geo_pedidos'); c.execute('UPDATE geo_eventos SET lat=NULL,lng=NULL,acc=NULL'); c.execute("UPDATE geo_entregas SET lat=NULL,lng=NULL WHERE status IN ('entregado','cancelado')"); mensajeros.forget(now+1,multibar.current_id()); seen(c,user,'Borró todas las ubicaciones guardadas')
  else:
   r=pos.one(c,'SELECT id,name FROM geo_turnos WHERE id=?',number(d.get('id')))
   if not r: raise Stop('Registro no encontrado.',404)
   c.execute("UPDATE geo_turnos SET in_state=CASE WHEN in_lat IS NULL THEN in_state ELSE 'eliminada' END,out_state=CASE WHEN out_lat IS NULL THEN out_state ELSE 'eliminada' END,in_lat=NULL,in_lng=NULL,in_acc=NULL,out_lat=NULL,out_lng=NULL,out_acc=NULL WHERE id=?",(r['id'],)); seen(c,user,'Borró la ubicación del registro %d de %s'%(r['id'],r['name']))
  return {'ok':True}
 raise Stop('No encontrado.',404)

def get(h,c,path,args):
 user=pos.current(h,c); what=path.rsplit('/',1)[1]
 if not user: return 401,{'error':'Ingresa con tu cuenta.'}
 try:
  if what=='mio': out=mine(c,user)
  elif what=='entregas': out=bag(c,user)
  elif what=='panel': out=panel(c,user,{k:v[0] for k,v in args.items()})
  else: return 404,{'error':'No encontrado.'}
  return 200,{**out,'clock':int(time.time())}
 except Stop as e: return e.status,{'error':str(e)}
def post(h,c,path,d):
 try:
  c.execute('BEGIN IMMEDIATE'); user=pos.current(h,c)
  if not user: raise Stop('Ingresa con tu cuenta.',401)
  return 200,write(c,user,path.rsplit('/',1)[1],d)
 except Stop as e: c.rollback(); return e.status,{'error':str(e)}
