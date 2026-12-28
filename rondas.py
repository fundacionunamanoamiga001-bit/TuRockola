"""Registro permanente de los pedidos de cada mesa: qué se envió, quién y a qué hora exacta. Cada envío es una fila nueva.
Una fila no se puede cambiar ni borrar (lo impide la propia base). Solo «account» puede cambiar, cuando dos cuentas se unen.
La hora se guarda en segundos universales y se muestra siempre en la hora de Colombia."""
import json, time
import multibar

def setup(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS pos_rounds(id INTEGER PRIMARY KEY AUTOINCREMENT,bar INTEGER NOT NULL,mesa TEXT NOT NULL,sale INTEGER NOT NULL,account INTEGER NOT NULL,title TEXT NOT NULL DEFAULT '',actor TEXT NOT NULL,user INTEGER NOT NULL DEFAULT 0,order_id INTEGER,items TEXT NOT NULL,created INTEGER NOT NULL);
 CREATE INDEX IF NOT EXISTS rounds_mesa ON pos_rounds(mesa,id); CREATE INDEX IF NOT EXISTS rounds_account ON pos_rounds(account,id);
 CREATE TRIGGER IF NOT EXISTS rounds_fijo BEFORE UPDATE OF id,bar,mesa,sale,title,actor,user,order_id,items,created ON pos_rounds BEGIN SELECT RAISE(ABORT,'El registro de pedidos no se puede cambiar.'); END;
 CREATE TRIGGER IF NOT EXISTS rounds_queda BEFORE DELETE ON pos_rounds BEGIN SELECT RAISE(ABORT,'El registro de pedidos no se puede borrar.'); END;''')
def record(c,user,sid,items,order_id=None):
 """items: [(producto, nombre, cantidad, precio)]. Va en la misma transacción que la cuenta: o quedan los dos o ninguno."""
 s=c.execute('SELECT mesa,title FROM pos_sales WHERE id=?',(sid,)).fetchone()
 c.execute('INSERT INTO pos_rounds(bar,mesa,sale,account,title,actor,user,order_id,items,created) VALUES(?,?,?,?,?,?,?,?,?,?)',(multibar.current_id(),s['mesa'],sid,sid,s['title'] or '',user['name'],user.get('id') or 0,order_id,json.dumps([{'product':p,'name':n,'qty':q,'price':v} for p,n,q,v in items],ensure_ascii=False),int(time.time())))
def merged(c,source,into): c.execute('UPDATE pos_rounds SET account=? WHERE account=?',(into,source))
def shape(r):
 import pos
 return {'id':r['id'],'mesa':r['mesa'],'place':pos.label(r['mesa']) if r['mesa'] else r['title'] or 'Cuenta %d'%r['sale'],'actor':r['actor'],'order':r['order_id'],'created':r['created'],'items':json.loads(r['items'])}
LIVE="NOT EXISTS(SELECT 1 FROM orders o WHERE o.id=pos_rounds.order_id AND o.status='rejected')"   # un pedido del cliente que luego se canceló sigue en el historial, pero no es «el último»
def last(c,sid):
 """El último envío de una cuenta. Si es anterior a este registro, la hora del último producto que se le anotó."""
 r=c.execute('SELECT * FROM pos_rounds WHERE account=? AND '+LIVE+' ORDER BY id DESC LIMIT 1',(sid,)).fetchone()
 if r: return shape(r)
 x=c.execute('SELECT actor,created FROM pos_items WHERE sale=? AND qty>0 ORDER BY created DESC,id DESC LIMIT 1',(sid,)).fetchone()
 return {'id':0,'actor':x['actor'],'created':x['created'],'order':None,'items':[]} if x else None
def history(c,key,before=0):
 """Todos los envíos de una mesa o barra, también los de cuentas ya cerradas; o los de una cuenta sin mesa (#número)."""
 live={r['id'] for r in c.execute("SELECT id FROM pos_sales WHERE status='open' AND "+('id=?' if key.startswith('#') else 'mesa=?'),(int(key[1:]) if key[1:].isdigit() and key.startswith('#') else key,))}
 where,args=('account=?',[int(key[1:]) if key[1:].isdigit() else 0]) if key.startswith('#') else ('(mesa=?%s)'%(' OR account IN (%s)'%','.join('?'*len(live)) if live else ''),[key,*live])
 got=c.execute('SELECT *,NOT '+LIVE+' AS cancelled FROM pos_rounds WHERE '+where+(' AND id<?' if before else '')+' ORDER BY id DESC LIMIT 41',args+([before] if before else [])).fetchall()
 return {'items':[{**shape(r),'open':r['account'] in live and not r['cancelled'],'cancelled':r['cancelled']} for r in got[:40]],'more':len(got)>40}
