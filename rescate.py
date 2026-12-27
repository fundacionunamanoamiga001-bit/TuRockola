"""Canciones que YouTube no deja reproducir: se comprueban antes de sonar, se busca otra versión autorizada y, si no hay, la música sigue.
Nunca se esquiva una restricción: solo se usan videos que YouTube permite insertar y que son de una fuente autorizada."""
import json, os, re, threading, time, unicodedata
import catalog, multibar, music
COUNTRY='CO'; RECHECK=3600; DAY=86400
SEARCHES=int(os.environ.get('RESCUE_SEARCHES','10'))   # búsquedas de versiones al día en toda la plataforma: cada una gasta 100 de la cuota diaria de YouTube
SWAPS=2            # versiones distintas que se intentan por solicitud, como máximo
ERRORS={0:'el video no arrancó',2:'dirección de video no válida',5:'error del reproductor',100:'eliminado o privado',101:'el dueño no permite verlo fuera de YouTube',150:'el dueño no permite verlo fuera de YouTube',153:'YouTube no reconoció el sitio'}

def setup(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS no_disponible(video TEXT PRIMARY KEY,reason TEXT NOT NULL,at INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS music_fallas(id INTEGER PRIMARY KEY AUTOINCREMENT,request INTEGER NOT NULL,video TEXT NOT NULL,title TEXT NOT NULL,mesa TEXT NOT NULL,reason TEXT NOT NULL,result TEXT NOT NULL,other TEXT NOT NULL DEFAULT '',created INTEGER NOT NULL);
 CREATE INDEX IF NOT EXISTS fallas_request ON music_fallas(request);''')
 columns=[r['name'] for r in c.execute('PRAGMA table_info(requests)')]
 for name,kind in (('checked','INTEGER NOT NULL DEFAULT 0'),('swaps','INTEGER NOT NULL DEFAULT 0'),('note',"TEXT NOT NULL DEFAULT ''"),('note_at','INTEGER NOT NULL DEFAULT 0')):
  if name not in columns: c.execute('ALTER TABLE requests ADD COLUMN %s %s'%(name,kind))
 c.execute("INSERT OR IGNORE INTO settings VALUES('videos_checked','0')")
def setup_platform():
 with multibar.platform() as c:
  c.execute('CREATE TABLE IF NOT EXISTS versiones(video TEXT PRIMARY KEY,found TEXT NOT NULL,created INTEGER NOT NULL)')
  c.execute('CREATE TABLE IF NOT EXISTS versiones_cuota(day INTEGER PRIMARY KEY,n INTEGER NOT NULL)')

# ---------- qué dice YouTube de un video ----------
def problem(x):
 """Motivo por el que no se puede reproducir aquí, o ''."""
 s,d,sn=x.get('status',{}),x.get('contentDetails',{}),x.get('snippet',{}); region=d.get('regionRestriction',{})
 if s.get('privacyStatus','public')=='private': return 'el video es privado'
 if s.get('uploadStatus','processed') in ('deleted','failed','rejected'): return 'YouTube retiró el video'
 if not s.get('embeddable'): return 'el dueño no permite verlo fuera de YouTube'
 if COUNTRY in region.get('blocked',[]) or ('allowed' in region and COUNTRY not in region['allowed']): return 'está bloqueado en Colombia'
 if d.get('contentRating',{}).get('ytRating')=='ytAgeRestricted': return 'tiene restricción de edad'
 if sn.get('liveBroadcastContent')=='upcoming': return 'todavía no se ha estrenado'
 return ''
def consult(ids,key):
 """{video: ficha de YouTube}. Los que no vienen fueron eliminados o son privados. Hasta 50 por consulta, que gasta 1 de cuota."""
 out={}
 for i in range(0,len(ids),50):
  for x in catalog.api('videos',{'part':'snippet,status,contentDetails','id':','.join(ids[i:i+50]),'maxResults':50,'key':key}).get('items',[]): out[x['id']]=x
 return out
def reason_of(x): return problem(x) if x else 'el video fue eliminado o es privado'

# ---------- otra versión de la misma canción ----------
NOISE=set('oficial official video videoclip clip audio lyric lyrics letra letras hd hq 4k 1080p remastered remasterizado visualizer music musica feat ft con y e and the la el los las de del en records tv vevo topic canal prod by'.split())
OTHER=set('karaoke cover remix instrumental pista reaccion reaction tutorial live vivo concierto mix mezcla enganchado mashup slowed reverb nightcore 8d parodia acustico acoustic sped speed bachata salsa cumbia version versiones popurri'.split())
def words(v):
 v=unicodedata.normalize('NFKD',str(v)).encode('ascii','ignore').decode().lower(); return [w for w in re.split(r'[^a-z0-9]+',v) if w]
def same_song(title,artist,x):
 """¿El video x es la misma canción del mismo artista? Ante la duda, no."""
 all_=words(title); want={w for w in all_ if w not in NOISE}; who={w for w in words(artist) if w not in NOISE}
 have=set(words(x['snippet']['title'])); more=have|set(words(x['snippet'].get('channelTitle','')))
 song=want-who or want
 if not song or not song<=have: return False
 if any((w in have)!=(w in all_) for w in OTHER): return False      # ni en vivo por estudio, ni karaoke, ni una mezcla
 named=who&want or who                                               # si el canal no es del artista, manda lo que dice el título
 return bool(named) and bool(named&more) and len(named&more)*2>=len(named)
def allowed_source(artist,x):
 """Contenido con licencia registrada en YouTube, canal de la disquera o del propio artista."""
 channel=x['snippet'].get('channelTitle',''); who={w for w in words(artist) if w not in NOISE}
 return bool(x.get('contentDetails',{}).get('licensedContent')) or bool(re.search(r'(VEVO|\s-\sTopic)$',channel)) or bool(who) and who<=set(words(channel))
def rank(artist,seconds,x):
 channel=set(words(x['snippet'].get('channelTitle',''))); who={w for w in words(artist) if w not in NOISE}; t=set(words(x['snippet']['title']))
 return (not (who and who<=channel),not t&{'oficial','official'},abs(catalog.seconds(x['contentDetails'].get('duration'))-(seconds or 0)) if seconds else 0)
def good(title,artist,seconds,x):
 n=catalog.seconds(x.get('contentDetails',{}).get('duration'))
 return not problem(x) and n>45 and (n<=900 if not seconds else seconds*.55<=n<=seconds*1.7) and x['snippet'].get('liveBroadcastContent','none')=='none' and same_song(title,artist,x) and allowed_source(artist,x)
def card(x):
 return {'video':x['id'],'title':x['snippet']['title'][:250],'artist':music.artist(x['snippet'].get('channelTitle','')),'thumb':x['snippet'].get('thumbnails',{}).get('medium',{}).get('url',''),'seconds':catalog.seconds(x['contentDetails'].get('duration'))}
def spend():
 day=int((time.time()-28800)//DAY)   # la cuota de YouTube se reinicia a medianoche del Pacífico
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT n FROM versiones_cuota WHERE day=?',(day,)).fetchone()
  if r and r['n']>=SEARCHES: return False
  c.execute('INSERT INTO versiones_cuota VALUES(?,1) ON CONFLICT(day) DO UPDATE SET n=n+1',(day,)); return True
def version(r,skip,library,key,report):
 """La mejor versión disponible de la solicitud r, o None. Primero lo que ya se conoce; buscar en YouTube es lo último."""
 title,artist,seconds=r['title'],r['artist'],r['seconds']
 def best(ids):
  ids=[i for i in dict.fromkeys(ids) if i not in skip][:50]
  if not ids: return []
  return sorted((x for x in consult(ids,key).values() if good(title,artist,seconds,x)),key=lambda x:rank(artist,seconds,x))
 try:
  with multibar.platform() as c: old=c.execute('SELECT found,created FROM versiones WHERE video=?',(r['video'],)).fetchone()
  known=json.loads(old['found']) if old and time.time()-old['created']<(7*DAY if old['found']!='[]' else DAY) else None
  want=[w for w in words(title) if w not in NOISE]; near=[x['video'] for x in library if want and len(set(want)&set(words(x['title']+' '+x['artist'])))*2>=len(set(want))]
  found=best((known or [])+near)
  if not found and known is None and spend():
   seen=catalog.api('search',{'part':'snippet','type':'video','videoEmbeddable':'true','videoSyndicated':'true','regionCode':COUNTRY,'maxResults':20,'q':(' '.join(dict.fromkeys([w for w in words(artist) if w not in NOISE and w not in want]+want)))[:120],'key':key})
   ids=[x['id']['videoId'] for x in seen.get('items',[]) if 'videoId' in x.get('id',{})]; found=best(ids)
   with multibar.platform() as c: c.execute('INSERT OR REPLACE INTO versiones VALUES(?,?,?)',(r['video'],json.dumps([x['id'] for x in found][:5]),int(time.time())))
  return card(found[0]) if found else None
 except Exception as e: report(e); return None

# ---------- registro para el administrador ----------
def fault(c,r,reason,result,other=''):
 c.execute('INSERT INTO music_fallas(request,video,title,mesa,reason,result,other,created) VALUES(?,?,?,?,?,?,?,?)',(r['id'],r['video'],r['title'],r['mesa'],reason,result,other,int(time.time())))
 c.execute('DELETE FROM music_fallas WHERE id<=(SELECT MAX(id) FROM music_fallas)-5000')
def waiting(c,rid): return bool(rid) and bool(c.execute("SELECT 1 FROM music_fallas f JOIN requests r ON r.id=f.request AND r.video=f.video WHERE f.request=? AND f.result='en espera'",(rid,)).fetchone())
def health(c):
 now=int(time.time()); today=(now-18000)//DAY*DAY+18000; out={}
 for name,since in (('today',today),('week',today-6*DAY)):
  n=lambda sql:c.execute(sql,(since,)).fetchone()[0]
  out[name]={'played':n("SELECT COUNT(*) FROM requests WHERE status='done' AND started>=?"),'missing':n("SELECT COUNT(DISTINCT video) FROM music_fallas WHERE result NOT IN ('observada','en espera') AND created>=?"),
   'replaced':n("SELECT COUNT(*) FROM music_fallas WHERE result='reemplazada' AND created>=?"),'errors':n('SELECT COUNT(*) FROM music_fallas WHERE created>=?')}
 return {**out,'faults':[dict(r) for r in c.execute('SELECT title,mesa,reason,result,other,created FROM music_fallas ORDER BY id DESC LIMIT 60')]}

# ---------- revisión previa, sin esperar a que fallen ----------
def due(c):
 """Solicitudes en fila que llevan más de una hora sin comprobarse."""
 return [dict(r) for r in c.execute("SELECT * FROM requests WHERE status='queued' AND mesa!='DJ' AND MAX(checked,created)<? ORDER BY "+music.ORDER+' LIMIT 50',(int(time.time())-RECHECK,))]
def review(db,key):
 """Una vez al día repasa la música automática: aparta lo que ya no se puede ver y repone lo que volvió."""
 now=int(time.time())
 with db() as c:
  if now-int(c.execute("SELECT value FROM settings WHERE key='videos_checked'").fetchone()[0])<DAY: return
  ids=[r['video'] for r in c.execute('SELECT video FROM auto_library WHERE hidden=0 UNION SELECT video FROM auto_songs')][:1500]
  c.execute("UPDATE settings SET value=? WHERE key='videos_checked'",(str(now-DAY+3600),))   # si algo falla, se intenta en una hora
 found=consult(ids,key) if ids else {}
 if ids and not found: return   # una respuesta vacía completa no es creíble: no se aparta nada
 with db() as c:
  c.execute('BEGIN IMMEDIATE'); c.execute('DELETE FROM no_disponible')
  for i in ids:
   why=reason_of(found.get(i))
   if why: c.execute('INSERT OR REPLACE INTO no_disponible VALUES(?,?,?)',(i,why,now))
  c.execute("UPDATE settings SET value=? WHERE key='videos_checked'",(str(now),))
def start(round):
 def run():
  while True:
   try: round()
   except Exception as e: print('Revisión de canciones:',type(e).__name__,flush=True)
   time.sleep(float(os.environ.get('RESCUE_EVERY','20')))
 threading.Thread(target=run,daemon=True).start()
