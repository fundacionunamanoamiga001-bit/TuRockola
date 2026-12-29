"""Género musical automático: biblioteca de YouTube guardada por género para cuando nadie pide canciones."""
import json, random, re, threading, time
import catalog

FRESH=259200        # cada género se renueva cada 3 días
RETRY=900           # espera tras un error de YouTube
KEEP=2592000        # lo que YouTube no vuelve a mostrar en 30 días sale de la biblioteca
BUDGET=DAILY=40            # búsquedas máximas al día: el resto de la cuota queda para los clientes
GENRES=[
 ('regueton','Reguetón',('reguetón éxitos video oficial','reguetón clásico video oficial','reguetón nuevo video oficial')),
 ('salsa','Salsa',('salsa éxitos video oficial','salsa romántica video oficial','salsa clásica Cali Colombia')),
 ('vallenato','Vallenato',('vallenato éxitos video oficial','vallenato romántico video oficial','vallenato clásico')),
 ('merengue','Merengue',('merengue éxitos video oficial','merengue clásico bailable','merengue dominicano video oficial')),
 ('bachata','Bachata',('bachata éxitos video oficial','bachata romántica video oficial','bachata clásica')),
 ('popular','Música popular colombiana',('música popular colombiana éxitos video oficial','música popular colombiana video oficial nuevo','popular colombiana cantina video oficial')),
 ('mexicano','Regional mexicano',('regional mexicano éxitos video oficial','rancheras video oficial','banda y norteño video oficial')),
 ('rock','Rock en español',('rock en español éxitos video oficial','rock en español clásicos','rock latino video oficial')),
 ('pop','Pop latino',('pop latino éxitos video oficial','pop en español video oficial','pop latino clásicos video oficial')),
 ('champeta','Champeta',('champeta éxitos video oficial','champeta urbana video oficial','champeta cartagenera')),
 ('electronica','Electrónica',('electronic dance music official video','guaracha electrónica video oficial','house music official video')),
 ('urbana','Música urbana',('música urbana colombiana video oficial','trap latino video oficial','urbano latino éxitos video oficial')),
 ('despecho','Despecho y cantina',('música de despecho video oficial','canciones de cantina despecho','despecho colombiano video oficial')),
 ('tropical','Música tropical',('música tropical bailable colombiana','cumbia colombiana éxitos','porro y cumbia video oficial')),
 ('baladas','Baladas románticas',('baladas románticas en español video oficial','baladas en español clásicas','baladas pop románticas video oficial')),
]
MIXES={'crossover':('Crossover',('regueton','salsa','vallenato','merengue','bachata','popular','champeta','tropical')),
 'todos':('Todos los géneros',tuple(g[0] for g in GENRES))}
NAMES={**{g[0]:g[1] for g in GENRES},**{k:v[0] for k,v in MIXES.items()}}
QUERIES={g[0]:g[2] for g in GENRES}
SKIP=re.compile(r'\b(mix|megamix|mezcla|karaoke|reacci[oó]n|reaction|enganchad[oa]s?|playlist|álbum completo|full album|recopilaci[oó]n|instrumental)\b',re.I)
wake=threading.Event()

