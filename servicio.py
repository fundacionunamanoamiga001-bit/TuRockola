"""Fiados, domicilios, alertas de pedidos, agotados y productos más vendidos de cada bar.
No lleva cuentas aparte: un fiado es una cuenta abierta del POS a nombre de un cliente y un abono es un pago de esa cuenta,
así que inventario, caja, comprobantes y reportes siguen siendo los mismos. Un domicilio es un pedido con dirección."""
import json, time
import multibar, perfiles, pos

READS=('alerts','fiados','fiado','top')
WRITES=('alert','soldout','delivery','fiado_client','fiado_open','fiado_add','fiado_move','fiado_toggle')
CLIENT=('carta','tanda')   # pedidos que llegan solos, desde el celular de un cliente
SOLD_OUT='(soldout=1 OR (track=1 AND stock<=0))'
SECRET=('device','seen','seen_by')

def setup(c):
 def columns(table,items):
  have=[r['name'] for r in c.execute('PRAGMA table_info(%s)'%table)]; new=[n for n,_ in items if n not in have]
  for name,kind in items:
   if name in new: c.execute('ALTER TABLE %s ADD COLUMN %s %s'%(table,name,kind))
  return new
 text="TEXT NOT NULL DEFAULT ''"; whole='INTEGER NOT NULL DEFAULT 0'
 columns('pos_products',(('soldout',whole),))
 columns('pos_sales',(('fiado',whole),))
 if 'seen' in columns('orders',(('delivery',whole),('address',text),('note',text),('contact',text),('device',whole),('seen',whole),('seen_by',text))):
  c.execute('UPDATE orders SET seen=1 WHERE created<?',(int(time.time())-43200,))   # los pedidos viejos no hacen sonar la alarma al actualizar
 c.execute('''CREATE TABLE IF NOT EXISTS fiados(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,phone TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',active INTEGER NOT NULL DEFAULT 1,created INTEGER NOT NULL)''')
 c.execute('CREATE INDEX IF NOT EXISTS pos_sales_fiado ON pos_sales(fiado) WHERE fiado>0')
 c.execute("CREATE INDEX IF NOT EXISTS orders_open ON orders(status) WHERE status IN ('pending','accepted')")
 columns('orders',(('fee',whole),('pay',"TEXT NOT NULL DEFAULT ''"),('remark',"TEXT NOT NULL DEFAULT ''")))
 c.execute("INSERT OR IGNORE INTO settings VALUES('domicilio_valor','')")   # vacío: el negocio todavía no dijo cuánto cobra
 # Una sola vez: los domicilios quedan listos en todos los negocios, menos en el que los haya apagado a propósito. Quién puede recibirlos lo decide el Control Central.
 if not pos.one(c,"SELECT 1 FROM settings WHERE key='domicilios_todos'"):
  last=pos.one(c,"SELECT action FROM pos_log WHERE action IN ('Activó domicilios','Desactivó domicilios') ORDER BY id DESC LIMIT 1")
  c.execute("INSERT OR REPLACE INTO settings VALUES('domicilios',?)",('0' if last and last['action']=='Desactivó domicilios' else '1',)); c.execute("INSERT INTO settings VALUES('domicilios_todos','1')")
 # Los empleados que ya eran administradores reciben el permiso nuevo una sola vez.
 if c.execute("INSERT OR IGNORE INTO settings VALUES('perm_fiados','1')").rowcount:
  for u in pos.rows(c,"SELECT id,perms FROM pos_users WHERE role='administrador'"):
   perms=json.loads(u['perms'])
   if 'fiados' not in perms: c.execute('UPDATE pos_users SET perms=? WHERE id=?',(json.dumps([p for p in pos.PERMS if p in perms or p=='fiados']),u['id']))

