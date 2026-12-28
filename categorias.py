"""Categorías del punto de venta: cada bar pone las suyas, con ícono, foto y orden. Los productos siguen guardando el nombre de su categoría."""
import json, re, time, unicodedata
KINDS=('cerveza','coctel','licor','whisky','ron','aguardiente','tequila','ginebra','vino','refresco','agua','energizante','comida','snack','promo','cafe','cigarrillo','otro')
BASE=(('Cervezas','cerveza'),('Cócteles','coctel'),('Licores','licor'),('Refrescos','refresco'),('Comidas','comida'),('Promociones','promo'))
WORDS=(('promo',r'promo|combo|oferta|2x1'),('coctel',r'coctel|cocktail|trago|michelad|mojito'),('vino',r'vino|champ|espum'),('cerveza',r'cervez|beer|pola'),
 ('whisky',r'^whisk'),('ron',r'^ron(es)?$'),('aguardiente',r'^aguardientes?$'),('tequila',r'^tequila'),('ginebra',r'^ginebra'),('agua',r'^aguas?$'),('energizante',r'^energiz'),('snack',r'^snack'),
 ('licor',r'licor|aguardiente|ron\b|whisk|tequila|vodka|ginebra|brandy|botella'),('cafe',r'cafe|te\b|caliente|aromatica'),
 ('refresco',r'refresc|gaseosa|agua|jugo|bebida|soda|energiz|malta'),('comida',r'comid|picad|snack|paquete|mecato|empanad|hambur|pizza|perro|almuerz|dulce'),('cigarrillo',r'cigar|tabaco|vape'))
# Las que se ofrecen a todos los bares. Cada bar las cambia, las desactiva o las elimina a su gusto; vacías no salen en Ventas.
OFFER=(('Cervezas','cerveza'),('Cócteles','coctel'),('Licores','licor'),('Whisky','whisky'),('Ron','ron'),('Aguardiente','aguardiente'),('Tequila','tequila'),('Ginebra','ginebra'),('Vinos','vino'),('Refrescos','refresco'),('Aguas','agua'),('Energizantes','energizante'),('Comidas','comida'),('Snacks','snack'),('Otros','otro'))
# Para proponer la categoría según el nombre del producto. Solo es una propuesta: decide quien registra. El orden importa.
HINTS=(('Snacks',r'\bpapas\b|de todito|doritos|cheetos|chocoramo|mani\b|chicle|galleta|snack|mecato|paquete|platanit|trident|bombon|chocolat|halls'),('Cócteles',r'coctel|cocktail|mojito|margarita|michelad|pina colada|daiquiri|cuba libre|gin tonic'),('Aguardiente',r'aguardiente|guaro|antioqueno|\bnectar (azul|club|verde|rojo)|blanco del valle'),
 ('Whisky',r'whisk|buchanan|old parr|johnn(y|ie) walker|chivas|something special|jack daniel|grants\b|sello (rojo|negro)'),('Ron',r'\bron\b|medellin anejo|viejo de caldas|bacardi|havana club|santa fe'),('Tequila',r'tequila|jose cuervo|don julio|mezcal|jimador|patron\b'),('Ginebra',r'ginebra|\bgin\b|tanqueray|bombay|hendrick|beefeater'),
 ('Vinos',r'\bvino|champan|espumoso|gato negro|casillero|sangria|merlot|cabernet'),('Licores',r'vodka|smirnoff|absolut|brandy|baileys|jager|crema de|licor'),
 ('Cervezas',r'cervez|\baguila\b|poker|club colombia|corona|coronita|costena|budweiser|heineken|stella artois|kaufmann|andina|redd.?s|3 cordilleras|tres cordilleras|\bbbc\b|michelob|pilsen'),
 ('Energizantes',r'energiz|vive ?100|red ?bull|monster|speed ?max|gatorade|powerade|sporade|electrolit'),('Refrescos',r'coca.?cola|gaseosa|pepsi|quatro|sprite|colombiana|postobon|manzana|uva\b|ginger|soda|bretana|schweppes|jugo|\bhit\b|del valle|\bte\b|mr tea|fuze|limonada|malta'),
 ('Aguas',r'\bagua\b|brisa|manantial|cristal\b'),('Comidas',r'hambur|perro caliente|pizza|empanad|picada|alitas|salchipapa|arepa|sandwich|almuerzo|costilla|nachos'))
