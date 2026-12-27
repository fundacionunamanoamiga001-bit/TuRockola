"""Historial musical, DJ automático, lista automática y promociones de la TV."""
import random, re, time
import radio

def setup(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS music_log(id INTEGER PRIMARY KEY AUTOINCREMENT,request INTEGER,title TEXT NOT NULL,mesa TEXT NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,created INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS auto_songs(video TEXT PRIMARY KEY,title TEXT NOT NULL,artist TEXT NOT NULL,thumb TEXT NOT NULL,seconds INTEGER NOT NULL,created INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS promos(id INTEGER PRIMARY KEY AUTOINCREMENT,text TEXT NOT NULL,created INTEGER NOT NULL);''')
 columns=[r['name'] for r in c.execute('PRAGMA table_info(requests)')]
 if 'artist' not in columns: c.execute("ALTER TABLE requests ADD COLUMN artist TEXT NOT NULL DEFAULT ''")
 if 'dedication' not in columns: c.execute("ALTER TABLE requests ADD COLUMN dedication TEXT NOT NULL DEFAULT ''")
 if 'priority' not in columns: c.execute('ALTER TABLE requests ADD COLUMN priority INTEGER NOT NULL DEFAULT 0')
 if 'pos' not in columns: c.execute('ALTER TABLE requests ADD COLUMN pos INTEGER')
 if 'asked_by' not in columns: c.execute("ALTER TABLE requests ADD COLUMN asked_by TEXT NOT NULL DEFAULT ''")
 # Antes el administrador podía pasar la solicitud de un cliente a su propia prioridad: vuelve a su turno de llegada.
 c.execute("UPDATE requests SET priority=0,pos=NULL WHERE status='queued' AND priority=1 AND mesa NOT IN ('DJ','Barra')")
 c.execute("INSERT OR IGNORE INTO settings VALUES('autodj','1')")
 c.execute("INSERT OR IGNORE INTO settings VALUES('show_next','1')")
 c.execute("INSERT OR IGNORE INTO settings VALUES('tv_mode','logo')"); c.execute("INSERT OR IGNORE INTO settings VALUES('tv_info','1')")
 # Ya no hay aprobación: lo que estuviera pendiente entra a la fila.
 c.execute("UPDATE settings SET value='0' WHERE key='approval'")
 c.execute("UPDATE requests SET status='queued' WHERE status='pending'")

# Quién sigue: 1) clientes, 2) administrador, 3) música automática. Dentro de cada grupo, por orden de llegada.
# El origen sale de 'mesa': 'DJ' es automática, 'Barra' es el administrador y cualquier otra es de un cliente.
KINDS=('CLIENTE','ADMINISTRADOR','AUTOMÁTICA')
def level(t=''): return "CASE "+t+"mesa WHEN 'DJ' THEN 2 WHEN 'Barra' THEN 1 ELSE 0 END"
def order(t=''): return level(t)+',COALESCE(%spos,%sid),%sid'%(t,t,t)
ORDER=order()
def kind(mesa): return KINDS[2 if mesa=='DJ' else 1 if mesa=='Barra' else 0]
def marked(data):
 for x in data: x['kind']=kind(x['mesa']); x['priority']=int(x['mesa']=='Barra')
 return data
def place(c,rid):
 ids=[r['id'] for r in c.execute("SELECT id FROM requests WHERE status='queued' ORDER BY "+ORDER)]
 return ids.index(rid)+1 if rid in ids else 0
def rows(c,sql,*a): return [dict(r) for r in c.execute(sql,a)]
def on(c,key): return c.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone()[0]=='1'
def artist(channel): return re.sub(r'(\s*-\s*Topic|\s*VEVO|VEVO)$','',str(channel)).strip()[:80]
def log(c,rid,action,actor):
 c.execute('INSERT INTO music_log(request,title,mesa,action,actor,created) SELECT id,title,mesa,?,?,? FROM requests WHERE id=?',(action,actor,int(time.time()),rid))
def first(c,rid):
 """La primera de su grupo. Una del administrador nunca pasa por delante de las de clientes."""
 c.execute("UPDATE requests SET pos=(SELECT COALESCE(MIN(COALESCE(pos,id)),0)-1 FROM requests WHERE status='queued') WHERE id=?",(rid,))

def pick(c):
 """Cuando no hay solicitudes, elige una canción para el DJ automático."""
 if not on(c,'autodj'): return None
 # Primero el género elegido; si aún no hay canciones guardadas, la lista de siempre para no quedar en silencio.
 songs,genre=radio.songs(c)
 if not songs: songs=rows(c,'SELECT video,title,artist,thumb,seconds FROM auto_songs WHERE video NOT IN (SELECT video FROM blocked) AND video NOT IN (SELECT video FROM no_disponible)')
 # Sin lista propia, repasa lo que ya pidieron los clientes.
 if not songs: songs=rows(c,"SELECT video,MAX(title) AS title,MAX(artist) AS artist,MAX(thumb) AS thumb,MAX(seconds) AS seconds FROM requests WHERE status='done' AND phone IS NOT NULL AND video NOT IN (SELECT video FROM blocked) AND video NOT IN (SELECT video FROM no_disponible) GROUP BY video")
 if not songs: return None
 recent=[r['video'] for r in c.execute("SELECT r.video FROM music_log l JOIN requests r ON r.id=l.request WHERE l.action='reproducida' ORDER BY l.id DESC LIMIT ?",(max(1,len(songs)//2),))]
 options=[s for s in songs if s['video'] not in recent] or [s for s in songs if s['video']!=(recent or [''])[0]] or songs
 # Evita dos seguidas del mismo artista cuando hay de dónde escoger.
 before=c.execute("SELECT r.artist FROM music_log l JOIN requests r ON r.id=l.request WHERE l.action='reproducida' ORDER BY l.id DESC LIMIT 1").fetchone()
 if before and before['artist']: options=[s for s in options if s['artist']!=before['artist']] or options
 s=random.choice(options)
 return c.execute("INSERT INTO requests(video,title,thumb,mesa,status,created,seconds,artist,genre) VALUES(?,?,?,'DJ','queued',?,?,?,?)",(s['video'],s['title'],s['thumb'],int(time.time()),s['seconds'],s['artist'],genre)).lastrowid

def move(c,rid,step):
 """Sube (-1) o baja (1) un puesto. No mezcla las del administrador con las de los clientes."""
 r=c.execute('SELECT '+level()+' AS level FROM requests WHERE id=?',(rid,)).fetchone()
 group=rows(c,"SELECT id,COALESCE(pos,id) AS place FROM requests WHERE status='queued' AND "+level()+"=? ORDER BY "+ORDER,r['level'])
 ids=[x['id'] for x in group]; i=ids.index(rid); j=i+step
 if not 0<=j<len(ids): return False
 places=[x['place'] for x in group]; ids[i],ids[j]=ids[j],ids[i]
 # Puestos distintos y nunca mayores que antes: lo que se pida después sigue entrando al final.
 for k in range(len(places)-2,-1,-1): places[k]=min(places[k],places[k+1]-1)
 for x,place in zip(ids,places): c.execute('UPDATE requests SET pos=? WHERE id=?',(place,x))
 return True

def mine(c,phone):
 queue=[r['id'] for r in c.execute("SELECT id FROM requests WHERE status='queued' ORDER BY "+ORDER)]
 data=rows(c,'SELECT id,title,artist,thumb,status,created,dedication,note FROM requests WHERE phone=? ORDER BY id DESC LIMIT 30',phone)
 for x in data: x['position']=queue.index(x['id'])+1 if x['id'] in queue else None
 return data

def fila(c):
 """La que suena y las próximas, con quién pidió cada una. Con nombres: solo para el personal del bar."""
 queue=marked(rows(c,"SELECT r.id,r.title,r.artist,r.thumb,r.genre,r.mesa,r.status,r.created,r.dedication,r.asked_by,u.name,r.phone FROM requests r LEFT JOIN customers u ON u.phone=r.phone WHERE r.status IN ('playing','queued') ORDER BY r.status='playing' DESC,"+order('r.')))
 n=0
 for x in queue:
  if x['status']=='queued': n+=1; x['position']=n
  else: x['position']=0
 return queue
def panel(c):
 import rescate
 return {'health':rescate.health(c),'queue':fila(c),'autodj':on(c,'autodj'),'auto':radio.info(c),'history':rows(c,'SELECT title,mesa,action,actor,created FROM music_log ORDER BY id DESC LIMIT 200'),
  'playlist':rows(c,'SELECT video,title,artist FROM auto_songs ORDER BY created DESC'),'promos':rows(c,'SELECT id,text FROM promos ORDER BY id')}
