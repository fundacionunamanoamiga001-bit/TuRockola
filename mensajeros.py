"""Domiciliarios: un bar pide uno desde su portal y la solicitud le llega a los empleados activos con rol MENSAJERO de todos los bares.
Vive en plataforma.db, aparte de los pedidos, la caja y las cuentas de cada bar. El bar sale SIEMPRE de la sesión, nunca del navegador."""
import sqlite3, time
import multibar
from multibar import Stop

ROLE='mensajero'
STATES={'pendiente':'Pendiente','aceptado':'Aceptado','camino':'En camino','finalizado':'Finalizado','cancelado':'Cancelado'}
OPEN=('pendiente','aceptado','camino'); MOST=5   # solicitudes abiertas a la vez por bar
# Lo que puede hacer el mensajero con un servicio suyo: acción -> (desde, hasta, momento que se guarda)
STEPS={'onway':(('aceptado',),'camino','onway'),'finish':(('camino',),'finalizado','closed'),'cancel':(('aceptado','camino'),'cancelado','closed')}

def setup():
 with multibar.platform() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS courier_requests(id INTEGER PRIMARY KEY AUTOINCREMENT,bar_id INTEGER NOT NULL REFERENCES bars(id),key TEXT NOT NULL,bar_name TEXT NOT NULL,address TEXT NOT NULL DEFAULT '',city TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',asked_by TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'pendiente' CHECK(status IN ('pendiente','aceptado','camino','finalizado','cancelado')),courier_bar INTEGER NOT NULL DEFAULT 0,courier_id INTEGER NOT NULL DEFAULT 0,courier_name TEXT NOT NULL DEFAULT '',cancelled_by TEXT NOT NULL DEFAULT '',created INTEGER NOT NULL,accepted INTEGER,onway INTEGER,closed INTEGER,UNIQUE(bar_id,key));
  CREATE INDEX IF NOT EXISTS courier_status ON courier_requests(status,id); CREATE INDEX IF NOT EXISTS courier_mine ON courier_requests(courier_bar,courier_id,id);
  CREATE TABLE IF NOT EXISTS courier_rejects(request INTEGER NOT NULL,courier_bar INTEGER NOT NULL,courier_id INTEGER NOT NULL,created INTEGER NOT NULL,PRIMARY KEY(request,courier_bar,courier_id));
  CREATE TABLE IF NOT EXISTS courier_log(id INTEGER PRIMARY KEY AUTOINCREMENT,request INTEGER NOT NULL,actor TEXT NOT NULL,action TEXT NOT NULL,created INTEGER NOT NULL);
  CREATE TRIGGER IF NOT EXISTS courier_bar_fixed BEFORE UPDATE OF bar_id ON courier_requests WHEN NEW.bar_id!=OLD.bar_id BEGIN SELECT RAISE(ABORT,'una solicitud no cambia de bar'); END;''')

def log(c,rid,actor,action): c.execute('INSERT INTO courier_log(request,actor,action,created) VALUES(?,?,?,?)',(rid,actor[:60],action,int(time.time())))
def number(v):
 if type(v) is not int or not 0<v<10**12: raise Stop('Solicitud no válida.')
 return v
def shown(r): return {**{k:r[k] for k in ('id','note','status','created','accepted','onway','closed')},'state':STATES[r['status']]}

# ---------- portal del bar ----------
def available():
 """Cuántos mensajeros activos hay ahora en los bares activos."""
 n=0
 for b in multibar.all_bars():
  if b['status']!='active' or 'pos' in multibar.disabled(b): continue
  try:
   db=sqlite3.connect(multibar.path(b['id']),timeout=5)
   try: n+=db.execute('SELECT COUNT(*) FROM pos_users WHERE role=? AND active=1',(ROLE,)).fetchone()[0]
   finally: db.close()
  except sqlite3.Error: pass
 return n
def of_bar(bar_id):
 bar=multibar.get(bar_id)
 with multibar.platform() as c: found=c.execute("SELECT * FROM courier_requests WHERE bar_id=? ORDER BY status IN ('pendiente','aceptado','camino') DESC,id DESC LIMIT 15",(bar_id,)).fetchall()
 return {'bar':{k:bar[k] for k in ('name','address','city')},'items':[{**shown(r),'courier':r['courier_name'],'cancelled_by':r['cancelled_by']} for r in found]}
def ask(owner,d):
 bar=multibar.get(owner['bar_id'])
 if not bar or bar['status']!='active': raise Stop('Tu establecimiento no está activo.',403)
 key=multibar.clean(d.get('key'),40)
 if len(key)<8: raise Stop('Solicitud no válida.')
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE')
  old=c.execute('SELECT id FROM courier_requests WHERE bar_id=? AND key=?',(bar['id'],key)).fetchone()
  if old: rid=old['id']   # el mismo envío repetido por una falla de conexión
  else:
   if c.execute("SELECT COUNT(*) FROM courier_requests WHERE bar_id=? AND status IN ('pendiente','aceptado','camino')",(bar['id'],)).fetchone()[0]>=MOST: raise Stop('Ya tienes %d solicitudes abiertas. Cancela o espera a que termine una.'%MOST,409)
   rid=c.execute('INSERT INTO courier_requests(bar_id,key,bar_name,address,city,note,asked_by,created) VALUES(?,?,?,?,?,?,?,?)',(bar['id'],key,bar['name'],bar['address'],bar['city'],multibar.clean(d.get('note'),200),owner['name'],int(time.time()))).lastrowid
   log(c,rid,owner['name'],'Solicitó domiciliario')
 return {'ok':True,'id':rid,'couriers':available()}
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
 me=courier(user); card=lambda r:{**shown(r),'business':r['bar_name'],'address':r['address'],'city':r['city'],'cancelled_by':r['cancelled_by']}
 with multibar.platform() as c:
  wait=c.execute("SELECT r.* FROM courier_requests r JOIN bars b ON b.id=r.bar_id AND b.status='active' WHERE r.status='pendiente' AND NOT EXISTS(SELECT 1 FROM courier_rejects x WHERE x.request=r.id AND x.courier_bar=? AND x.courier_id=?) ORDER BY r.id LIMIT 100",me).fetchall()
  mine=c.execute("SELECT * FROM courier_requests WHERE courier_bar=? AND courier_id=? ORDER BY status IN ('aceptado','camino') DESC,id DESC LIMIT 25",me).fetchall()
 return {'pending':[card(r) for r in wait],'mine':[card(r) for r in mine]}
def act(user,name,d):
 """Un solo UPDATE condicionado decide quién se queda con el servicio: dos mensajeros no pueden aceptarlo a la vez."""
 me=courier(user); do=d.get('do'); rid=number(d.get('id')); now=int(time.time())
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT r.*,b.status AS bar_status FROM courier_requests r JOIN bars b ON b.id=r.bar_id WHERE r.id=?',(rid,)).fetchone(); own=bool(r) and (r['courier_bar'],r['courier_id'])==me
  if not r or r['status']!='pendiente' and not own:
   if r and r['courier_id']: raise Stop('Otro mensajero ya aceptó este servicio.',409)
   raise Stop('El negocio canceló esta solicitud.' if r else 'Solicitud no encontrada.',409 if r else 404)
  if do=='accept':
   if own and r['status'] in ('aceptado','camino'): return {'ok':True}
   if r['status']!='pendiente' or r['bar_status']!='active': raise Stop('Esta solicitud ya no está disponible.',409)
   if not c.execute("UPDATE courier_requests SET status='aceptado',courier_bar=?,courier_id=?,courier_name=?,accepted=? WHERE id=? AND status='pendiente'",(*me,name[:60],now,rid)).rowcount: raise Stop('Otro mensajero ya aceptó este servicio.',409)
   log(c,rid,name,'Aceptó el servicio'); return {'ok':True}
  if do=='reject':
   if r['status']!='pendiente': raise Stop('Ya aceptaste este servicio. Si no puedes hacerlo, cancélalo.',409)
   if c.execute('INSERT OR IGNORE INTO courier_rejects VALUES(?,?,?,?)',(rid,*me,now)).rowcount: log(c,rid,name,'Rechazó el servicio')
   return {'ok':True}
  if do not in STEPS: raise Stop('Acción no válida.')
  if not own: raise Stop('Primero acepta el servicio.',409)
  since,to,mark=STEPS[do]
  if r['status']==to: return {'ok':True}
  if r['status'] not in since: raise Stop('Este servicio está en estado %s.'%STATES[r['status']],409)
  c.execute('UPDATE courier_requests SET status=?,%s=?,cancelled_by=? WHERE id=?'%mark,(to,now,'el mensajero' if do=='cancel' else '',rid)); log(c,rid,name,STATES[to]); return {'ok':True}
