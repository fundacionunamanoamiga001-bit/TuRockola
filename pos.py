"""TuRockola POS. Dinero en pesos enteros. Todo permiso, precio, existencia y saldo se valida aquí.
Los créditos musicales son aparte: nunca mueven la caja."""
import base64, datetime, hashlib, hmac, json, os, re, secrets, sqlite3, time
import avisos, categorias, mensajeros, multibar, music, perfiles, productos, servicio, rondas, traslados

PERMS={'ventas':'Registrar consumos y ventas','cobrar':'Cobrar','pedidos':'Gestionar pedidos','mesas':'Mesas y cuentas',
 'productos':'Productos y precios','inventario':'Inventario','caja':'Abrir y cerrar caja','retiros':'Retiros de caja',
 'compras':'Compras y gastos','reportes':'Ver reportes','finanzas':'Ver costos y utilidad','descuento':'Aplicar descuentos',
 'anular':'Anular y devolver','negativo':'Vender sin existencias','fiados':'Fiar a clientes'}
ROLES={'administrador':list(PERMS),'cajero':['ventas','cobrar','pedidos','mesas','caja'],'mesero':['ventas','pedidos','mesas'],'atencion':['pedidos'],mensajeros.ROLE:[]}   # el mensajero solo ve los domicilios que le asignan
ADMIN={'id':0,'name':'Administrador','role':'administrador','perms':list(PERMS),'admin':True}
CASH='Efectivo'
BACKUPS=7
FREE='Venta por valor'   # renglón de la calculadora: producto 0, sin inventario ni costo
TABLES=20; BARS=10   # espacios que se crean en cada bar
PERIODS=('dia','semana','mes')
denied={}
grants={}   # autorizaciones del administrador para vender sin existencias: por empleado, por producto y por 15 minutos

class Stop(Exception):
 def __init__(self,message,status=400): super().__init__(message); self.status=status

