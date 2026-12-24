import os, re, json, sqlite3, secrets, hashlib, hmac, time, urllib.request, urllib.parse, threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from http.cookies import SimpleCookie
from pathlib import Path
ROOT=Path(__file__).resolve().parent
DB=os.environ.get('DB_PATH',str(ROOT/'rockola.db'))
KEY=os.environ.get('YOUTUBE_API_KEY','')
PASSWORD=os.environ.get('ADMIN_PASSWORD','')
SECURE=os.environ.get('COOKIE_SECURE','0')=='1'
if len(PASSWORD)<8: raise SystemExit('Configura ADMIN_PASSWORD con al menos 8 caracteres.')
def db():
 c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row; return c
with db() as c:
 c.executescript('''CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY AUTOINCREMENT,video TEXT NOT NULL,title TEXT NOT NULL,thumb TEXT NOT NULL,mesa TEXT NOT NULL,status TEXT NOT NULL,created INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,expires INTEGER); CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT); CREATE TABLE IF NOT EXISTS blocked(video TEXT PRIMARY KEY); CREATE TABLE IF NOT EXISTS customers(phone TEXT PRIMARY KEY,created INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS devices(id INTEGER PRIMARY KEY AUTOINCREMENT,token TEXT UNIQUE NOT NULL,phone TEXT NOT NULL,status TEXT NOT NULL,created INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS credits(id INTEGER PRIMARY KEY AUTOINCREMENT,phone TEXT NOT NULL,delta INTEGER NOT NULL,reason TEXT NOT NULL,request INTEGER,created INTEGER NOT NULL);''')
 # Bases creadas antes de los créditos: se agrega la columna sin borrar datos.
 if 'phone' not in [r['name'] for r in c.execute('PRAGMA table_info(requests)')]: c.execute('ALTER TABLE requests ADD COLUMN phone TEXT')
 c.execute("INSERT OR IGNORE INTO settings VALUES('current','')")
 c.execute("INSERT OR IGNORE INTO settings VALUES('approval','1')")
 c.execute("INSERT OR IGNORE INTO settings VALUES('room','TuRockola')")
lock=threading.Lock(); attempts={}; searches={}; signups={}
DEVICE_AGE=31536000
ON_RAILWAY=bool(os.environ.get('RAILWAY_ENVIRONMENT'))
def phone_number(v):
 v=str(v).strip()
 if not re.fullmatch(r'\+?[0-9 ()-]{10,20}',v): return ''
 n=re.sub(r'\D','',v)
 if len(n)==10 and n.startswith('3'): n='57'+n  # celular colombiano sin indicativo
 return n if 11<=len(n)<=15 else ''
def digest(token): return hashlib.sha256(token.encode()).hexdigest()
def balance(c,phone): return c.execute('SELECT COALESCE(SUM(delta),0) FROM credits WHERE phone=?',(phone,)).fetchone()[0]
def movement(c,phone,delta,reason,request=None):
 c.execute('INSERT INTO credits(phone,delta,reason,request,created) VALUES(?,?,?,?,?)',(phone,delta,reason,request,int(time.time())))
