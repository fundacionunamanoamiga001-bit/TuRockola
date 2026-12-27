"""Catálogo central de productos de NEBULA: nombre, presentación, categoría, marca y código de barras para todos los bares.
Vive en plataforma.db. El precio de venta y las existencias son de cada bar, en su propia base (pos_products).
Además aprende: cada código que un bar escanea o registra queda en catalog_sources, y el precio que ese bar usa, en catalog_prices.
A los demás bares solo les llegan la ficha y una referencia de precio sin decir de quién es. Nunca ventas, existencias, costos ni clientes.
Un código solo nace «verificado» si nombre y tamaño coincidieron con una fuente publicada. Los demás quedan pendientes y nunca se corrigen solos."""
import queue, re, sqlite3, threading, time
import multibar
from multibar import Stop, clean
STATES={'verificado':'Verificado','pendiente':'Pendiente de verificación'}
CHECKED='2026-12-26'
A,B,C='Gaseosas, aguas y bebidas','Cervezas','Aguardientes y licores'
OFF='Open Food Facts'
def six(where): return 'En %s este código aparece como SIX PACK (6 unidades), no como una sola. Revisa si está impreso en el empaque de seis o en la unidad.'%where
# código, nombre, presentación, categoría, marca, fuente («» = pendiente), motivo de lo pendiente
SEED=(
 ('7702535001752','Coca-Cola','600 ml',A,'Coca-Cola',OFF+', Éxito y Olímpica',''),
 ('7702535006764','Coca-Cola Zero','600 ml',A,'Coca-Cola',OFF,''),
 ('7702535011089','Coca-Cola','400 ml',A,'Coca-Cola',OFF,''),
 ('7702535012079','Quatro','400 ml',A,'Quatro',OFF,''),
 ('7702609005372','Agua Manantial','600 ml',A,'Manantial',OFF,''),
 ('7702609005488','Manantial con gas','600 ml',A,'Manantial','Colsubsidio, Megatiendas y OXXO',''),
 ('7702535013212','Brisa manzana','600 ml',A,'Brisa',OFF,''),
 ('7702535030660','Brisa con gas maracuyá','600 ml',A,'Brisa','OXXO y Megatiendas',''),
 ('7702535012857','Brisa con gas lima-limón','600 ml',A,'Brisa',OFF+' y Autoservicio Los Portales',''),
 ('7702535022054','Del Valle frutas cítricas','400 ml',A,'Del Valle','OXXO y El Súper',''),
 ('7702090022711','Agua Cristal','600 ml',A,'Cristal','OXXO y Megatiendas',''),
 ('7702090042054','Agua Cristal','1 litro',A,'Cristal',OFF+' y Mercasur',''),
 ('7702090023008','Agua Cristal con gas','600 ml',A,'Cristal',OFF,''),
 ('7702354929503','Vive100','240 ml',A,'Vive100','Mercasur y Droguerías Santa María',''),
 ('7702354934361','Vive100','380 ml',A,'Vive100','Mercasur y Droguerías Santa María',''),
 ('7702192422051','Gatorade','500 ml',A,'Gatorade',OFF+' (sabor frutas tropicales)',''),
 ('7702535009994','Powerade','500 ml',A,'Powerade',OFF+' (sabor Mountain Blast)',''),
 ('7702192705895','Pepsi','1 litro',A,'Pepsi','','No se encontró este código en ninguna fuente consultada.'),
 ('7702004007841','Poker lata','330 ml',B,'Poker','','Las fuentes no coinciden: unas lo dan para la lata sola y otras para el SIX PACK (6 unidades). Revisa el empaque.'),
 ('7702004007377','Poker botella','330 ml',B,'Poker','','En las fuentes consultadas aparece como SIX PACK de Poker en lata, no como una botella. Revisa el empaque.'),
 ('7702004111548','Corona Extra','330 ml',B,'Corona','',six('Supermaxi y otras tiendas')),
 ('7702004110701','Coronita','210 ml',B,'Corona','Farmanorte',''),
 ('7702004035103','Kaufmann','310 ml',B,'Kaufmann','',six('OXXO y Mercacentro')),
 ('7702004110619','Budweiser','269 ml',B,'Budweiser','',six('Jumbo y Mercacentro')),
 ('7702004001924','Águila','330 ml',B,'Águila','',six('Olímpica')),
 ('7702168594300','Aguardiente Amarillo','375 ml',C,'Amarillo de Manzanares','OXXO y El Súper',''),
 ('7702168278477','Aguardiente Amarillo','750 ml',C,'Amarillo de Manzanares','Walmart, Supermaxi y Mercacentro',''),
 ('7702049000449','Antioqueño tradicional','375 ml',C,'Antioqueño','El Súper y Booz',''),
 ('7702049000432','Antioqueño tradicional','750 ml',C,'Antioqueño','El Súper',''),
 ('7702049000548','Antioqueño sin azúcar','375 ml',C,'Antioqueño','Megatiendas y Akí',''),
 ('7702049000531','Antioqueño sin azúcar','750 ml',C,'Antioqueño','OXXO, Megatiendas y Mercacentro',''),
 ('7702049001637','Antioqueño verde','375 ml',C,'Antioqueño','OXXO y Akí',''),
 ('7702049001644','Antioqueño verde','750 ml',C,'Antioqueño','OXXO y Licores Medellín',''),
 ('7702049000746','Antioqueño Real','750 ml',C,'Antioqueño','Mercasur',''),
 ('7702168117004','Cristal tradicional','750 ml',C,'Aguardiente Cristal','El Súper',''),
 ('7702404006031','Néctar azul','375 ml',C,'Néctar','Shots Zone',''),
 ('7702404006048','Néctar azul','750 ml',C,'Néctar','Mercacentro',''),
 ('7702404005034','Néctar Club','375 ml',C,'Néctar',OFF+' y Shots Zone',''),
 ('7702404005041','Néctar Club','750 ml',C,'Néctar','Shots Zone',''),
)
def setup():
 """Carga lo que falte. Repetirlo no duplica nada ni pisa lo que el superadministrador haya cambiado."""
 now=int(time.time())
 with multibar.platform() as c:
  c.execute("CREATE TABLE IF NOT EXISTS catalog_products(code TEXT PRIMARY KEY,name TEXT NOT NULL,presentation TEXT NOT NULL,category TEXT NOT NULL,brand TEXT NOT NULL,status TEXT NOT NULL CHECK(status IN ('verificado','pendiente')),source TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',checked_at TEXT NOT NULL DEFAULT '',checked_by TEXT NOT NULL DEFAULT '',created INTEGER NOT NULL)")
  c.execute('CREATE TABLE IF NOT EXISTS catalog_checks(code TEXT NOT NULL,bar_id INTEGER NOT NULL,name TEXT NOT NULL,actor TEXT NOT NULL,created INTEGER NOT NULL,PRIMARY KEY(code,bar_id))')
  c.execute("CREATE TABLE IF NOT EXISTS catalog_sources(code TEXT NOT NULL,bar_id INTEGER NOT NULL,name TEXT NOT NULL DEFAULT '',category TEXT NOT NULL DEFAULT '',scans INTEGER NOT NULL DEFAULT 0,first INTEGER NOT NULL,last INTEGER NOT NULL,hidden INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(code,bar_id))")
  c.execute('CREATE TABLE IF NOT EXISTS catalog_prices(id INTEGER PRIMARY KEY AUTOINCREMENT,code TEXT NOT NULL,bar_id INTEGER NOT NULL,price INTEGER NOT NULL CHECK(price>0),created INTEGER NOT NULL,seen INTEGER NOT NULL)')
  c.execute('CREATE INDEX IF NOT EXISTS catalog_prices_code ON catalog_prices(code,bar_id,id)')
  before=c.total_changes
  c.executemany('INSERT OR IGNORE INTO catalog_products VALUES(?,?,?,?,?,?,?,?,?,?,?)',[(code,name,size,cat,brand,'verificado' if source else 'pendiente',source,note,CHECKED if source else '','Fuente publicada' if source else '',now) for code,name,size,cat,brand,source,note in SEED])
  if c.total_changes>before: multibar.audit(c,0,'Cargó productos al catálogo central','%d productos'%(c.total_changes-before))
