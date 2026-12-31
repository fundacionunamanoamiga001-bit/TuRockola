"""Archivar, reactivar y eliminar bares. Solo lo usa el súper administrador.
Archivar bloquea el bar y conserva todo. Eliminar borra su base, pero solo si no guarda registros contables que la ley obliga a conservar."""
import json, os, shutil, sqlite3, time
import billing, multibar
from multibar import Stop
YEARS=10; KEEP=YEARS*365*86400+3*86400   # Ley 962 de 2005, art. 28: diez años desde el último asiento, documento o comprobante
NAMES={'active':'Activo','suspended':'Desactivado','archived':'Archivado','deleted':'Eliminado'}
def setup():
 with multibar.platform() as c:
  c.executescript("""CREATE TABLE IF NOT EXISTS bar_bajas(id INTEGER PRIMARY KEY AUTOINCREMENT,bar_id INTEGER NOT NULL,name TEXT NOT NULL,slug TEXT NOT NULL,action TEXT NOT NULL,reason TEXT NOT NULL,actor TEXT NOT NULL,before TEXT NOT NULL,after TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',created INTEGER NOT NULL);
  CREATE TRIGGER IF NOT EXISTS bar_bajas_fixed BEFORE UPDATE ON bar_bajas BEGIN SELECT RAISE(ABORT,'historial cerrado'); END;
  CREATE TRIGGER IF NOT EXISTS bar_bajas_kept BEFORE DELETE ON bar_bajas BEGIN SELECT RAISE(ABORT,'historial cerrado'); END;""")
def actor():
 a=multibar.main_account('super'); return a['email'] or a['username']
def note(c,bar,action,reason,after,detail=''):
 c.execute('INSERT INTO bar_bajas(bar_id,name,slug,action,reason,actor,before,after,detail,created) VALUES(?,?,?,?,?,?,?,?,?,?)',(bar['id'],bar['name'],bar['slug'],action,reason,actor(),bar['status'],after,detail,int(time.time())))
 multibar.audit(c,bar['id'],action,reason or detail)
def named(rows): return [{**dict(r),'before_name':NAMES[r['before']],'after_name':NAMES[r['after']]} for r in rows]
def listing():
 with multibar.platform() as c: return named(c.execute('SELECT * FROM bar_bajas ORDER BY id DESC LIMIT 500'))
def one(ref):
 b=multibar.get(ref) if type(ref) is int else None
 if not b: raise Stop('Bar no encontrado.',404)
 return b