def plain(v): return ''.join(ch for ch in unicodedata.normalize('NFD',str(v).lower()) if unicodedata.category(ch)!='Mn')
def kind_of(name): return next((k for k,w in WORDS if re.search(w,plain(name))),'otro')
def setup(c):
 import pos
 c.executescript('''CREATE TABLE IF NOT EXISTS pos_categories(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,plain TEXT NOT NULL UNIQUE,kind TEXT NOT NULL,position INTEGER NOT NULL DEFAULT 0,hidden INTEGER NOT NULL DEFAULT 0,photo INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS pos_category_photos(category INTEGER PRIMARY KEY,data BLOB NOT NULL);''')
 if not pos.one(c,"SELECT 1 FROM settings WHERE key='pos_categories_ready'"):
  # Primera vez: las que ya usan los productos y, de las básicas, solo las que no tengan una equivalente.
  used=[r['category'] for r in pos.rows(c,'SELECT category FROM pos_products GROUP BY category ORDER BY COUNT(*) DESC')]; kinds={kind_of(n) for n in used}
  order=[k for _,k in BASE]; names=[(n,k) for n,k in BASE if k not in kinds]+[(n,kind_of(n)) for n in used]
  for n,k in sorted(names,key=lambda x:order.index(x[1]) if x[1] in order else 99): ensure(c,n,k)
  c.execute("INSERT INTO settings VALUES('pos_categories_ready','1')")
 if not pos.one(c,"SELECT 1 FROM settings WHERE key='pos_nequi_ready'"):
  # Nequi se ofrece una vez como medio de pago; si el bar lo quita, no vuelve a aparecer.
  ways=json.loads(pos.setting(c,'pos_methods'))
  if len(ways)<10 and not any('nequi' in plain(w) for w in ways):
   c.execute("UPDATE settings SET value=? WHERE key='pos_methods'",(json.dumps(sorted(ways+['Nequi'],key=lambda w:{pos.CASH:0,'Tarjeta':1,'Nequi':2}.get(w,3)),ensure_ascii=False),))
  c.execute("INSERT INTO settings VALUES('pos_nequi_ready','1')")
 offer(c)
def offer(c):
 """Agrega una sola vez las categorías que le falten a este bar. No toca productos, ni las que el bar ya tiene, ni las que eliminó."""
 import pos
 if pos.one(c,"SELECT 1 FROM settings WHERE key='pos_categories_offer'"): return
 stem=lambda v:re.sub(r'(es|s)$','',plain(v)); have={stem(r['name']) for r in pos.rows(c,'SELECT name FROM pos_categories')}
 gone={stem(r['detail'].split(' · ')[0]) for r in pos.rows(c,"SELECT detail FROM pos_log WHERE action='Eliminó categoría'")}
 for n,k in OFFER:
  if stem(n) not in have|gone: ensure(c,n,k)
 c.execute("INSERT INTO settings VALUES('pos_categories_offer','1')")
def ensure(c,name,kind=None):
 """Devuelve el nombre registrado de la categoría y la crea si no existe: «cervezas» y «Cervezas» son la misma."""
 import pos
 r=pos.one(c,'SELECT name FROM pos_categories WHERE plain=?',plain(name))
 if r: return r['name']
 c.execute('INSERT INTO pos_categories(name,plain,kind,position) VALUES(?,?,?,(SELECT COALESCE(MAX(position),0)+1 FROM pos_categories))',(name,plain(name),kind or kind_of(name))); return name
def listing(c):
 import pos
 items=pos.rows(c,'SELECT id,name,kind,position,hidden,photo FROM pos_categories ORDER BY position,id'); found={}
 for p in pos.rows(c,'SELECT id,category,photo FROM pos_products WHERE active=1 ORDER BY photo=0,id'): found.setdefault(plain(p['category']),[]).append(p)
 for x in items:
  mine=found.get(plain(x['name']),[]); x['count']=len(mine); x['cover']={'id':mine[0]['id'],'photo':mine[0]['photo']} if mine and mine[0]['photo'] else None
 return items
def picture(c,ref):
 import pos
 r=pos.one(c,'SELECT data FROM pos_category_photos WHERE category=?',ref); return bytes(r['data']) if r else None
