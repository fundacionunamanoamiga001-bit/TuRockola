"""Catálogo de canciones populares: solicitudes reales, destacadas del administrador y YouTube."""
import datetime, http.client, os, json, re, sqlite3, threading, time, unicodedata, urllib.error, urllib.parse, urllib.request
API=os.environ.get('YOUTUBE_API_URL','https://www.googleapis.com/youtube/v3')   # solo cambia en las pruebas

TTL=86400          # cada categoría se consulta a YouTube máximo una vez al día (cuota)
RETRY=900
lock=threading.Lock()
SEED=[('Las más solicitadas','top',''),('Éxitos del momento','chart',''),
 ('Música popular colombiana','search','música popular colombiana éxitos video oficial'),('Vallenato','search','vallenato éxitos video oficial'),
 ('Reguetón','search','reguetón éxitos video oficial'),('Salsa','search','salsa éxitos video oficial'),('Merengue','search','merengue éxitos video oficial'),
 ('Bachata','search','bachata éxitos video oficial'),('Música romántica','search','música romántica en español video oficial'),
 ('Clásicos de siempre','search','clásicos en español de siempre video oficial')]

def setup(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,kind TEXT NOT NULL,query TEXT NOT NULL,position INTEGER NOT NULL,active INTEGER NOT NULL DEFAULT 1,cache TEXT NOT NULL DEFAULT '[]',updated INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS featured(category INTEGER NOT NULL,video TEXT NOT NULL,title TEXT NOT NULL,artist TEXT NOT NULL,thumb TEXT NOT NULL,seconds INTEGER NOT NULL,hidden INTEGER NOT NULL DEFAULT 0,created INTEGER NOT NULL,PRIMARY KEY(category,video));''')
 if not c.execute('SELECT 1 FROM categories').fetchone():
  for i,(name,kind,query) in enumerate(SEED): c.execute('INSERT INTO categories(name,kind,query,position) VALUES(?,?,?,?)',(name,kind,query,i))

def rows(c,sql,*a): return [dict(r) for r in c.execute(sql,a)]
def seconds(iso):
 m=re.fullmatch(r'P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?',iso or '')
 if not m: return 0
 d,h,mi,s=(int(v or 0) for v in m.groups())
 return d*86400+h*3600+mi*60+s

# ---- conexión con YouTube ----
# Google permite 100 búsquedas al día para toda la plataforma (las consultas de videos van en otra cuota, de 10.000). Por eso cada
# búsqueda se guarda y se comparte entre los bares, y cuando el día se agota no se insiste: se responde con lo que ya se conoce.
SHARED=72000       # una búsqueda automática (categorías, géneros) sirve a los demás bares durante 20 horas
ASKED=604800       # lo que busca una persona sirve 7 días
KEEP=2160000       # nada se conserva más de 25 días (YouTube permite 30)
PROBE=900          # agotada la cuota se vuelve a probar cada 15 minutos, por si Google la amplía
WAITS=(.5,1.5)     # pausas entre reintentos de una falla pasajera
closed=[0,None]    # hasta cuándo no buscar, y por qué
class Fault(Exception):
 """Falla de YouTube con su motivo. Nunca lleva la clave ni la dirección consultada."""
 def __init__(self,kind,code='',reason='',limit=''): super().__init__(kind); self.kind=kind; self.code=code; self.reason=reason; self.limit=limit
def fault(e):
 """'cuota' (se acabó por hoy), 'clave' (configuración), 'ocupado' o 'red' (pasajeras: se reintentan) u 'otro'."""
 if not isinstance(e,urllib.error.HTTPError): return Fault('red',reason=type(getattr(e,'reason',e)).__name__)
 reason=text=''
 try: d=json.load(e)['error']; text=str(d.get('message','')); reason=d['errors'][0]['reason']
 except Exception: pass
 limit=(re.search(r"limit '([^']{1,60})'",text) or ['',''])[1]
 if reason in ('quotaExceeded','dailyLimitExceeded') or 'per day' in limit.lower(): kind='cuota'
 elif reason in ('keyInvalid','keyExpired','badRequest','forbidden','accessNotConfigured','ipRefererBlocked'): kind='clave'
 elif e.code==429 or e.code>=500 or reason in ('rateLimitExceeded','userRateLimitExceeded'): kind='ocupado'
 else: kind='otro'
 return Fault(kind,e.code,reason,limit)
def reset():
 """Próximo reinicio de la cuota: medianoche en California (3:00 a. m. en Colombia, o 2:00 en su horario de verano)."""
 try:
  from zoneinfo import ZoneInfo; now=datetime.datetime.now(ZoneInfo('America/Los_Angeles')); return int((now+datetime.timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
 except Exception: return (int(time.time()-28800)//86400+1)*86400+28800
def reset_text(): return '%d:00 a. m.'%time.gmtime(reset()-18000).tm_hour
def plain(v): return ' '.join(re.findall(r'\w+',''.join(x for x in unicodedata.normalize('NFD',str(v).lower()) if not unicodedata.combining(x))))
def shelf():
 # Archivo aparte y prescindible: si se borra, solo se pierde lo guardado de YouTube. No entra en las copias de seguridad.
 import multibar
 c=sqlite3.connect(os.path.join(multibar.folder(),'busquedas.db'),timeout=5); c.execute('CREATE TABLE IF NOT EXISTS busquedas(key TEXT PRIMARY KEY,data TEXT NOT NULL,created INTEGER NOT NULL)'); return c
def saved(key,age):
 try:
  c=shelf()
  try: r=c.execute('SELECT data FROM busquedas WHERE key=? AND created>?',(key,int(time.time())-age)).fetchone()
  finally: c.close()
  return json.loads(r[0]) if r else None
 except Exception: return None   # lo guardado es una ayuda: si falla, se consulta a YouTube
def prune():
 try:
  c=shelf()
  try:
   with c: c.execute('DELETE FROM busquedas WHERE created<?',(int(time.time())-KEEP,))
  finally: c.close()
 except Exception as e: print('Búsquedas guardadas:',type(e).__name__,flush=True)
def save(key,data):
 try:
  c=shelf()
  try:
   with c: c.execute('DELETE FROM busquedas WHERE created<?',(int(time.time())-KEEP,)); c.execute('INSERT OR REPLACE INTO busquedas VALUES(?,?,?)',(key,json.dumps(data,ensure_ascii=False),int(time.time())))
  finally: c.close()
 except Exception as e: print('Búsquedas guardadas:',type(e).__name__,flush=True)
def api(path,params,keep=0):
 """Consulta a YouTube. Reintenta las fallas pasajeras. Con keep, una búsqueda igual y reciente no se repite."""
 key=json.dumps([path,sorted((k,plain(v) if k=='q' else str(v)) for k,v in params.items() if k!='key')],ensure_ascii=False) if keep else ''
 old=saved(key,keep) if keep else None
 if old: return old
 if path=='search' and closed[0]>time.time():
  old=saved(key,KEEP) if keep else None
  if old: return old
  raise Fault(*closed[1])
 began=time.time()
 for wait in (*WAITS,None):
  try:
   with urllib.request.urlopen(API+'/'+path+'?'+urllib.parse.urlencode(params),timeout=8) as r: data=json.load(r)
   break
  except (OSError,ValueError,http.client.HTTPException) as e: bad=fault(e)
  if bad.kind=='cuota' and path=='search': closed[:]=[min(reset(),time.time()+PROBE),(bad.kind,bad.code,bad.reason,bad.limit)]
  if bad.kind not in ('red','ocupado') or wait is None or time.time()-began>9:
   old=saved(key,KEEP) if keep else None   # mejor lo de hace unos días que nada
   if old: return old
   raise bad
  time.sleep(wait)
 if keep and data.get('items'): save(key,{'items':[{'id':x.get('id',{}),'snippet':{'title':x.get('snippet',{}).get('title',''),'thumbnails':{'medium':x.get('snippet',{}).get('thumbnails',{}).get('medium',{})}}} for x in data['items']]})
 return data
def known(c,q,limit=15):
 """Canciones que este bar ya conoce y coinciden con lo buscado, para cuando YouTube no responde. Se verifican como siempre al pedirlas."""
 want=set(plain(q).split()); found={}
 if not want: return []
 skip={r[0] for r in c.execute('SELECT video FROM blocked UNION SELECT video FROM no_disponible')}
 pool=rows(c,"SELECT video,title,artist,thumb FROM requests WHERE status!='rejected' AND title!='Canción no disponible' ORDER BY id DESC LIMIT 5000")+rows(c,'SELECT video,title,artist,thumb FROM featured WHERE hidden=0')+rows(c,'SELECT video,title,artist,thumb FROM auto_library WHERE hidden=0 AND strikes<2')
 for r in rows(c,'SELECT cache FROM categories'): pool+=json.loads(r['cache'])
 for x in pool:
  if x['video'] in skip or x['video'] in found or not x['title']: continue
  hit=len(want&set(plain(x['title']+' '+(x.get('artist') or '')).split()))/len(want)
  if hit>=.6: found[x['video']]=(hit,{'video':x['video'],'title':x['title'],'thumb':x['thumb']})
 return [x for _,x in sorted(found.values(),key=lambda p:-p[0])[:limit]]

def youtube(kind,query,key,artist):
 """Solo devuelve videos que se pueden insertar, con duración de canción (no mezclas ni cortos)."""
 base={'part':'snippet,status,contentDetails','key':key}
 if kind=='chart': params=dict(base,chart='mostPopular',videoCategoryId='10',regionCode='CO',maxResults=30)
 else:
  found=api('search',{'part':'snippet','type':'video','videoEmbeddable':'true','videoSyndicated':'true','videoCategoryId':'10','regionCode':'CO','maxResults':30,'q':query,'key':key},SHARED)
  ids=[x['id']['videoId'] for x in found.get('items',[]) if 'videoId' in x.get('id',{})]
  if not ids: return []
  params=dict(base,id=','.join(ids))
 out=[]
 for x in api('videos',params).get('items',[]):
  length=seconds(x.get('contentDetails',{}).get('duration'))
  if not x.get('status',{}).get('embeddable') or not 90<=length<=600: continue
  s=x['snippet']
  out.append({'video':x['id'],'title':s['title'][:250],'artist':artist(s.get('channelTitle','')),'thumb':s['thumbnails'].get('medium',{}).get('url',''),'seconds':length})
 return out[:24]

def categories(c,all_=False):
 return rows(c,'SELECT id,name,kind,active FROM categories '+('' if all_ else 'WHERE active=1 ')+'ORDER BY position,id')

def top(c,since=0,limit=24):
 return rows(c,"""SELECT video,MAX(title) AS title,MAX(artist) AS artist,MAX(thumb) AS thumb,MAX(seconds) AS seconds,COUNT(*) AS times FROM requests
  WHERE phone IS NOT NULL AND status!='rejected' AND title!='Canción no disponible' AND created>=? AND video NOT IN (SELECT video FROM blocked) GROUP BY video ORDER BY times DESC,MAX(id) DESC LIMIT ?""",since,limit)

def songs(db,cid,key,artist,report):
 with db() as c:
  cat=c.execute('SELECT * FROM categories WHERE id=?',(cid,)).fetchone()
 if not cat: return None
 error=''
 if cat['kind']!='top' and key and time.time()-cat['updated']>TTL:
  with lock:
   with db() as c: cat=c.execute('SELECT * FROM categories WHERE id=?',(cid,)).fetchone()
   if time.time()-cat['updated']>TTL:
    try: data=json.dumps(youtube(cat['kind'],cat['query'],key,artist),ensure_ascii=False); stamp=int(time.time())
    except Exception as e: error=report(e); data=cat['cache']; stamp=int(time.time())-TTL+RETRY
    with db() as c:
     c.execute('UPDATE categories SET cache=?,updated=? WHERE id=?',(data,stamp,cid)); cat=c.execute('SELECT * FROM categories WHERE id=?',(cid,)).fetchone()
 with db() as c:
  # Destacadas primero; las ocultas y las bloqueadas no se muestran.
  chosen=rows(c,'SELECT video,title,artist,thumb,seconds FROM featured WHERE category=? AND hidden=0 ORDER BY created DESC',cid)
  for x in chosen: x['featured']=True
  skip={r['video'] for r in c.execute('SELECT video FROM featured WHERE category=?',(cid,))}|{r['video'] for r in c.execute('SELECT video FROM blocked')}
  base=top(c) if cat['kind']=='top' else json.loads(cat['cache'])
  blocked={r['video'] for r in c.execute('SELECT video FROM blocked')}
 items=[x for x in chosen if x['video'] not in blocked]+[x for x in base if x['video'] not in skip]
 return {'items':items,'error':error if not items else ''}

def admin(c,d,info,artist):
 """Cambios del panel. info son los datos ya verificados del video (solo para destacar)."""
 action=d.get('action'); cid=d.get('id') if type(d.get('id')) is int else 0
 cat=c.execute('SELECT * FROM categories WHERE id=?',(cid,)).fetchone()
 name=' '.join(str(d.get('name','')).split())[:40]
 if action=='add':
  if len(name)<3: return 400,{'error':'Escribe el nombre de la categoría.'}
  if c.execute('SELECT COUNT(*) FROM categories').fetchone()[0]>=20: return 400,{'error':'Máximo 20 categorías.'}
  c.execute("INSERT INTO categories(name,kind,query,position) VALUES(?,'search',?,(SELECT COALESCE(MAX(position),0)+1 FROM categories))",(name,name+' éxitos video oficial'))
  return 200,{'ok':True}
 if not cat: return 404,{'error':'Categoría no encontrada.'}
 if action=='rename':
  if len(name)<3: return 400,{'error':'Escribe el nombre de la categoría.'}
  c.execute('UPDATE categories SET name=? WHERE id=?',(name,cid))
 elif action=='toggle': c.execute('UPDATE categories SET active=1-active WHERE id=?',(cid,))
 elif action=='up':
  order=[x['id'] for x in categories(c,True)]; i=order.index(cid)
  if i: order[i-1],order[i]=order[i],order[i-1]
  for n,x in enumerate(order): c.execute('UPDATE categories SET position=? WHERE id=?',(n,x))
 elif action=='feature':
  c.execute('INSERT OR REPLACE INTO featured VALUES(?,?,?,?,?,?,0,?)',(cid,d['video'],info['title'],info['artist'],info['thumb'],info['seconds'],int(time.time())))
 elif action=='remove':
  video=str(d.get('video',''))[:11]
  # Una destacada se borra; una automática queda oculta para que no reaparezca.
  if not c.execute('DELETE FROM featured WHERE category=? AND video=? AND hidden=0',(cid,video)).rowcount:
   c.execute("INSERT OR REPLACE INTO featured VALUES(?,?,'','','',0,1,?)",(cid,video,int(time.time())))
 else: return 400,{'error':'Acción no válida.'}
 return 200,{'ok':True}
