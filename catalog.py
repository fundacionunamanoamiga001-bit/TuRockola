"""Catálogo de canciones populares: solicitudes reales, destacadas del administrador y YouTube."""
import os, json, re, threading, time, urllib.parse, urllib.request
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

def api(path,params):
 with urllib.request.urlopen(API+'/'+path+'?'+urllib.parse.urlencode(params),timeout=12) as r: return json.load(r)

def youtube(kind,query,key,artist):
 """Solo devuelve videos que se pueden insertar, con duración de canción (no mezclas ni cortos)."""
 base={'part':'snippet,status,contentDetails','key':key}
 if kind=='chart': params=dict(base,chart='mostPopular',videoCategoryId='10',regionCode='CO',maxResults=30)
 else:
  found=api('search',{'part':'snippet','type':'video','videoEmbeddable':'true','videoSyndicated':'true','videoCategoryId':'10','regionCode':'CO','maxResults':30,'q':query,'key':key})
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
  WHERE phone IS NOT NULL AND status!='rejected' AND created>=? AND video NOT IN (SELECT video FROM blocked) GROUP BY video ORDER BY times DESC,MAX(id) DESC LIMIT ?""",since,limit)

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