def day(t): return time.strftime('%d/%m/%Y',time.gmtime(t-18000))
def check(ref):
 """Estado del bar, lo que hay que conservar y lo que impide eliminarlo."""
 b=one(ref); now=int(time.time()); db=sqlite3.connect(multibar.path(b['id']),timeout=15)
 try:
  q=lambda sql:db.execute(sql).fetchone()
  sales=q("SELECT COUNT(*),COALESCE(MAX(COALESCE(voided_at,paid_at,opened)),0) FROM pos_sales WHERE number IS NOT NULL OR status IN ('paid','void')"); bills=q('SELECT COUNT(*),COALESCE(MAX(created),0) FROM pos_bills'); cash=q('SELECT COUNT(*),COALESCE(MAX(COALESCE(closed,opened)),0) FROM pos_cash'); pays=q('SELECT COUNT(*),COALESCE(MAX(created),0) FROM pos_payments')
  waiting=q("SELECT COUNT(*) FROM pos_sales s WHERE s.status='open' AND EXISTS(SELECT 1 FROM pos_items i WHERE i.sale=s.id AND i.qty>0)")[0]; boxes=q('SELECT COUNT(*) FROM pos_cash WHERE closed IS NULL')[0]; clients=q('SELECT COUNT(*) FROM customers')[0]; staff=q('SELECT COUNT(*) FROM pos_users')[0]; goods=q('SELECT COUNT(*) FROM pos_products')[0]
 finally: db.close()
 with multibar.platform() as c:
  fees=c.execute("SELECT COUNT(*),COALESCE(MAX(COALESCE(paid_at,created)),0) FROM payments WHERE bar_id=? AND status IN ('aprobado','anulado')",(b['id'],)).fetchone(); going=c.execute("SELECT COUNT(*) FROM payments WHERE bar_id=? AND (status IN ('pendiente','revisar') OR status='creado' AND created>?)",(b['id'],now-3*86400)).fetchone()[0]
  s=c.execute('SELECT s.*,p.name AS plan FROM subscriptions s LEFT JOIN plans p ON p.id=s.plan_id WHERE s.bar_id=?',(b['id'],)).fetchone(); owners=c.execute('SELECT COUNT(*) FROM owners WHERE bar_id=?',(b['id'],)).fetchone()[0]
  past=named(c.execute('SELECT * FROM bar_bajas WHERE bar_id=? ORDER BY id DESC LIMIT 100',(b['id'],))); log=[dict(r) for r in c.execute('SELECT action,detail,created FROM audit WHERE bar_id=? ORDER BY id DESC LIMIT 100',(b['id'],))]
 paying=bool(s and not s['exempt'] and not s['trial'] and s['plan_id'] and s['expires']>now); last=max(x[1] for x in (sales,bills,cash,pays,fees)); until=last+KEEP if last else 0; stop=[]
 if b['id']==1: stop.append('Es el bar principal: su base sostiene la plataforma. Se puede archivar, no eliminar.')
 if b['status']!='archived': stop.append('Primero hay que archivarlo.')
 if paying: stop.append('Tiene una suscripción pagada vigente hasta el %s.'%day(s['expires']))
 if going: stop.append('Tiene pagos de suscripción en proceso o por revisar.')
 if waiting: stop.append('Tiene %d cuenta%s sin cobrar.'%(waiting,'' if waiting==1 else 's'))
 if until>now: stop.append('Tiene registros contables; el último es del %s. La Ley 962 de 2005 (art. 28) pide conservarlos %d años: hasta el %s.'%(day(last),YEARS,day(until)))
 return {'bar':{'id':b['id'],'name':b['name'],'slug':b['slug'],'status':b['status'],'status_name':NAMES[b['status']],'created':b['created']},'paying':paying,'plan':s['plan'] if s else None,'expires':s['expires'] if s and not s['exempt'] else 0,
  'counts':{'sales':sales[0],'bills':bills[0],'fees':fees[0],'clients':clients,'products':goods,'users':staff+owners},'open':waiting,'cash_open':bool(boxes),'blockers':stop,'bajas':past,'log':log}
def reason_of(d):
 r=multibar.clean(d.get('reason'),200)
 if len(r)<5: raise Stop('Escribe el motivo (mínimo 5 letras).')
 return r
def close_sessions(bar_id):
 """Saca de inmediato a propietarios, administradores y empleados de ese bar. No toca a nadie más."""
 with multibar.platform() as c: c.execute('DELETE FROM owner_sessions WHERE bar_id=?',(bar_id,))
 db=sqlite3.connect(multibar.path(bar_id),timeout=15)
 try:
  with db: db.execute('DELETE FROM sessions'); db.execute('DELETE FROM pos_sessions')
 finally: db.close()
def switch(c,bar,to):
 # Si dos solicitudes llegan a la vez, solo la primera encuentra el estado que leyó.
 if c.execute('UPDATE bars SET status=? WHERE id=? AND status=?',(to,bar['id'],bar['status'])).rowcount!=1: raise Stop('El estado del bar cambió. Actualiza la página.',409)
def archive(d):
 b=one(d.get('bar')); reason=reason_of(d); info=check(b['id'])
 if b['status']=='archived': raise Stop('Ese bar ya está archivado.',409)
 if info['paying'] and d.get('paying') is not True: raise Stop('Este bar tiene una suscripción pagada vigente hasta el %s. Confirma que quieres archivarlo así.'%day(info['expires']),409)
 with multibar.platform() as c: switch(c,b,'archived'); note(c,b,'Archivó el bar',reason,'archived','%d cuentas sin cobrar'%info['open'] if info['open'] else '')
 close_sessions(b['id']); return {'ok':True}
