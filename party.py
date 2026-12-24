"""TuRockola Party: juegos de mesa. Las respuestas y los puntos se validan en el servidor."""
import json, random, secrets, time

GAMES=('trivia','verdad','ruleta','numero')
KINDS=('trivia','verdad','reto','ruleta')

TRIVIA=[
 ('¿Cuántas cuerdas tiene una guitarra clásica?',['6','4','5','8']),
 ('¿Qué instrumento de fuelle es protagonista del vallenato?',['Acordeón','Gaita','Arpa','Violín']),
 ('¿Quién canta "Hips Don\'t Lie"?',['Shakira','Karol G','Thalía','Paulina Rubio']),
 ('¿A quién llaman el "Rey del Pop"?',['Michael Jackson','Elvis Presley','Prince','Freddie Mercury']),
 ('¿Qué banda grabó "Bohemian Rhapsody"?',['Queen','The Beatles','Kiss','U2']),
 ('¿Qué ciudad colombiana es conocida como la capital de la salsa?',['Cali','Medellín','Bogotá','Pasto']),
 ('¿Cuántas teclas tiene un piano estándar?',['88','76','64','100']),
 ('¿En qué ciudad nació Joe Arroyo?',['Cartagena','Barranquilla','Santa Marta','Sincelejo']),
 ('¿De qué país era Celia Cruz?',['Cuba','Puerto Rico','Colombia','Venezuela']),
 ('¿En qué ciudad nació Juanes?',['Medellín','Cali','Manizales','Pereira']),
 ('¿En qué ciudad nació Carlos Vives?',['Santa Marta','Valledupar','Barranquilla','Riohacha']),
 ('¿De qué ciudad inglesa eran The Beatles?',['Liverpool','Londres','Mánchester','Leeds']),
 ('¿De qué país es originario el merengue?',['República Dominicana','México','Panamá','Perú']),
 ('¿En qué país nació el reggae?',['Jamaica','Brasil','Haití','Bahamas']),
 ('¿De qué país es tradicional el mariachi?',['México','España','Chile','Ecuador']),
 ('¿A quién llaman el "Rey del Rock and Roll"?',['Elvis Presley','Chuck Berry','Mick Jagger','David Bowie']),
 ('¿Cuántas cuerdas tiene un violín?',['4','5','6','3']),
 ('¿Cuántas notas naturales tiene la escala musical?',['7','5','8','12']),
 ('¿En qué ciudad nació Karol G?',['Medellín','Bogotá','Cali','Cúcuta']),
 ('¿Con qué país se asocia la samba?',['Brasil','Argentina','Cuba','Uruguay']),
]
CARDS={
 'verdad':['¿Cuál es la canción que cantas a escondidas?','¿Qué artista te da pena admitir que te gusta?','¿Cuál fue tu primer concierto o el que sueñas ver?',
  '¿Qué canción te recuerda tu época del colegio?','¿Quién de la mesa baila mejor?','¿Cuál es el apodo más raro que has tenido?'],
 'reto':['Imita a un cantante famoso y que la mesa adivine quién es.','Haz 15 segundos de guitarra invisible.','Inventa un piropo musical para la mesa.',
  'Baila sentado hasta tu próximo turno.','Tararea una canción y que la mesa la adivine.','Presenta a la persona de tu derecha como si fuera una estrella.'],
 'ruleta':['Todos dicen un artista que empiece por la letra M.','Quien está a tu izquierda elige la próxima canción.','La mesa hace un brindis (vale cualquier bebida).',
  'Concurso de la mejor pose de estrella de rock.','Cada uno nombra una canción para bailar. Sin repetir.','Aplauso para el que llegó de último.'],
}

