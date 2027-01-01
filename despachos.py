"""Control de domicilios por negocio, solo para el súper administrador: cuántos ha pedido cada uno, su estado de pago y si puede pedir más.
Las solicitudes viven en courier_requests y aquí solo se cuentan. La puerta que decide es allowed(), dentro de la misma transacción que crea la solicitud."""
import sqlite3, time
import multibar
from multibar import Stop

PAY={'':'SIN DEFINIR','pagado':'PAGADO','pendiente':'PENDIENTE DE PAGO','vencido':'VENCIDO'}
FIRST={'authorized':0,'pay':'pendiente','updated':0}   # un negocio nuevo empieza sin autorización
def setup():
 with multibar.platform() as c:
  old=c.execute("SELECT 1 FROM sqlite_master WHERE name='courier_control'").fetchone()
  c.execute("CREATE TABLE IF NOT EXISTS courier_control(bar_id INTEGER PRIMARY KEY,authorized INTEGER NOT NULL DEFAULT 0,pay TEXT NOT NULL DEFAULT 'pendiente' CHECK(pay IN ('','pagado','pendiente','vencido')),updated INTEGER NOT NULL DEFAULT 0)")
  # Los negocios que ya usaban domicilios siguen igual hasta que el súper administrador les defina el pago. Nunca se da un pago por hecho.
  if not old: c.execute("INSERT OR IGNORE INTO courier_control SELECT id,1,'',0 FROM bars WHERE status!='deleted'")
def rule(c,bar_id):
 r=c.execute('SELECT * FROM courier_control WHERE bar_id=?',(bar_id,)).fetchone(); return dict(r) if r else {'bar_id':bar_id,**FIRST}
def reason(r):
 """Por qué no puede pedir, o vacío si puede. Tiene que estar encendido Y con el pago al día."""
 if r['pay'] in ('pendiente','vencido'): return 'Tu servicio de domicilios está %s. Comunícate con NEBULA CLUB para activarlo.'%('pendiente de pago' if r['pay']=='pendiente' else 'vencido')
 return '' if r['authorized'] else 'Tu negocio no tiene autorización para solicitar mensajeros. Comunícate con NEBULA CLUB.'
def allowed(c,bar_id):
 why=reason(rule(c,bar_id))
 if why: raise Stop(why,403)
def off(bar_id):
 """El súper administrador apagó el módulo DOMICILIOS de este negocio (un pago atrasado no lo apaga: solo lo pone en pausa)."""
 with multibar.platform() as c: return not rule(c,bar_id)['authorized']
def module(bar_id):
 """Lo que muestra la casilla DOMICILIOS en la lista de módulos del Control Central."""
 import cuentas
 with multibar.platform() as c: r=rule(c,bar_id)
 try:
  with cuentas.bar_db(bar_id) as c: takes=(c.execute("SELECT value FROM settings WHERE key='domicilios'").fetchone() or ['1'])[0]=='1'   # el negocio puede pausarlos desde su POS
 except sqlite3.Error: takes=False
 return {'on':bool(r['authorized']),'pay':r['pay'],'paused':not takes,'live':not reason(r) and takes}
def blocked(bar_id):
 with multibar.platform() as c: return reason(rule(c,bar_id))

COUNT="COUNT(*) AS total,COALESCE(SUM(status='finalizado'),0) AS done,COALESCE(SUM(status IN ('pendiente','aceptado','camino')),0) AS open,COALESCE(SUM(status='cancelado'),0) AS cancelled,COALESCE(MAX(created),0) AS last"
def shown(b,r,n):
 return {'bar':b['id'],'name':b['name'],'city':b['city'],'bar_status':b['status'],'logo':bool(b['logo']),'authorized':bool(r['authorized']),'pay':r['pay'],'pay_name':PAY[r['pay']],'can':not reason(r) and b['status']=='active','updated':r['updated'],**n}