# ---------- agotados ----------
def missing(c,items):
 """Productos de una lista que hoy no se pueden pedir."""
 out=[]
 for x in items:
  p=pos.one(c,'SELECT name,%s AS off FROM pos_products WHERE id=? AND active=1'%SOLD_OUT,x.get('product') or 0) or pos.one(c,'SELECT name,%s AS off FROM pos_products WHERE lower(name)=lower(?) AND active=1'%SOLD_OUT,x['name'])
  if p and p['off']: out.append(p['name'])
 return out
def back(c,user,p):
 """Entró mercancía: el producto vuelve a la carta."""
 if c.execute('UPDATE pos_products SET soldout=0 WHERE id=? AND soldout=1',(p['id'],)).rowcount: pos.log(c,user,'Reactivó producto',p['name'])

# ---------- domicilios ----------
def blocked():
 """Por qué el Control Central no deja que este negocio reciba domicilios, o vacío."""
 import despachos
 return despachos.blocked(multibar.current_id())
def off():
 import despachos
 return despachos.off(multibar.current_id())
def delivers(c): return pos.setting(c,'domicilios')=='1' and 'orders' not in multibar.disabled(multibar.get(multibar.current_id())) and not blocked()
def fee(c):
 v=pos.setting(c,'domicilio_valor'); return int(v) if v else None
def menu_open(): return multibar.menu_open(multibar.get(multibar.current_id()))
NO_MENU='La carta de este establecimiento no está disponible.'
def menu_needed(c):
 """Sin carta, los productos solo se entregan para armar un domicilio."""
 if not menu_open() and not delivers(c): raise pos.Stop(NO_MENU,403)
def terms(c): return {'table':menu_open(),'delivery':delivers(c),'fee':fee(c),'methods':pos.methods(c)}
def extras(c,d):
 """Lo que el cliente elige al confirmar: medio de pago y observaciones. El costo lo pone el negocio, nunca el celular."""
 pay=str(d.get('pay') or ''); cost=fee(c)
 if pay and pay not in pos.methods(c): raise pos.Stop('Elige un medio de pago de la lista.')
 if 'fee' in d and d['fee']!=cost: raise pos.Stop('El costo del domicilio cambió. Revisa el total y confirma otra vez.',409)
 return cost or 0,pay,pos.words(d.get('remark'),160)
# ---- entrega con los mensajeros de NEBULA ----
def runs(bar_id=None):
 """Último servicio de mensajería de cada pedido de este negocio."""
 import mensajeros
 with multibar.platform() as c: return {r['order_id']:{'id':r['id'],'step':mensajeros.step_of(r),'state':mensajeros.NAMES[mensajeros.step_of(r)],'courier':r['courier_name']} for r in c.execute('SELECT * FROM courier_requests WHERE bar_id=? AND order_id!=0 AND created>? ORDER BY id',(multibar.current_id(),int(time.time())-7*86400))}
def track(c):
 """Lo que marca el mensajero se ve en el pedido: va en camino o entregado. La cuenta sigue abierta hasta cobrarla."""
 live=runs(); now=int(time.time())
 for oid,r in live.items():
  if r['step'] in ('camino','entregado') and c.execute("UPDATE orders SET stage='onway' WHERE id=? AND delivery=1 AND status='accepted' AND stage!='onway'",(oid,)).rowcount: pos.log(c,{'name':r['courier'] or 'Mensajero'},'Cambió pedido','Pedido %d · onway'%oid)
  if r['step']=='entregado' and c.execute("UPDATE orders SET status='served',stage='',closed=? WHERE id=? AND delivery=1 AND status='accepted'",(now,oid)).rowcount: pos.log(c,{'name':r['courier'] or 'Mensajero'},'Cambió pedido','Pedido %d · delivered'%oid)
 return live