def setup(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS party_cards(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT NOT NULL,text TEXT NOT NULL,options TEXT NOT NULL DEFAULT '[]',active INTEGER NOT NULL DEFAULT 1);
 CREATE TABLE IF NOT EXISTS party_plays(id INTEGER PRIMARY KEY AUTOINCREMENT,phone TEXT,mesa TEXT NOT NULL,game TEXT NOT NULL,points INTEGER NOT NULL,ref TEXT NOT NULL,created INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS party_state(phone TEXT NOT NULL,game TEXT NOT NULL,data TEXT NOT NULL,PRIMARY KEY(phone,game));
 CREATE TABLE IF NOT EXISTS party_tables(mesa TEXT PRIMARY KEY,last_play INTEGER NOT NULL);''')
 c.executescript('''CREATE TABLE IF NOT EXISTS contests(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT NOT NULL,status TEXT NOT NULL,winner TEXT NOT NULL DEFAULT '',created INTEGER NOT NULL,closed INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS contest_entries(contest INTEGER NOT NULL,phone TEXT NOT NULL,mesa TEXT NOT NULL,PRIMARY KEY(contest,phone));''')
 for k in ('party',)+tuple('party_'+g for g in GAMES): c.execute('INSERT OR IGNORE INTO settings VALUES(?,?)',(k,'1'))
 c.execute("INSERT OR IGNORE INTO settings VALUES('party_reset','0')")
 if not c.execute("SELECT 1 FROM settings WHERE key='party_seeded'").fetchone():
  for text,options in TRIVIA: c.execute('INSERT INTO party_cards(kind,text,options) VALUES(?,?,?)',('trivia',text,json.dumps(options,ensure_ascii=False)))
  for kind,texts in CARDS.items():
   for text in texts: c.execute('INSERT INTO party_cards(kind,text) VALUES(?,?)',(kind,text))
  c.execute("INSERT INTO settings VALUES('party_seeded','1')")

def get_setting(c,k): return c.execute('SELECT value FROM settings WHERE key=?',(k,)).fetchone()[0]
def flags(c): return {'on':get_setting(c,'party')=='1','games':{g:get_setting(c,'party_'+g)=='1' for g in GAMES}}
def rows(c,sql,*a): return [dict(r) for r in c.execute(sql,a)]

# Puntos por mesa: desde el último reinicio y desde que la mesa se liberó.
RANKING='''SELECT p.mesa,SUM(p.points) AS points FROM party_plays p LEFT JOIN party_tables t ON t.mesa=p.mesa
 WHERE p.id>? AND p.id>COALESCE(t.last_play,0) GROUP BY p.mesa HAVING SUM(p.points)!=0 ORDER BY points DESC,p.mesa LIMIT 20'''
def ranking(c): return rows(c,RANKING,int(get_setting(c,'party_reset')))
def free(c,mesa): c.execute('INSERT OR REPLACE INTO party_tables VALUES(?,(SELECT COALESCE(MAX(id),0) FROM party_plays))',(mesa,))

def play(c,user,game,points,ref):
 c.execute('INSERT INTO party_plays(phone,mesa,game,points,ref,created) VALUES(?,?,?,?,?,?)',(user['phone'],user['mesa'],game,points,ref,int(time.time())))
def state(c,phone,game):
 r=c.execute('SELECT data FROM party_state WHERE phone=? AND game=?',(phone,game)).fetchone()
 return json.loads(r['data']) if r else None
def keep(c,phone,game,data):
 if data is None: c.execute('DELETE FROM party_state WHERE phone=? AND game=?',(phone,game))
 else: c.execute('INSERT OR REPLACE INTO party_state VALUES(?,?,?)',(phone,game,json.dumps(data,ensure_ascii=False)))

def contest(c,phone=None,public=False):
 # El ganador se anuncia durante 10 minutos.
 k=c.execute("SELECT * FROM contests WHERE status='open' OR (status='closed' AND closed>?) ORDER BY status='open' DESC,id DESC LIMIT 1",(int(time.time())-600,)).fetchone()
 if not k: return None
 data={'title':k['title'],'status':k['status'],'winner':k['winner'],'count':c.execute('SELECT COUNT(*) FROM contest_entries WHERE contest=?',(k['id'],)).fetchone()[0]}
 if not public: data['joined']=bool(c.execute('SELECT 1 FROM contest_entries WHERE contest=? AND phone=?',(k['id'],phone or '')).fetchone())
 return data

def get(h,c,path):
 if path=='/api/party/contest':
  d=h.device(c)
  return 200,{'contest':contest(c,d['phone'] if d and d['active'] and d['status']=='ok' else None)}
 if path=='/api/party/ranking': return 200,{'tables':ranking(c)}
 if path=='/api/party/admin':
  if not h.auth(): return 401,{'error':'Inicia sesión como administrador.'}
  since=int(get_setting(c,'party_reset'))
  cards=rows(c,'SELECT id,kind,text,options FROM party_cards WHERE active=1 ORDER BY kind,id')
  for x in cards: x['options']=json.loads(x['options'])
  return 200,dict(flags(c),contest=contest(c,public=True),tables=ranking(c),cards=cards,
   players=rows(c,'SELECT u.name,u.phone,SUM(p.points) AS points FROM party_plays p JOIN customers u ON u.phone=p.phone WHERE p.id>? GROUP BY u.phone ORDER BY points DESC LIMIT 10',since),
   recent=rows(c,'SELECT p.mesa,p.game,p.points,p.created,u.name FROM party_plays p LEFT JOIN customers u ON u.phone=p.phone ORDER BY p.id DESC LIMIT 30'))
 return 404,{'error':'No encontrado'}

def post(h,c,path,d):
 c.execute('BEGIN IMMEDIATE')
 if path.startswith('/api/party/admin/'):
  if not h.auth(): return 401,{'error':'Inicia sesión como administrador.'}
  return admin(c,path.rsplit('/',1)[1],d)
 dev=h.device(c)
 if not dev or not dev['active'] or dev['status']!='ok': return 401,{'error':'Ingresa con tu número.'}
 user=c.execute('SELECT phone,mesa,blocked FROM customers WHERE phone=?',(dev['phone'],)).fetchone()
 if user['blocked']: return 403,{'error':'Tu cuenta está bloqueada.'}
 if not user['mesa']: return 400,{'error':'Primero indica tu número de mesa.'}
 action=path.rsplit('/',1)[1]; on=flags(c)
 if action=='join':
  k=c.execute("SELECT id FROM contests WHERE status='open' ORDER BY id DESC LIMIT 1").fetchone()
  if not k: return 404,{'error':'No hay un concurso abierto.'}
  c.execute('INSERT OR IGNORE INTO contest_entries VALUES(?,?,?)',(k['id'],user['phone'],user['mesa']))
  return 200,{'ok':True}
 game={'question':'trivia','answer':'trivia','number':'numero'}.get(action)
 if action=='card': game='ruleta' if d.get('game')=='ruleta' else 'verdad'
 if not game: return 404,{'error':'No encontrado'}
 if not on['on'] or not on['games'][game]: return 403,{'error':'Este juego está cerrado por ahora.'}
 phone=user['phone']
 if action=='question':
  q=state(c,phone,'trivia')
  if not q:
   left=c.execute("SELECT id,text,options FROM party_cards WHERE kind='trivia' AND active=1 AND 'q'||id NOT IN (SELECT ref FROM party_plays WHERE phone=? AND game='trivia' AND id>?)",(phone,int(get_setting(c,'party_reset')))).fetchall()
   if not left: return 404,{'error':'Ya respondiste todas las preguntas. ¡Vuelve pronto!'}
   card=random.choice(left); options=json.loads(card['options']); answer=options[0]; random.shuffle(options)
   q={'id':card['id'],'text':card['text'],'options':options,'answer':answer}; keep(c,phone,'trivia',q)
  return 200,{'text':q['text'],'options':q['options']}
 if action=='answer':
  q=state(c,phone,'trivia')
  if not q: return 409,{'error':'Pide una nueva pregunta.'}
  right=d.get('answer')==q['answer']; keep(c,phone,'trivia',None); play(c,user,'trivia',10 if right else 0,'q%d'%q['id'])
  return 200,{'right':right,'answer':q['answer']}
 if action=='card':
  kind=d.get('game')
  if kind not in ('verdad','reto','ruleta'): return 400,{'error':'Juego no válido.'}
  if c.execute('SELECT 1 FROM party_plays WHERE phone=? AND game=? AND created>?',(phone,game,int(time.time())-3)).fetchone(): return 429,{'error':'Espera unos segundos.'}
  left=c.execute('SELECT text FROM party_cards WHERE kind=? AND active=1',(kind,)).fetchall()
  if not left: return 404,{'error':'No hay tarjetas disponibles.'}
  text=random.choice(left)['text']; play(c,user,game,0,kind)
  return 200,{'text':text}
 guess=d.get('guess')
 if type(guess) is not int or not 1<=guess<=100: return 400,{'error':'Escribe un número del 1 al 100.'}
 g=state(c,phone,'numero') or {'secret':secrets.randbelow(100)+1,'tries':0}
 g['tries']+=1
 if guess==g['secret']:
  wins=c.execute("SELECT COUNT(*) FROM party_plays WHERE phone=? AND game='numero' AND points>0 AND created>?",(phone,int(time.time())-43200)).fetchone()[0]
  points=20 if wins<3 else 0; keep(c,phone,'numero',None); play(c,user,'numero',points,'ganó')
  return 200,{'done':True,'text':'¡Adivinaste! '+('+20 puntos para tu mesa.' if points else 'Ya no sumas más puntos hoy.')}
 if g['tries']>=7:
  keep(c,phone,'numero',None); play(c,user,'numero',0,'perdió')
  return 200,{'done':True,'text':'Se acabaron los intentos. Era el %d.'%g['secret']}
 keep(c,phone,'numero',g)
 return 200,{'done':False,'text':('Es MAYOR que %d.' if guess<g['secret'] else 'Es MENOR que %d.')%guess+' Te quedan %d intentos.'%(7-g['tries'])}

def admin(c,action,d):
 if action=='toggle':
  key=d.get('key')
  if key!='party' and key not in ['party_'+g for g in GAMES]: return 400,{'error':'Opción no válida.'}
  c.execute('UPDATE settings SET value=? WHERE key=?',('1' if d.get('on') else '0',key))
 elif action=='points':
  mesa=str(d.get('mesa','')).strip().lower().removeprefix('mesa').strip(); mesa=(mesa.lstrip('0') or mesa)[:24]; points=d.get('points')
  if not mesa or type(points) is not int or not 0<abs(points)<=1000: return 400,{'error':'Escribe la mesa y puntos entre -1000 y 1000.'}
  play(c,{'phone':None,'mesa':mesa},'admin',points,'ajuste')
 elif action=='reset':
  c.execute("UPDATE settings SET value=(SELECT COALESCE(MAX(id),0) FROM party_plays) WHERE key='party_reset'"); c.execute('DELETE FROM party_state')
 elif action=='contest_open':
  title=' '.join(str(d.get('title','')).split())[:80]
  if len(title)<3: return 400,{'error':'Escribe el nombre del concurso.'}
  if c.execute("SELECT 1 FROM contests WHERE status='open'").fetchone(): return 409,{'error':'Ya hay un concurso abierto.'}
  c.execute("INSERT INTO contests(title,status,created) VALUES(?,'open',?)",(title,int(time.time())))
 elif action in ('contest_draw','contest_cancel'):
  k=c.execute("SELECT id FROM contests WHERE status='open'").fetchone()
  if not k: return 404,{'error':'No hay un concurso abierto.'}
  winner=''
  if action=='contest_draw':
   entries=c.execute('SELECT mesa FROM contest_entries WHERE contest=?',(k['id'],)).fetchall()
   if not entries: return 400,{'error':'Nadie ha participado todavía.'}
   winner=secrets.choice(entries)['mesa']
  c.execute('UPDATE contests SET status=?,winner=?,closed=? WHERE id=?',('closed' if winner else 'cancelled',winner,int(time.time()),k['id']))
 elif action=='add':
  kind=d.get('kind'); text=' '.join(str(d.get('text','')).split())[:200]
  options=[' '.join(str(x).split())[:80] for x in d.get('options',[]) if str(x).strip()] if isinstance(d.get('options',[]),list) else []
  if kind not in KINDS or len(text)<5: return 400,{'error':'Escribe el texto de la actividad.'}
  if kind=='trivia' and (not 2<=len(options)<=4 or len(set(options))!=len(options)): return 400,{'error':'La trivia necesita de 2 a 4 respuestas distintas; la primera es la correcta.'}
  c.execute('INSERT INTO party_cards(kind,text,options) VALUES(?,?,?)',(kind,text,json.dumps(options if kind=='trivia' else [],ensure_ascii=False)))
 elif action=='remove':
  c.execute('UPDATE party_cards SET active=0 WHERE id=?',(d.get('id') if type(d.get('id')) is int else 0,))
 else: return 404,{'error':'No encontrado'}
 return 200,{'ok':True}