def orders(bar_id):
 """Domicilios que los clientes le pidieron a ese negocio. Solo cantidades: ni nombres ni direcciones."""
 import cuentas
 try:
  with cuentas.bar_db(bar_id) as c: r=c.execute("SELECT COUNT(*) AS asked,COALESCE(SUM(status='accepted'),0) AS taken,COALESCE(SUM(status='pending'),0) AS waiting,COALESCE(SUM(status='served'),0) AS done,COALESCE(SUM(status='rejected'),0) AS cancelled FROM orders WHERE delivery=1").fetchone(); return dict(r)
 except sqlite3.Error: return {'asked':0,'taken':0,'waiting':0,'done':0,'cancelled':0}
def listing():
 zero={'total':0,'done':0,'open':0,'cancelled':0,'last':0}
 with multibar.platform() as c:
  n={r['bar_id']:{k:r[k] for k in zero} for r in c.execute('SELECT bar_id,%s FROM courier_requests GROUP BY bar_id'%COUNT)}; rules={r['bar_id']:dict(r) for r in c.execute('SELECT * FROM courier_control')}
 return {'items':[{**shown(b,rules.get(b['id'],FIRST),n.get(b['id'],zero)),'orders':orders(b['id'])} for b in multibar.all_bars()]}
def one(bar_id,before=0):
 """Un negocio con su historial completo, de a 50 solicitudes."""
 import mensajeros
 b=multibar.get(bar_id)
 if not b: raise Stop('Negocio no encontrado.',404)
 names={x['id']:x['name'] for x in multibar.all_bars()}
 with multibar.platform() as c:
  n=c.execute('SELECT %s FROM courier_requests WHERE bar_id=?'%COUNT,(bar_id,)).fetchone(); r=rule(c,bar_id); rows=c.execute('SELECT * FROM courier_requests WHERE bar_id=? AND (?=0 OR id<?) ORDER BY id DESC LIMIT 51',(bar_id,before,before)).fetchall()
 return {**shown(b,r,dict(n)),'orders':orders(bar_id),'more':len(rows)>50,'history':[{**{k:x[k] for k in ('id','created','closed','asked_by')},'state':mensajeros.NAMES[mensajeros.step_of(x)],'step':mensajeros.step_of(x),'courier':x['courier_name'],'courier_bar':names.get(x['courier_bar'],'') if x['courier_bar']!=bar_id else ''} for x in rows[:50]]}
def change(d):
 """Interruptor o estado de pago. Rige desde la siguiente solicitud; las anteriores no se tocan."""
 b=multibar.get(d.get('bar')) if type(d.get('bar')) is int else None; now=int(time.time())
 if not b: raise Stop('Negocio no encontrado.',404)
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); r=rule(c,b['id'])
  if 'pay' in d:
   if d['pay'] not in ('pagado','pendiente','vencido'): raise Stop('Elige el estado de pago.')
   if d['pay']!=r['pay']: multibar.audit(c,b['id'],'Cambió el pago de domicilios','%s → %s'%(PAY[r['pay']],PAY[d['pay']]))
   r['pay']=d['pay']
  elif type(d.get('authorized')) is bool:
   if d['authorized'] and r['pay']!='pagado' and not r['authorized']: raise Stop('Primero marca el pago como PAGADO.',409)
   if d['authorized']!=bool(r['authorized']): multibar.audit(c,b['id'],'Encendió la autorización de domicilios' if d['authorized'] else 'Apagó la autorización de domicilios')
   r['authorized']=1 if d['authorized'] else 0
  else: raise Stop('Acción no válida.')
  c.execute('INSERT OR REPLACE INTO courier_control(bar_id,authorized,pay,updated) VALUES(?,?,?,?)',(b['id'],r['authorized'],r['pay'],now))
 if 'pay' not in d and d['authorized']:   # al encenderlo, el negocio queda recibiendo; después puede pausarlo desde su POS
  import cuentas
  with cuentas.bar_db(b['id']) as c: c.execute("INSERT OR REPLACE INTO settings VALUES('domicilios','1')")
 return {'ok':True}