def full(p): return (p['name']+' '+p['presentation']).strip()
def shape(r): p=dict(r); p.pop('created',None); return {**p,'full':full(p),'status_name':STATES[p['status']]}
def find(code):
 if not code: return None
 with multibar.platform() as c: r=c.execute('SELECT * FROM catalog_products WHERE code=?',(code,)).fetchone()
 return shape(r) if r else learned(code).get(code)
def listing():
 with multibar.platform() as c: return [shape(r) for r in c.execute('SELECT * FROM catalog_products ORDER BY category,name,presentation')]
def checked(code,bar_id,name,actor):
 """Un bar confirmó un código pendiente mirando el empaque. Vale para ese bar; el catálogo central no cambia."""
 with multibar.platform() as c: c.execute('INSERT OR REPLACE INTO catalog_checks VALUES(?,?,?,?,?)',(code,bar_id,name[:60],actor[:60],int(time.time())))
def panel():
 items=listing(); known={p['code'] for p in items}; news=[p for c,p in sorted(learned().items(),key=lambda x:x[1]['name'].lower()) if c not in known]
 with multibar.platform() as c:
  checks=[dict(r) for r in c.execute('SELECT k.*,b.name AS bar FROM catalog_checks k JOIN bars b ON b.id=k.bar_id ORDER BY k.created DESC')]
  found=[dict(r) for r in c.execute('SELECT s.*,b.name AS bar,(SELECT price FROM catalog_prices WHERE code=s.code AND bar_id=s.bar_id ORDER BY id DESC LIMIT 1) AS price,(SELECT seen FROM catalog_prices WHERE code=s.code AND bar_id=s.bar_id ORDER BY id DESC LIMIT 1) AS seen FROM catalog_sources s JOIN bars b ON b.id=s.bar_id ORDER BY s.last DESC')]
 for p in items: p['checks']=[{k:x[k] for k in ('bar','name','actor','created')} for x in checks if x['code']==p['code']]
 done=sum(p['status']=='verificado' for p in items); named=known|{p['code'] for p in news}; by={}
 for x in found: by.setdefault(x['code'],[]).append({k:x[k] for k in ('bar','bar_id','name','price','seen','scans','last','hidden')})
 blank=[{'code':code,'scans':sum(x['scans'] for x in L),'last':max(x['last'] for x in L),'bars':len(L)} for code,L in by.items() if code not in named]
 return {'items':items,'total':len(items),'verified':done,'pending':len(items)-done,'learned':[{**p,'checks':[]} for p in news],'unknown':sorted(blank,key=lambda x:-x['last'])[:300],'sources':by,'references':references()}

