"""Ruleta Loca: el servidor elige el reto, guarda la configuración y controla los premios."""
import json, re, secrets, time
import party

THEMES=('neon','dorado','rojo')
SIZES=(8,10,12,16,20)
rng=secrets.SystemRandom()
# (nombre, icono, color, [(reto, descripción)])
SEED=[
 ('Cerveza','🍺','#ffc400',[
  ('Brindis cervecero','Inventa un brindis con la palabra "espuma". Vale con cualquier bebida.'),
  ('Catador experto','Prueba un sorbo de lo que tengas y descríbelo como catador de televisión.'),
  ('Espuma famosa','Imita un comercial de cerveza en 20 segundos.'),
  ('Marca secreta','Nombra cinco marcas de cerveza sin repetir ni dudar.'),
  ('Mesero por un minuto','Toma el pedido de tu mesa con voz de presentador.')]),
 ('Licores y cócteles','🍹','#e6007e',[
  ('Cóctel inventado','Crea un cóctel con el nombre de alguien de la mesa y cuenta qué lleva.'),
  ('Bartender estrella','Haz la mímica de un bartender haciendo malabares.'),
  ('Adivina el trago','Describe un cóctel sin decir su nombre hasta que la mesa lo adivine.'),
  ('Sin alcohol, con estilo','Pide o inventa la mejor bebida sin alcohol de la noche.'),
  ('Tres ingredientes','Di tres ingredientes de un mojito. Si fallas, haz una reverencia.')]),
 ('Retos atrevidos','🔥','#ff2d2d',[
  ('Piropo elegante','Di un piropo respetuoso y divertido a alguien de tu mesa que quiera recibirlo.'),
  ('Voz de telenovela','Cuenta qué hiciste hoy como si fuera el final de una telenovela.'),
  ('Confesión musical','Confiesa qué canción cantas cuando nadie te oye.'),
  ('Pasarela','Desfila como modelo alrededor de tu mesa.'),
  ('Estatua','Quédate como estatua 20 segundos mientras la mesa intenta hacerte reír.')]),
 ('Retos de baile','💃','#9d1bff',[
  ('Paso prohibido','Inventa un paso de baile y ponle nombre.'),
  ('Solo en la pista','Baila 20 segundos la canción que está sonando.'),
  ('Baila sentado','Baila sin levantarte de la silla hasta que cambie el coro.'),
  ('Espejo','Elige a alguien que quiera jugar y copia sus pasos por 20 segundos.'),
  ('Vuelta de salsa','Da tu mejor vuelta de salsa, solo o en pareja.')]),
 ('Karaoke','🎤','#ff6a00',[
  ('Coro a todo pulmón','Canta el coro de tu canción favorita.'),
  ('Ranchera dolida','Canta una frase con todo el sentimiento de una ranchera.'),
  ('Tararea y adivinen','Tararea una canción hasta que la mesa la adivine.'),
  ('Dúo sorpresa','Canta una frase a dúo con quien se anime.')]),
 ('Invitaciones de bebidas','🥂','#c9a000',[
  ('Invita si quieres','Si te animas, invita a alguien de tu mesa una bebida, con o sin alcohol.'),
  ('Ronda de agua','Propón una ronda de agua para la mesa. Mañana lo agradecen.'),
  ('Tú escoges','Elige la próxima bebida de alguien que acepte. Vale sin alcohol.'),
  ('Brinda con otra mesa','Saluda a la mesa vecina y levanten juntos el vaso.')]),
 ('Retos de dinero','💰','#6a11ff',[
  ('Cara o sello','Lanza una moneda. Quien pierda escoge la próxima canción.'),
  ('Propina feliz','Si quieres, deja una propina con un mensaje bonito para el personal.'),
  ('Millonario','Cuenta en 20 segundos qué harías si te ganaras la lotería.'),
  ('Adivina la cuenta','Cada uno dice cuánto cree que va la cuenta. Gana quien más se acerque.')]),
 ('Premios sorpresa','🎁','#ffe600',[
  ('Corona de la noche','La mesa te nombra rey o reina hasta la próxima ronda.'),
  ('Comodín','Guarda este comodín: puedes pasar cualquier reto esta noche.'),
  ('Aplauso VIP','Tu mesa te debe un aplauso de pie.'),
  ('Elige al siguiente','Tú decides quién gira ahora la ruleta.')]),
 ('Retos colectivos','🙌','#ff0f6b',[
  ('Ola de la mesa','Hagan la ola entre todos, tres veces seguidas.'),
  ('Foto de portada','Tómense una foto posando como banda famosa. Solo quien quiera salir.'),
  ('Coro grupal','Canten todos juntos el próximo coro que suene.'),
  ('Historia en cadena','Cada uno dice una frase y entre todos arman una historia.')]),
]