def send_courier(c,user,d):
 """Pide un mensajero para un pedido ya aceptado, con los datos que dejó el cliente."""
 import geo, mensajeros
 o=pos.one(c,'SELECT * FROM orders WHERE id=?',pos.ident(d.get('id')))
 if not o or not o['delivery']: raise pos.Stop('Pedido no encontrado.',404)
 if o['status']!='accepted': raise pos.Stop('Primero acepta el pedido.',409)
 old=runs().get(o['id'])
 if old and old['step'] not in ('cancelado','entregado'): return {'ok':True,'id':old['id']}
 if pos.one(c,"SELECT 1 FROM geo_entregas WHERE order_id=? AND status!='cancelado'",o['id']): raise pos.Stop('Ese pedido ya tiene un mensajero de tu negocio en Geolocalización.',409)
 who=pos.one(c,'SELECT name FROM customers WHERE phone=?',o['phone']); sale=pos.one(c,"SELECT s.id FROM pos_items i JOIN pos_sales s ON s.id=i.sale WHERE i.order_id=? AND i.qty>0 AND s.status='open'",o['id']); due=pos.totals(c,sale['id'])['balance'] if sale else 0; place=geo.of_order(c,o['id']) or {}
 note=' · '.join(x for x in ('Pedido %d'%o['id'],'Cobrar %s pesos%s'%(format(due,',').replace(',','.'),' · '+o['pay'] if o['pay'] else '') if due>0 else 'Ya está pagado' if not sale else '',o['note'],o['remark']) if x)
 try: return mensajeros.ask({'bar_id':multibar.current_id(),'name':user['name']},{'key':'pedido-%d-%d'%(o['id'],old['id'] if old else 0),'order':o['id'],'address':o['address'],'client':who['name'] if who else '','phone':o['contact'] or '+'+str(o['phone']),'note':note,**{k:place[k] for k in ('lat','lng') if k in place}})
 except multibar.Stop as e: raise pos.Stop(str(e),e.status)
def address_of(d):
 address=pos.words(d.get('address'),120); note=pos.words(d.get('note'),160)
 if len(address)<6: raise pos.Stop('Escribe la dirección completa para el domicilio.')
 try: contact=perfiles.phone_of(d.get('phone'))
 except multibar.Stop as e: raise pos.Stop(str(e))
 return address,note,contact
def where(o): return 'Domicilio' if o['delivery'] else pos.label(o['mesa'])
def state_of(o):
 """Los cinco estados de un domicilio, con las mismas palabras para el cliente y el personal."""
 return {'pending':'recibido','rejected':'cancelado','served':'entregado'}.get(o['status']) or ('camino' if o['stage']=='onway' else 'preparacion')
def delivery_account(c,user,o):
 """Cada domicilio tiene su propia cuenta: se cobra al entregarlo, sin mezclarse con una mesa."""
 who=pos.one(c,'SELECT name FROM customers WHERE phone=?',o['phone'])
 sid=pos.new_account(c,user,''); c.execute('UPDATE pos_sales SET title=? WHERE id=?',(('Domicilio %d · %s'%(o['id'],who['name'] if who else 'cliente'))[:60],sid)); return sid
def mine(c,device,limit=20):
 """Domicilios del cliente. La dirección solo se muestra en el celular desde el que se pidió o a quien entró con contraseña."""
 track(c); locked=pos.one(c,'SELECT clave FROM customers WHERE phone=?',device['phone']); safe=bool(locked and locked['clave']); out=[]
 for o in priced(c,pos.rows(c,'SELECT * FROM orders WHERE delivery=1 AND phone=? ORDER BY id DESC LIMIT %d'%limit,device['phone'])):
  show=safe or o['device']==device['id']
  out.append({'id':o['id'],'state':state_of(o),'items':o['items'],'total':o['total'],'fee':o['fee'],'pay':o['pay'],'created':o['created'],'accepted':o['accepted'],'closed':o['closed'],'address':o['address'] if show else '','note':o['note'] if show else ''})
 return out
def live(c,phone):
 """Estado del último domicilio en curso, para mostrarlo en el inicio del cliente."""
 o=pos.one(c,"SELECT * FROM orders WHERE delivery=1 AND phone=? AND (status IN ('pending','accepted') OR closed>?) ORDER BY status IN ('pending','accepted') DESC,id DESC LIMIT 1",phone,int(time.time())-3600)
 return {'id':o['id'],'state':state_of(o)} if o else None