def assign(c,user,d):
 """Pasa productos a otra categoría. Solo cambia la categoría: precio, existencias, código, ventas y movimientos quedan iguales."""
 import pos
 items=d.get('items')
 if not isinstance(items,list) or not 1<=len(items)<=500 or any(not isinstance(x,dict) for x in items): raise pos.Stop('Elige los productos.')
 places={r['id']:r['name'] for r in pos.rows(c,'SELECT id,name FROM pos_categories')}; have={p['id']:p for p in pos.rows(c,'SELECT id,name,category FROM pos_products')}; moved={}
 for x in items:
  p,to=have.get(pos.ident(x.get('product'))),places.get(pos.ident(x.get('to')))
  if not p: raise pos.Stop('Uno de los productos ya no existe.',404)
  if not to: raise pos.Stop('Elige la categoría de «%s».'%p['name'])
  if p['category']!=to: c.execute('UPDATE pos_products SET category=? WHERE id=?',(to,p['id'])); moved.setdefault(to,[]).append(p['name'])
 for to,names in moved.items(): pos.log(c,user,'Cambió productos de categoría',('%s: %s'%(to,', '.join(names)))[:300])
 return {'ok':True,'moved':sum(map(len,moved.values()))}
def write(c,user,action,d):
 import pos
 pos.need(user,'productos'); r=pos.one(c,'SELECT * FROM pos_categories WHERE id=?',pos.ident(d.get('id'))) if d.get('id') else None
 if d.get('id') and not r: raise pos.Stop('Esa categoría ya no existe.',404)
 if action=='category_move':
  if not r: raise pos.Stop('Elige la categoría.')
  ids=[x['id'] for x in pos.rows(c,'SELECT id FROM pos_categories ORDER BY position,id')]; i=ids.index(r['id']); j=max(0,min(len(ids)-1,i+(-1 if d.get('up') is True else 1))); ids[i],ids[j]=ids[j],ids[i]
  for n,x in enumerate(ids): c.execute('UPDATE pos_categories SET position=? WHERE id=?',(n+1,x))
  return {'ok':True}
 if action=='category_toggle':
  if not r: raise pos.Stop('Elige la categoría.')
  c.execute('UPDATE pos_categories SET hidden=1-hidden WHERE id=?',(r['id'],)); pos.log(c,user,'Activó categoría' if r['hidden'] else 'Desactivó categoría',r['name']); return {'ok':True}
 if action=='category_assign':
  return assign(c,user,d)
 if action=='category_remove':
  if not r: raise pos.Stop('Elige la categoría.')
  used=[p['id'] for p in pos.rows(c,'SELECT id,category FROM pos_products') if plain(p['category'])==r['plain']]
  if used:
   to=pos.one(c,'SELECT * FROM pos_categories WHERE id=? AND id!=?',pos.ident(d.get('to')),r['id'])
   if not to: raise pos.Stop('Elige a qué categoría pasan sus productos.')
   for p in used: c.execute('UPDATE pos_products SET category=? WHERE id=?',(to['name'],p))
  c.execute('DELETE FROM pos_categories WHERE id=?',(r['id'],)); c.execute('DELETE FROM pos_category_photos WHERE category=?',(r['id'],))
  pos.log(c,user,'Eliminó categoría',r['name']+(' · %d productos pasaron a %s'%(len(used),to['name']) if used else '')); return {'ok':True,'moved':len(used)}
 name=pos.words(d.get('name'),30); kind=d.get('kind') if d.get('kind') in KINDS else kind_of(name)
 if len(name)<2: raise pos.Stop('Escribe el nombre de la categoría.')
 other=pos.one(c,'SELECT id FROM pos_categories WHERE plain=?',plain(name))
 if other and (not r or other['id']!=r['id']): raise pos.Stop('Ya existe una categoría con ese nombre.',409)
 if r:
  for p in pos.rows(c,'SELECT id,category FROM pos_products'):
   if plain(p['category'])==r['plain']: c.execute('UPDATE pos_products SET category=? WHERE id=?',(name,p['id']))
  c.execute('UPDATE pos_categories SET name=?,plain=?,kind=?,hidden=? WHERE id=?',(name,plain(name),kind,1 if d.get('hidden') is True else 0,r['id'])); ref=r['id']
 else: ensure(c,name,kind); ref=pos.one(c,'SELECT id FROM pos_categories WHERE plain=?',plain(name))['id']
 if d.get('photo')=='': c.execute('DELETE FROM pos_category_photos WHERE category=?',(ref,)); c.execute('UPDATE pos_categories SET photo=0 WHERE id=?',(ref,))
 elif isinstance(d.get('photo'),str): c.execute('INSERT OR REPLACE INTO pos_category_photos VALUES(?,?)',(ref,pos.image_of(d['photo']))); c.execute('UPDATE pos_categories SET photo=? WHERE id=?',(int(time.time()),ref))
 pos.log(c,user,'Editó categoría' if r else 'Creó categoría',name); return {'ok':True,'id':ref}
