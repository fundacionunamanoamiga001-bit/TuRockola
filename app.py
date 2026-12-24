import os, sys, html, json, sqlite3, secrets, hashlib, hmac, time, urllib.request, urllib.parse, urllib.error, threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from http.cookies import SimpleCookie
from pathlib import Path
ROOT=Path(__file__).resolve().parent
DB=os.environ.get('DB_PATH',str(ROOT/'rockola.db'))
# Se quitan espacios y comillas que suelen colarse al pegar la clave.
KEY=os.environ.get('YOUTUBE_API_KEY','').strip().strip('"\'').strip()
PASSWORD=os.environ.get('ADMIN_PASSWORD','')
SECURE=os.environ.get('COOKIE_SECURE','0')=='1'
if len(PASSWORD)<8: raise SystemExit('Configura ADMIN_PASSWORD con al menos 8 caracteres.')
def db():
 c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row; return c
with db() as c:
 c.executescript('''CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY AUTOINCREMENT,video TEXT NOT NULL,title TEXT NOT NULL,thumb TEXT NOT NULL,mesa TEXT NOT NULL,status TEXT NOT NULL,created INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,expires INTEGER); CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT); CREATE TABLE IF NOT EXISTS blocked(video TEXT PRIMARY KEY);''')
 c.execute("INSERT OR IGNORE INTO settings VALUES('current','')")
 c.execute("INSERT OR IGNORE INTO settings VALUES('approval','1')")
 c.execute("INSERT OR IGNORE INTO settings VALUES('room','TuRockola')")