# ---------- catálogo que aprende de los bares ----------
FRESH=90*86400; RECENT=30*86400; ENOUGH=3   # una referencia vale 90 días; el promedio pide al menos 3 bares y prefiere los últimos 30 días
def shared(code):
 """Solo códigos de fábrica con dígito de control correcto. Los internos de cada bar (2…, 02…, 04…) y los cupones no se comparten."""
 code=str(code or '')
 if not re.fullmatch(r'\d{8}|\d{13,14}',code) or not int(code): return False
 if sum(int(n)*(3 if i%2 else 1) for i,n in enumerate(reversed(code)))%10: return False
 return not code.startswith(('0','2') if len(code)==8 else ('2','02','04','05','98','99') if len(code)==13 else ('9',))
SIZE=re.compile(r'^(.*\S)\s+((?:\d+\s*[x×]\s*)?\d+(?:[.,]\d+)?\s*(?:ml|cc|cl|l|lt|lts|litros?|g|gr|grs|kg|oz|und|unds|unidades))\.?$',re.I)
def learned(code=None):
 """Fichas que salieron de los propios bares: gana el nombre que más bares usan y, si empatan, el primero que llegó."""
 with multibar.platform() as c: rows=c.execute("SELECT code,name,category,first FROM catalog_sources WHERE name!='' AND hidden=0"+(' AND code=?' if code else '')+' ORDER BY first,bar_id',(code,) if code else ()).fetchall()
 group={}
 for x in rows: group.setdefault(x['code'],[]).append(x)
 brands=sorted({p[4] for p in SEED},key=len,reverse=True); out={}
 for key,L in group.items():
  votes={}
  for x in L: votes[x['name'].casefold()]=votes.get(x['name'].casefold(),0)+1
  best=max(L,key=lambda x:votes[x['name'].casefold()]); m=SIZE.match(best['name']); low=' %s '%best['name'].casefold()
  p={'code':key,'name':m[1] if m else best['name'],'presentation':m[2] if m else '','category':best['category'],'brand':next((b for b in brands if ' %s '%b.casefold() in low),''),'status':'aprendido','status_name':'Registrado por bares','source':'','note':'','checked_at':'','checked_by':'','bars':len(L)}
  out[key]={**p,'full':full(p)}
 return out
