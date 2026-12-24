"""Ruleta Loca. El servidor elige el segmento; la pantalla solo lo anima hasta el puntero."""
import json, re, secrets, time
import party

CATEGORIES=[('cerveza','Cerveza','🍺','#f59e0b'),('cocteles','Licores y cócteles','🍹','#db2777'),('atrevidos','Retos atrevidos','🔥','#dc2626'),
 ('baile','Baile','💃','#7c3aed'),('karaoke','Karaoke','🎤','#2563eb'),('invitaciones','Invitaciones de bebidas','🥂','#c026d3'),
 ('dinero','Retos de dinero','💰','#ca8a04'),('sorpresa','Premios sorpresa','🎁','#059669'),('colectivos','Retos colectivos','🎉','#0891b2')]
PRIZE_COLOR='#facc15'
RETOS={
'cerveza':[('Brindis de la cerveza','Levanta tu bebida (con o sin alcohol) y dedica un brindis a la mesa.'),
 ('El catador','Describe tu bebida como si fueras un experto muy exagerado.'),
 ('Comercial en vivo','Haz un comercial de 20 segundos de la bebida que tengas en la mesa.'),
 ('Marca secreta','Con los ojos cerrados, nombra cinco marcas de cerveza. Sin afán.'),
 ('Salud musical','Haz un brindis cantando. Vale agua, gaseosa o cerveza.')],
'cocteles':[('Bartender creativo','Inventa un cóctel imaginario y ponle el nombre de alguien de la mesa.'),
 ('La receta loca','Explica cómo se prepara tu cóctel favorito, haciendo los gestos.'),
 ('Coctelera invisible','Agita una coctelera imaginaria al ritmo de la canción que suena.'),
 ('Carta poética','Lee el nombre de un producto de la carta como si fuera un poema.'),
 ('Sommelier por un minuto','Recomienda a la mesa una bebida para celebrar, con mucha elegancia.')],
'atrevidos':[('Piropo de película','Dile un piropo respetuoso y creativo a alguien de tu mesa que quiera oírlo.'),
 ('Confesión musical','Confiesa la canción que más te da pena que te guste.'),
 ('Imitador','Imita a alguien famoso hasta que la mesa adivine quién es.'),
 ('Pasarela','Desfila como modelo hasta la barra o alrededor de tu silla.'),
 ('Voz de locutor','Presenta a tu mesa con voz de locutor de radio.')],
'baile':[('Paso prohibido','Inventa un paso de baile y que la mesa lo copie.'),
 ('Baile del robot','Baila como robot durante 20 segundos.'),
 ('Salsa imaginaria','Baila 20 segundos de salsa con una pareja invisible.'),
 ('Reto del espejo','Alguien de la mesa baila y tú lo imitas como un espejo.'),
 ('Estatua','Baila y quédate inmóvil cuando la mesa grite ¡ya!')],
'karaoke':[('Coro estrella','Canta el coro de la canción que elija la mesa.'),
 ('Micrófono de botella','Usa una botella como micrófono y da un concierto de 20 segundos.'),
 ('Voz de ópera','Canta el "cumpleaños feliz" como cantante de ópera.'),
 ('Adivina la canción','Tararea una canción hasta que alguien la adivine.')],
'invitaciones':[('Invitación voluntaria','Si quieres, invita una bebida (con o sin alcohol) a quien elijas.'),
 ('Ronda de agua','Consigue agua para la mesa: hidratarse también es de fiesta.'),
 ('Brindis compartido','Propón un brindis e incluye a quien no toma alcohol.'),
 ('Picada de amigos','Si la mesa quiere, propongan entre todos una picada para compartir.')],
'dinero':[('La vaca de la propina','Quien quiera aporta una moneda para la propina del equipo.'),
 ('Precio justo','Adivina cuánto cuesta un producto de la carta. La mesa dice si estuviste cerca.'),
 ('Vendedor estrella','Intenta "vender" una servilleta a la mesa en 30 segundos.'),
 ('Millonario por un minuto','Cuenta qué harías primero si te ganaras la lotería.')],
'sorpresa':[('Corona de la noche','Eres la estrella de la mesa hasta el próximo giro: ¡que te aplaudan!'),
 ('Comodín','Elige a alguien que quiera cumplir un reto contigo.'),
 ('Elige la canción','Pide a la mesa que te dejen escoger la próxima canción.'),
 ('Foto del recuerdo','Organiza una foto de la mesa con la mejor pose (solo quien quiera).')],
'colectivos':[('Ola de la mesa','Toda la mesa hace una ola, ida y vuelta.'),
 ('Coro general','Todos cantan el coro de la canción que está sonando.'),
 ('Ronda de artistas','Cada uno dice un artista que empiece por M, sin repetir.'),
 ('Foto de rockstars','Todos posan como una banda de rock famosa.')],
}
OLD_DEFAULTS=set(party.CARDS['ruleta'])