def setup(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS wheel_categories(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,icon TEXT NOT NULL,color TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1);
 CREATE TABLE IF NOT EXISTS wheel_challenges(id INTEGER PRIMARY KEY AUTOINCREMENT,category INTEGER NOT NULL,title TEXT NOT NULL,text TEXT NOT NULL,prize TEXT NOT NULL DEFAULT '',stock INTEGER,active INTEGER NOT NULL DEFAULT 1);
 CREATE TABLE IF NOT EXISTS wheel_spins(id INTEGER PRIMARY KEY AUTOINCREMENT,phone TEXT NOT NULL,mesa TEXT NOT NULL,challenge INTEGER NOT NULL,title TEXT NOT NULL,text TEXT NOT NULL,category TEXT NOT NULL,icon TEXT NOT NULL,prize TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'open',delivered INTEGER NOT NULL DEFAULT 0,created INTEGER NOT NULL);
 CREATE INDEX IF NOT EXISTS wheel_spins_open ON wheel_spins(phone,status);''')
 for k,v in (('wheel_title','RULETA LOCA'),('wheel_theme','neon'),('wheel_size','12')): c.execute('INSERT OR IGNORE INTO settings VALUES(?,?)',(k,v))
 if c.execute("SELECT 1 FROM settings WHERE key='wheel_seeded'").fetchone(): return
 for name,icon,color,items in SEED:
  cid=c.execute('INSERT INTO wheel_categories(name,icon,color) VALUES(?,?,?)',(name,icon,color)).lastrowid
  for title,text in items: c.execute('INSERT INTO wheel_challenges(category,title,text) VALUES(?,?,?)',(cid,title,text))
 # Los retos de ruleta que el administrador había escrito pasan a la ruleta nueva (cid: colectivos).
 for r in c.execute("SELECT text FROM party_cards WHERE kind='ruleta' AND active=1").fetchall():
  if r['text'] not in party.CARDS['ruleta']: c.execute('INSERT INTO wheel_challenges(category,title,text) VALUES(?,?,?)',(cid,r['text'][:24].strip(),r['text']))
 c.execute("INSERT INTO settings VALUES('wheel_seeded','1')")

POOL='''SELECT h.id,h.title,h.text,h.prize,h.stock,k.id AS cat,k.name AS category,k.icon,k.color FROM wheel_challenges h JOIN wheel_categories k ON k.id=h.category
 WHERE h.active=1 AND k.active=1 AND (h.stock IS NULL OR h.stock>0)'''
def pool(c): return {r['id']:dict(r) for r in c.execute(POOL)}
def segments(c,phone,fresh=False):
 # La ruleta de cada cliente: retos mezclados, alternando categorías para que no se repita el color.
 p=pool(c); ids=None if fresh else party.state(c,phone,'ruleta')
 if not ids or any(i not in p for i in ids):
  groups={}
  for x in p.values(): groups.setdefault(x['cat'],[]).append(x['id'])
  for g in groups.values(): rng.shuffle(g)
  ids=[]; size=int(party.get_setting(c,'wheel_size'))
  while groups and len(ids)<size:
   order=list(groups); rng.shuffle(order)
   if ids and len(order)>1 and p[ids[-1]]['cat']==order[0]: order.append(order.pop(0))
   for k in order:
    if len(ids)<size: ids.append(groups[k].pop())
    if not groups[k]: del groups[k]
  party.keep(c,phone,'ruleta',ids or None)
 return [{k:p[i][k] for k in ('id','title','icon','color')} for i in ids],p
def view(c): return {'title':party.get_setting(c,'wheel_title'),'theme':party.get_setting(c,'wheel_theme')}
def spin_view(r): return {k:r[k] for k in ('id','title','text','category','icon','prize')}
def release(c,where,*a):
 # Un reto pasado o abandonado devuelve su premio al inventario.
 for r in c.execute("SELECT id,challenge FROM wheel_spins WHERE status='open' AND "+where,a).fetchall():
  c.execute("UPDATE wheel_spins SET status='passed' WHERE id=?",(r['id'],))
  c.execute('UPDATE wheel_challenges SET stock=stock+1 WHERE id=? AND stock IS NOT NULL',(r['challenge'],))

def player(h,c):
 d=h.device(c)
 if not d or not d['active'] or d['status']!='ok': return None,(401,{'error':'Ingresa con tu número.'})
 u=c.execute('SELECT phone,mesa,blocked FROM customers WHERE phone=?',(d['phone'],)).fetchone()
 if u['blocked']: return None,(403,{'error':'Tu cuenta está bloqueada.'})
 if not u['mesa']: return None,(400,{'error':'Primero indica tu número de mesa.'})
 on=party.flags(c)
 if not on['on'] or not on['games']['ruleta']: return None,(403,{'error':'Este juego está cerrado por ahora.'})
 return u,None

def get(h,c,path):
 if path=='/api/wheel/admin':
  if not h.auth(): return 401,{'error':'Inicia sesión como administrador.'}
  return 200,dict(view(c),size=int(party.get_setting(c,'wheel_size')),
   categories=party.rows(c,'SELECT k.*,(SELECT COUNT(*) FROM wheel_challenges h WHERE h.category=k.id AND h.active=1) AS total FROM wheel_categories k ORDER BY k.id'),
   challenges=party.rows(c,'SELECT * FROM wheel_challenges ORDER BY category,id'),
   prizes=party.rows(c,"SELECT s.id,s.mesa,s.title,s.prize,s.created,u.name FROM wheel_spins s LEFT JOIN customers u ON u.phone=s.phone WHERE s.status='done' AND s.prize!='' AND s.delivered=0 ORDER BY s.id"))
 if path=='/api/wheel/state':
  c.execute('BEGIN IMMEDIATE')
  u,stop=player(h,c)
  if stop: return stop
  r=c.execute("SELECT * FROM wheel_spins WHERE phone=? AND status='open' AND created>? ORDER BY id DESC LIMIT 1",(u['phone'],int(time.time())-1800)).fetchone()
  return 200,dict(view(c),segments=segments(c,u['phone'])[0],open=spin_view(r) if r else None)
 return 404,{'error':'No encontrado'}

def post(h,c,path,d):
 c.execute('BEGIN IMMEDIATE')
 action=path.rsplit('/',1)[1]
 if path.startswith('/api/wheel/admin/'):
  if not h.auth(): return 401,{'error':'Inicia sesión como administrador.'}
  return admin(c,action,d)
 u,stop=player(h,c)
 if stop: return stop
 phone=u['phone']; now=int(time.time())
 if action=='spin':
  # Un giro dura unos 7 segundos: el servidor tampoco acepta dos a la vez.
  if c.execute('SELECT 1 FROM wheel_spins WHERE phone=? AND created>?',(phone,now-6)).fetchone(): return 429,{'error':'La ruleta todavía está girando.'}
  release(c,'(phone=? OR created<?)',phone,now-1800)
  segs,p=segments(c,phone)
  if len(segs)<2: return 404,{'error':'La ruleta necesita al menos dos retos activos.'}
  index=secrets.randbelow(len(segs)); x=p[segs[index]['id']]
  c.execute('UPDATE wheel_challenges SET stock=stock-1 WHERE id=? AND stock IS NOT NULL',(x['id'],))
  sid=c.execute('INSERT INTO wheel_spins(phone,mesa,challenge,title,text,category,icon,prize,created) VALUES(?,?,?,?,?,?,?,?,?)',(phone,u['mesa'],x['id'],x['title'],x['text'],x['category'],x['icon'],x['prize'],now)).lastrowid
  party.play(c,u,'ruleta',0,'reto%d'%x['id'])
  return 200,{'segments':segs,'index':index,'spin':dict(spin_view(x),id=sid)}
 if action=='finish':
  r=c.execute("SELECT * FROM wheel_spins WHERE id=? AND phone=? AND status='open'",(d.get('id') if type(d.get('id')) is int else 0,phone)).fetchone()
  if not r: return 409,{'error':'Ese reto ya terminó. Vuelve a girar.'}
  if d.get('done') is True: c.execute("UPDATE wheel_spins SET status='done' WHERE id=?",(r['id'],))
  else: release(c,'id=?',r['id'])
  return 200,{'prize':r['prize'] if d.get('done') is True else '','number':r['id'],'segments':segments(c,phone,True)[0]}
 return 404,{'error':'No encontrado'}

def words(v,n): return ' '.join(str(v or '').split())[:n]
def number(v): return v if type(v) is int else 0
def admin(c,action,d):
 i=number(d.get('id'))
 if action=='settings':
  title=words(d.get('title'),24)
  if len(title)<3 or d.get('theme') not in THEMES or d.get('size') not in SIZES: return 400,{'error':'Revisa el nombre, el estilo y los segmentos.'}
  for k in ('title','theme','size'): c.execute('UPDATE settings SET value=? WHERE key=?',(title if k=='title' else str(d[k]),'wheel_'+k))
  c.execute("DELETE FROM party_state WHERE game='ruleta'")
 elif action=='challenge':
  title,text,prize,stock=words(d.get('title'),24),words(d.get('text'),200),words(d.get('prize'),80),d.get('stock')
  if len(title)<3 or len(text)<5: return 400,{'error':'Escribe el nombre y la descripción del reto.'}
  if stock is not None and (type(stock) is not int or not 0<=stock<=9999): return 400,{'error':'La cantidad de premios va de 0 a 9999.'}
  if not prize: stock=None
  if not c.execute('SELECT 1 FROM wheel_categories WHERE id=?',(number(d.get('category')),)).fetchone(): return 400,{'error':'Elige una categoría.'}
  row=(d['category'],title,text,prize,stock)
  if not i: c.execute('INSERT INTO wheel_challenges(category,title,text,prize,stock) VALUES(?,?,?,?,?)',row)
  elif not c.execute('UPDATE wheel_challenges SET category=?,title=?,text=?,prize=?,stock=? WHERE id=?',row+(i,)).rowcount: return 404,{'error':'Ese reto ya no existe.'}
 elif action=='category':
  name,icon,color=words(d.get('name'),30),words(d.get('icon'),8),str(d.get('color',''))
  if len(name)<3 or not icon or not re.fullmatch('#[0-9a-fA-F]{6}',color): return 400,{'error':'Escribe el nombre, el icono y el color.'}
  if not i: c.execute('INSERT INTO wheel_categories(name,icon,color) VALUES(?,?,?)',(name,icon,color))
  elif not c.execute('UPDATE wheel_categories SET name=?,icon=?,color=? WHERE id=?',(name,icon,color,i)).rowcount: return 404,{'error':'Esa categoría ya no existe.'}
 elif action=='toggle':
  table={'category':'wheel_categories','challenge':'wheel_challenges'}.get(d.get('kind'))
  if not table: return 400,{'error':'Opción no válida.'}
  c.execute('UPDATE %s SET active=? WHERE id=?'%table,(1 if d.get('on') is True else 0,i))
 elif action=='remove': c.execute('DELETE FROM wheel_challenges WHERE id=?',(i,))
 elif action=='deliver': c.execute("UPDATE wheel_spins SET delivered=1 WHERE id=? AND status='done'",(i,))
 else: return 404,{'error':'No encontrado'}
 return 200,{'ok':True}