def references(code=None,but=0):
 """Precio de referencia por código. Solo precios que un bar puso de verdad, uno por bar y recientes; al consultar un bar no se cuenta el suyo."""
 now=int(time.time()); group={}
 with multibar.platform() as c:
  for x in c.execute("""SELECT p.code,p.price,p.seen FROM catalog_prices p JOIN catalog_sources s ON s.code=p.code AND s.bar_id=p.bar_id AND s.hidden=0 JOIN bars b ON b.id=p.bar_id AND b.status NOT IN ('archived','deleted')
   WHERE p.id=(SELECT MAX(id) FROM catalog_prices WHERE code=p.code AND bar_id=p.bar_id) AND p.seen>=? AND p.bar_id!=?"""+(' AND p.code=?' if code else '')+' ORDER BY p.seen DESC,p.id DESC',(now-FRESH,but)+((code,) if code else ())): group.setdefault(x['code'],[]).append((x['price'],x['seen']))
 out={}
 for key,L in group.items():
  if len(L)>=ENOUGH:   # un precio absurdo (un cero de más o de menos) no cuenta
   mid=sorted(v for v,_ in L)[len(L)//2]; sane=[x for x in L if mid/3<=x[0]<=mid*3]; L=sane or L
  ref={'last':L[0][0],'at':L[0][1],'bars':len(L)}
  if len(L)>=ENOUGH:
   near=[x for x in L if x[1]>=now-RECENT]; days=30 if len(near)>=ENOUGH else 90; use=[v for v,_ in (near if days==30 else L)]; mean=sum(use)/len(use)   # el promedio se muestra en múltiplos de $50, como se cobra
   ref.update(average=round(mean/50)*50 if mean>=1000 else round(mean),low=min(use),high=max(use),many=len(use),days=days)
  out[key]=ref
 return out
def note_scan(c,bar_id,code,now):
 c.execute('INSERT INTO catalog_sources(code,bar_id,scans,first,last) VALUES(?,?,1,?,?) ON CONFLICT(code,bar_id) DO UPDATE SET scans=scans+1,last=excluded.last',(code,bar_id,now,now))
def sync_bar(bar_id):
 """Pone al día lo que este bar aporta: sus productos con código de fábrica y el precio que usa hoy. Repetirlo no duplica nada."""
 now=int(time.time()); db=sqlite3.connect('file:%s?mode=ro'%multibar.path(bar_id).replace('?','%3f'),uri=True,timeout=15); db.row_factory=sqlite3.Row
 try: mine={p['code']:p for p in db.execute("SELECT code,name,category,price,active,created FROM pos_products WHERE code!='' ORDER BY active") if shared(p['code'])}
 finally: db.close()
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); had={x['code']:x for x in c.execute('SELECT * FROM catalog_sources WHERE bar_id=?',(bar_id,))}
  price={x['code']:x['price'] for x in c.execute('SELECT code,price FROM catalog_prices WHERE bar_id=? ORDER BY id',(bar_id,))}
  for code,p in mine.items():
   old=had.get(code); start=min(now,p['created'] or now)
   if not old: c.execute('INSERT INTO catalog_sources(code,bar_id,name,category,first,last) VALUES(?,?,?,?,?,?)',(code,bar_id,p['name'],p['category'],start,start))
   elif (old['name'],old['category'])!=(p['name'],p['category']): c.execute('UPDATE catalog_sources SET name=?,category=?,last=? WHERE code=? AND bar_id=?',(p['name'],p['category'],now,code,bar_id))
   if p['active'] and p['price']>0 and price.get(code)!=p['price']: c.execute('INSERT INTO catalog_prices(code,bar_id,price,created,seen) VALUES(?,?,?,?,?)',(code,bar_id,p['price'],*([now]*2 if code in price or old and old['name'] else [start]*2)))
  for code,x in had.items():   # el bar corrigió el código: lo que había aportado con el equivocado se retira
   if x['name'] and code not in mine: c.execute("UPDATE catalog_sources SET name='',category='' WHERE code=? AND bar_id=?",(code,bar_id)); c.execute('DELETE FROM catalog_prices WHERE code=? AND bar_id=?',(code,bar_id))
