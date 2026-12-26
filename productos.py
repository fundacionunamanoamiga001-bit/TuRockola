"""Catálogo central de productos de NEBULA: nombre, presentación, categoría, marca y código de barras para todos los bares.
Vive en plataforma.db. No guarda precios ni existencias: eso es de cada bar, en su propia base (pos_products).
Un código solo nace «verificado» si nombre y tamaño coincidieron con una fuente publicada. Los demás quedan pendientes y nunca se corrigen solos."""
import time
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
  before=c.total_changes
  c.executemany('INSERT OR IGNORE INTO catalog_products VALUES(?,?,?,?,?,?,?,?,?,?,?)',[(code,name,size,cat,brand,'verificado' if source else 'pendiente',source,note,CHECKED if source else '','Fuente publicada' if source else '',now) for code,name,size,cat,brand,source,note in SEED])
  if c.total_changes>before: multibar.audit(c,0,'Cargó productos al catálogo central','%d productos'%(c.total_changes-before))
def full(p): return (p['name']+' '+p['presentation']).strip()
def shape(r): p=dict(r); p.pop('created',None); return {**p,'full':full(p),'status_name':STATES[p['status']]}
def find(code):
 if not code: return None
 with multibar.platform() as c: r=c.execute('SELECT * FROM catalog_products WHERE code=?',(code,)).fetchone()
 return shape(r) if r else None
def listing():
 with multibar.platform() as c: return [shape(r) for r in c.execute('SELECT * FROM catalog_products ORDER BY category,name,presentation')]
def checked(code,bar_id,name,actor):
 """Un bar confirmó un código pendiente mirando el empaque. Vale para ese bar; el catálogo central no cambia."""
 with multibar.platform() as c: c.execute('INSERT OR REPLACE INTO catalog_checks VALUES(?,?,?,?,?)',(code,bar_id,name[:60],actor[:60],int(time.time())))
def panel():
 items=listing()
 with multibar.platform() as c: checks=[dict(r) for r in c.execute('SELECT k.*,b.name AS bar FROM catalog_checks k JOIN bars b ON b.id=k.bar_id ORDER BY k.created DESC')]
 for p in items: p['checks']=[{k:x[k] for k in ('bar','name','actor','created')} for x in checks if x['code']==p['code']]
 done=sum(p['status']=='verificado' for p in items)
 return {'items':items,'total':len(items),'verified':done,'pending':len(items)-done}
def save(d):
 """Solo el superadministrador: corrige la ficha o cambia el estado. El código nunca se edita."""
 code=str(d.get('code') or ''); name=clean(d.get('name')); size=clean(d.get('presentation'),30); cat=clean(d.get('category'),30); brand=clean(d.get('brand'),40); status=d.get('status'); source=clean(d.get('source'),120)
 if len(name)<2 or not size or not cat: raise Stop('Escribe nombre, presentación y categoría.')
 if status not in STATES: raise Stop('Estado no válido.')
 if status=='verificado' and len(source)<3: raise Stop('Escribe con qué comprobaste el código: el empaque, el proveedor o una página.')
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); old=c.execute('SELECT * FROM catalog_products WHERE code=?',(code,)).fetchone()
  if not old: raise Stop('Ese código no está en el catálogo.',404)
  if c.execute('SELECT 1 FROM catalog_products WHERE lower(name)=lower(?) AND lower(presentation)=lower(?) AND code!=?',(name,size,code)).fetchone(): raise Stop('Ya hay otro producto con ese nombre y presentación.',409)
  new=status!=old['status'] or source!=old['source']; ok=status=='verificado'
  c.execute('UPDATE catalog_products SET name=?,presentation=?,category=?,brand=?,status=?,source=?,note=?,checked_at=?,checked_by=? WHERE code=?',(name,size,cat,brand,status,source if ok else '','' if ok else clean(d.get('note'),200) or old['note'],(time.strftime('%Y-%m-%d',time.gmtime(time.time()-18000)) if new else old['checked_at']) if ok else '',('Superadministrador' if new else old['checked_by']) if ok else '',code))
  multibar.audit(c,0,'Verificó un código del catálogo' if ok and old['status']!='verificado' else 'Editó el catálogo central','%s · %s %s · %s'%(code,name,size,STATES[status]))
 return {'ok':True}