def setup(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS auto_library(genre TEXT NOT NULL,video TEXT NOT NULL,title TEXT NOT NULL,artist TEXT NOT NULL,thumb TEXT NOT NULL,seconds INTEGER NOT NULL,hidden INTEGER NOT NULL DEFAULT 0,strikes INTEGER NOT NULL DEFAULT 0,seen INTEGER NOT NULL,PRIMARY KEY(genre,video));
 CREATE TABLE IF NOT EXISTS auto_genres(genre TEXT PRIMARY KEY,step INTEGER NOT NULL DEFAULT 0,updated INTEGER NOT NULL DEFAULT 0,retry INTEGER NOT NULL DEFAULT 0,error TEXT NOT NULL DEFAULT '');''')
 if 'genre' not in [r['name'] for r in c.execute('PRAGMA table_info(requests)')]: c.execute("ALTER TABLE requests ADD COLUMN genre TEXT NOT NULL DEFAULT ''")
 # Vacío = el DJ automático sigue usando su lista, como antes.
 c.execute("INSERT OR IGNORE INTO settings VALUES('auto_genre','')"); c.execute("INSERT OR IGNORE INTO settings VALUES('auto_searches','')")
 for g in QUERIES: c.execute('INSERT OR IGNORE INTO auto_genres(genre) VALUES(?)',(g,))

def rows(c,sql,*a): return [dict(r) for r in c.execute(sql,a)]
def value(c,k): return c.execute('SELECT value FROM settings WHERE key=?',(k,)).fetchone()[0]
def chosen(c): return value(c,'auto_genre')
def members(genre): return MIXES[genre][1] if genre in MIXES else (genre,) if genre in QUERIES else ()
USABLE='hidden=0 AND strikes<2 AND video NOT IN (SELECT video FROM blocked) AND video NOT IN (SELECT video FROM no_disponible)'
def info(c): return {'on':value(c,'autodj')=='1','genre':NAMES.get(chosen(c),'')}

def songs(c):
 """Canciones del género elegido. En las mezclas primero se sortea el género, para que suene variado."""
 options=[(g,rows(c,'SELECT video,title,artist,thumb,seconds FROM auto_library WHERE genre=? AND '+USABLE,g)) for g in members(chosen(c))]
 options=[x for x in options if x[1]]
 if not options: return [],''
 if len(options)>1:
  last=c.execute("SELECT genre FROM requests WHERE mesa='DJ' AND genre!='' ORDER BY id DESC LIMIT 1").fetchone()
  options=[x for x in options if not last or NAMES[x[0]]!=last['genre']] or options
 g,found=random.choice(options)
 return found,NAMES[g]

def strike(c,video):
 # Un video que falla dos veces en pantalla deja de sonar.
 c.execute('UPDATE auto_library SET strikes=strikes+1 WHERE video=?',(video,))

def usable(x):
 s,d,sn=x.get('status',{}),x.get('contentDetails',{}),x['snippet']; region=d.get('regionRestriction',{})
 if not s.get('embeddable') or s.get('privacyStatus','public')!='public' or sn.get('liveBroadcastContent','none')!='none': return False
 if d.get('contentRating',{}).get('ytRating')=='ytAgeRestricted': return False
 if 'CO' in region.get('blocked',[]) or ('allowed' in region and 'CO' not in region['allowed']): return False
 return 90<=catalog.seconds(d.get('duration'))<=480 and not SKIP.search(sn['title'])

def fetch(query,key,artist):
 found=catalog.api('search',{'part':'snippet','type':'video','videoEmbeddable':'true','videoSyndicated':'true','videoCategoryId':'10','regionCode':'CO','maxResults':50,'q':query,'key':key},catalog.SHARED)
 ids=[x['id']['videoId'] for x in found.get('items',[]) if 'videoId' in x.get('id',{})]
 if not ids: return []
 return [{'video':x['id'],'title':x['snippet']['title'][:250],'artist':artist(x['snippet'].get('channelTitle','')),'thumb':x['snippet']['thumbnails'].get('medium',{}).get('url',''),'seconds':catalog.seconds(x['contentDetails']['duration'])}
  for x in catalog.api('videos',{'part':'snippet,status,contentDetails','id':','.join(ids),'key':key}).get('items',[]) if usable(x)]

def spend(c):
 # La cuota de YouTube se reinicia a medianoche del Pacífico.
 day=str(int((time.time()-28800)//86400)); old,_,n=value(c,'auto_searches').partition(':'); n=int(n or 0) if old==day else 0
 if n>=DAILY: return False
 c.execute("UPDATE settings SET value=? WHERE key='auto_searches'",('%s:%d'%(day,n+1),)); return True

def pending(c):
 """El siguiente género de la selección que necesita canciones nuevas."""
 if value(c,'autodj')!='1': return None
 now=time.time(); group=members(chosen(c)); enough=12 if len(group)>1 else 45; late=None
 for g in group:
  s=c.execute('SELECT * FROM auto_genres WHERE genre=?',(g,)).fetchone()
  if s['retry']>now: continue
  n=c.execute('SELECT COUNT(*) FROM auto_library WHERE genre=? AND '+USABLE,(g,)).fetchone()[0]
  if n==0 or (n<enough and s['step']<len(QUERIES[g])): return dict(s)
  if now-s['updated']>FRESH: late=late or dict(s)
 return late

def load(db,key,artist,report):
 """Hace una sola búsqueda. Nunca se llama dentro de una transacción ni al cambiar de canción."""
 with db() as c:
  c.execute('BEGIN IMMEDIATE'); s=pending(c)
  if not s: return False
  if not spend(c): return False
 g=s['genre']; now=int(time.time())
 try: found=fetch(QUERIES[g][s['step']%len(QUERIES[g])],key,artist); error='' if found else 'YouTube no devolvió canciones de este género.'
 except Exception as e: found=[]; error=report(e)
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if not found: c.execute('UPDATE auto_genres SET error=?,retry=?,step=step+? WHERE genre=?',(error,now+RETRY*(1 if 'cuota' not in error else 12),1 if 'devolvió' in error else 0,g)); return True
  for x in found: c.execute('INSERT INTO auto_library(genre,video,title,artist,thumb,seconds,seen) VALUES(?,?,?,?,?,?,?) ON CONFLICT(genre,video) DO UPDATE SET title=excluded.title,artist=excluded.artist,thumb=excluded.thumb,seconds=excluded.seconds,strikes=0,seen=excluded.seen',(g,x['video'],x['title'],x['artist'],x['thumb'],x['seconds'],now))
  c.execute('DELETE FROM auto_library WHERE genre=? AND hidden=0 AND seen<?',(g,now-KEEP))
  c.execute("UPDATE auto_genres SET step=step+1,updated=?,retry=0,error='' WHERE genre=?",(now,g))
 return True

def start(round):
 def run():
  while True:
   try: round()
   except Exception as e: print('Biblioteca automática:',type(e).__name__,flush=True)
   wake.wait(60); wake.clear()
 threading.Thread(target=run,daemon=True).start()

def panel(c,key):
 genre=chosen(c); group=members(genre)
 cur=c.execute("SELECT title,artist,mesa,genre FROM requests WHERE status='playing' AND CAST(id AS TEXT)=?",(value(c,'current'),)).fetchone()
 counts={r['genre']:r['n'] for r in c.execute('SELECT genre,COUNT(*) AS n FROM auto_library WHERE '+USABLE+' GROUP BY genre')}
 errors=[r['error'] for r in c.execute("SELECT genre,error FROM auto_genres WHERE error!=''") if r['genre'] in group]
 return {'genre':genre,'name':NAMES.get(genre,''),'on':value(c,'autodj')=='1','paused':value(c,'paused')=='1','current':dict(cur) if cur else None,
  'queued':c.execute("SELECT COUNT(*) FROM requests WHERE status='queued'").fetchone()[0],
  'options':[{'key':k,'name':n} for k,n in NAMES.items()],'ready':sum(counts.get(g,0) for g in group),'empty':sum(not counts.get(g) for g in group),
  'error':'' if not errors else errors[0],'key_configured':bool(key),
  'songs':rows(c,'SELECT genre,video,title,artist,thumb FROM auto_library WHERE genre=? AND '+USABLE+' ORDER BY title COLLATE NOCASE',genre) if len(group)==1 else []}

def admin(c,d):
 action=d.get('action')
 if action=='save':
  if d.get('genre') not in NAMES and d.get('genre')!='': return 400,{'error':'Elige un género de la lista.'}
  c.execute("UPDATE settings SET value=? WHERE key='auto_genre'",(d['genre'],))
  for g in members(d['genre']): c.execute("UPDATE auto_genres SET retry=0 WHERE genre=? AND error NOT LIKE '%cuota%'",(g,))
 elif action=='toggle': c.execute("UPDATE settings SET value=? WHERE key='autodj'",('1' if d.get('on') is True else '0',))
 elif action=='remove': c.execute('UPDATE auto_library SET hidden=1 WHERE genre=? AND video=?',(str(d.get('genre')),str(d.get('video'))[:11]))
 else: return 400,{'error':'Acción no válida.'}
 return 200,{'ok':True}