# ---------- pedidos y alertas ----------
def link():
 """Enlace propio del bar que abre la carta: para compartir por WhatsApp, redes o en un código QR."""
 import owners, qr
 bar=multibar.get(multibar.current_id())
 if bar['status']!='active' or 'orders' in multibar.disabled(bar) or not bar['carta'] and blocked(): return {}
 url=owners.base_url()+('' if bar['id']==1 else '/bar/'+bar['slug'])+'/pedir'
 return {'menu':bool(bar['carta']),'link':url,'qr':qr.svg(url),'bar':bar['name']}
def priced(c,data):
 prices={r['name'].lower():r['price'] for r in c.execute('SELECT name,price FROM pos_products WHERE active=1')}
 for o in data:
  if isinstance(o['items'],str): o['items']=json.loads(o['items'])
  o['where']=where(o); o['total']=sum(x['qty']*(x.get('price') if type(x.get('price')) is int else prices.get(x['name'].lower(),0)) for x in o['items'])+(o.get('fee') or 0)
 return data
def account_of(c,o):
 """La cuenta abierta del cliente de un pedido: la que tiene sus pedidos anteriores o, si no hay, la de la mesa del pedido."""
 s=o['phone'] and pos.one(c,"SELECT s.id,s.mesa FROM pos_sales s JOIN pos_items i ON i.sale=s.id JOIN orders p ON p.id=i.order_id WHERE s.status='open' AND s.mesa!='' AND s.fiado=0 AND i.qty>0 AND p.delivery=0 AND p.phone=? ORDER BY s.mesa=? DESC,i.id DESC LIMIT 1",o['phone'],o['mesa'])
 s=s or pos.one(c,"SELECT id,mesa FROM pos_sales s WHERE mesa=? AND mesa!='' AND status='open' AND fiado=0 AND EXISTS(SELECT 1 FROM pos_items WHERE sale=s.id AND qty>0) ORDER BY id LIMIT 1",o['mesa'])
 return {'sale':s['id'],'mesa':s['mesa'],'place':pos.label(s['mesa']),'balance':pos.totals(c,s['id'])['balance']} if s else None
def alerts(c):
 """Pedidos de clientes que nadie ha revisado. Viven en la base: cerrar la página o reiniciar no los borra."""
 data=priced(c,pos.rows(c,"SELECT o.id,o.mesa,o.items,o.origin,o.created,o.delivery,o.address,o.note,o.contact,o.fee,o.pay,o.remark,o.phone,u.name FROM orders o LEFT JOIN customers u ON u.phone=o.phone WHERE o.status='pending' AND o.seen=0 AND o.origin IN ('carta','tanda') ORDER BY o.id LIMIT 50"))
 for o in data: o['account']=None if o['delivery'] else account_of(c,o)
 for o in data: del o['phone']
 spots=[{k:p[k] for k in ('key','kind','name','state','balance')} for p in pos.board(c)] if any(not o['delivery'] for o in data) else []
 return {'items':data,'places':spots,'pending':pos.val(c,"SELECT COUNT(*) FROM orders WHERE status='pending'")}
def attend(c,user,d):
 do=d.get('do'); o=pos.one(c,'SELECT * FROM orders WHERE id=?',pos.ident(d.get('id')))
 if not o: raise pos.Stop('Pedido no encontrado.',404)
 if o['status']!='pending': raise pos.Stop('Otra persona ya atendió ese pedido.',409)
 if do=='seen':
  c.execute('UPDATE orders SET seen=1,seen_by=? WHERE id=?',(user['name'],o['id'])); pos.log(c,user,'Revisó pedido','Pedido %d'%o['id']); return {'ok':True}
 if do=='place': return relocate(c,user,o,d)
 state={'accept':'preparing','serve':'delivered'}.get(do)
 if not state: raise pos.Stop('Acción no válida.')
 # La mesa que confirmó el empleado: si otro la cambió mientras tanto, hay que mirarla de nuevo.
 if isinstance(d.get('mesa'),str) and not o['delivery'] and pos.mesa_name(d['mesa'])!=o['mesa']: raise pos.Stop('Este pedido ahora es de %s. Confirma la mesa otra vez.'%pos.label(o['mesa']),409)
 return pos.write(c,user,'order',{'id':o['id'],'state':state,'force':d.get('force') is True},None)