def setup(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS pos_products(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,category TEXT NOT NULL,price INTEGER NOT NULL,cost INTEGER NOT NULL DEFAULT 0,stock INTEGER NOT NULL DEFAULT 0,minimum INTEGER NOT NULL DEFAULT 0,track INTEGER NOT NULL DEFAULT 1,active INTEGER NOT NULL DEFAULT 1,created INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS pos_stock(id INTEGER PRIMARY KEY AUTOINCREMENT,product INTEGER NOT NULL,delta INTEGER NOT NULL,reason TEXT NOT NULL,ref TEXT NOT NULL,actor TEXT NOT NULL,created INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS pos_sales(id INTEGER PRIMARY KEY AUTOINCREMENT,number INTEGER UNIQUE,mesa TEXT NOT NULL,status TEXT NOT NULL,discount INTEGER NOT NULL DEFAULT 0,opened INTEGER NOT NULL,opened_by TEXT NOT NULL,paid_at INTEGER,closed_by TEXT,void_reason TEXT NOT NULL DEFAULT '',einvoice TEXT NOT NULL DEFAULT 'no_emitida');
 CREATE TABLE IF NOT EXISTS pos_items(id INTEGER PRIMARY KEY AUTOINCREMENT,sale INTEGER NOT NULL,product INTEGER NOT NULL,name TEXT NOT NULL,qty INTEGER NOT NULL,price INTEGER NOT NULL,cost INTEGER NOT NULL,order_id INTEGER,returned INTEGER NOT NULL DEFAULT 0,actor TEXT NOT NULL,created INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS pos_payments(id INTEGER PRIMARY KEY AUTOINCREMENT,sale INTEGER NOT NULL,method TEXT NOT NULL,amount INTEGER NOT NULL,cash INTEGER NOT NULL,actor TEXT NOT NULL,created INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS pos_returns(id INTEGER PRIMARY KEY AUTOINCREMENT,sale INTEGER NOT NULL,item INTEGER NOT NULL,qty INTEGER NOT NULL,amount INTEGER NOT NULL,cost INTEGER NOT NULL,reason TEXT NOT NULL,actor TEXT NOT NULL,created INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS pos_cash(id INTEGER PRIMARY KEY AUTOINCREMENT,opened INTEGER NOT NULL,opened_by TEXT NOT NULL,base INTEGER NOT NULL,closed INTEGER,closed_by TEXT,counted INTEGER,expected INTEGER,note TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS pos_moves(id INTEGER PRIMARY KEY AUTOINCREMENT,cash INTEGER NOT NULL,kind TEXT NOT NULL,amount INTEGER NOT NULL,reason TEXT NOT NULL,actor TEXT NOT NULL,created INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS pos_suppliers(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,phone TEXT NOT NULL,nit TEXT NOT NULL,created INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS pos_bills(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT NOT NULL,supplier INTEGER,invoice TEXT NOT NULL,description TEXT NOT NULL,total INTEGER NOT NULL,void INTEGER NOT NULL DEFAULT 0,actor TEXT NOT NULL,created INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS pos_bill_items(bill INTEGER NOT NULL,product INTEGER NOT NULL,name TEXT NOT NULL,qty INTEGER NOT NULL,cost INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS pos_bill_payments(id INTEGER PRIMARY KEY AUTOINCREMENT,bill INTEGER NOT NULL,method TEXT NOT NULL,amount INTEGER NOT NULL,cash INTEGER,actor TEXT NOT NULL,created INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS pos_users(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,role TEXT NOT NULL,perms TEXT NOT NULL,pin TEXT UNIQUE NOT NULL,active INTEGER NOT NULL DEFAULT 1,created INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS pos_sessions(token TEXT PRIMARY KEY,user INTEGER NOT NULL,expires INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS pos_log(id INTEGER PRIMARY KEY AUTOINCREMENT,actor TEXT NOT NULL,action TEXT NOT NULL,detail TEXT NOT NULL,created INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS pos_keys(key TEXT PRIMARY KEY,response TEXT NOT NULL,created INTEGER NOT NULL);''')
 columns=[r['name'] for r in c.execute('PRAGMA table_info(orders)')]
 for name,kind in (('stage',"TEXT NOT NULL DEFAULT ''"),('posted','INTEGER NOT NULL DEFAULT 0'),('unpriced',"TEXT NOT NULL DEFAULT ''")):
  if name not in columns:
   c.execute('ALTER TABLE orders ADD COLUMN %s %s'%(name,kind))
   # Los pedidos anteriores al POS no se vuelven a cobrar.
   if name=='posted': c.execute("UPDATE orders SET posted=1 WHERE status!='pending'")
 columns=[r['name'] for r in c.execute('PRAGMA table_info(pos_users)')]
 for name,kind in (('username',"TEXT NOT NULL DEFAULT ''"),('password',"TEXT NOT NULL DEFAULT ''"),('last_login','INTEGER NOT NULL DEFAULT 0')):
  if name not in columns: c.execute('ALTER TABLE pos_users ADD COLUMN %s %s'%(name,kind))
 c.execute("CREATE UNIQUE INDEX IF NOT EXISTS pos_users_username ON pos_users(username) WHERE username!=''")
 columns=[r['name'] for r in c.execute('PRAGMA table_info(pos_sales)')]
 for name,kind in (('bar','INTEGER NOT NULL DEFAULT 0'),('seller','INTEGER NOT NULL DEFAULT 0'),('voided_by',"TEXT NOT NULL DEFAULT ''"),('voided_at','INTEGER'),('asked','INTEGER NOT NULL DEFAULT 0'),('title',"TEXT NOT NULL DEFAULT ''")):
  if name not in columns: c.execute('ALTER TABLE pos_sales ADD COLUMN %s %s'%(name,kind))
 c.execute('CREATE TABLE IF NOT EXISTS pos_places(key TEXT PRIMARY KEY,kind TEXT NOT NULL,number INTEGER NOT NULL)')
 for kind,many in (('mesa',TABLES),('barra',BARS)):
  for n in range(1,many+1): c.execute('INSERT OR IGNORE INTO pos_places VALUES(?,?,?)',(str(n) if kind=='mesa' else 'barra %d'%n,kind,n))
 c.execute("CREATE INDEX IF NOT EXISTS pos_sales_open ON pos_sales(mesa) WHERE status='open'")
 columns=[r['name'] for r in c.execute('PRAGMA table_info(pos_products)')]
 for name,kind in (('code',"TEXT NOT NULL DEFAULT ''"),('photo','INTEGER NOT NULL DEFAULT 0')):
  if name not in columns: c.execute('ALTER TABLE pos_products ADD COLUMN %s %s'%(name,kind))
 c.execute("CREATE UNIQUE INDEX IF NOT EXISTS pos_products_code ON pos_products(code) WHERE code!=''")
 c.execute('CREATE INDEX IF NOT EXISTS pos_stock_product ON pos_stock(product)')
 c.execute('CREATE TABLE IF NOT EXISTS pos_photos(product INTEGER PRIMARY KEY,data BLOB NOT NULL)')   # aparte: las listas no cargan imágenes
 for table,column in (('pos_items','sale'),('pos_payments','sale'),('pos_payments','created'),('pos_returns','sale'),('pos_returns','created'),('pos_sales','paid_at')):
  c.execute('CREATE INDEX IF NOT EXISTS %s_%s ON %s(%s)'%(table,column,table,column))
 for key,value in (('pos_name','NEBULA CLUB BAR'),('pos_nit',''),('pos_methods',json.dumps([CASH,'Transferencia','Tarjeta','Otro'])),('pos_salt',secrets.token_hex(16))):
  c.execute('INSERT OR IGNORE INTO settings VALUES(?,?)',(key,value))
 servicio.setup(c)
 categorias.setup(c); rondas.setup(c); traslados.setup(c)

def backup(db_path):
 """Copia diaria de la base en la carpeta backups; conserva las últimas."""
 folder=os.path.join(os.path.dirname(os.path.abspath(db_path)),'backups'); os.makedirs(folder,exist_ok=True)
 target=os.path.join(folder,'rockola-%s.db'%time.strftime('%Y%m%d',time.gmtime(time.time()-18000)))
 if not os.path.exists(target):
  source=sqlite3.connect(db_path); copy=sqlite3.connect(target); source.backup(copy); copy.close(); source.close()
 for old in sorted(f for f in os.listdir(folder) if f.endswith('.db'))[:-BACKUPS]: os.remove(os.path.join(folder,old))

# ---- utilidades ----
def rows(c,sql,*a): return [dict(r) for r in c.execute(sql,a)]
def one(c,sql,*a): return c.execute(sql,a).fetchone()
def val(c,sql,*a): return c.execute(sql,a).fetchone()[0]
def setting(c,k): return val(c,'SELECT value FROM settings WHERE key=?',k)
def words(v,n=80): return ' '.join(str(v if v is not None else '').split())[:n]
def number(v,label,low=0,high=100000000):
 if type(v) is not int or not low<=v<=high: raise Stop('%s: escribe un número entero entre %d y %d.'%(label,low,high))
 return v
def ident(v): return v if type(v) is int else 0
def mesa_name(v):
 """Nombre interno del lugar: 'Mesa 05' y '5' son '5'; 'Barra 03' y 'barra3' son 'barra 3'."""
 n=words(v,30).lower()
 if n.startswith('mesa'): n=n[4:].strip()
 bar=re.fullmatch(r'barra\s*0*([1-9]\d{0,2})',n)
 return 'barra '+bar[1] if bar else (n.lstrip('0') or n)[:24]
def name_of(s):
 """Una cuenta pendiente no tiene mesa: se conoce por el nombre con que se guardó."""
 return label(s['mesa']) if s['mesa'] else s['title'] or 'Mostrador'
def label(m):
 if not m: return 'Mostrador'
 return 'Barra '+m[6:] if m.startswith('barra ') else 'Mesa '+m
def place(c,v):
 """Solo se carga a una mesa o barra del bar, o a una que ya esté en uso."""
 m=mesa_name(v)
 if not m or not (one(c,'SELECT 1 FROM pos_places WHERE key=?',m) or one(c,"SELECT 1 FROM pos_sales WHERE mesa=? AND status='open'",m) or one(c,'SELECT 1 FROM customers WHERE mesa=?',m)): raise Stop('Elige una mesa o barra de la lista.',404)
 return m
def log(c,user,action,detail=''): c.execute('INSERT INTO pos_log(actor,action,detail,created) VALUES(?,?,?,?)',(user['name'],action,detail[:300],int(time.time())))
def need(user,*perms):
 if not any(p in user['perms'] for p in perms): raise Stop('Tu usuario no tiene permiso para esta operación.',403)
def methods(c): return json.loads(setting(c,'pos_methods'))
def open_cash(c): return one(c,'SELECT * FROM pos_cash WHERE closed IS NULL ORDER BY id DESC LIMIT 1')
def need_cash(c):
 box=open_cash(c)
 if not box: raise Stop('Primero abre la caja.',409)
 return box['id']

# ---- inventario ----
def product(c,pid,active=True):
 p=one(c,'SELECT * FROM pos_products WHERE id=?',ident(pid))
 if not p or (active and not p['active']): raise Stop('Producto no disponible.',404)
 return p

def check_digit(digits): return str(-sum(int(x)*(3 if i%2==0 else 1) for i,x in enumerate(reversed(digits)))%10)
def barcode(v):
 """Código tal como se guarda. UPC-A (12 dígitos) y EAN-13 con cero delante son el mismo."""
 s=words(v,60)
 if not s: return ''
 if s.replace(' ','').isdigit(): s=s.replace(' ','')
 if not re.fullmatch(r'[A-Za-z0-9 ./+$%_-]{3,48}',s): raise Stop('Ese código no es válido: usa entre 3 y 48 letras o números.')
 if s.isdigit() and len(s)==12: s='0'+s
 if s.isdigit() and len(s)==13 and check_digit(s[:-1])!=s[-1]: raise Stop('Revisa el código: algún número no coincide.')
 return s
def by_code(c,code): return one(c,'SELECT * FROM pos_products WHERE code=?',code) if code else None
def set_code(c,pid,code,auto=False):
 """Un código pertenece a un solo producto del bar. Los internos empiezan por 20, reservado para uso propio."""
 if not code and auto:
  n=pid
  while True:
   code='20%010d'%n; code+=check_digit(code)
   if not by_code(c,code): break
   n+=1000000
 other=by_code(c,code)
 if other and other['id']!=pid: raise Stop('Ese código ya es de %s%s.'%(other['name'],'' if other['active'] else ' (desactivado)'),409)
 c.execute('UPDATE pos_products SET code=? WHERE id=?',(code,pid)); return code
def image_of(v):
 try: data=base64.b64decode(str(v).split(',')[-1],validate=True)
 except Exception: raise Stop('No se pudo leer la imagen.')
 if len(data)>90000 or not (data[:4]==b'\x89PNG' or data[:3]==b'\xff\xd8\xff'): raise Stop('La imagen debe ser una foto JPG o PNG pequeña.')
 return data
def set_photo(c,pid,v):
 if v=='': c.execute('DELETE FROM pos_photos WHERE product=?',(pid,)); c.execute('UPDATE pos_products SET photo=0 WHERE id=?',(pid,)); return
 data=image_of(v)
 c.execute('INSERT OR REPLACE INTO pos_photos VALUES(?,?)',(pid,data)); c.execute('UPDATE pos_products SET photo=? WHERE id=?',(int(time.time()),pid))
def photo(h,c,pid,category=0):
 """Imagen de un producto o de una categoría del bar, solo para su personal."""
 user=current(h,c)
 if not user or only_courier(user): return None
 if category: return categorias.picture(c,category)
 r=one(c,'SELECT data FROM pos_photos WHERE product=?',pid); return bytes(r['data']) if r else None
LOW="active=1 AND track=1 AND stock<=minimum"
def low_after(c,sid):
 """Productos de esa venta que quedaron en nivel bajo."""
 return rows(c,'SELECT DISTINCT p.name,p.stock,p.minimum FROM pos_products p JOIN pos_items i ON i.product=p.id WHERE i.sale=? AND i.qty>0 AND p.'+LOW.replace(' AND ',' AND p.'),sid)
def same_total(d,total):
 """Si un precio cambió mientras se escaneaba, se avisa antes de registrar."""
 if type(d.get('expected')) is int and d['expected']!=total: raise Stop('Un precio cambió mientras vendías: ahora son $%s. Revisa y confirma otra vez.'%'{:,}'.format(total).replace(',','.'),409)

def stock(c,user,pid,delta,reason,ref='',force=False):
 p=one(c,'SELECT * FROM pos_products WHERE id=?',pid)
 if not p or not p['track'] or not delta: return
 if delta<0 and p['stock']+delta<0 and not (force and 'negativo' in user['perms']):
  raise Stop('No hay existencias de %s (quedan %d).'%(p['name'],p['stock']),409)
 c.execute('UPDATE pos_products SET stock=stock+? WHERE id=?',(delta,pid))
 c.execute('INSERT INTO pos_stock(product,delta,reason,ref,actor,created) VALUES(?,?,?,?,?,?)',(pid,delta,reason,ref,user['name'],int(time.time())))

# ---- cuentas y ventas ----
def totals(c,sid):
 s=one(c,'SELECT * FROM pos_sales WHERE id=?',sid)
 subtotal=val(c,'SELECT COALESCE(SUM(qty*price),0) FROM pos_items WHERE sale=?',sid)
 paid=val(c,'SELECT COALESCE(SUM(amount),0) FROM pos_payments WHERE sale=?',sid)
 total=max(0,subtotal-s['discount'])
 return {'subtotal':subtotal,'discount':s['discount'],'total':total,'paid':paid,'balance':total-paid}

def detail(c,sid,finance=False):
 s=one(c,'SELECT * FROM pos_sales WHERE id=?',sid)
 if not s: raise Stop('Cuenta no encontrada.',404)
 d=dict(s,**totals(c,sid),place=name_of(s))
 d['items']=rows(c,'SELECT id,product,name,qty,price,cost,returned,order_id,actor,created FROM pos_items WHERE sale=? AND qty>0 ORDER BY id',sid)
 if not finance:
  for x in d['items']: del x['cost']
 d['payments']=rows(c,'SELECT method,amount,actor,created FROM pos_payments WHERE sale=? ORDER BY id',sid)
 return d

def not_debt(s):
 if s['fiado']: raise Stop('Es la cuenta de fiado de un cliente: se maneja en FIADOS.',409)
def account(c,sid,status='open'):
 s=one(c,'SELECT * FROM pos_sales WHERE id=?',ident(sid))
 if not s: raise Stop('Cuenta no encontrada.',404)
 if status=='open' and s['status']=='merged': raise Stop('Esa cuenta se unió con otra y ya no está abierta.',409)
 if status and s['status']!=status: raise Stop('Esa cuenta ya no está %s.'%('abierta' if status=='open' else 'pagada'),409)
 return s

def table_account(c,user,mesa):
 """Cuenta abierta más antigua de la mesa; si no hay, la abre."""
 s=one(c,"SELECT id FROM pos_sales WHERE mesa=? AND status='open' ORDER BY id LIMIT 1",mesa)
 if s: return s['id']
 return new_account(c,user,mesa)
def new_account(c,user,mesa):
 return c.execute("INSERT INTO pos_sales(mesa,status,opened,opened_by,bar) VALUES(?,'open',?,?,?)",(mesa,int(time.time()),user['name'],multibar.current_id())).lastrowid

def over_items(user,d):
 """Productos que este empleado puede vender sin existencias en esta operación."""
 ids={x for x in d.get('over') if type(x) is int} if isinstance(d.get('over'),list) else set()
 if 'negativo' in user['perms']: return ids
 g=grants.get(str(d.get('grant') or ''))
 return ids&g['products'] if g and g['who']==(multibar.current_id(),user['id']) and g['until']>time.time() else set()
def grant_over(c,user,d,admin_password):
 ids={product(c,x)['id'] for x in d['products']} if isinstance(d.get('products'),list) and 1<=len(d['products'])<=50 else set()
 if not ids: raise Stop('Elige el producto.')
 boss=authorize(c,user,d,admin_password); now=time.time()
 for k in [k for k,g in grants.items() if g['until']<now]: del grants[k]
 token=secrets.token_urlsafe(24); grants[token]={'who':(multibar.current_id(),user['id']),'products':ids,'until':now+900}
 log(c,user,'Autorizó vender sin existencias',', '.join(product(c,i)['name'] for i in sorted(ids))+' · autorizó '+boss); return {'ok':True,'grant':token,'boss':boss}
def edit_order(c,user,d):
 """Cambia productos y cantidades de un pedido que nadie ha confirmado. No toca el inventario: eso ocurre al confirmarlo."""
 o=one(c,'SELECT * FROM orders WHERE id=?',ident(d.get('order')))
 if not o: raise Stop('Pedido no encontrado.',404)
 if o['status']!='pending' or o['posted']: raise Stop('Ese pedido ya se confirmó. Agrega los productos en la cuenta de la mesa.',409)
 old=json.loads(o['items'])
 if d.get('was')!=old: raise Stop('El pedido cambió mientras lo editabas. Ábrelo otra vez.',409)
 if not isinstance(d.get('items'),list) or len(d['items'])>30: raise Stop('Un pedido lleva máximo 30 productos.')
 agreed={}; out=[]
 for x in old:
  p=one(c,'SELECT id FROM pos_products WHERE id=? AND active=1',x.get('product') or 0) or one(c,'SELECT id FROM pos_products WHERE lower(name)=lower(?) AND active=1',x['name'])
  if not p: out.append(x)   # escrito a mano o desactivado: se conserva
  elif type(x.get('price')) is int: agreed[p['id']]=x['price']
 qty={}
 for x in d['items']:
  if not isinstance(x,dict): raise Stop('Producto no válido.')
  p=product(c,x.get('product')); qty[p['id']]=number(qty.get(p['id'],0)+number(x.get('qty'),'Cantidad',1,999),'Cantidad',1,999)
 over=over_items(user,d); total=0
 for pid,n in qty.items():
  p=product(c,pid); price=agreed.get(pid,p['price']); total+=n*price
  if p['track'] and n>p['stock'] and pid not in over: raise Stop('No hay existencias de %s (quedan %d).'%(p['name'],p['stock']),409)
  out.append({'name':p['name'],'qty':n,'product':pid,**({'price':price} if o['origin']=='carta' or pid in agreed else {})})
 if not out: raise Stop('Deja al menos un producto, o cancela el pedido.')
 same_total(d,total); c.execute('UPDATE orders SET items=? WHERE id=?',(json.dumps(out,ensure_ascii=False),o['id']))
 log(c,user,'Editó pedido','Pedido %d · %s'%(o['id'],', '.join('%d × %s'%(x['qty'],x['name']) for x in out))); return {'ok':True}

def add_items(c,user,sid,items,force=False,order_id=None,prices=None,over=(),why='cuenta abierta',keep=True):
 """El mismo producto, al mismo precio y del mismo empleado, queda en una sola línea de la cuenta."""
 if not isinstance(items,list) or not 1<=len(items)<=50: raise Stop('Agrega al menos un producto.')
 sent=[]
 for x in items:
  if not isinstance(x,dict): raise Stop('Producto no válido.')
  qty=number(x.get('qty'),'Cantidad',1,999)
  if x.get('product')==0 and type(x['product']) is int:   # valor escrito en la calculadora: sin inventario ni costo
   c.execute('INSERT INTO pos_items(sale,product,name,qty,price,cost,actor,created) VALUES(?,0,?,?,?,0,?,?)',(sid,words(x.get('name'),60) or FREE,qty,number(x.get('price'),'Valor',1),user['name'],int(time.time()))); sent.append((0,words(x.get('name'),60) or FREE,qty,x['price'])); continue
  p=product(c,x.get('product')); price=(prices or {}).get(p['id'],p['price'])
  if x.get('price') is not None and x['price']!=price:
   if 'productos' not in user['perms']: raise Stop('Tu usuario no puede cambiar precios.',403)
   price=number(x['price'],'Precio',1); log(c,user,'Cambió precio al vender','%s · $%d → $%d · cuenta %d'%(p['name'],p['price'],price,sid))
  if p['id'] in over: stock(c,{**user,'perms':[*user['perms'],'negativo']},p['id'],-qty,why,'cuenta %d'%sid,True)
  else: stock(c,user,p['id'],-qty,why,'cuenta %d'%sid,force)
  sent.append((p['id'],p['name'],qty,price))
  same=None if order_id else one(c,'SELECT id FROM pos_items WHERE sale=? AND product=? AND name=? AND price=? AND cost=? AND actor=? AND order_id IS NULL AND returned=0 AND qty>0 ORDER BY id LIMIT 1',sid,p['id'],p['name'],price,p['cost'],user['name'])
  if same: c.execute('UPDATE pos_items SET qty=qty+? WHERE id=?',(qty,same['id'])); continue
  c.execute('INSERT INTO pos_items(sale,product,name,qty,price,cost,order_id,actor,created) VALUES(?,?,?,?,?,?,?,?,?)',(sid,p['id'],p['name'],qty,price,p['cost'],order_id,user['name'],int(time.time())))
 if keep: rondas.record(c,user,sid,sent,order_id)   # cada envío queda aparte, con su hora

def close_if_paid(c,user,sid):
 t=totals(c,sid)
 if t['balance']!=0 or not val(c,'SELECT COALESCE(SUM(qty),0) FROM pos_items WHERE sale=?',sid): return False
 n=val(c,'SELECT COALESCE(MAX(number),0)+1 FROM pos_sales')
 c.execute("UPDATE pos_sales SET status='paid',number=?,paid_at=?,closed_by=?,seller=? WHERE id=?",(n,int(time.time()),user['name'],user.get('id',0),sid))
 log(c,user,'Venta pagada','Comprobante %d · %s · $%d'%(n,label(one(c,'SELECT mesa FROM pos_sales WHERE id=?',sid)['mesa']),t['total']))
 settle(c,one(c,'SELECT mesa FROM pos_sales WHERE id=?',sid)['mesa'])
 return True

def settle(c,mesa):
 """Con todo pagado, la solicitud de cuenta de esa mesa queda atendida."""
 if mesa and not busy(c,mesa): c.execute("UPDATE services SET status='served',closed=? WHERE mesa=? AND kind='cuenta' AND status='pending'",(int(time.time()),mesa))
def items_of(c,sid): return val(c,'SELECT COALESCE(SUM(qty),0) FROM pos_items WHERE sale=?',sid)
def merge(c,user,source,into,close=True):
 """Une dos cuentas abiertas: pasan consumos, pagos y descuento. La de origen queda como unificada."""
 if source['id']==into['id']: raise Stop('Es la misma cuenta.')
 for t in ('pos_items','pos_payments'): c.execute('UPDATE %s SET sale=? WHERE sale=?'%t,(into['id'],source['id']))
 rondas.merged(c,source['id'],into['id'])
 c.execute('UPDATE pos_sales SET discount=discount+?,asked=0 WHERE id=?',(source['discount'],into['id']))
 c.execute("UPDATE pos_sales SET status='merged',discount=0,void_reason=?,closed_by=? WHERE id=?",('Unificada en la cuenta %d'%into['id'],user['name'],source['id']))
 if close: settle(c,source['mesa'])
 log(c,user,'Unificó cuentas','%s (cuenta %d) → %s (cuenta %d)'%(label(source['mesa']),source['id'],label(into['mesa']),into['id']))
def joined(c,sid):
 """Si la cuenta se unió con otra, la cuenta abierta donde quedaron sus consumos. Nunca lleva a la deuda de un cliente."""
 now=first=ident(sid)
 for _ in range(30):
  s=one(c,'SELECT status,fiado,void_reason FROM pos_sales WHERE id=?',now)
  if not s or s['status']!='merged': break
  now=int(s['void_reason'].rsplit(' ',1)[1])
 return now if s and s['status']=='open' and not s['fiado'] else first
def pesos(n): return '$'+'{:,}'.format(n).replace(',','.')
def content(c,*ids):
 """Todo lo que vale una o varias cuentas. Un traslado lo compara antes y después: tiene que ser idéntico."""
 q=','.join('?'*len(ids))
 return ([tuple(r) for r in c.execute('SELECT id,product,name,qty,price,cost,returned,order_id,actor,created FROM pos_items WHERE sale IN (%s) ORDER BY id'%q,ids)],
  [tuple(r) for r in c.execute('SELECT id,method,amount,cash,actor,created FROM pos_payments WHERE sale IN (%s) ORDER BY id'%q,ids)],
  {k:sum(totals(c,i)[k] for i in ids) for k in ('subtotal','discount','total','paid','balance')})
def follow(c,sid,old,to):
 """Lo que acompaña a la cuenta: sus pedidos y, si en el lugar no queda otra cuenta, los pedidos por confirmar, las solicitudes y los clientes."""
 c.execute('UPDATE orders SET mesa=? WHERE delivery=0 AND mesa=? AND id IN (SELECT order_id FROM pos_items WHERE sale=? AND order_id IS NOT NULL)',(to,old,sid))
 if not old or any(items_of(c,r['id']) or totals(c,r['id'])['paid'] for r in rows(c,"SELECT id FROM pos_sales WHERE mesa=? AND status='open'",old)): return
 c.execute("UPDATE orders SET mesa=? WHERE delivery=0 AND mesa=? AND status='pending'",(to,old))
 for r in rows(c,"SELECT id,kind FROM services WHERE mesa=? AND status='pending'",old):
  if r['kind']!='otra' and one(c,"SELECT 1 FROM services WHERE mesa=? AND kind=? AND status='pending'",to,r['kind']): c.execute("UPDATE services SET status='served',closed=? WHERE id=?",(int(time.time()),r['id']))   # el destino ya la tenía pedida
  else: c.execute('UPDATE services SET mesa=? WHERE id=?',(to,r['id']))
 c.execute('UPDATE customers SET mesa=? WHERE mesa=?',(to,old))
def board(c):
 """Estado de cada mesa y barra: libre, ocupada o por cobrar."""
 places=rows(c,"SELECT key,kind,number FROM pos_places ORDER BY kind DESC,number"); known={p['key'] for p in places}
 by={}
 for r in rows(c,"SELECT id,mesa,opened,asked FROM pos_sales WHERE status='open' ORDER BY id"): by.setdefault(r['mesa'],[]).append(r)
 clients={r['mesa']:r['n'] for r in c.execute("SELECT mesa,COUNT(*) AS n FROM customers WHERE mesa!='' GROUP BY mesa")}
 bill={r['mesa'] for r in c.execute("SELECT mesa FROM services WHERE kind='cuenta' AND status='pending'")}
 places+=[{'key':m,'kind':'otra','number':0} for m in sorted((set(by)|set(clients))-known-{''})]
 for p in places:
  balance=paid=items=0; since=None; asked=False; late=0
  for s in by.get(p['key'],[]):
   n=items_of(c,s['id']); t=totals(c,s['id'])
   if n or t['paid']: balance+=t['balance']; paid+=t['paid']; items+=n; since=min(since or s['opened'],s['opened']); asked=asked or bool(s['asked']); late=max(late,(rondas.last(c,s['id']) or {'created':0})['created'])
  busy_=since is not None
  p.update(name=label(p['key']),balance=balance,items=items,since=since,last=late,clients=clients.get(p['key'],0),state='libre' if not busy_ else 'cobrar' if asked or paid or p['key'] in bill else 'ocupada')
 return places

def pending(c):
 """Cuentas guardadas sin mesa, con la misma forma que una mesa ocupada."""
 out=[]
 for s in rows(c,"SELECT id,title,opened,opened_by,asked,fiado FROM pos_sales WHERE mesa='' AND status='open' ORDER BY id"):
  t=totals(c,s['id']); n=items_of(c,s['id'])
  if n or t['paid']: out.append({'key':'#%d'%s['id'],'kind':'fiado' if s['fiado'] else 'pendiente','fiado':s['fiado'],'number':s['id'],'name':s['title'] or 'Cuenta %d'%s['id'],'balance':t['balance'],'items':n,'since':s['opened'],'last':(rondas.last(c,s['id']) or {'created':0})['created'],'by':s['opened_by'],'clients':0,'state':'cobrar' if s['asked'] or t['paid'] else 'ocupada'})
 return out
def held(c):
 """Unidades apartadas en cuentas abiertas: ya no están disponibles, pero todavía no se han vendido."""
 return {r['product']:r['n'] for r in c.execute("SELECT i.product,SUM(i.qty) AS n FROM pos_items i JOIN pos_sales s ON s.id=i.sale WHERE s.status='open' AND i.product>0 AND i.qty>0 GROUP BY i.product")}

def pay(c,user,sid,method,amount):
 if method not in methods(c): raise Stop('Medio de pago no válido.')
 box=need_cash(c); t=totals(c,sid)
 if t['balance']<=0: raise Stop('Esa cuenta ya está pagada.',409)
 number(amount,'Valor',1,t['balance'])
 c.execute('INSERT INTO pos_payments(sale,method,amount,cash,actor,created) VALUES(?,?,?,?,?,?)',(sid,method,amount,box,user['name'],int(time.time())))
 log(c,user,'Pago recibido','Cuenta %d · %s · $%d'%(sid,method,amount))
 return close_if_paid(c,user,sid)

def refund_all(c,user,sid):
 paid=rows(c,'SELECT method,SUM(amount) AS amount FROM pos_payments WHERE sale=? GROUP BY method HAVING SUM(amount)!=0',sid)
 if not paid: return
 box=need_cash(c)
 for x in paid: c.execute('INSERT INTO pos_payments(sale,method,amount,cash,actor,created) VALUES(?,?,?,?,?,?)',(sid,x['method'],-x['amount'],box,user['name'],int(time.time())))

def not_below_paid(c,sid):
 t=totals(c,sid)
 if t['subtotal']-t['discount']<t['paid'] or t['subtotal']<t['discount']: raise Stop('La cuenta quedaría por debajo de lo ya pagado o descontado.',409)

# ---- pedidos de los clientes ----
def sync_order(c,oid,user=ADMIN,force=False):
 """Pasa un pedido confirmado a la cuenta de su mesa una sola vez; si se cancela, lo retira."""
 o=one(c,'SELECT * FROM orders WHERE id=?',oid)
 if not o: return
 if o['status'] in ('accepted','served') and not o['posted']:
  items=json.loads(o['items']); found=[]; missing=[]; prices={}
  for x in items:
   p=one(c,'SELECT * FROM pos_products WHERE id=? AND active=1',x.get('product') or 0) or one(c,'SELECT * FROM pos_products WHERE lower(name)=lower(?) AND active=1',x['name'])
   if not p: missing.append('%d × %s'%(x['qty'],x['name'])); continue
   found.append({'product':p['id'],'qty':x['qty']})
   if o['origin']=='carta' and type(x.get('price')) is int: prices[p['id']]=x['price']
  if found:
   sid=servicio.delivery_account(c,user,o) if o['delivery'] else table_account(c,user,o['mesa']); add_items(c,user,sid,found,force,oid,prices)
   if o['delivery'] and o['fee']: c.execute("INSERT INTO pos_items(sale,product,name,qty,price,cost,order_id,actor,created) VALUES(?,0,'Costo del domicilio',1,?,0,?,?,?)",(sid,o['fee'],oid,user['name'],int(time.time())))
  c.execute('UPDATE orders SET posted=1,unpriced=? WHERE id=?',(', '.join(missing),oid))
  log(c,user,'Pedido a la cuenta','Pedido %d · %s'%(oid,servicio.where(o)))
 elif o['status']=='rejected' and o['posted']:
  for x in rows(c,'SELECT i.*,s.status FROM pos_items i JOIN pos_sales s ON s.id=i.sale WHERE i.order_id=? AND i.qty>0',oid):
   if x['status']!='open': raise Stop('Ese pedido ya se cobró: anula o devuelve la venta.',409)
   c.execute('UPDATE pos_items SET qty=0 WHERE id=?',(x['id'],)); x['product'] and stock(c,user,x['product'],x['qty'],'pedido cancelado','pedido %d'%oid)
   not_below_paid(c,x['sale'])
  log(c,user,'Pedido cancelado','Pedido %d'%oid)

def pending_total(c,mesa):
 return sum(totals(c,r['id'])['balance'] for r in c.execute("SELECT id FROM pos_sales WHERE mesa=? AND status='open'",(mesa,)))
def busy(c,mesa):
 return bool(one(c,"SELECT 1 FROM pos_sales s JOIN pos_items i ON i.sale=s.id WHERE s.mesa=? AND s.status='open' AND i.qty>0",mesa))

# ---- carta del cliente ----
def menu(c):
 return rows(c,'SELECT id,name,category,price,photo,CASE WHEN '+servicio.SOLD_OUT+' THEN 1 ELSE 0 END AS soldout FROM pos_products WHERE active=1 ORDER BY category,name')

def client_order(c,phone,mesa,items,delivery=None,device=0):
 if not isinstance(items,list) or not 1<=len(items)<=30: raise Stop('Elige al menos un producto.')
 address=note=contact=pay=remark=''; cost=0
 if delivery is not None:
  if not servicio.delivers(c): raise Stop('Este bar no está recibiendo domicilios ahora.',409)
  mesa=''; address,note,contact=servicio.address_of(delivery); cost,pay,remark=servicio.extras(c,delivery)
  if val(c,"SELECT COUNT(*) FROM orders WHERE delivery=1 AND phone=? AND status='pending'",phone)>=3: raise Stop('Ya tienes domicilios esperando confirmación.',429)
 elif not servicio.menu_open(): raise Stop(servicio.NO_MENU,403)
 elif val(c,"SELECT COUNT(*) FROM orders WHERE mesa=? AND delivery=0 AND status='pending'",mesa)>=3: raise Stop('Tu mesa ya tiene pedidos esperando confirmación.',429)
 out=[]
 for x in items:
  if not isinstance(x,dict): raise Stop('Producto no válido.')
  p=product(c,x.get('product')); qty=number(x.get('qty'),'Cantidad',1,99)
  if p['soldout'] or (p['track'] and p['stock']<qty): raise Stop('%s está agotado o no alcanza.'%p['name'],409)
  out.append({'name':p['name'],'qty':qty,'product':p['id'],'price':p['price']})
 c.execute("INSERT INTO orders(mesa,items,status,origin,phone,created,delivery,address,note,contact,device,fee,pay,remark) VALUES(?,?,'pending','carta',?,?,?,?,?,?,?,?,?,?)",(mesa,json.dumps(out,ensure_ascii=False),phone,int(time.time()),0 if delivery is None else 1,address,note,contact,device,cost,pay,remark))
 return sum(x['qty']*x['price'] for x in out)+cost

# ---- caja ----
def cash_summary(c,box):
 by={r['method']:r['total'] for r in c.execute('SELECT method,SUM(amount) AS total FROM pos_payments WHERE cash=? GROUP BY method',(box['id'],))}
 moves={r['kind']:r['total'] for r in c.execute('SELECT kind,SUM(amount) AS total FROM pos_moves WHERE cash=? GROUP BY kind',(box['id'],))}
 bills=val(c,'SELECT COALESCE(SUM(amount),0) FROM pos_bill_payments WHERE cash=? AND method=?',box['id'],CASH)
 expected=box['base']+by.get(CASH,0)+moves.get('ingreso',0)-moves.get('egreso',0)-moves.get('retiro',0)-bills
 return dict(box,methods=by,income=moves.get('ingreso',0),outcome=moves.get('egreso',0),withdrawals=moves.get('retiro',0),bills=bills,expected=box['expected'] if box['closed'] else expected,
  moves=rows(c,'SELECT kind,amount,reason,actor,created FROM pos_moves WHERE cash=? ORDER BY id DESC',box['id']))

# ---- ventas por período ----
LOCAL="date(%s,'unixepoch','-5 hours') BETWEEN ? AND ?"
def span_of(period):
 """Día, semana (desde el lunes) o mes en curso, con hora de Colombia."""
 today=datetime.datetime.utcfromtimestamp(time.time()-18000).date()
 first={'dia':today,'semana':today-datetime.timedelta(days=today.weekday()),'mes':today.replace(day=1)}.get(period)
 if not first: raise Stop('Período no válido.')
 return first.isoformat(),today.isoformat()
def scope(seller,where):
 sql='' if seller is None else ' AND s.seller=%d'%seller
 if where=='mesas': return sql+" AND s.mesa!='' AND s.mesa NOT LIKE 'barra %'",()
 if where=='barras': return sql+" AND s.mesa LIKE 'barra %'",()
 return (sql+' AND s.mesa=?',(mesa_name(where),)) if where else (sql,())
def sold(c,span,seller=None,where=''):
 """Cantidad y valor neto vendido. Las anuladas no suman y las devoluciones restan."""
 who,extra=scope(seller,where); span=tuple(span)+extra
 r=c.execute("SELECT COUNT(*),COALESCE(SUM(MAX(0,(SELECT COALESCE(SUM(qty*price),0) FROM pos_items WHERE sale=s.id)-s.discount)),0) FROM pos_sales s WHERE s.status='paid' AND "+LOCAL%'s.paid_at'+who,span).fetchone()
 back=c.execute("SELECT COALESCE(SUM(r.amount),0) FROM pos_returns r JOIN pos_sales s ON s.id=r.sale WHERE s.status='paid' AND "+LOCAL%'r.created'+who,span).fetchone()[0]
 return {'count':r[0],'total':r[1]-back}
def sales_of(c,period,seller=None,finance=False,limit=200,where=''):
 span=span_of(period); who,extra=scope(seller,where)
 found=rows(c,"SELECT s.id FROM pos_sales s WHERE s.status IN ('paid','void') AND "+LOCAL%'COALESCE(s.paid_at,s.opened)'+who+' ORDER BY COALESCE(s.paid_at,s.opened) DESC,s.id DESC LIMIT %d'%limit,*span,*extra)
 return {'period':period,'from':span[0],'to':span[1],**sold(c,span,seller,where),'items':[detail(c,r['id'],finance) for r in found]}
def only_mine(user):
 """Quien solo registra ventas ve las suyas; caja, reportes y administración ven las del bar."""
 return None if any(p in user['perms'] for p in ('cobrar','reportes','anular')) else user['id']

def allowed(c,user,d,admin_password):
 """Quitar o corregir consumos: con el permiso que dio el administrador, o con su clave."""
 return user['name'] if 'anular' in user['perms'] else authorize(c,user,d,admin_password)
def authorize(c,user,d,admin_password):
 """Anular o devolver una venta cobrada exige al administrador: su sesión o su clave en ese momento."""
 if user['role']=='administrador': return user['name']
 who=(multibar.current_id(),user['id']); now=time.time(); recent=[t for t in denied.get(who,[]) if now-t<900]; denied[who]=recent
 if len(recent)>=5: raise Stop('Demasiados intentos. Espera quince minutos.',429)
 secret=str(d.get('admin_password') or '')[:200]
 if not secret: raise Stop('Pide la clave del administrador para autorizar.',403)
 for boss in rows(c,"SELECT name,password,pin FROM pos_users WHERE role='administrador' AND active=1"):
  if right(c,boss,secret): return boss['name']
 if admin_password and admin_password(secret): return 'Administrador'
 with multibar.platform() as p:
  found=p.execute('SELECT name,password FROM bar_admins WHERE bar_id=? AND active=1',(who[0],)).fetchall()
  found+=[r for r in p.execute('SELECT name,password,perms FROM owners WHERE bar_id=? AND active=1 AND must_change=0',(who[0],)).fetchall() if 'pos' in r['perms'].split(',')]
 for r in found:
  if hmac.compare_digest(multibar.hash_password(secret,bytes.fromhex(r['password'].split(':')[0])),r['password']): return r['name']
 recent.append(now); multibar.security_event('autorización de anulación rechazada','bar %d · %s'%(who[0],user['name']),'')
 raise Stop('La clave del administrador no es correcta.',403)

# ---- reportes ----
def day(v,default):
 try: return datetime.date.fromisoformat(str(v))
 except ValueError: return default
def report(c,start,end,finance):
 today=datetime.datetime.utcfromtimestamp(time.time()-18000).date()
 a=day(start,today); b=day(end,a)
 if b<a: a,b=b,a
 local="date(%s,'unixepoch','-5 hours') BETWEEN ? AND ?"; span=(a.isoformat(),b.isoformat())
 sales=rows(c,"SELECT id,mesa,closed_by,date(paid_at,'unixepoch','-5 hours') AS day FROM pos_sales WHERE status='paid' AND "+local%'paid_at',*span)
 returns=rows(c,"SELECT r.amount,r.cost,r.qty,s.mesa,s.closed_by,i.name,date(r.created,'unixepoch','-5 hours') AS day FROM pos_returns r JOIN pos_sales s ON s.id=r.sale JOIN pos_items i ON i.id=r.item WHERE s.status='paid' AND "+local%'r.created',*span)
 days={}; tables={}; staff={}; items={}; gross=0; discounts=0; cost=0
 def add(box,key,v): box[key]=box.get(key,0)+v
 for s in sales:
  t=totals(c,s['id']); where=label(s['mesa'])
  gross+=t['subtotal']; discounts+=t['discount']
  add(days,s['day'],t['total']); add(tables,where,t['total']); add(staff,s['closed_by'],t['total'])
  for x in c.execute('SELECT name,qty,price,cost FROM pos_items WHERE sale=? AND qty>0',(s['id'],)):
   i=items.setdefault(x['name'],{'name':x['name'],'qty':0,'sales':0}); i['qty']+=x['qty']; i['sales']+=x['qty']*x['price']; cost+=x['qty']*x['cost']
 refunded=0
 for r in returns:
  refunded+=r['amount']; cost-=r['cost']
  add(days,r['day'],-r['amount']); add(tables,label(r['mesa']),-r['amount']); add(staff,r['closed_by'],-r['amount'])
  if r['name'] in items: items[r['name']]['qty']-=r['qty']; items[r['name']]['sales']-=r['amount']
 net=gross-discounts-refunded
 expenses=val(c,"SELECT COALESCE(SUM(total),0) FROM pos_bills WHERE kind='gasto' AND void=0 AND "+local%'created',*span)
 purchases=val(c,"SELECT COALESCE(SUM(total),0) FROM pos_bills WHERE kind='compra' AND void=0 AND "+local%'created',*span)
 ordered=lambda box:sorted(([k,v] for k,v in box.items()),key=lambda x:-x[1])
 out={'from':span[0],'to':span[1],'count':len(sales),'gross':gross,'discounts':discounts,'returns':refunded,'net':net,
  'days':sorted(days.items()),'products':sorted(items.values(),key=lambda x:(-x['qty'],x['name']))[:30],'tables':ordered(tables),'staff':ordered(staff),
  'methods':rows(c,'SELECT method,SUM(amount) AS total FROM pos_payments WHERE '+local%'created'+' GROUP BY method ORDER BY total DESC',*span),
  'inventory':{'products':val(c,'SELECT COUNT(*) FROM pos_products WHERE active=1'),'low':rows(c,'SELECT name,stock,minimum FROM pos_products WHERE active=1 AND track=1 AND stock<=minimum ORDER BY stock')},
  'free':val(c,"SELECT COALESCE(SUM(i.qty*i.price),0) FROM pos_items i JOIN pos_sales s ON s.id=i.sale WHERE i.product=0 AND s.status='paid' AND "+local%'s.paid_at',*span),
  'open_balance':sum(totals(c,r['id'])['balance'] for r in c.execute("SELECT id FROM pos_sales WHERE status='open'"))}
 if finance:
  out.update(cost=cost,gross_profit=net-cost,expenses=expenses,purchases=purchases,profit=net-cost-expenses)
  out['inventory']['value']=val(c,'SELECT COALESCE(SUM(stock*cost),0) FROM pos_products WHERE active=1 AND track=1 AND stock>0')
 return out

# ---- sesión ----
def pin_hash(c,pin): return hashlib.pbkdf2_hmac('sha256',str(pin).encode(),bytes.fromhex(setting(c,'pos_salt')),100000).hex()
def matches(password,stored): return hmac.compare_digest(multibar.hash_password(password,bytes.fromhex(stored.split(':')[0])),stored)
def right(c,u,password):
 """Contraseña de un empleado. Las cuentas antiguas conservan su clave hasta que se les cree una contraseña."""
 return matches(password,u['password']) if u['password'] else hmac.compare_digest(u['pin'],pin_hash(c,password))
DUMMY='00'*16+':'+'0'*64
def enter(c,d):
 """Empleado de ESTE bar con ese usuario y contraseña. Solo usuario vacío acepta las claves antiguas."""
 name=str(d.get('username') or '').strip().lower()[:80]; password=str(d.get('password') or '')[:100]
 key=(multibar.current_id(),'ingreso',name); now=time.time(); recent=[t for t in denied.get(key,[]) if now-t<900]; denied[key]=recent
 if name and len(recent)>=8: raise Stop('Demasiados intentos con este usuario. Espera quince minutos.',429)
 if name:
  found=rows(c,"SELECT * FROM pos_users WHERE username=? OR (email!='' AND lower(email)=?) ORDER BY username=? DESC,active DESC,id LIMIT 5",name,name,name)
  hit=next((x for x in found if right(c,x,password)),None); good=bool(hit) or not found and matches(password,DUMMY) and False; u=hit or (found[0] if found else None)
 else:
  u=one(c,"SELECT * FROM pos_users WHERE pin=? AND password=''",pin_hash(c,password)); good=bool(u)
 if not good:
  recent.append(now); c.rollback(); log(c,{'name':'Sistema'},'Ingreso fallido de empleado',name if u else ''); c.commit()
  raise Stop('Usuario o contraseña incorrectos.',403)
 if not u['active']: raise Stop('Tu cuenta está desactivada. Habla con el propietario del bar.',403)
 import cuentas
 if cuentas.must('empleado',multibar.current_id(),u['id']): raise Stop('Debes crear tu propia contraseña: entra con tu correo.',403)
 denied.pop(key,None); return u
def current(h,c):
 if h.auth():
  o=None if h.admin_session() else h.owner()
  if not o: return ADMIN
  if 'pos' in o['perms']: return {**ADMIN,'name':o['name']}
  return {**ADMIN,'name':o['name'],'role':'propietario','perms':['productos','inventario']}   # solo módulo Productos
 token=h.cookie('pos')
 if not token: return None
 u=one(c,'SELECT u.* FROM pos_sessions s JOIN pos_users u ON u.id=s.user WHERE s.token=? AND s.expires>? AND u.active=1',hashlib.sha256(token.encode()).hexdigest(),int(time.time()))
 return {'id':u['id'],'name':u['name'],'role':u['role'],'perms':[] if u['role']==mensajeros.ROLE else json.loads(u['perms']),'admin':False} if u else None

def get(h,c,path,args):
 user=current(h,c)
 if not user: return 401,{'error':'Ingresa con tu clave.'}
 try: return 200,read(c,user,path.rsplit('/',1)[1],{k:v[0] for k,v in args.items()})
 except Stop as e: return e.status,{'error':str(e)}

def courier(f,*args):
 try: return f(*args)
 except multibar.Stop as e: raise Stop(str(e),e.status)
def only_courier(user): return not user['admin'] and user['role']==mensajeros.ROLE
CLOSED='Tu cuenta de mensajero solo abre tus domicilios.'
def read(c,user,what,q):
 if only_courier(user):   # lista cerrada: lo que no está aquí no existe para un mensajero
  if what=='domiciliario': return courier(mensajeros.board,user)
  if what=='avisos': return courier(avisos.state,(multibar.current_id(),user['id']))
  if what=='me': return {'user':user,'perm_names':{},'roles':{},'methods':[],'name':setting(c,'pos_name'),'nit':'','cash_open':False,'low':0}
  raise Stop(CLOSED,403)
 if what in servicio.READS: return servicio.read(c,user,what,q)
 if what=='domiciliario': return courier(mensajeros.board,user)
 finance='finanzas' in user['perms']
 if what=='me': return {'user':user,'perm_names':PERMS,'roles':ROLES,'methods':methods(c),'name':setting(c,'pos_name'),'nit':setting(c,'pos_nit'),'cash_open':bool(open_cash(c)),'low':val(c,'SELECT COUNT(*) FROM pos_products WHERE '+LOW) if any(p in user['perms'] for p in ('inventario','productos')) else 0}
 if what=='categories': return {'items':categorias.listing(c),'kinds':list(categorias.KINDS),'hints':[[n,w,dict(categorias.OFFER)[n]] for n,w in categorias.HINTS]}
 if what=='products':
  items=rows(c,'SELECT * FROM pos_products ORDER BY active DESC,category,name'); kept=held(c)
  for x in items: x['held']=kept.get(x['id'],0)
  if not (finance or 'productos' in user['perms']):
   items=[{k:v for k,v in x.items() if k!='cost'} for x in items if x['active']]
  return {'items':items}
 if what=='code':
  need(user,'productos','inventario','ventas','cobrar','mesas','pedidos'); code=barcode(q.get('code')); p=by_code(c,code)
  if p and not (finance or 'productos' in user['perms']): p={k:v for k,v in dict(p).items() if k!='cost'}
  found=None if p else productos.find(code)   # si el bar no lo tiene, se busca en el catálogo central
  productos.scanned(multibar.current_id(),code,bool(p and p['active']))
  ref=productos.references(code,multibar.current_id()).get(code) if not p and 'productos' in user['perms'] else None
  return {'code':code,'product':dict(p) if p else None,**({'catalog':found} if found else {}),**({'reference':ref} if ref else {})}
 if what=='reference':
  need(user,'productos'); code=barcode(q.get('code')); return {'reference':productos.references(code,multibar.current_id()).get(code)}
 if what=='catalog':
  need(user,'productos','inventario','ventas','cobrar','mesas','pedidos'); mine={r['code']:r['id'] for r in c.execute("SELECT id,code FROM pos_products WHERE code!=''")}
  items=productos.listing(); known={p['code'] for p in items}
  return {'items':[{**p,'mine':p['code'] in mine} for p in items],'learned':[{**p,'mine':p['code'] in mine} for p in sorted(productos.learned().values(),key=lambda p:p['full'].lower()) if p['code'] not in known],'references':productos.references(but=multibar.current_id()) if 'productos' in user['perms'] else {}}
 if what=='music':   # la misma fila que ven los clientes y el administrador; solo para mirar
  return {'autodj':music.on(c,'autodj'),'auto':music.radio.info(c),'paused':setting(c,'paused')=='1','queue':[{k:x[k] for k in ('id','title','artist','thumb','mesa','kind','name','asked_by','status','position','genre')} for x in music.fila(c)]}
 if what=='accounts':
  need(user,'mesas','ventas','cobrar')
  mesas=[r['mesa'] for r in c.execute("SELECT DISTINCT mesa FROM customers WHERE mesa!='' UNION SELECT DISTINCT mesa FROM pos_sales WHERE status='open' AND mesa!=''")]
  return {'clock':time.time(),'accounts':[{**detail(c,r['id'],finance),'last':rondas.last(c,r['id'])} for r in c.execute("SELECT id FROM pos_sales WHERE status='open' ORDER BY mesa,id").fetchall()],'mesas':sorted(mesas,key=lambda m:(not m.isdigit(),int(m) if m.isdigit() else 0,m)),'places':board(c),'pending':pending(c),
   'merged':{r['id']:n for r in c.execute("SELECT id FROM pos_sales WHERE status='merged' ORDER BY id DESC LIMIT 100").fetchall() if (n:=joined(c,r['id']))!=r['id']}}
 if what=='rounds':
  need(user,'mesas','ventas','cobrar'); key=str(q.get('place') or '')[:60]; old=str(q.get('before') or '')
  return {'clock':time.time(),**rondas.history(c,key,int(old) if old.isdigit() and len(old)<12 else 0)}
 if what=='transfers':
  need(user,'mesas','ventas','cobrar'); old=str(q.get('before') or ''); return traslados.history(c,str(q.get('place') or '')[:60],int(old) if old.isdigit() and len(old)<12 else 0)
 if what=='sales':
  need(user,'cobrar','reportes','anular','ventas'); mine=only_mine(user)
  if q.get('period'): return {**sales_of(c,q['period'],mine,finance,where=q.get('place','')),'own':mine is not None}
  need(user,'cobrar','reportes','anular')
  found=rows(c,"SELECT id FROM pos_sales WHERE status IN ('paid','void') ORDER BY COALESCE(paid_at,opened) DESC LIMIT 100")
  return {'items':[detail(c,r['id'],finance) for r in found]}
 if what=='sale':
  need(user,'cobrar','mesas','reportes','anular')
  return detail(c,ident(int(q.get('id','0')) if q.get('id','0').isdigit() else 0),finance)
 if what=='orders':
  need(user,'pedidos'); live=servicio.track(c)
  data=rows(c,"SELECT o.*,u.name FROM orders o LEFT JOIN customers u ON u.phone=o.phone WHERE o.created>? OR o.status IN ('pending','accepted') ORDER BY o.id DESC LIMIT 100",int(time.time())-86400)
  for o in servicio.priced(c,data):
   o.pop('phone',None); o.pop('device',None)
   if o['delivery']: import geo; o['run']=live.get(o['id']); o['geo']=geo.of_order(c,o['id']); o['state']=servicio.state_of(o); o['sale']=(one(c,"SELECT s.id FROM pos_items i JOIN pos_sales s ON s.id=i.sale WHERE i.order_id=? AND i.qty>0 AND s.status='open'",o['id']) or {'id':0})['id']
  return {'items':data,'delivery':setting(c,'domicilios')=='1','blocked':servicio.blocked(),'off':servicio.off(),'fee':servicio.fee(c),**servicio.link()}
 if what=='inventory':
  need(user,'inventario')
  only=int(q['product']) if q.get('product','').isdigit() else 0
  kept=held(c); return {'items':[{**x,'held':kept.get(x['id'],0)} for x in rows(c,'SELECT id,name,code,category,photo,stock,minimum FROM pos_products WHERE active=1 AND track=1 ORDER BY stock-minimum,name')],
   'moves':rows(c,'SELECT p.name,s.delta,s.reason,s.ref,s.actor,s.created FROM pos_stock s JOIN pos_products p ON p.id=s.product WHERE ?=0 OR s.product=? ORDER BY s.id DESC LIMIT 200',only,only)}
 if what=='cash':
  need(user,'caja','retiros')
  box=open_cash(c)
  history=rows(c,'SELECT opened,opened_by,closed,closed_by,base,counted,expected,note FROM pos_cash WHERE closed IS NOT NULL ORDER BY id DESC LIMIT 15')
  return {'open':cash_summary(c,box) if box else None,'history':history}
 if what=='bills':
  need(user,'compras')
  bills=rows(c,'SELECT b.*,s.name AS supplier_name,(SELECT COALESCE(SUM(amount),0) FROM pos_bill_payments p WHERE p.bill=b.id) AS paid FROM pos_bills b LEFT JOIN pos_suppliers s ON s.id=b.supplier ORDER BY b.id DESC LIMIT 80')
  for b in bills: b['items']=rows(c,'SELECT name,qty,cost FROM pos_bill_items WHERE bill=?',b['id'])
  return {'bills':bills,'suppliers':rows(c,'SELECT id,name,phone,nit FROM pos_suppliers ORDER BY name'),'methods':methods(c)}
 if what=='report':
  need(user,'reportes')
  return report(c,q.get('from',''),q.get('to',''),finance)
 if what in ('users','log'):
  if user['role']!='administrador': raise Stop('Solo el administrador.',403)
  if what=='log': return {'items':rows(c,'SELECT actor,action,detail,created FROM pos_log ORDER BY id DESC LIMIT 200')}
  items=rows(c,"SELECT id,name,username,role,perms,active,last_login,password='' AS old,full_name,phone,email FROM pos_users ORDER BY active DESC,name")
  for x in items: x['perms']=json.loads(x['perms']); x['photo']=perfiles.photo(c,'empleado',x['id'])
  return {'items':items}
 raise Stop('No encontrado',404)

def post(h,c,path,d,admin_password):
 """Cada operación es una transacción. 'key' evita registrar dos veces la misma."""
 action=path.rsplit('/',1)[1]
 try:
  c.execute('BEGIN IMMEDIATE')
  if action=='login':
   u=enter(c,d)
   token=secrets.token_urlsafe(32)
   c.execute('DELETE FROM pos_sessions WHERE expires<?',(int(time.time()),))
   c.execute('INSERT INTO pos_sessions VALUES(?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),u['id'],int(time.time())+43200))
   c.execute('UPDATE pos_users SET last_login=? WHERE id=?',(int(time.time()),u['id'])); log(c,{'name':u['name']},'Inició sesión')
   return 200,{'ok':True},'pos='+token+'; Path=/; HttpOnly; SameSite=Strict; Max-Age=43200'
  if action=='logout':
   token=h.cookie('pos'); who=one(c,'SELECT u.name FROM pos_sessions s JOIN pos_users u ON u.id=s.user WHERE s.token=?',hashlib.sha256(token.encode()).hexdigest())
   if who: log(c,who,'Cerró sesión')
   c.execute('DELETE FROM pos_sessions WHERE token=?',(hashlib.sha256(token.encode()).hexdigest(),))
   return 200,{'ok':True},'pos=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0'
  user=current(h,c)
  if not user: raise Stop('Ingresa con tu clave.',401)
  key=words(d.get('key',''),60)
  if key:
   key='%d:%s:%s'%(user['id'],action,key)
   done=one(c,'SELECT response FROM pos_keys WHERE key=?',key)
   if done: return 200,json.loads(done['response'])
  result=write(c,user,action,d,admin_password)
  if key:
   c.execute('DELETE FROM pos_keys WHERE created<?',(int(time.time())-86400,))
   c.execute('INSERT INTO pos_keys VALUES(?,?,?)',(key,json.dumps(result,ensure_ascii=False),int(time.time())))
  return 200,result
 except Stop as e:
  c.rollback(); return e.status,{'error':str(e)}

def write(c,user,action,d,admin_password):
 now=int(time.time()); force=d.get('force') is True; ok={'ok':True}
 if only_courier(user):
  if action=='avisos': return courier(avisos.change,(multibar.current_id(),user['id']),d)
  if action!='domiciliario': raise Stop(CLOSED,403)
 if action in servicio.WRITES: return servicio.write(c,user,action,d)
 if action=='domiciliario':
  me=one(c,'SELECT name,full_name FROM pos_users WHERE id=?',user['id']); return courier(mensajeros.act,user,me and (me['full_name'] or me['name']) or user['name'],d)
 if action in ('category','category_move','category_remove','category_toggle','category_assign'): return categorias.write(c,user,action,d)
 if action=='product':
  need(user,'productos')
  if d.get('remove'):
   p=product(c,d.get('id'),False); c.execute('UPDATE pos_products SET active=1-active WHERE id=?',(p['id'],))
   log(c,user,'Desactivó producto' if p['active'] else 'Activó producto',p['name']); return ok
  name=words(d.get('name'),60); category=words(d.get('category'),30)
  if len(name)<2: raise Stop('Escribe el nombre del producto.')
  if not category and d.get('id'): category=product(c,d.get('id'),False)['category']   # sin categoría en el envío, conserva la que tiene
  if not category: raise Stop('Elige la categoría del producto.')
  category=categorias.ensure(c,category)
  price=number(d.get('price'),'Precio de venta',0); cost=number(d.get('cost',0),'Precio de compra',0)
  minimum=number(d.get('minimum',0),'Alerta mínima',0,100000); track=1 if d.get('track',True) else 0
  if one(c,'SELECT 1 FROM pos_products WHERE lower(name)=lower(?) AND id!=?',name,ident(d.get('id'))): raise Stop('Ya existe un producto con ese nombre.',409)
  # Un código pendiente del catálogo central solo entra al bar si alguien confirma que miró el empaque. Los que el bar ya usaba siguen igual.
  waiting=productos.find(barcode(d.get('code')))
  if waiting and (waiting['status']!='pendiente' or one(c,'SELECT 1 FROM pos_products WHERE id=? AND code=?',ident(d.get('id')),waiting['code'])): waiting=None
  if waiting and d.get('validated') is not True: raise Stop('Código pendiente de verificación. %s Revisa el empaque y confirma que corresponde a este producto.'%waiting['note'],409)
  if d.get('id'):
   p=product(c,d.get('id'),False)
   c.execute('UPDATE pos_products SET name=?,category=?,price=?,cost=?,minimum=?,track=? WHERE id=?',(name,category,price,cost,minimum,track,p['id']))
   pid=p['id']; log(c,user,'Editó producto','%s · $%d → $%d'%(name,p['price'],price))
  else:
   pid=c.execute('INSERT INTO pos_products(name,category,price,cost,minimum,track,created) VALUES(?,?,?,?,?,?,?)',(name,category,price,cost,minimum,track,now)).lastrowid
   first=number(d.get('stock',0),'Existencias',0,100000)
   stock(c,user,pid,first,'inventario inicial'); log(c,user,'Creó producto','%s · $%d'%(name,price))
  code=set_code(c,pid,barcode(d.get('code')),d.get('auto_code') is True) if 'code' in d or d.get('auto_code') is True else ''
  if isinstance(d.get('photo'),str): set_photo(c,pid,d['photo'])
  if waiting: log(c,user,'Validó código pendiente','%s · %s'%(waiting['code'],name)); productos.checked(waiting['code'],multibar.current_id(),name,user['name'])
  return {'ok':True,'id':pid,'code':code}
 if action=='receive':
  # Entrada de unidades: suma existencias y deja el movimiento. Si el producto no llevaba control, lo empieza.
  need(user,'inventario'); p=product(c,d.get('product')); qty=number(d.get('qty'),'Cantidad',1,100000)
  if not p['track']: c.execute('UPDATE pos_products SET track=1 WHERE id=?',(p['id'],))
  if d.get('cost') is not None:
   need(user,'productos','compras'); c.execute('UPDATE pos_products SET cost=? WHERE id=?',(number(d.get('cost'),'Precio de compra',0),p['id']))
  stock(c,user,p['id'],qty,'entrada de mercancía',words(d.get('ref'),40) or 'escáner'); servicio.back(c,user,p); log(c,user,'Ingresó mercancía','%s +%d'%(p['name'],qty))
  return {'ok':True,'name':p['name'],'stock':val(c,'SELECT stock FROM pos_products WHERE id=?',p['id'])}
 if action=='stock':
  need(user,'inventario')
  p=product(c,d.get('product'),False); delta=number(d.get('delta'),'Cantidad',-100000,100000); reason=words(d.get('reason'),100)
  if not delta or len(reason)<3: raise Stop('Escribe la cantidad y el motivo.')
  stock(c,user,p['id'],delta,reason,'ajuste',force); log(c,user,'Ajustó inventario','%s %+d · %s'%(p['name'],delta,reason)); return ok
 if action=='over':
  need(user,'ventas','cobrar','mesas','pedidos'); return grant_over(c,user,d,admin_password)
 if action=='order_edit':
  need(user,'pedidos'); return edit_order(c,user,d)
 if action=='sale':
  # Venta de mostrador: se registra y se cobra en un solo paso.
  need(user,'cobrar'); sid=new_account(c,user,''); add_items(c,user,sid,d.get('items'),force,over=over_items(user,d),why='venta',keep=False)   # venta de mostrador: no es de ninguna mesa
  discount(c,user,sid,d.get('discount',0)); same_total(d,totals(c,sid)['total'])
  if totals(c,sid)['total']: pay(c,user,sid,d.get('method'),totals(c,sid)['total'])
  else: close_if_paid(c,user,sid)
  return {'ok':True,'sale':sid,'low':low_after(c,sid)}
 if action=='hold':
  # Guarda la venta como cuenta pendiente: queda abierta en la base, con sus productos apartados, hasta cobrarla o cancelarla.
  need(user,'ventas','mesas','cobrar'); sid=new_account(c,user,''); title=words(d.get('title'),40) or 'Cuenta %d'%sid
  c.execute('UPDATE pos_sales SET title=? WHERE id=?',(title,sid)); add_items(c,user,sid,d.get('items'),force,over=over_items(user,d)); same_total(d,totals(c,sid)['subtotal']); discount(c,user,sid,d.get('discount',0))
  log(c,user,'Guardó cuenta pendiente','%s · cuenta %d · $%d'%(title,sid,totals(c,sid)['balance'])); return {'ok':True,'sale':sid,'place':title,'balance':totals(c,sid)['balance'],'low':low_after(c,sid)}
 if action=='checkout':
  # Cobra una cuenta guardada, mesa o barra junto con lo que falte por guardar. Todo ocurre o nada ocurre.
  need(user,'cobrar'); s=account(c,d.get('sale')) if d.get('sale') else account(c,table_account(c,user,place(c,d.get('mesa')))); sid=s['id']
  if d.get('items'): add_items(c,user,sid,d['items'],force,over=over_items(user,d),why='venta')
  if not items_of(c,sid): raise Stop('Agrega al menos un producto.')
  due=totals(c,sid)['balance']
  if d.get('expected')!=due: raise Stop('La cuenta cambió mientras vendías: ahora son $%s. Revisa y confirma otra vez.'%'{:,}'.format(due).replace(',','.'),409)
  if due: pay(c,user,sid,d.get('method'),due)
  else: close_if_paid(c,user,sid)
  return {'ok':True,'sale':sid,'place':name_of(s),'low':low_after(c,sid)}
 if action=='quick':
  # Calculadora: un solo valor, sin productos. Usa las mismas tablas, caja y reportes que las demás ventas.
  need(user,'cobrar','ventas'); amount=d.get('amount')
  if type(amount) is not int or amount<=0: raise Stop('Escribe un valor mayor que cero.')
  number(amount,'Valor',1); sid=new_account(c,user,'')
  c.execute('INSERT INTO pos_items(sale,product,name,qty,price,cost,actor,created) VALUES(?,0,?,1,?,0,?,?)',(sid,words(d.get('concept'),60) or FREE,amount,user['name'],now))
  pay(c,user,sid,d.get('method',CASH),amount)
  return {'ok':True,'sale':detail(c,sid),'day':sold(c,span_of('dia'),only_mine(user))}
 if action=='charge':
  # Calculadora: carga un valor a la cuenta de una mesa o barra; se cobra después.
  need(user,'ventas','mesas','cobrar'); amount=d.get('amount')
  if type(amount) is not int or amount<=0: raise Stop('Escribe un valor mayor que cero.')
  number(amount,'Valor',1); mesa=place(c,d.get('place')); sid=table_account(c,user,mesa); name=words(d.get('concept'),60) or FREE
  c.execute('INSERT INTO pos_items(sale,product,name,qty,price,cost,actor,created) VALUES(?,0,?,1,?,0,?,?)',(sid,name,amount,user['name'],now))
  c.execute('UPDATE pos_sales SET asked=0 WHERE id=?',(sid,)); log(c,user,'Cargó consumo','%s · %s · $%d'%(label(mesa),name,amount))
  return {'ok':True,'sale':sid,'place':label(mesa),'balance':pending_total(c,mesa)}
 if action=='fix':
  need(user,'ventas','mesas','cobrar'); item=one(c,'SELECT * FROM pos_items WHERE id=? AND qty>0',ident(d.get('item')))
  if not item: raise Stop('Consumo no encontrado.',404)
  s=account(c,item['sale'])
  if item['product']: raise Stop('El precio de un producto se cambia en PRODUCTOS. Aquí puedes eliminarlo de la cuenta.',409)
  amount=number(d.get('amount'),'Valor',1); reason=words(d.get('reason'),100)
  if len(reason)<3: raise Stop('Escribe el motivo.')
  boss=allowed(c,user,d,admin_password); name=words(d.get('concept'),60) or FREE
  c.execute('UPDATE pos_items SET price=?,name=? WHERE id=?',(amount,name,item['id'])); not_below_paid(c,s['id'])
  log(c,user,'Corrigió consumo','%s · %s $%d → %s $%d · %s · autorizó %s'%(label(s['mesa']),item['name'],item['price'],name,amount,reason,boss)); close_if_paid(c,user,s['id']); return ok
 if action=='bill_ask':
  need(user,'ventas','mesas','cobrar'); s=account(c,d.get('sale')); on=1 if d.get('on') is True else 0
  c.execute('UPDATE pos_sales SET asked=? WHERE id=?',(on,s['id'])); log(c,user,'Marcó por cobrar' if on else 'Quitó por cobrar',label(s['mesa'])); return ok
 if action=='move':
  # Traslada la cuenta completa. Si el destino tiene cuenta, solo se une cuando se confirma.
  # Todo ocurre en una sola transacción: si algo falla, o si algo no cuadra al final, la cuenta queda como estaba.
  need(user,'mesas','cobrar'); to=place(c,d.get('to')); seen=d.get('from')
  if isinstance(seen,str):   # el lugar donde la veía el empleado: otro pudo moverla antes, o ya se hizo y se perdió la respuesta
   now_=one(c,'SELECT * FROM pos_sales WHERE id=?',joined(c,d.get('sale')))
   if now_ and now_['status']=='open' and now_['mesa']!=mesa_name(seen):
    if now_['mesa']==to: return {'ok':True,'sale':now_['id'],'mesa':to,'place':label(to)}
    raise Stop('Esa cuenta ya no está ahí: ahora está en %s.'%name_of(now_),409)
  s=account(c,d.get('sale')); not_debt(s); old=s['mesa']
  if to==old: raise Stop('Elige un lugar distinto.')
  if not items_of(c,s['id']): raise Stop('Esa cuenta no tiene consumos.')
  other=[r for r in rows(c,"SELECT * FROM pos_sales WHERE mesa=? AND status='open' ORDER BY id",to)]; full=[r for r in other if items_of(c,r['id']) or totals(c,r['id'])['paid']]
  if full and d.get('merge') is not True: raise Stop('%s ya tiene una cuenta abierta.'%label(to),409)
  sid=full[0]['id'] if full else s['id']; ids=(s['id'],sid) if full else (sid,); mine=totals(c,s['id']); many=items_of(c,s['id']); before=content(c,*ids)
  if full: merge(c,user,s,full[0],False)   # la solicitud de la cuenta viaja con ella
  else:
   for r in other: c.execute('DELETE FROM pos_sales WHERE id=?',(r['id'],))   # aperturas vacías
   c.execute('UPDATE pos_sales SET mesa=? WHERE id=?',(to,sid))
  follow(c,sid,old,to); settle(c,old)
  if content(c,sid)!=before: raise Stop('El traslado no cuadró y no se hizo. La cuenta sigue en %s.'%name_of(s),409)
  log(c,user,'Trasladó cuenta','%s → %s · cuenta %d%s · %d productos · total %s · pagado %s · debe %s'%(name_of(s),label(to),s['id'],' unida a la %d'%sid if full else '',many,pesos(mine['total']),pesos(mine['paid']),pesos(mine['balance'])))
  return {'ok':True,'sale':sid,'mesa':to,'place':label(to)}
 if action=='transfer': return traslados.move(c,user,d)
 if action=='merge':
  need(user,'mesas','cobrar'); source=account(c,d.get('sale')); into=account(c,d.get('into')); not_debt(source); not_debt(into); merge(c,user,source,into); return {'ok':True,'sale':into['id']}
 if action=='add':
  need(user,'ventas','mesas')
  if d.get('sale'):
   s=account(c,joined(c,d.get('sale'))); sid=s['id']   # si mientras tanto se trasladó o se unió con otra, llega a donde está ahora
   if s['fiado']: need(user,'fiados')
  else:
   mesa=mesa_name(d.get('mesa',''))
   if not mesa: raise Stop('Escribe el número de mesa.')
   sid=table_account(c,user,mesa)
  c.execute('UPDATE pos_sales SET asked=0 WHERE id=?',(sid,)); before=totals(c,sid)['subtotal']; add_items(c,user,sid,d.get('items'),force,over=over_items(user,d)); same_total(d,totals(c,sid)['subtotal']-before)
  if d.get('discount'): discount(c,user,sid,totals(c,sid)['discount']+number(d['discount'],'Descuento',0,totals(c,sid)['subtotal']-before))   # el de una venta directa que se envía: se suma al que ya tenga la cuenta
  s=account(c,sid); log(c,user,'Agregó consumo','%s · cuenta %d'%(name_of(s),sid)); return {'ok':True,'sale':sid,'place':name_of(s),'balance':pending_total(c,s['mesa']) if s['mesa'] else totals(c,sid)['balance'],'low':low_after(c,sid)}
 if action=='open_table':
  need(user,'mesas'); mesa=mesa_name(d.get('mesa',''))
  if not mesa: raise Stop('Escribe el número de mesa.')
  sid=table_account(c,user,mesa); log(c,user,'Abrió mesa',mesa); return {'ok':True,'sale':sid}
 if action=='discount':
  need(user,'descuento'); s=account(c,d.get('sale')); discount(c,user,s['id'],d.get('value')); close_if_paid(c,user,s['id']); return ok
 if action=='pay':
  need(user,'cobrar'); s=account(c,d.get('sale'))
  return {'ok':True,'closed':pay(c,user,s['id'],d.get('method'),d.get('amount')),'sale':s['id']}
 if action=='remove':
  need(user,'ventas','mesas','cobrar','anular'); item=one(c,'SELECT * FROM pos_items WHERE id=? AND qty>0',ident(d.get('item')))
  if not item: raise Stop('Producto no encontrado.',404)
  s=account(c,item['sale']); qty=number(d.get('qty',item['qty']),'Cantidad',1,item['qty']); reason=words(d.get('reason'),100)
  if len(reason)<3: raise Stop('Escribe el motivo.')
  boss=allowed(c,user,d,admin_password)
  c.execute('UPDATE pos_items SET qty=qty-? WHERE id=?',(qty,item['id'])); stock(c,user,item['product'],qty,'retirado de la cuenta','cuenta %d'%s['id'])
  not_below_paid(c,s['id']); log(c,user,'Retiró consumo','%s · %d × %s $%d · %s · autorizó %s'%(label(s['mesa']),qty,item['name'],qty*item['price'],reason,boss)); close_if_paid(c,user,s['id']); return ok
 if action=='split':
  need(user,'mesas','cobrar'); s=account(c,d.get('sale')); picks=d.get('items'); not_debt(s)
  if not isinstance(picks,list) or not picks: raise Stop('Elige qué productos pasan a la otra cuenta.')
  to=place(c,d.get('to')) if d.get('to') else ''   # con destino, los consumos pasan a la cuenta de ese lugar
  if to==s['mesa']: raise Stop('Elige un lugar distinto.')
  new=table_account(c,user,to) if to else new_account(c,user,s['mesa'])
  if to: c.execute('UPDATE pos_sales SET asked=0 WHERE id=?',(new,))
  elif not s['mesa']: c.execute('UPDATE pos_sales SET title=? WHERE id=?',((s['title'] or 'Cuenta')[:36]+' (2)',new))
  for x in picks:
   item=one(c,'SELECT * FROM pos_items WHERE id=? AND sale=? AND qty>0',ident(x.get('item') if isinstance(x,dict) else 0),s['id'])
   if not item: raise Stop('Producto no encontrado.',404)
   qty=number(x.get('qty'),'Cantidad',1,item['qty'])
   c.execute('UPDATE pos_items SET qty=qty-? WHERE id=?',(qty,item['id']))
   c.execute('INSERT INTO pos_items(sale,product,name,qty,price,cost,order_id,actor,created) VALUES(?,?,?,?,?,?,?,?,?)',(new,item['product'],item['name'],qty,item['price'],item['cost'],item['order_id'],item['actor'],item['created']))
  if not to and not items_of(c,s['id']): raise Stop('Deja al menos un producto en la cuenta original.')
  not_below_paid(c,s['id']); log(c,user,'Trasladó consumos' if to else 'Dividió cuenta','%s (cuenta %d) → %s (cuenta %d)'%(label(s['mesa']),s['id'],label(to or s['mesa']),new)); close_if_paid(c,user,s['id']); settle(c,s['mesa']); return {'ok':True,'sale':new}
 if action=='close_table':
  need(user,'mesas'); mesa=mesa_name(d.get('mesa',''))
  if not mesa: raise Stop('Mesa no válida.')
  if busy(c,mesa): raise Stop('%s tiene saldo pendiente de $%d.'%(label(mesa),pending_total(c,mesa)),409)
  c.execute("DELETE FROM pos_sales WHERE mesa=? AND status='open' AND id NOT IN (SELECT sale FROM pos_payments)",(mesa,))
  c.execute("UPDATE customers SET mesa='' WHERE mesa=?",(mesa,))
  c.execute('INSERT OR REPLACE INTO party_tables VALUES(?,(SELECT COALESCE(MAX(id),0) FROM party_plays))',(mesa,))
  c.execute('INSERT OR REPLACE INTO tables VALUES(?,(SELECT COALESCE(MAX(id),0) FROM orders))',(mesa,))
  log(c,user,'Cerró mesa',mesa); return ok
 if action=='void':
  s=account(c,d.get('sale'),None); reason=words(d.get('reason'),100); mine=only_mine(user)
  if s['status']=='open': need(user,'anular','ventas','mesas','cobrar')
  elif mine is not None and s['seller']!=mine: raise Stop('Esa venta no es tuya.',403)
  if s['status']=='void': raise Stop('Esa venta ya está anulada.',409)
  if s['status']=='merged': raise Stop('Esa cuenta se unió con otra.',409)
  if len(reason)<3: raise Stop('Escribe el motivo de la anulación.')
  boss=authorize(c,user,d,admin_password) if s['status']=='paid' else allowed(c,user,d,admin_password)
  for x in rows(c,'SELECT * FROM pos_items WHERE sale=? AND qty>returned',s['id']): stock(c,user,x['product'],x['qty']-x['returned'],'anulación','cuenta %d'%s['id'])
  refund_all(c,user,s['id']); c.execute("UPDATE pos_sales SET status='void',void_reason=?,closed_by=COALESCE(closed_by,?),voided_by=?,voided_at=? WHERE id=?",(reason,user['name'],boss,now,s['id']))
  settle(c,s['mesa'])
  log(c,user,'Anuló venta' if s['status']=='paid' else 'Canceló cuenta','%s · %s · autorizó %s'%('Comprobante %s'%s['number'] if s['number'] else name_of(s)+' · cuenta %d'%s['id'],reason,boss)); return ok
 if action=='return':
  need(user,'anular'); item=one(c,'SELECT * FROM pos_items WHERE id=?',ident(d.get('item')))
  if not item: raise Stop('Producto no encontrado.',404)
  s=account(c,item['sale'],'paid'); qty=number(d.get('qty'),'Cantidad',1,max(1,item['qty']-item['returned'])); reason=words(d.get('reason'),100)
  if item['returned']+qty>item['qty']: raise Stop('Ya se devolvió esa cantidad.',409)
  authorize(c,user,d,admin_password)
  method=d.get('method',CASH)
  if method not in methods(c): raise Stop('Medio de pago no válido.')
  if len(reason)<3: raise Stop('Escribe el motivo de la devolución.')
  t=totals(c,s['id']); amount=round(item['price']*qty*t['total']/t['subtotal']) if t['subtotal'] else 0; box=need_cash(c)
  c.execute('UPDATE pos_items SET returned=returned+? WHERE id=?',(qty,item['id']))
  c.execute('INSERT INTO pos_returns(sale,item,qty,amount,cost,reason,actor,created) VALUES(?,?,?,?,?,?,?,?)',(s['id'],item['id'],qty,amount,qty*item['cost'],reason,user['name'],now))
  if amount: c.execute('INSERT INTO pos_payments(sale,method,amount,cash,actor,created) VALUES(?,?,?,?,?,?)',(s['id'],method,-amount,box,user['name'],now))
  stock(c,user,item['product'],qty,'devolución','cuenta %d'%s['id']); log(c,user,'Devolución','%d × %s · $%d · %s'%(qty,item['name'],amount,reason)); return {'ok':True,'amount':amount}
 if action=='order_courier': need(user,'pedidos'); return servicio.send_courier(c,user,d)
 if action=='order':
  need(user,'pedidos'); o=one(c,'SELECT * FROM orders WHERE id=?',ident(d.get('id'))); state=d.get('state')
  if not o: raise Stop('Pedido no encontrado.',404)
  if o['status'] in ('served','rejected'): raise Stop('Ese pedido ya está cerrado.',409)
  change={'preparing':('accepted','preparing'),**({'onway':('accepted','onway')} if o['delivery'] else {'ready':('accepted','ready')}),'delivered':('served',''),'cancelled':('rejected','')}.get(state)
  if not change: raise Stop('Estado no válido.')
  if state=='cancelled' and o['status']!='pending': need(user,'anular')
  c.execute('UPDATE orders SET status=?,stage=?,accepted=COALESCE(accepted,?),closed=? WHERE id=?',(change[0],change[1],None if state=='cancelled' else now,now if state in ('delivered','cancelled') else None,o['id']))
  if state=='cancelled' and o['delivery']:
   run=servicio.runs().get(o['id'])
   if run and run['step'] not in ('cancelado','entregado'): courier(mensajeros.withdraw,{'bar_id':multibar.current_id(),'name':user['name']},{'id':run['id']})
  sync_order(c,o['id'],user,force); log(c,user,'Cambió pedido','Pedido %d · %s'%(o['id'],state)); return ok
 if action=='cash_open':
  need(user,'caja')
  if open_cash(c): raise Stop('Ya hay una caja abierta.',409)
  base=number(d.get('base'),'Saldo inicial'); c.execute('INSERT INTO pos_cash(opened,opened_by,base) VALUES(?,?,?)',(now,user['name'],base)); log(c,user,'Abrió caja','Base $%d'%base); return ok
 if action=='cash_move':
  kind=d.get('kind')
  if kind not in ('ingreso','egreso','retiro'): raise Stop('Movimiento no válido.')
  need(user,'retiros' if kind=='retiro' else 'caja')
  box=open_cash(c)
  if not box: raise Stop('Primero abre la caja.',409)
  amount=number(d.get('amount'),'Valor',1); reason=words(d.get('reason'),100)
  if len(reason)<3: raise Stop('Escribe el motivo.')
  if kind!='ingreso' and amount>cash_summary(c,box)['expected']: raise Stop('No hay tanto efectivo en caja.',409)
  c.execute('INSERT INTO pos_moves(cash,kind,amount,reason,actor,created) VALUES(?,?,?,?,?,?)',(box['id'],kind,amount,reason,user['name'],now)); log(c,user,'Movimiento de caja','%s $%d · %s'%(kind,amount,reason)); return ok
 if action=='cash_close':
  need(user,'caja'); box=open_cash(c)
  if not box: raise Stop('No hay caja abierta.',409)
  counted=number(d.get('counted'),'Efectivo contado'); expected=cash_summary(c,box)['expected']
  c.execute('UPDATE pos_cash SET closed=?,closed_by=?,counted=?,expected=?,note=? WHERE id=?',(now,user['name'],counted,expected,words(d.get('note'),200),box['id']))
  log(c,user,'Cerró caja','Esperado $%d · contado $%d · diferencia $%d'%(expected,counted,counted-expected)); return {'ok':True,'expected':expected,'difference':counted-expected}
 if action=='supplier':
  need(user,'compras'); name=words(d.get('name'),60)
  if len(name)<2: raise Stop('Escribe el nombre del proveedor.')
  c.execute('INSERT INTO pos_suppliers(name,phone,nit,created) VALUES(?,?,?,?)',(name,words(d.get('phone'),20),words(d.get('nit'),20),now)); log(c,user,'Creó proveedor',name); return ok
 if action=='bill':
  need(user,'compras'); kind=d.get('kind')
  if kind=='compra':
   lines=d.get('items')
   if not isinstance(lines,list) or not 1<=len(lines)<=50: raise Stop('Agrega los productos comprados.')
   parsed=[(product(c,x.get('product'),False),number(x.get('qty'),'Cantidad',1,100000),number(x.get('cost'),'Costo unitario',0)) for x in lines if isinstance(x,dict)]
   total=sum(q*cost for _,q,cost in parsed); description='Compra de mercancía'
  elif kind=='gasto':
   parsed=[]; description=words(d.get('description'),120); total=number(d.get('total'),'Valor',1)
   if len(description)<3: raise Stop('Describe el gasto.')
  else: raise Stop('Tipo no válido.')
  supplier=ident(d.get('supplier')) or None
  bid=c.execute('INSERT INTO pos_bills(kind,supplier,invoice,description,total,actor,created) VALUES(?,?,?,?,?,?,?)',(kind,supplier,words(d.get('invoice'),40),description,total,user['name'],now)).lastrowid
  for p,q,cost in parsed:
   c.execute('INSERT INTO pos_bill_items VALUES(?,?,?,?,?)',(bid,p['id'],p['name'],q,cost))
   c.execute('UPDATE pos_products SET cost=? WHERE id=?',(cost,p['id'])); stock(c,user,p['id'],q,'compra','factura %d'%bid); servicio.back(c,user,p) if q>0 else None
  if d.get('method'): bill_pay(c,user,bid,d.get('method'),total,d.get('from_cash') is True)
  log(c,user,'Registró '+kind,'%s · $%d'%(description,total)); return {'ok':True,'id':bid}
 if action=='bill_pay':
  need(user,'compras'); bill_pay(c,user,ident(d.get('id')),d.get('method'),d.get('amount'),d.get('from_cash') is True); return ok
 if action=='bill_void':
  need(user,'anular'); need(user,'compras'); b=one(c,'SELECT * FROM pos_bills WHERE id=? AND void=0',ident(d.get('id')))
  if not b: raise Stop('Registro no encontrado.',404)
  if one(c,'SELECT 1 FROM pos_bill_payments WHERE bill=?',b['id']): raise Stop('Ya tiene pagos: no se puede anular.',409)
  for x in rows(c,'SELECT * FROM pos_bill_items WHERE bill=?',b['id']): stock(c,user,x['product'],-x['qty'],'anulación de compra','factura %d'%b['id'],force)
  c.execute('UPDATE pos_bills SET void=1 WHERE id=?',(b['id'],)); log(c,user,'Anuló '+b['kind'],'$%d'%b['total']); return ok
 if action=='announce':
  need(user,'productos'); p=product(c,d.get('id'))
  if val(c,'SELECT COUNT(*) FROM promos')>=10: raise Stop('Ya hay 10 promociones en la TV.')
  c.execute('INSERT INTO promos(text,created) VALUES(?,?)',('%s $%s'%(p['name'],'{:,}'.format(p['price']).replace(',','.')),now)); log(c,user,'Anunció en la TV',p['name']); return ok
 # Desde aquí, solo administración.
 if user['role']!='administrador': raise Stop('Solo el administrador.',403)
 if action=='user':
  u=one(c,'SELECT * FROM pos_users WHERE id=?',ident(d.get('id'))) if d.get('id') else None
  if d.get('id') and not u: raise Stop('Empleado no encontrado.',404)
  # Un empleado con rol de administrador no crea ni cambia a otros administradores (tampoco sus propios permisos).
  if not user['admin'] and ((u and u['role']=='administrador') or d.get('role')=='administrador'): raise Stop('Solo el propietario administra esa cuenta.',403)
  if d.get('toggle'):
   c.execute('UPDATE pos_users SET active=1-active WHERE id=?',(u['id'],)); c.execute('DELETE FROM pos_sessions WHERE user=?',(u['id'],))
   log(c,user,'Desactivó empleado' if u['active'] else 'Activó empleado',u['name']); return ok
  if u and d.get('reset'):
   secret=new_password(d,u['username']); c.execute('UPDATE pos_users SET password=?,pin=? WHERE id=?',(multibar.hash_password(secret),'-'+secrets.token_hex(16),u['id'])); c.execute('DELETE FROM pos_sessions WHERE user=?',(u['id'],))
   import cuentas
   if d.get('force') is True and not u['email']: raise Stop('Primero escribe su correo en EDITAR PERFIL: con él crea su contraseña.')
   cuentas.mark('empleado',multibar.current_id(),u['id'],d.get('force') is True); log(c,user,'Restableció contraseña',u['name']); return ok
  name=words(d.get('name'),40); role=d.get('role'); perms=d.get('perms'); login=str(d.get('username') or '').strip().lower()
  if len(name)<2 or role not in ROLES: raise Stop('Escribe el nombre y elige el rol.')
  if not isinstance(perms,list): perms=ROLES[role]
  perms=[p for p in PERMS if p in perms]
  import cuentas
  try:
   mail=perfiles.owners.email_of(d.get('email',u['email'] if u else ''))
   if not mail and not (u and not u['email']): cuentas.required(mail)
   if not u or mail!=u['email']: cuentas.check_free(mail,'empleado',multibar.current_id(),u['id'] if u else -1)
   login=login or (u['username'] if u else '') or cuentas.username_for('empleado',mail or name,0,c)
  except multibar.Stop as e: raise Stop(str(e),e.status)
  if not re.fullmatch(r'[a-z0-9._-]{3,30}',login): raise Stop('El usuario debe tener de 3 a 30 letras o números, sin espacios ni tildes.')
  me=u['id'] if u else 0
  if one(c,'SELECT 1 FROM pos_users WHERE username=? AND id!=?',login,me): raise Stop('Ese usuario ya existe en este bar.',409)
  # El nombre firma cada venta: no puede haber dos iguales.
  if name.lower() in ('administrador','sistema') or any(x['name'].lower()==name.lower() for x in rows(c,'SELECT name FROM pos_users WHERE id!=?',me)): raise Stop('Ya hay alguien con ese nombre. Agrega un apellido.',409)
  # Ficha personal: solo cambia lo que llega, para no borrar lo que el empleado escribió en su perfil.
  try: extra={k:f(d[k]) for k,f in (('full_name',lambda v:multibar.clean(v,60)),('phone',perfiles.phone_of),('email',perfiles.owners.email_of)) if k in d}; image=perfiles.picture(d.get('photo'))
  except multibar.Stop as e: raise Stop(str(e),e.status)
  if u:
   c.execute('UPDATE pos_users SET name=?,username=?,role=?,perms=? WHERE id=?',(name,login,role,json.dumps(perms),me))
   log(c,user,'Editó empleado','%s%s · %s · %s'%(name,' (antes %s)'%u['name'] if u['name']!=name else '',role,', '.join(perms)))
  else:
   secret=new_password(d,login)
   if admin_password and admin_password(secret): raise Stop('Elige una contraseña distinta.',409)
   c.execute('INSERT INTO pos_users(name,username,role,perms,pin,password,created) VALUES(?,?,?,?,?,?,?)',(name,login,role,json.dumps(perms),'-'+secrets.token_hex(16),multibar.hash_password(secret),now))
   me=one(c,'SELECT id FROM pos_users WHERE username=?',login)['id']
   cuentas.mark('empleado',multibar.current_id(),me,d.get('force') is True); log(c,user,'Creó empleado','%s · %s · %s'%(name,role,', '.join(perms)))
  if extra: c.execute('UPDATE pos_users SET %s WHERE id=?'%','.join(k+'=?' for k in extra),list(extra.values())+[me])
  perfiles.set_photo(c,'empleado',me,image)
  return ok
 if action=='config':
  name=words(d.get('name'),60); extra=[words(x,30) for x in d.get('methods',[]) if words(x,30)] if isinstance(d.get('methods'),list) else []
  if len(name)<3: raise Stop('Escribe el nombre del establecimiento.')
  c.execute("UPDATE settings SET value=? WHERE key='pos_name'",(name,)); c.execute("UPDATE settings SET value=? WHERE key='pos_nit'",(words(d.get('nit'),30),))
  c.execute("UPDATE settings SET value=? WHERE key='pos_methods'",(json.dumps(list(dict.fromkeys([CASH]+extra))[:10],ensure_ascii=False),))
  log(c,user,'Cambió configuración'); return ok
 raise Stop('No encontrado',404)

def new_password(d,login):
 p=str(d.get('password') or '')
 if not 8<=len(p)<=100: raise Stop('La contraseña debe tener al menos 8 caracteres.')
 if login and login in p.lower(): raise Stop('La contraseña no puede contener el usuario.')
 return p

def discount(c,user,sid,value):
 if value in (None,0) and not val(c,'SELECT discount FROM pos_sales WHERE id=?',sid): return
 need(user,'descuento'); t=totals(c,sid)
 number(value,'Descuento',0,max(0,t['subtotal']-t['paid']))
 c.execute('UPDATE pos_sales SET discount=? WHERE id=?',(value,sid)); log(c,user,'Aplicó descuento','Cuenta %d · $%d'%(sid,value))

def bill_pay(c,user,bid,method,amount,from_cash):
 b=one(c,'SELECT * FROM pos_bills WHERE id=? AND void=0',bid)
 if not b: raise Stop('Registro no encontrado.',404)
 if method not in methods(c): raise Stop('Medio de pago no válido.')
 owed=b['total']-val(c,'SELECT COALESCE(SUM(amount),0) FROM pos_bill_payments WHERE bill=?',bid)
 if owed<=0: raise Stop('Ya está pagado.',409)
 number(amount,'Valor del pago',1,owed); box=None
 if from_cash and method==CASH:
  opened=open_cash(c)
  if not opened: raise Stop('Primero abre la caja.',409)
  if amount>cash_summary(c,opened)['expected']: raise Stop('No hay tanto efectivo en caja.',409)
  box=opened['id']
 c.execute('INSERT INTO pos_bill_payments(bill,method,amount,cash,actor,created) VALUES(?,?,?,?,?,?)',(bid,method,amount,box,user['name'],int(time.time())))
 log(c,user,'Pago a proveedor o gasto','Registro %d · %s · $%d'%(bid,method,amount))