def seen_again(c,bar_id,code,now):
 """El bar volvió a escanear el producto con el mismo precio: la referencia sigue vigente. Como mucho una vez cada 12 horas."""
 c.execute('UPDATE catalog_prices SET seen=? WHERE id=(SELECT MAX(id) FROM catalog_prices WHERE code=? AND bar_id=?) AND seen<?',(now,code,bar_id,now-43200))
# Aprender va en segundo plano: si algo falla o tarda, el escáner y las ventas siguen igual.
_tasks=queue.Queue(5000)
def _put(task):
 try: _tasks.put_nowait(task)
 except queue.Full: pass
def scanned(bar_id,code,own):
 if shared(code): _put((bar_id,code,own))
def changed(bar_id): _put((bar_id,'',False))
def _work():
 while True:
  bar_id,code,own=_tasks.get()
  try:
   if not code: sync_bar(bar_id)
   else:
    now=int(time.time())
    with multibar.platform() as c:
     note_scan(c,bar_id,code,now)
     if own: seen_again(c,bar_id,code,now)
  except Exception as e: print('Catálogo inteligente: no se guardó un registro (%s)'%type(e).__name__,flush=True)
def start():
 """Al arrancar se recoge lo que los bares ya tenían registrado."""
 for b in multibar.all_bars(): changed(b['id'])
 threading.Thread(target=_work,daemon=True).start()
def source(d):
 """El superadministrador retira o repone el aporte de un bar que tiene mal el nombre o el precio."""
 code=str(d.get('code') or ''); bar=d.get('bar') if type(d.get('bar')) is int else 0; hide=d.get('hide') is True
 with multibar.platform() as c:
  if not c.execute('UPDATE catalog_sources SET hidden=? WHERE code=? AND bar_id=?',(1 if hide else 0,code,bar)).rowcount: raise Stop('Ese registro no existe.',404)
  multibar.audit(c,bar,'Retiró un aporte al catálogo' if hide else 'Repuso un aporte al catálogo',code)
 return {'ok':True}
def save(d):
 """Solo el superadministrador: corrige la ficha o cambia el estado. El código nunca se edita."""
 code=str(d.get('code') or ''); name=clean(d.get('name')); size=clean(d.get('presentation'),30); cat=clean(d.get('category'),30); brand=clean(d.get('brand'),40); status=d.get('status'); source=clean(d.get('source'),120)
 if len(name)<2 or not size or not cat: raise Stop('Escribe nombre, presentación y categoría.')
 if status not in STATES: raise Stop('Estado no válido.')
 if status=='verificado' and len(source)<3: raise Stop('Escribe con qué comprobaste el código: el empaque, el proveedor o una página.')
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); old=c.execute('SELECT * FROM catalog_products WHERE code=?',(code,)).fetchone()
  if not old:   # ficha que registraron los bares: al guardarla pasa al catálogo revisado
   if not c.execute("SELECT 1 FROM catalog_sources WHERE code=? AND name!=''",(code,)).fetchone(): raise Stop('Ese código no está en el catálogo.',404)
   c.execute("INSERT INTO catalog_products VALUES(?,?,?,?,?,'pendiente','','Lo registraron bares de NEBULA.','','',?)",(code,name,size,cat,brand,int(time.time()))); old=c.execute('SELECT * FROM catalog_products WHERE code=?',(code,)).fetchone()
  if c.execute('SELECT 1 FROM catalog_products WHERE lower(name)=lower(?) AND lower(presentation)=lower(?) AND code!=?',(name,size,code)).fetchone(): raise Stop('Ya hay otro producto con ese nombre y presentación.',409)
  new=status!=old['status'] or source!=old['source']; ok=status=='verificado'
  c.execute('UPDATE catalog_products SET name=?,presentation=?,category=?,brand=?,status=?,source=?,note=?,checked_at=?,checked_by=? WHERE code=?',(name,size,cat,brand,status,source if ok else '','' if ok else clean(d.get('note'),200) or old['note'],(time.strftime('%Y-%m-%d',time.gmtime(time.time()-18000)) if new else old['checked_at']) if ok else '',('Superadministrador' if new else old['checked_by']) if ok else '',code))
  multibar.audit(c,0,'Verificó un código del catálogo' if ok and old['status']!='verificado' else 'Editó el catálogo central','%s · %s %s · %s'%(code,name,size,STATES[status]))
 return {'ok':True}