def relocate(c,user,o,d):
 """El cliente está en otra mesa: el pedido, que sigue por confirmar, queda ahí y, si se pide, también su cuenta completa. Repetirlo no cambia nada."""
 if o['delivery']: raise pos.Stop('Un domicilio no tiene mesa.')
 to=pos.place(c,d.get('to')); old=o['mesa']
 if d.get('sale'): pos.write(c,user,'move',{'sale':d['sale'],'from':str(d.get('from') or ''),'to':to,'merge':d.get('merge') is True},None)
 if o['phone']:   # lo demás que ese cliente tenga por confirmar, y lo próximo que pida desde el celular
  c.execute("UPDATE orders SET mesa=? WHERE phone=? AND delivery=0 AND status='pending' AND mesa=?",(to,o['phone'],old)); c.execute('UPDATE customers SET mesa=? WHERE phone=?',(to,o['phone']))
 c.execute('UPDATE orders SET mesa=? WHERE id=?',(to,o['id']))
 if to!=old: pos.log(c,user,'Cambió la mesa de un pedido','Pedido %d · %s → %s'%(o['id'],pos.label(old),pos.label(to)))
 return {'ok':True,'mesa':to,'where':pos.label(to)}

# ---------- fiados ----------
def client_of(c,cid,active=False):
 r=pos.one(c,'SELECT * FROM fiados WHERE id=?',pos.ident(cid))
 if not r: raise pos.Stop('Cliente no encontrado.',404)
 if active and not r['active']: raise pos.Stop('Ese cliente está archivado. Actívalo primero.',409)
 return r
def debt_account(c,user,r):
 s=pos.one(c,"SELECT id FROM pos_sales WHERE fiado=? AND status='open' ORDER BY id LIMIT 1",r['id'])
 if s: return s['id']
 sid=pos.new_account(c,user,''); c.execute('UPDATE pos_sales SET fiado=?,title=? WHERE id=?',(r['id'],r['name'],sid)); return sid
def balance(c,cid): return sum(pos.totals(c,s['id'])['balance'] for s in c.execute("SELECT id FROM pos_sales WHERE fiado=? AND status='open'",(cid,)).fetchall())
def listing(c,user):
 items=pos.rows(c,"""SELECT f.*,(SELECT MIN(i.created) FROM pos_items i JOIN pos_sales s ON s.id=i.sale WHERE s.fiado=f.id AND s.status='open' AND i.qty>0) AS since,
  (SELECT MAX(p.created) FROM pos_payments p JOIN pos_sales s ON s.id=p.sale WHERE s.fiado=f.id AND p.amount>0) AS paid_at FROM fiados f ORDER BY f.name COLLATE NOCASE""")
 for x in items: x['balance']=balance(c,x['id'])
 out={'items':items,'total':sum(x['balance'] for x in items),'debtors':sum(x['balance']>0 for x in items)}
 if 'fiados' in user['perms']:
  known={x['phone'] for x in items}; out['customers']=[r for r in pos.rows(c,"SELECT name,phone FROM customers WHERE name!='' ORDER BY name COLLATE NOCASE LIMIT 500") if r['phone'] not in known]
 return out
