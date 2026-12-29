"""Trasladar uno o varios productos de la cuenta de una mesa a la de otra, con su historial permanente.
El renglón cambia de cuenta tal como está: precio, costo, pedido, empleado, fecha y hora. No toca inventario ni caja, ni crea ventas."""
import json, time
import rondas

def setup(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS pos_transfers(id INTEGER PRIMARY KEY AUTOINCREMENT,source INTEGER NOT NULL,source_key TEXT NOT NULL,source_name TEXT NOT NULL,target INTEGER NOT NULL,target_key TEXT NOT NULL,target_name TEXT NOT NULL,items TEXT NOT NULL,total INTEGER NOT NULL,actor TEXT NOT NULL,user INTEGER NOT NULL DEFAULT 0,created INTEGER NOT NULL);
 CREATE INDEX IF NOT EXISTS transfers_source ON pos_transfers(source_key,id); CREATE INDEX IF NOT EXISTS transfers_target ON pos_transfers(target_key,id);
 CREATE TRIGGER IF NOT EXISTS transfers_fijo BEFORE UPDATE ON pos_transfers BEGIN SELECT RAISE(ABORT,'El historial de traslados no se puede cambiar.'); END;
 CREATE TRIGGER IF NOT EXISTS transfers_queda BEFORE DELETE ON pos_transfers BEGIN SELECT RAISE(ABORT,'El historial de traslados no se puede borrar.'); END;''')

def worth(c,a,b):
 """Todo lo que suman las dos cuentas, sin importar en cuál está ni en cuántos renglones. Antes y después tiene que ser idéntico."""
 import pos
 lines=[tuple(r) for r in c.execute('SELECT product,name,price,cost,order_id,actor,created,SUM(qty),SUM(returned) FROM pos_items WHERE sale IN (?,?) AND qty>0 GROUP BY product,name,price,cost,order_id,actor,created ORDER BY product,name,price,cost,order_id,actor,created',(a,b))]
 return lines,{k:pos.totals(c,a)[k]+pos.totals(c,b)[k] for k in ('subtotal','discount','total','paid','balance')}

def move(c,user,d):
 """{sale, from, to, items:[{item, qty}]}. Va dentro de la transacción de pos.post: o se hace todo o no se hace nada."""
 import pos
 Stop=pos.Stop; pos.need(user,'mesas','cobrar'); to=pos.place(c,d.get('to')); s=pos.account(c,d.get('sale')); pos.not_debt(s); old=s['mesa']; origin=pos.name_of(s)
 if isinstance(d.get('from'),str) and pos.mesa_name(d['from'])!=old: raise Stop('Esa cuenta ya no está ahí: ahora está en %s.'%origin,409)
 if to==old: raise Stop('Elige una mesa distinta.')
 picks=d.get('items')
 if not isinstance(picks,list) or not 1<=len(picks)<=200: raise Stop('Marca al menos un producto para trasladar.')
 chosen={}
 for x in picks:
  item=pos.one(c,'SELECT * FROM pos_items WHERE id=? AND sale=? AND qty>0',pos.ident(x.get('item') if isinstance(x,dict) else 0),s['id'])
  if not item: raise Stop('Uno de esos productos ya no está en la cuenta. Revísala y marca otra vez.',409)
  if item['id'] in chosen: raise Stop('Un producto está repetido en el traslado.')
  if type(x.get('qty')) is int and x['qty']>item['qty']: raise Stop('La cuenta cambió: de %s quedan %d. Revisa y marca otra vez.'%(item['name'],item['qty']),409)
  chosen[item['id']]=(item,pos.number(x.get('qty'),'Cantidad',1,item['qty']))
 # La cuenta que ya está en uso en el destino; si no hay, la de esa mesa como la abre el sistema.
 used=[r['id'] for r in pos.rows(c,"SELECT id FROM pos_sales WHERE mesa=? AND status='open' ORDER BY id",to) if pos.items_of(c,r['id']) or pos.totals(c,r['id'])['paid']]
 into=used[0] if used else pos.table_account(c,user,to); before=worth(c,s['id'],into)
 columns=','.join(r['name'] for r in c.execute('PRAGMA table_info(pos_items)') if r['name'] not in ('id','sale','qty'))
 for item,qty in chosen.values():
  if qty==item['qty']: c.execute('UPDATE pos_items SET sale=? WHERE id=?',(into,item['id']))   # el mismo renglón, intacto
  else:
   c.execute('INSERT INTO pos_items(sale,qty,%s) SELECT ?,?,%s FROM pos_items WHERE id=?'%(columns,columns),(into,qty,item['id'])); c.execute('UPDATE pos_items SET qty=qty-? WHERE id=?',(qty,item['id']))
 whole=not pos.items_of(c,s['id'])
 if whole:   # no quedó nada: el descuento y los abonos de esos productos van con ellos, para que ningún valor se pierda
  c.execute('UPDATE pos_payments SET sale=? WHERE sale=?',(into,s['id'])); c.execute('UPDATE pos_sales SET discount=discount+? WHERE id=?',(s['discount'],into)); c.execute('UPDATE pos_sales SET discount=0,asked=0 WHERE id=?',(s['id'],)); rondas.merged(c,s['id'],into)
 else:
  t=pos.totals(c,s['id'])
  if t['subtotal']<t['discount']+t['paid']: raise Stop('%s tiene %s entre abonos y descuento, y lo que quedaría allí vale %s. Traslada menos productos, o todos.'%(origin,pos.pesos(t['discount']+t['paid']),pos.pesos(t['subtotal'])),409)
 if not used: c.execute('UPDATE pos_sales SET opened=(SELECT MIN(created) FROM pos_items WHERE sale=? AND qty>0) WHERE id=?',(into,into))   # conserva la hora del pedido original
 c.execute('UPDATE pos_sales SET asked=0 WHERE id=?',(into,))
 if worth(c,s['id'],into)!=before: raise Stop('El traslado no cuadró y no se hizo. Los productos siguen en %s.'%origin,409)
 moved=[{'product':i['product'],'name':i['name'],'qty':q,'price':i['price'],'created':i['created'],'actor':i['actor'],'order':i['order_id']} for i,q in chosen.values()]; total=sum(x['qty']*x['price'] for x in moved)
 c.execute('INSERT INTO pos_transfers(source,source_key,source_name,target,target_key,target_name,items,total,actor,user,created) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(s['id'],old or '#%d'%s['id'],origin,into,to,pos.label(to),json.dumps(moved,ensure_ascii=False),total,user['name'],user.get('id') or 0,int(time.time())))
 pos.log(c,user,'Trasladó productos','%s → %s · %s · %s'%(origin,pos.label(to),pos.pesos(total),', '.join('%d × %s'%(x['qty'],x['name']) for x in moved)))
 # Igual que hoy al pasar consumos: si lo que queda ya estaba pagado, esa cuenta se cierra; y sin consumos, la mesa queda libre.
 closed=not whole and pos.totals(c,s['id'])['paid']>0 and pos.close_if_paid(c,user,s['id']); pos.settle(c,old)
 return {'ok':True,'sale':into,'mesa':to,'place':pos.label(to),'empty':whole,'closed':closed}

def history(c,key,before=0):
 """Traslados que salieron de una mesa o llegaron a ella, del más reciente al más antiguo."""
 got=c.execute('SELECT * FROM pos_transfers WHERE (source_key=? OR target_key=?)'+(' AND id<?' if before else '')+' ORDER BY id DESC LIMIT 41',[key,key]+([before] if before else [])).fetchall()
 return {'items':[{'id':r['id'],'from':r['source_name'],'to':r['target_name'],'items':json.loads(r['items']),'total':r['total'],'actor':r['actor'],'created':r['created']} for r in got[:40]],'more':len(got)>40}
