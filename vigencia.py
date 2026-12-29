"""Los datos de YouTube que guarda un bar (título, canal, miniatura y duración) nunca pasan de 30 días sin comprobarse.
Cada uno se vuelve a consultar antes; si YouTube ya no lo entrega, se borra. No toca créditos, solicitudes, cuentas ni ventas."""
import json, time
import catalog, music, rescate

AGE=20*86400       # se renueva a los 20 días: con las 7 copias de seguridad diarias, ninguna guarda datos de más de 30
BATCH=1000         # videos por bar en cada pasada: 20 consultas, de una cuota de 10.000 al día
GONE='Canción no disponible'

def setup(c):
 c.execute('CREATE TABLE IF NOT EXISTS datos_youtube(video TEXT PRIMARY KEY,checked INTEGER NOT NULL)')
 c.execute("INSERT OR IGNORE INTO settings VALUES('youtube_renewed','0')"); c.execute('CREATE INDEX IF NOT EXISTS requests_video ON requests(video)')

def due(c,now):
 """Videos con datos guardados que llevan 20 días sin comprobarse, primero los más atrasados."""
 seen={r['video']:r['checked'] for r in c.execute('SELECT video,checked FROM datos_youtube')}; oldest={}
 def add(video,when):
  if video: oldest[video]=min(when,oldest.get(video,when))
 for sql in ("SELECT video,MIN(created) FROM requests WHERE title!='%s' GROUP BY video"%GONE,'SELECT video,created FROM auto_songs','SELECT video,created FROM featured WHERE hidden=0','SELECT video,0 FROM favorites',"SELECT video,MIN(created) FROM music_fallas WHERE title!='%s' GROUP BY video"%GONE):
  for r in c.execute(sql): add(r[0],r[1])
 for r in c.execute('SELECT video,seen FROM auto_library WHERE hidden=0'): add(r[0],r[1])
 for r in c.execute('SELECT cache FROM categories'):
  for x in json.loads(r['cache']): add(x['video'],0)
 late=sorted((max(when,seen.get(v,0)),v) for v,when in oldest.items())
 return [v for when,v in late if when<now-AGE][:BATCH]

def renew(c,found,ids,now):
 """found: {video: ficha}. Lo que sigue en YouTube se actualiza; de lo demás se borran los datos."""
 cards={v:rescate.card(x) for v,x in found.items()}
 for v in ids:
  x=cards.get(v)
  if x:
   for table in ('requests','auto_songs','auto_library','featured'): c.execute('UPDATE %s SET title=?,artist=?,thumb=? WHERE video=?%s'%(table,' AND hidden=0' if table in ('auto_library','featured') else ''),(x['title'],x['artist'],x['thumb'],v))
   c.execute('UPDATE favorites SET title=?,thumb=? WHERE video=?',(x['title'],x['thumb'],v)); c.execute('UPDATE music_fallas SET title=? WHERE video=?',(x['title'],v)); c.execute('INSERT OR REPLACE INTO datos_youtube VALUES(?,?)',(v,now))
  else:
   # La solicitud queda en el historial con su mesa, su fecha y su crédito, pero sin datos del video.
   c.execute("UPDATE requests SET title=?,artist='',thumb='' WHERE video=? AND status NOT IN ('queued','playing')",(GONE,v)); c.execute('UPDATE music_fallas SET title=? WHERE video=?',(GONE,v))
   for table in ('auto_songs','auto_library','favorites'): c.execute('DELETE FROM %s WHERE video=?'%table,(v,))
   c.execute('DELETE FROM featured WHERE video=? AND hidden=0',(v,)); c.execute('DELETE FROM datos_youtube WHERE video=?',(v,))
 gone=set(ids)-set(cards)
 for r in c.execute('SELECT id,cache FROM categories').fetchall():
  old=json.loads(r['cache']); new=[{**x,**{k:cards[x['video']][k] for k in ('title','artist','thumb')}} if x['video'] in cards else x for x in old if x['video'] not in gone]
  if new!=old: c.execute('UPDATE categories SET cache=? WHERE id=?',(json.dumps(new,ensure_ascii=False),r['id']))
 # Los registros que copian el título siguen al de su solicitud.
 c.execute('UPDATE music_log SET title=(SELECT title FROM requests WHERE id=music_log.request) WHERE created<? AND EXISTS(SELECT 1 FROM requests WHERE id=music_log.request AND title!=music_log.title)',(now-AGE,))
 c.execute("UPDATE music_fallas SET other='' WHERE other!='' AND created<?",(now-AGE,))

def review(db,key):
 """Una pasada al día por bar. Si YouTube falla, se intenta en una hora y no se borra nada."""
 now=int(time.time())
 with db() as c:
  if now-int(c.execute("SELECT value FROM settings WHERE key='youtube_renewed'").fetchone()[0])<86400: return
  ids=due(c,now); c.execute("UPDATE settings SET value=? WHERE key='youtube_renewed'",(str(now-86400+3600),))
 for i in range(0,len(ids),50):
  part=ids[i:i+50]; found=rescate.consult(part,key)
  if not found and len(part)>1: return   # una respuesta vacía para varios a la vez no es creíble
  with db() as c: c.execute('BEGIN IMMEDIATE'); renew(c,found,part,now)
 with db() as c: c.execute("UPDATE settings SET value=? WHERE key='youtube_renewed'",(str(now if len(ids)<BATCH else now-86400+3600),))

def clean_platform():
 """Lo compartido entre bares: búsquedas guardadas y versiones conocidas."""
 import multibar
 catalog.prune()
 with multibar.platform() as c: c.execute('DELETE FROM versiones WHERE created<?',(int(time.time())-AGE,))