lock=threading.Lock(); attempts={}; searches={}
def setting(c,k): return c.execute('SELECT value FROM settings WHERE key=?',(k,)).fetchone()[0]
def setval(c,k,v): c.execute('UPDATE settings SET value=? WHERE key=?',(v,k))
def clean(row): return dict(row) if row else None
def nextsong(c):
 r=c.execute("SELECT id FROM requests WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
 if r:
  c.execute("UPDATE requests SET status='playing' WHERE id=?",(r['id'],)); setval(c,'current',str(r['id']))
 else: setval(c,'current','')
def advance(c):
 cur=setting(c,'current')
 if cur: c.execute("UPDATE requests SET status='done' WHERE id=?",(cur,))
 nextsong(c)
class YouTubeError(Exception):
 def __init__(self,status,message): super().__init__(message); self.status=status; self.message=message
def yt_message(code,reason):
 r=reason.lower()
 if 'quota' in r or 'dailylimit' in r: return 429,'Se agotó la cuota diaria de YouTube. Se renueva a medianoche, hora del Pacífico.'
 if code==429 or 'ratelimit' in r: return 429,'YouTube recibió demasiadas consultas. Espera un momento e intenta de nuevo.'
 if r in ('api_key_invalid','keyinvalid','keyexpired','api_key_expired'): return 502,'La clave de YouTube no es válida o venció.'
 if r in ('accessnotconfigured','service_disabled'): return 502,'YouTube Data API v3 no está habilitada en el proyecto de Google de esta clave.'
 if r.startswith('api_key_') or r=='iprefererblocked': return 502,'Las restricciones de la clave de YouTube bloquean este servidor.'
 if code==401: return 502,'El valor configurado no es una clave de API que YouTube acepte. Crea una clave de API estándar (empieza por AIza).'
 if code==400: return 502,'YouTube rechazó la consulta (error 400). Revisa la clave.'
 if code==403: return 502,'YouTube negó el acceso (error 403). Revisa la clave y sus permisos.'
 return 502,'YouTube no respondió correctamente. Intenta de nuevo.'
def yt_get(resource,params):
 # La clave viaja en un encabezado para que nunca aparezca en una URL.
 req=urllib.request.Request('https://www.googleapis.com/youtube/v3/'+resource+'?'+urllib.parse.urlencode(params),headers={'X-goog-api-key':KEY,'Accept':'application/json'})
 try:
  with urllib.request.urlopen(req,timeout=12) as r: return json.load(r)
 except urllib.error.HTTPError as e:
  reason=detail=''
  try:
   err=json.load(e)['error']; detail=str(err.get('message',''))
   # details[].reason (p. ej. API_KEY_INVALID) es más preciso que errors[].reason (badRequest).
   for x in list(err.get('details',[]))+list(err.get('errors',[])):
    if x.get('reason'): reason=str(x['reason']); break
  except Exception: pass
  if KEY: detail=detail.replace(KEY,'[oculta]')
  print('YouTube %s: HTTP %s reason=%s message=%s'%(resource,e.code,reason or '-',detail[:300]),file=sys.stderr,flush=True)
  raise YouTubeError(*yt_message(e.code,reason))
 except (OSError,ValueError) as e:
  print('YouTube %s: fallo de conexión (%s)'%(resource,type(e).__name__),file=sys.stderr,flush=True)
  raise YouTubeError(502,'No se pudo conectar con YouTube. Intenta de nuevo.')
def yt(q):
 data=yt_get('search',{'part':'snippet','type':'video','videoEmbeddable':'true','videoSyndicated':'true','maxResults':15,'q':q})
 # search.list entrega los títulos con entidades HTML (&amp;, &#39;).
 return [{'video':x['id']['videoId'],'title':html.unescape(x['snippet']['title']),'thumb':x['snippet']['thumbnails'].get('medium',{}).get('url','')} for x in data.get('items',[]) if 'videoId' in x.get('id',{})]
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a): pass
 def send(self,status,data,ctype='application/json; charset=utf-8',cookie=None):
  raw=json.dumps(data,ensure_ascii=False).encode() if ctype.startswith('application/json') else data
  self.send_response(status); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(raw))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','strict-origin-when-cross-origin'); self.send_header('X-Frame-Options','DENY')
  if cookie: self.send_header('Set-Cookie',cookie)
  self.end_headers(); self.wfile.write(raw)
 def auth(self):
  try:
   ck=SimpleCookie(self.headers.get('Cookie','')); token=ck['session'].value
   with db() as c: return bool(c.execute('SELECT 1 FROM sessions WHERE token=? AND expires>?',(token,int(time.time()))).fetchone())
  except (KeyError,ValueError): return False
 def do_GET(self):
  u=urllib.parse.urlparse(self.path); p=u.path; args=urllib.parse.parse_qs(u.query)
  if p in ('/','/admin','/player'):
   return self.send(200,(ROOT/'index.html').read_bytes(),'text/html; charset=utf-8')
  if p=='/api/state':
   with db() as c:
    cur=setting(c,'current'); rows=[dict(r) for r in c.execute("SELECT id,video,title,thumb,mesa,status FROM requests WHERE status IN ('queued','pending','playing') ORDER BY id")]
    admin=self.auth(); rows=[r for r in rows if admin or r['status']!='pending']
    return self.send(200,{'admin':admin,'room':setting(c,'room'),'approval':setting(c,'approval')=='1','current':cur,'requests':rows,'key_configured':bool(KEY)})
  if p=='/api/search':
   q=args.get('q',[''])[0].strip()[:120]
   if len(q)<2: return self.send(400,{'error':'Escribe al menos dos caracteres.'})
   if not KEY: return self.send(503,{'error':'Falta configurar YOUTUBE_API_KEY en el servidor.'})
   ip=self.client_address[0]; now=time.time()
   with lock:
    old=searches.get(ip,[]); old=[t for t in old if now-t<60]; searches[ip]=old
    if len(old)>=12: return self.send(429,{'error':'Demasiadas búsquedas. Espera un minuto.'})
    old.append(now)
   try: return self.send(200,{'items':yt(q)})
   except YouTubeError as e: return self.send(e.status,{'error':e.message})
  return self.send(404,{'error':'No encontrado'})
 def do_POST(self):
  p=urllib.parse.urlparse(self.path).path
  # JSON-only requests prevent cross-site form submissions; no CORS is enabled.
  if not self.headers.get('Content-Type','').startswith('application/json'): return self.send(415,{'error':'Se requiere JSON'})
  try:
   n=int(self.headers.get('Content-Length','0'))
   if n>8192 or n<0: raise ValueError()
   d=json.loads(self.rfile.read(n)); assert isinstance(d,dict)
  except Exception: return self.send(400,{'error':'Solicitud inválida'})
  if p=='/api/login':
   ip=self.client_address[0]; now=time.time()
   with lock:
    a=[t for t in attempts.get(ip,[]) if now-t<300]; attempts[ip]=a
    if len(a)>=10: return self.send(429,{'error':'Espera cinco minutos.'})
    if not hmac.compare_digest(str(d.get('password','')).encode(),PASSWORD.encode()):
     a.append(now); return self.send(403,{'error':'Contraseña incorrecta'})
    attempts.pop(ip,None)
   token=secrets.token_urlsafe(32)
   with db() as c:
    c.execute('DELETE FROM sessions WHERE expires<?',(int(now),)); c.execute('INSERT INTO sessions VALUES(?,?)',(token,int(now)+43200))
   return self.send(200,{'ok':True},cookie='session='+token+'; Path=/; HttpOnly; SameSite=Strict; Max-Age=43200'+('; Secure' if SECURE else ''))
  if p=='/api/request':
   video=str(d.get('video','')); mesa=str(d.get('mesa','')).strip()[:24]
   import re
   if not re.fullmatch(r'[A-Za-z0-9_-]{11}',video) or not mesa: return self.send(400,{'error':'Video o mesa inválidos'})
   if not KEY: return self.send(503,{'error':'Falta configurar YouTube.'})
   # Verify metadata and embedding availability on the server, not from client input.
   try:
    items=yt_get('videos',{'part':'snippet,status','id':video}).get('items',[])
    if not items or not items[0]['status'].get('embeddable'): return self.send(400,{'error':'Video no disponible para insertar.'})
    x=items[0]['snippet']; title=x['title'][:250]; thumb=x['thumbnails'].get('medium',{}).get('url','')
   except YouTubeError as e: return self.send(e.status,{'error':e.message})
   except Exception: return self.send(502,{'error':'No se pudo verificar el video.'})
   with db() as c:
    c.execute('BEGIN IMMEDIATE')
    if c.execute('SELECT 1 FROM blocked WHERE video=?',(video,)).fetchone(): return self.send(403,{'error':'Video bloqueado por el administrador.'})
    if c.execute("SELECT 1 FROM requests WHERE video=? AND status IN ('pending','queued','playing')",(video,)).fetchone(): return self.send(409,{'error':'Esta canción ya está solicitada.'})
    if c.execute("SELECT count(*) FROM requests WHERE mesa=? AND status IN ('pending','queued','playing')",(mesa,)).fetchone()[0]>=3: return self.send(429,{'error':'Máximo tres solicitudes activas por mesa.'})
    if c.execute("SELECT count(*) FROM requests WHERE status IN ('pending','queued','playing')").fetchone()[0]>=100: return self.send(429,{'error':'La fila está llena.'})
    status='pending' if setting(c,'approval')=='1' else 'queued'
    c.execute('INSERT INTO requests(video,title,thumb,mesa,status,created) VALUES(?,?,?,?,?,?)',(video,title,thumb,mesa,status,int(time.time())))
   return self.send(200,{'ok':True,'status':status})
  if not self.auth(): return self.send(401,{'error':'Inicia sesión como administrador.'})
  with db() as c:
   c.execute('BEGIN IMMEDIATE')
   if p=='/api/logout':
    ck=SimpleCookie(self.headers.get('Cookie','')); c.execute('DELETE FROM sessions WHERE token=?',(ck['session'].value,)); return self.send(200,{'ok':True},cookie='session=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict')
   if p=='/api/settings':
    if 'approval' in d: setval(c,'approval','1' if d['approval'] else '0')
    if 'room' in d: setval(c,'room',str(d['room']).strip()[:60] or 'TuRockola')
   elif p=='/api/control':
    action=d.get('action'); rid=d.get('id'); cur=setting(c,'current')
    r=c.execute('SELECT * FROM requests WHERE id=?',(rid,)).fetchone() if rid else None
    if action=='approve' and r and r['status']=='pending': c.execute("UPDATE requests SET status='queued' WHERE id=?",(rid,))
    elif action=='reject' and r and r['status'] in ('pending','queued'): c.execute("UPDATE requests SET status='rejected' WHERE id=?",(rid,))
    elif action=='block' and r:
     c.execute('INSERT OR IGNORE INTO blocked VALUES(?)',(r['video'],)); c.execute("UPDATE requests SET status='rejected' WHERE video=? AND status IN ('pending','queued')",(r['video'],))
     if str(r['id'])==cur: advance(c)
    elif action=='next': advance(c)
    elif action=='start' and not cur: nextsong(c)
    elif action=='finish' and str(rid)==cur and cur: advance(c)
    elif action=='priority' and r and r['status']=='queued':
     c.execute("UPDATE requests SET status='pending' WHERE id=?",(rid,))
     # Put selected track next by reordering queued IDs via separate priority column is not implemented.
     c.execute("UPDATE requests SET status='queued' WHERE id=?",(rid,))
     return self.send(400,{'error':'Acción no disponible'})
    else: return self.send(400,{'error':'Acción no válida para esta solicitud.'})
   else: return self.send(404,{'error':'No encontrado'})
  return self.send(200,{'ok':True})
if __name__=='__main__':
 print('TuRockola: http://localhost:'+os.environ.get('PORT','8000'),flush=True)
 ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8000'))),Handler).serve_forever()