def refund(c,where,value):
 # Devuelve el crédito de canciones que aún no sonaban; llamar antes de rechazarlas.
 for r in c.execute("SELECT id,phone FROM requests WHERE status IN ('pending','queued') AND phone IS NOT NULL AND "+where+"=?",(value,)).fetchall():
  movement(c,r['phone'],1,'devolución',r['id'])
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
def yt(q):
 p=urllib.parse.urlencode({'part':'snippet','type':'video','videoEmbeddable':'true','videoSyndicated':'true','maxResults':15,'q':q,'key':KEY})
 with urllib.request.urlopen('https://www.googleapis.com/youtube/v3/search?'+p,timeout=12) as r: data=json.load(r)
 return [{'video':x['id']['videoId'],'title':x['snippet']['title'],'thumb':x['snippet']['thumbnails'].get('medium',{}).get('url','')} for x in data.get('items',[]) if 'videoId' in x.get('id',{})]
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a): pass
 def send(self,status,data,ctype='application/json; charset=utf-8',cookie=None):
  raw=json.dumps(data,ensure_ascii=False).encode() if ctype.startswith('application/json') else data
  self.send_response(status); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(raw))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','strict-origin-when-cross-origin'); self.send_header('X-Frame-Options','DENY')
  if cookie: self.send_header('Set-Cookie',cookie)
  self.end_headers(); self.wfile.write(raw)
 def ip(self):
  # Detrás del proxy de Railway todas las conexiones llegan desde la misma IP.
  return (ON_RAILWAY and self.headers.get('X-Real-IP')) or self.client_address[0]
 def cookie(self,name):
  try: return SimpleCookie(self.headers.get('Cookie',''))[name].value
  except Exception: return ''
 def device(self,c):
  token=self.cookie('device')
  return c.execute('SELECT * FROM devices WHERE token=?',(digest(token),)).fetchone() if token else None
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
    d=self.device(c); me=None
    if d: me={'phone':d['phone'],'status':d['status'],'ref':d['id'],'credits':balance(c,d['phone']) if d['status']=='ok' else None}
    return self.send(200,{'me':me,'admin':admin,'room':setting(c,'room'),'approval':setting(c,'approval')=='1','current':cur,'requests':rows,'key_configured':bool(KEY)})
  if p=='/api/customers':
   if not self.auth(): return self.send(401,{'error':'Inicia sesión como administrador.'})
   with db() as c:
    people=[dict(r) for r in c.execute('SELECT phone,(SELECT COALESCE(SUM(delta),0) FROM credits WHERE credits.phone=customers.phone) AS credits FROM customers ORDER BY created DESC')]
    waiting=[dict(r) for r in c.execute("SELECT id,phone FROM devices WHERE status='pending' ORDER BY id")]
   return self.send(200,{'customers':people,'pending':waiting})
  if p=='/api/search':
   q=args.get('q',[''])[0].strip()[:120]
   if len(q)<2: return self.send(400,{'error':'Escribe al menos dos caracteres.'})
   if not KEY: return self.send(503,{'error':'Falta configurar YOUTUBE_API_KEY en el servidor.'})
   with db() as c: d=self.device(c)
   ip='d%d'%d['id'] if d else self.ip(); now=time.time()
   with lock:
    old=searches.get(ip,[]); old=[t for t in old if now-t<60]; searches[ip]=old
    if len(old)>=12: return self.send(429,{'error':'Demasiadas búsquedas. Espera un minuto.'})
    old.append(now)
   try: return self.send(200,{'items':yt(q)})
   except Exception: return self.send(502,{'error':'No se pudo consultar YouTube. Revisa la clave, cuota y conexión.'})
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
  if p=='/api/register':
   phone=phone_number(d.get('phone',''))
   if not phone: return self.send(400,{'error':'Escribe un número de WhatsApp válido, por ejemplo 300 123 4567.'})
   ip=self.ip(); now=time.time()
   with lock:
    a=[t for t in signups.get(ip,[]) if now-t<600]; signups[ip]=a
    if len(a)>=60: return self.send(429,{'error':'Demasiados registros. Espera unos minutos.'})
    a.append(now)
   token=secrets.token_urlsafe(32)
   with db() as c:
    c.execute('BEGIN IMMEDIATE')
    old=self.device(c)
    if old and old['phone']==phone: return self.send(200,{'ok':True,'status':old['status']})
    new=not c.execute('SELECT 1 FROM customers WHERE phone=?',(phone,)).fetchone()
    if not new and c.execute("SELECT count(*) FROM devices WHERE phone=? AND status='pending'",(phone,)).fetchone()[0]>=3: return self.send(429,{'error':'Este número ya tiene solicitudes en espera. Habla con el administrador.'})
    if old: c.execute('DELETE FROM devices WHERE id=?',(old['id'],))
    if new: c.execute('INSERT INTO customers VALUES(?,?)',(phone,int(now)))
    status='ok' if new else 'pending'
    c.execute('INSERT INTO devices(token,phone,status,created) VALUES(?,?,?,?)',(digest(token),phone,status,int(now)))
   return self.send(200,{'ok':True,'status':status},cookie='device='+token+'; Path=/; HttpOnly; SameSite=Strict; Max-Age='+str(DEVICE_AGE)+('; Secure' if SECURE else ''))
  if p=='/api/forget':
   with db() as c:
    old=self.device(c)
    if old: c.execute('DELETE FROM devices WHERE id=?',(old['id'],))
   return self.send(200,{'ok':True},cookie='device=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict')
  if p=='/api/login':
   ip=self.ip(); now=time.time()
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
   with db() as c:
    dev=self.device(c)
    if not dev: return self.send(401,{'error':'Regístrate con tu número de WhatsApp.'})
    if dev['status']!='ok': return self.send(403,{'error':'El administrador aún no ha aprobado este celular.'})
    if balance(c,dev['phone'])<1: return self.send(402,{'error':'No tienes créditos. Pídelos al administrador.'})
   if not re.fullmatch(r'[A-Za-z0-9_-]{11}',video) or not mesa: return self.send(400,{'error':'Video o mesa inválidos'})
   if not KEY: return self.send(503,{'error':'Falta configurar YouTube.'})
   # Verify metadata and embedding availability on the server, not from client input.
   try:
    query=urllib.parse.urlencode({'part':'snippet,status','id':video,'key':KEY})
    with urllib.request.urlopen('https://www.googleapis.com/youtube/v3/videos?'+query,timeout=12) as r: items=json.load(r).get('items',[])
    if not items or not items[0]['status'].get('embeddable'): return self.send(400,{'error':'Video no disponible para insertar.'})
    x=items[0]['snippet']; title=x['title'][:250]; thumb=x['thumbnails'].get('medium',{}).get('url','')
   except Exception: return self.send(502,{'error':'No se pudo verificar el video.'})
   with db() as c:
    c.execute('BEGIN IMMEDIATE')
    if c.execute('SELECT 1 FROM blocked WHERE video=?',(video,)).fetchone(): return self.send(403,{'error':'Video bloqueado por el administrador.'})
    if c.execute("SELECT 1 FROM requests WHERE video=? AND status IN ('pending','queued','playing')",(video,)).fetchone(): return self.send(409,{'error':'Esta canción ya está solicitada.'})
    if c.execute("SELECT count(*) FROM requests WHERE mesa=? AND status IN ('pending','queued','playing')",(mesa,)).fetchone()[0]>=3: return self.send(429,{'error':'Máximo tres solicitudes activas por mesa.'})
    if c.execute("SELECT count(*) FROM requests WHERE status IN ('pending','queued','playing')").fetchone()[0]>=100: return self.send(429,{'error':'La fila está llena.'})
    status='pending' if setting(c,'approval')=='1' else 'queued'
    # Se vuelve a validar dentro de la transacción para no gastar el mismo crédito dos veces.
    dev=self.device(c)
    if not dev or dev['status']!='ok' or balance(c,dev['phone'])<1: return self.send(402,{'error':'No tienes créditos. Pídelos al administrador.'})
    rid=c.execute('INSERT INTO requests(video,title,thumb,mesa,status,created,phone) VALUES(?,?,?,?,?,?,?)',(video,title,thumb,mesa,status,int(time.time()),dev['phone'])).lastrowid
    movement(c,dev['phone'],-1,'canción',rid)
   return self.send(200,{'ok':True,'status':status})
  if not self.auth(): return self.send(401,{'error':'Inicia sesión como administrador.'})
  with db() as c:
   c.execute('BEGIN IMMEDIATE')
   if p=='/api/logout':
    ck=SimpleCookie(self.headers.get('Cookie','')); c.execute('DELETE FROM sessions WHERE token=?',(ck['session'].value,)); return self.send(200,{'ok':True},cookie='session=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict')
   if p=='/api/settings':
    if 'approval' in d: setval(c,'approval','1' if d['approval'] else '0')
    if 'room' in d: setval(c,'room',str(d['room']).strip()[:60] or 'TuRockola')
   elif p=='/api/credits':
    phone=phone_number(d.get('phone','')); amount=d.get('amount')
    if type(amount) is not int or amount==0 or abs(amount)>1000: return self.send(400,{'error':'La cantidad debe ser un número entero entre -1000 y 1000, distinto de cero.'})
    if not c.execute('SELECT 1 FROM customers WHERE phone=?',(phone,)).fetchone(): return self.send(404,{'error':'Ese número aún no se ha registrado.'})
    if balance(c,phone)+amount<0: return self.send(400,{'error':'El saldo no puede quedar negativo.'})
    movement(c,phone,amount,'administrador')
   elif p=='/api/device':
    dev=c.execute("SELECT * FROM devices WHERE id=? AND status='pending'",(d.get('id') if type(d.get('id')) is int else 0,)).fetchone()
    if not dev or d.get('action') not in ('approve','reject'): return self.send(404,{'error':'Solicitud no encontrada.'})
    if d['action']=='approve':
     c.execute("DELETE FROM devices WHERE phone=? AND id<>?",(dev['phone'],dev['id'])); c.execute("UPDATE devices SET status='ok' WHERE id=?",(dev['id'],))
    else: c.execute('DELETE FROM devices WHERE id=?',(dev['id'],))
   elif p=='/api/control':
    action=d.get('action'); rid=d.get('id'); cur=setting(c,'current')
    r=c.execute('SELECT * FROM requests WHERE id=?',(rid,)).fetchone() if rid else None
    if action=='approve' and r and r['status']=='pending': c.execute("UPDATE requests SET status='queued' WHERE id=?",(rid,))
    elif action=='reject' and r and r['status'] in ('pending','queued'): refund(c,'id',r['id']); c.execute("UPDATE requests SET status='rejected' WHERE id=?",(rid,))
    elif action=='block' and r:
     c.execute('INSERT OR IGNORE INTO blocked VALUES(?)',(r['video'],)); refund(c,'video',r['video']); c.execute("UPDATE requests SET status='rejected' WHERE video=? AND status IN ('pending','queued')",(r['video'],))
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