def restore(d):
 b=one(d.get('bar'))
 if b['status']!='archived': raise Stop('Ese bar no está archivado.',409)
 with multibar.platform() as c: switch(c,b,'active'); note(c,b,'Reactivó el bar archivado',multibar.clean(d.get('reason'),200),'active')
 billing.manual_status(b['id'],True); return {'ok':True}
def toggle(bar,active):
 """Desactivar o activar a mano. Un bar archivado se recupera desde ARCHIVADOS."""
 if bar['status']=='archived': raise Stop('Ese bar está archivado. Reactívalo desde BARES ARCHIVADOS.',409)
 to='active' if active else 'suspended'
 if to!=bar['status']:
  with multibar.platform() as c: switch(c,bar,to); note(c,bar,'Activó el bar' if active else 'Desactivó el bar','',to)
 billing.manual_status(bar['id'],active); return {'ok':True}
def safe_copy(source,target):
 a=sqlite3.connect(source,timeout=15); z=sqlite3.connect(target)
 try:
  a.backup(z)
  if z.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise Stop('La copia de seguridad no quedó bien. No se eliminó nada.',500)
 finally: a.close(); z.close()
 os.chmod(target,0o600)
def remove(d):
 b=one(d.get('bar')); reason=reason_of(d); same=lambda v:' '.join(str(v or '').split()).casefold()
 if same(d.get('name'))!=same(b['name']): raise Stop('El nombre no coincide. Escribe exactamente: %s'%b['name'])
 if d.get('confirm') is not True: raise Stop('Marca que entiendes que no se puede deshacer.')
 info=check(b['id'])
 if info['blockers']: raise Stop('No se puede eliminar. '+' '.join(info['blockers']),409)
 folder=os.path.join(multibar.folder(),'bajas'); os.makedirs(folder,exist_ok=True); mark='%d-%s'%(b['id'],time.strftime('%Y%m%d-%H%M%S',time.gmtime(time.time()-18000)))
 try: safe_copy(multibar.path(b['id']),os.path.join(folder,'bar-%s.db'%mark)); safe_copy(os.path.join(multibar.folder(),'plataforma.db'),os.path.join(folder,'plataforma-%s.db'%mark))
 except (OSError,sqlite3.Error): raise Stop('No se pudo hacer la copia de seguridad. No se eliminó nada.',500)
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); switch(c,b,'deleted')
  own=[r[0] for r in c.execute('SELECT id FROM owners WHERE bar_id=?',(b['id'],))]; boss=[r[0] for r in c.execute('SELECT id FROM bar_admins WHERE bar_id=?',(b['id'],))]
  for kind,ids in (('propietario',own),('administrador',boss)):
   for x in ids: c.execute('DELETE FROM profile_photos WHERE kind=? AND ref=?',(kind,str(x)))
  c.execute('DELETE FROM catalog_prices WHERE bar_id=?',(b['id'],))   # la ficha general del producto queda; sus precios no
  for x in own: c.execute('DELETE FROM owner_tokens WHERE owner_id=?',(x,))
  for table in ('owner_sessions','owners','bar_admins','registros','subscriptions','inscripciones','inscripcion_enlaces'): c.execute('DELETE FROM %s WHERE bar_id=?'%table,(b['id'],))
  c.execute("DELETE FROM usuarios WHERE bar_id=? AND kind IN ('propietario','administrador','empleado')",(b['id'],))
  # Queda solo el nombre y el número, para que los pagos y el historial sigan diciendo de quién eran.
  c.execute("UPDATE bars SET slug=?,address='',city='',phone='',email='',welcome='',logo=NULL WHERE id=?",('eliminado-%d'%b['id'],b['id']))
  extra=[k for k in ('phone2','hours','about','department','category') if k in b]
  if extra: c.execute('UPDATE bars SET %s WHERE id=?'%','.join(k+"=''" for k in extra),(b['id'],))
  note(c,b,'Eliminó definitivamente el bar',reason,'deleted','Copia de seguridad: bar-%s.db'%mark)
 shutil.rmtree(os.path.dirname(multibar.path(b['id'])),ignore_errors=True)
 return {'ok':True,'backup':'bar-%s.db'%mark}