def setup(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS wheel_categories(key TEXT PRIMARY KEY,name TEXT NOT NULL,icon TEXT NOT NULL,color TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1,pos INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS wheel_items(id INTEGER PRIMARY KEY AUTOINCREMENT,category TEXT NOT NULL,title TEXT NOT NULL,text TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1);
 CREATE TABLE IF NOT EXISTS wheel_prizes(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,daily INTEGER NOT NULL,active INTEGER NOT NULL DEFAULT 1,deleted INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS wheel_spins(id INTEGER PRIMARY KEY AUTOINCREMENT,phone TEXT NOT NULL,mesa TEXT NOT NULL,title TEXT NOT NULL,category TEXT NOT NULL,prize INTEGER,code TEXT NOT NULL DEFAULT '',result TEXT NOT NULL DEFAULT '',delivered INTEGER NOT NULL DEFAULT 0,created INTEGER NOT NULL);''')
 c.execute("INSERT OR IGNORE INTO settings VALUES('wheel_title','RULETA LOCA')")
 if not c.execute("SELECT 1 FROM settings WHERE key='wheel_seeded'").fetchone():
  for pos,(key,name,icon,color) in enumerate(CATEGORIES):
   c.execute('INSERT OR IGNORE INTO wheel_categories(key,name,icon,color,pos) VALUES(?,?,?,?,?)',(key,name,icon,color,pos))
   for title,text in RETOS[key]: c.execute('INSERT INTO wheel_items(category,title,text) VALUES(?,?,?)',(key,title,text))
  # Los retos que el administrador había agregado a la ruleta anterior se conservan.
  for r in c.execute("SELECT text FROM party_cards WHERE kind='ruleta' AND active=1").fetchall():
   if r['text'] not in OLD_DEFAULTS: c.execute('INSERT INTO wheel_items(category,title,text) VALUES(?,?,?)',('colectivos','Reto de la casa',r['text']))
  c.execute("INSERT INTO settings VALUES('wheel_seeded','1')")

def rows(c,sql,*a): return [dict(r) for r in c.execute(sql,a)]
def clean(v,n): return ' '.join(str(v if v is not None else '').split())[:n]
def ident(v): return v if type(v) is int else 0
def today(): return int((time.time()-18000)//86400)*86400+18000  # medianoche de Colombia

def segments(c,mesa):
 """Retos activos y, repartidos entre ellos, los premios que aún se pueden ganar hoy."""
 cats=rows(c,'SELECT * FROM wheel_categories WHERE active=1 ORDER BY pos')
 groups=[[dict(key='r%d'%x['id'],title=x['title'],text=x['text'],icon=k['icon'],category=k['name'],color=k['color'],prize=None)
   for x in c.execute('SELECT * FROM wheel_items WHERE active=1 AND category=? ORDER BY id',(k['key'],))] for k in cats]
 # Se intercalan las categorías para que los colores queden alternados.
 out=[]
 while any(groups):
  for g in groups:
   if g: out.append(g.pop(0))
 if not c.execute('SELECT 1 FROM wheel_spins WHERE mesa=? AND prize IS NOT NULL AND created>=?',(mesa,today())).fetchone():
  prizes=rows(c,'SELECT p.id,p.name FROM wheel_prizes p WHERE active=1 AND deleted=0 AND daily>(SELECT COUNT(*) FROM wheel_spins s WHERE s.prize=p.id AND s.created>=?) ORDER BY p.id',today())
  for i,p in enumerate(prizes):
   out.insert((i*len(out))//len(prizes)+i if out else 0,dict(key='p%d'%p['id'],title='PREMIO: '+p['name'],text='¡Ganaste! Muestra este código en la barra antes de irte.',icon='🏆',category='Premio',color=PRIZE_COLOR,prize=p['id']))
 return out

def public(s): return {k:s[k] for k in ('key','title','text','icon','category','color')}

def player(h,c):
 dev=h.device(c)
 if not dev or not dev['active'] or dev['status']!='ok': return None,(401,{'error':'Ingresa con tu número.'})
 user=c.execute('SELECT phone,mesa,blocked FROM customers WHERE phone=?',(dev['phone'],)).fetchone()
 if user['blocked']: return None,(403,{'error':'Tu cuenta está bloqueada.'})
 if not user['mesa']: return None,(400,{'error':'Primero indica tu número de mesa.'})
 f=party.flags(c)
 if not f['on'] or not f['games']['ruleta']: return None,(403,{'error':'La ruleta está cerrada por ahora.'})
 return user,None

def get(h,c,path):
 if path=='/api/wheel':
  user,error=player(h,c)
  if error: return error
  return 200,{'title':party.get_setting(c,'wheel_title'),'segments':[public(s) for s in segments(c,user['mesa'])],
   'prizes':rows(c,'SELECT s.title,s.code,s.delivered FROM wheel_spins s WHERE phone=? AND prize IS NOT NULL AND created>=? ORDER BY id DESC',user['phone'],today())}
 if path=='/api/wheel/admin':
  if not h.auth(): return 401,{'error':'Inicia sesión como administrador.'}
  return 200,{'title':party.get_setting(c,'wheel_title'),
   'categories':rows(c,'SELECT key,name,icon,color,active FROM wheel_categories ORDER BY pos'),
   'items':rows(c,'SELECT i.id,i.category,i.title,i.text,i.active FROM wheel_items i JOIN wheel_categories k ON k.key=i.category ORDER BY k.pos,i.id'),
   'prizes':rows(c,'SELECT id,name,daily,active,(SELECT COUNT(*) FROM wheel_spins s WHERE s.prize=p.id AND s.created>=?) AS today FROM wheel_prizes p WHERE deleted=0 ORDER BY id',today()),
   'winners':rows(c,'SELECT s.id,s.title,s.code,s.mesa,s.delivered,s.created,u.name FROM wheel_spins s LEFT JOIN customers u ON u.phone=s.phone WHERE prize IS NOT NULL ORDER BY s.id DESC LIMIT 30'),
   'recent':rows(c,'SELECT s.title,s.mesa,s.result,s.created,u.name FROM wheel_spins s LEFT JOIN customers u ON u.phone=s.phone ORDER BY s.id DESC LIMIT 20')}
 return 404,{'error':'No encontrado'}

def post(h,c,path,d):
 c.execute('BEGIN IMMEDIATE')
 if path.startswith('/api/wheel/admin/'):
  if not h.auth(): return 401,{'error':'Inicia sesión como administrador.'}
  return admin(c,path.rsplit('/',1)[1],d)
 user,error=player(h,c)
 if error: return error
 now=int(time.time())
 if path=='/api/wheel/spin':
  # Un solo giro a la vez por cliente: la animación dura unos 6 segundos.
  if c.execute('SELECT 1 FROM wheel_spins WHERE phone=? AND created>?',(user['phone'],now-6)).fetchone(): return 429,{'error':'La ruleta todavía está girando.'}
  found=segments(c,user['mesa'])
  if len(found)<2: return 404,{'error':'La ruleta aún no tiene retos.'}
  index=secrets.randbelow(len(found)); win=found[index]
  code='%06d'%secrets.randbelow(1000000) if win['prize'] else ''
  spin=c.execute('INSERT INTO wheel_spins(phone,mesa,title,category,prize,code,created) VALUES(?,?,?,?,?,?,?)',(user['phone'],user['mesa'],win['title'],win['category'],win['prize'],code,now)).lastrowid
  party.play(c,user,'ruleta',0,'giro %d'%spin)
  return 200,{'spin':spin,'index':index,'segments':[public(s) for s in found],'code':code}
 if path=='/api/wheel/result':
  result=d.get('result')
  if result not in ('done','passed'): return 400,{'error':'Opción no válida.'}
  n=c.execute("UPDATE wheel_spins SET result=? WHERE id=? AND phone=? AND result=''",(result,ident(d.get('spin')),user['phone'])).rowcount
  return (200,{'ok':True}) if n else (409,{'error':'Ese reto ya se respondió.'})
 return 404,{'error':'No encontrado'}

def admin(c,action,d):
 if action=='title':
  title=clean(d.get('title'),30)
  if len(title)<3: return 400,{'error':'Escribe el nombre de la ruleta.'}
  c.execute("UPDATE settings SET value=? WHERE key='wheel_title'",(title,))
 elif action=='category':
  color=str(d.get('color',''))
  if d.get('color') is not None:
   if not re.fullmatch('#[0-9a-fA-F]{6}',color): return 400,{'error':'Color no válido.'}
   c.execute('UPDATE wheel_categories SET color=? WHERE key=?',(color,str(d.get('key'))))
  else: c.execute('UPDATE wheel_categories SET active=? WHERE key=?',(1 if d.get('active') else 0,str(d.get('key'))))
 elif action=='item':
  title=clean(d.get('title'),40); text=clean(d.get('text'),200); category=str(d.get('category'))
  if len(title)<3 or len(text)<5: return 400,{'error':'Escribe el nombre y la descripción del reto.'}
  if not c.execute('SELECT 1 FROM wheel_categories WHERE key=?',(category,)).fetchone(): return 400,{'error':'Elige la categoría.'}
  if d.get('id'): c.execute('UPDATE wheel_items SET category=?,title=?,text=? WHERE id=?',(category,title,text,ident(d.get('id'))))
  else:
   if c.execute('SELECT COUNT(*) FROM wheel_items WHERE active=1').fetchone()[0]>=72: return 400,{'error':'La ruleta admite máximo 72 retos. Elimina alguno primero.'}
   c.execute('INSERT INTO wheel_items(category,title,text) VALUES(?,?,?)',(category,title,text))
 elif action=='item_delete': c.execute('DELETE FROM wheel_items WHERE id=?',(ident(d.get('id')),))
 elif action=='prize':
  name=clean(d.get('name'),30); daily=d.get('daily')
  if len(name)<3 or type(daily) is not int or not 1<=daily<=100: return 400,{'error':'Escribe el premio y cuántos se pueden ganar por día (1 a 100).'}
  if c.execute('SELECT COUNT(*) FROM wheel_prizes WHERE deleted=0').fetchone()[0]>=8: return 400,{'error':'Máximo 8 premios.'}
  c.execute('INSERT INTO wheel_prizes(name,daily) VALUES(?,?)',(name,daily))
 elif action=='prize_toggle': c.execute('UPDATE wheel_prizes SET active=1-active WHERE id=?',(ident(d.get('id')),))
 elif action=='prize_delete': c.execute('UPDATE wheel_prizes SET deleted=1 WHERE id=?',(ident(d.get('id')),))
 elif action=='delivered':
  if not c.execute('UPDATE wheel_spins SET delivered=1 WHERE id=? AND prize IS NOT NULL AND delivered=0',(ident(d.get('id')),)).rowcount: return 409,{'error':'Ese premio ya se entregó.'}
 else: return 404,{'error':'No encontrado'}
 return 200,{'ok':True}