def card(c,r):
 """Ficha del cliente con todos sus movimientos, del más reciente al más antiguo."""
 moves=[]; open_=0
 for s in pos.rows(c,"SELECT * FROM pos_sales WHERE fiado=? AND status IN ('open','paid','void') ORDER BY id",r['id']):
  if s['status']=='open': open_=s['id']
  if s['status']=='void':
   moves.append({'kind':'anulado','name':'Cuenta anulada: '+s['void_reason'],'qty':1,'amount':pos.totals(c,s['id'])['total'],'actor':s['voided_by'],'created':s['voided_at'] or s['opened'],'sale':s['id']}); continue
  for i in pos.rows(c,'SELECT name,qty,price,returned,actor,created FROM pos_items WHERE sale=? AND qty>0',s['id']): moves.append({'kind':'fiado','name':i['name'],'qty':i['qty'],'amount':i['qty']*i['price'],'returned':i['returned'],'actor':i['actor'],'created':i['created'],'sale':s['id']})
  for p in pos.rows(c,'SELECT method,amount,actor,created FROM pos_payments WHERE sale=?',s['id']): moves.append({'kind':'abono' if p['amount']>0 else 'devolucion','name':p['method'],'qty':1,'amount':abs(p['amount']),'actor':p['actor'],'created':p['created'],'sale':s['id']})
  if s['discount']: moves.append({'kind':'descuento','name':'Descuento','qty':1,'amount':s['discount'],'actor':'','created':s['paid_at'] or s['opened'],'sale':s['id']})
 moves.sort(key=lambda m:-m['created'])
 return {'client':dict(r),'balance':balance(c,r['id']),'sale':open_,'moves':moves[:300],
  'fiado':sum(m['amount'] for m in moves if m['kind']=='fiado'),'abonado':sum(m['amount'] if m['kind']=='abono' else -m['amount'] for m in moves if m['kind'] in ('abono','devolucion'))}

# ---------- más vendidos ----------
def top(c,q):
 """Ranking por unidades y valor. Cuenta ventas pagadas; anuladas y devueltas no suman, igual que en Reportes."""
 if q.get('period'): a,b=pos.span_of(q['period'])
 else:
  today=pos.span_of('dia')[0]; a=pos.day(q.get('from',''),pos.datetime.date.fromisoformat(today)); b=pos.day(q.get('to',''),a)
  if b<a: a,b=b,a
  a,b=a.isoformat(),b.isoformat()
 found=pos.rows(c,"SELECT i.product,COALESCE(p.name,MAX(i.name)) AS name,COALESCE(p.category,'') AS category,SUM(i.qty-i.returned) AS units,SUM((i.qty-i.returned)*i.price) AS total,COUNT(DISTINCT i.sale) AS sales FROM pos_items i JOIN pos_sales s ON s.id=i.sale LEFT JOIN pos_products p ON p.id=i.product WHERE s.status='paid' AND "+pos.LOCAL%'s.paid_at'+' GROUP BY i.product HAVING units>0 ORDER BY units DESC,total DESC,name',a,b)
 items=[x for x in found if x['product']]
 return {'from':a,'to':b,'items':items,'units':sum(x['units'] for x in items),'total':sum(x['total'] for x in items),'free':sum(x['total'] for x in found if not x['product'])}

# ---------- entradas del POS ----------
def read(c,user,what,q):
 if what=='alerts': pos.need(user,'pedidos'); return alerts(c)
 if what=='top': pos.need(user,'reportes'); return top(c,q)
 pos.need(user,'fiados','cobrar')
 return listing(c,user) if what=='fiados' else card(c,client_of(c,int(q['id']) if q.get('id','').isdigit() else 0))
def write(c,user,action,d):
 now=int(time.time()); on=d.get('on') is True
 if action=='alert': pos.need(user,'pedidos'); return attend(c,user,d)
 if action=='soldout':
  pos.need(user,'productos','inventario'); p=pos.product(c,d.get('id'))
  if not on and p['track'] and p['stock']<=0: raise pos.Stop('%s no tiene existencias. Ingresa la mercancía y vuelve solo a la carta.'%p['name'],409)
  c.execute('UPDATE pos_products SET soldout=? WHERE id=?',(1 if on else 0,p['id'])); pos.log(c,user,'Marcó agotado' if on else 'Reactivó producto',p['name']); return {'ok':True}
 if action=='delivery':
  if user['role']!='administrador': raise pos.Stop('Solo el administrador activa los domicilios.',403)
  if 'fee' in d:
   v=d['fee']
   if v is not None and (type(v) is not int or not 0<=v<=200000): raise pos.Stop('Escribe el costo del domicilio en pesos, sin puntos.')
   c.execute("INSERT OR REPLACE INTO settings VALUES('domicilio_valor',?)",('' if v is None else str(v),)); pos.log(c,user,'Cambió el costo del domicilio','por confirmar' if v is None else '$%d'%v); return {'ok':True}
  c.execute("UPDATE settings SET value=? WHERE key='domicilios'",('1' if on else '0',)); pos.log(c,user,'Activó domicilios' if on else 'Desactivó domicilios'); return {'ok':True}
 pos.need(user,'fiados')
 if action=='fiado_client':
  r=client_of(c,d['id']) if d.get('id') else None; name=pos.words(d.get('name'),60); note=pos.words(d.get('note'),160)
  if len(name)<3: raise pos.Stop('Escribe el nombre del cliente.')
  try: phone=perfiles.phone_of(d.get('phone'))
  except multibar.Stop as e: raise pos.Stop(str(e))
  me=r['id'] if r else 0
  if any(x['name'].lower()==name.lower() for x in pos.rows(c,'SELECT name FROM fiados WHERE id!=?',me)): raise pos.Stop('Ya hay un cliente con ese nombre. Agrega un apellido para no confundir las deudas.',409)
  if r: c.execute('UPDATE fiados SET name=?,phone=?,note=? WHERE id=?',(name,phone,note,me)); c.execute("UPDATE pos_sales SET title=? WHERE fiado=? AND status='open'",(name,me)); pos.log(c,user,'Editó cliente de fiados',name)
  else: me=c.execute('INSERT INTO fiados(name,phone,note,created) VALUES(?,?,?,?)',(name,phone,note,now)).lastrowid; pos.log(c,user,'Creó cliente de fiados',name)
  return {'ok':True,'id':me}
 r=client_of(c,d.get('client'),action!='fiado_toggle')
 if action=='fiado_toggle':
  if r['active'] and balance(c,r['id']): raise pos.Stop('%s todavía debe. Recibe el pago antes de archivarlo.'%r['name'],409)
  c.execute('UPDATE fiados SET active=1-active WHERE id=?',(r['id'],)); pos.log(c,user,'Archivó cliente de fiados' if r['active'] else 'Activó cliente de fiados',r['name']); return {'ok':True}
 if action=='fiado_open': return {'ok':True,'sale':debt_account(c,user,r),'title':r['name']}
 if action=='fiado_add':
  sid=debt_account(c,user,r); before=pos.totals(c,sid)['subtotal']; pos.add_items(c,user,sid,d.get('items'),d.get('force') is True,over=pos.over_items(user,d),why='fiado')
  pos.log(c,user,'Registró fiado','%s · $%d'%(r['name'],pos.totals(c,sid)['subtotal']-before)); return {'ok':True,'sale':sid,'balance':balance(c,r['id'])}
 # Una cuenta de mesa, barra o pendiente pasa completa a la deuda del cliente.
 s=pos.account(c,d.get('sale'))
 if s['fiado']: raise pos.Stop('Esa cuenta ya es un fiado.',409)
 if not pos.items_of(c,s['id']): raise pos.Stop('Esa cuenta no tiene consumos.')
 due=pos.totals(c,s['id'])['balance']; name=pos.name_of(s); sid=debt_account(c,user,r); pos.merge(c,user,s,pos.account(c,sid))
 pos.log(c,user,'Pasó cuenta a fiado','%s → %s · $%d'%(name,r['name'],due)); return {'ok':True,'balance':balance(c,r['id']),'name':r['name']}
