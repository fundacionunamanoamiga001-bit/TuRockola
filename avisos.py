"""Notificaciones push del sistema operativo para los mensajeros: llegan con la pantalla apagada o la aplicación cerrada.
El push viaja vacío: el celular pide aquí qué mostrar, así ningún dato de un cliente pasa por Google, Apple o Mozilla.
Solo se guarda la dirección del celular de quien activó sus alertas. Al enviar se comprueba otra vez que siga siendo un mensajero activo."""
import base64, hashlib, hmac, json, os, re, secrets, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
import multibar, owners
from multibar import Stop

HOSTS=re.compile(r'^(fcm|android)\.googleapis\.com$|^jmt17\.google\.com$|^([a-z0-9-]+\.)+(services\.mozilla|push\.apple|notify\.windows)\.com$')   # únicos servicios de push a los que se escribe
TEST=os.environ.get('PUSH_TEST_URL','')   # solo pruebas locales
WAIT=6*3600; pool=ThreadPoolExecutor(8,'avisos'); passes={}

# ---------- firma VAPID (ES256) sin dependencias ----------
P=2**256-2**224+2**192+2**96-1; N=0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
G=(0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296,0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5)
def plus(a,b):
 if not a or not b: return a or b
 if a[0]==b[0]:
  if (a[1]+b[1])%P==0: return None
  m=(3*a[0]*a[0]-3)*pow(2*a[1],-1,P)%P
 else: m=(b[1]-a[1])*pow(b[0]-a[0],-1,P)%P
 x=(m*m-a[0]-b[0])%P; return x,(m*(a[0]-x)-a[1])%P
def times(k,a=G):
 out=None
 while k:
  if k&1: out=plus(out,a)
  a=plus(a,a); k>>=1
 return out
def nonce(key,h):
 """Número de un solo uso de la firma, según RFC 6979: nunca se repite ni depende del azar."""
 x=key.to_bytes(32,'big')+(int.from_bytes(h,'big')%N).to_bytes(32,'big'); mac=lambda k,d:hmac.new(k,d,hashlib.sha256).digest(); v,k=b'\1'*32,b'\0'*32
 k=mac(k,v+b'\0'+x); v=mac(k,v); k=mac(k,v+b'\1'+x); v=mac(k,v)
 while True:
  v=mac(k,v); n=int.from_bytes(v,'big')
  if 0<n<N: return n
  k=mac(k,v+b'\0'); v=mac(k,v)
def sign(key,data):
 h=hashlib.sha256(data).digest(); k=nonce(key,h); r=times(k)[0]%N; s=pow(k,-1,N)*(int.from_bytes(h,'big')+r*key)%N; return r.to_bytes(32,'big')+s.to_bytes(32,'big')
b64=lambda b:base64.urlsafe_b64encode(b).rstrip(b'=').decode()
def key():
 with multibar.platform() as c: return int(c.execute("SELECT value FROM push_config WHERE key='vapid'").fetchone()[0],16)
def public():
 if 'k' not in passes: x,y=times(key()); passes['k']=b64(b'\4'+x.to_bytes(32,'big')+y.to_bytes(32,'big'))
 return passes['k']
def passport(endpoint):
 """Credencial para un servicio de push; se reutiliza unas horas."""
 u=urllib.parse.urlsplit(endpoint); aud=u.scheme+'://'+u.netloc; now=int(time.time()); old=passes.get(aud)
 if old and old[1]>now: return old[0]
 head=b64(b'{"typ":"JWT","alg":"ES256"}')+'.'+b64(json.dumps({'aud':aud,'exp':now+2*WAIT,'sub':'https://www.nebulaclub.com.co'},separators=(',',':')).encode()); token='vapid t=%s.%s, k=%s'%(head,b64(sign(key(),head.encode())),public()); passes[aud]=(token,now+WAIT); return token

def setup():
 with multibar.platform() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS push_config(key TEXT PRIMARY KEY,value TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS push_subs(id INTEGER PRIMARY KEY AUTOINCREMENT,endpoint TEXT NOT NULL UNIQUE,bar_id INTEGER NOT NULL,user_id INTEGER NOT NULL,created INTEGER NOT NULL,sent INTEGER NOT NULL DEFAULT 0);
  CREATE INDEX IF NOT EXISTS push_who ON push_subs(bar_id,user_id);
  CREATE TABLE IF NOT EXISTS push_prefs(bar_id INTEGER NOT NULL,user_id INTEGER NOT NULL,push INTEGER NOT NULL DEFAULT 1,sound INTEGER NOT NULL DEFAULT 1,vibrate INTEGER NOT NULL DEFAULT 1,PRIMARY KEY(bar_id,user_id));
  CREATE TABLE IF NOT EXISTS push_notes(sub INTEGER NOT NULL,tag TEXT NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL,quiet INTEGER NOT NULL,created INTEGER NOT NULL,PRIMARY KEY(sub,tag));''')
  if not c.execute("SELECT 1 FROM push_config WHERE key='vapid'").fetchone(): c.execute("INSERT INTO push_config VALUES('vapid',?)",('%064x'%(secrets.randbelow(N-1)+1),))

# ---------- el celular del mensajero ----------
def checked(v):
 """Solo direcciones de los servicios de push conocidos: el servidor nunca escribe a otro sitio."""
 v=str(v or '')[:1000]; u=urllib.parse.urlsplit(v)
 if TEST and v.startswith(TEST): return v
 try: ok=u.scheme=='https' and u.port in (None,443) and not u.username and HOSTS.search(u.hostname or '')
 except ValueError: ok=False
 if not ok: raise Stop('Este navegador no permite estas alertas.')
 return v
def prefs(c,who):
 r=c.execute('SELECT push,sound,vibrate FROM push_prefs WHERE bar_id=? AND user_id=?',who).fetchone(); return {k:bool(r[k]) if r else True for k in ('push','sound','vibrate')}
def state(who):
 with multibar.platform() as c: return {'key':public(),**prefs(c,who),'devices':c.execute('SELECT COUNT(*) FROM push_subs WHERE bar_id=? AND user_id=?',who).fetchone()[0]}
def change(who,d):
 do=d.get('do'); now=int(time.time())
 if do=='on':
  e=checked(d.get('endpoint'))
  with multibar.platform() as c:
   c.execute('INSERT INTO push_subs(endpoint,bar_id,user_id,created) VALUES(?,?,?,?) ON CONFLICT(endpoint) DO UPDATE SET bar_id=excluded.bar_id,user_id=excluded.user_id',(e,*who,now))   # un celular avisa solo a quien lo usa ahora
   c.execute('DELETE FROM push_subs WHERE bar_id=? AND user_id=? AND id NOT IN (SELECT id FROM push_subs WHERE bar_id=? AND user_id=? ORDER BY id DESC LIMIT 5)',(*who,*who))
 elif do=='off':
  with multibar.platform() as c: c.execute('DELETE FROM push_subs WHERE endpoint=? AND bar_id=? AND user_id=?',(str(d.get('endpoint') or '')[:1000],*who))
 elif do=='prefs':
  if any(type(d.get(k)) is not bool for k in ('push','sound','vibrate')): raise Stop('Elige qué alertas quieres.')
  with multibar.platform() as c: c.execute('INSERT OR REPLACE INTO push_prefs VALUES(?,?,?,?,?)',(*who,*(1 if d[k] else 0 for k in ('push','sound','vibrate'))))
 elif do=='test':
  if owners.hit('aviso-prueba:%d:%d'%who,6,600): raise Stop('Espera unos minutos para probar otra vez.',429)
  if not notify([who],'prueba','NEBULA CLUB – ALERTA DE PRUEBA','Así te avisaremos cuando haya un domicilio.',force=True): raise Stop('Este celular todavía no tiene las alertas activadas.',409)
 else: raise Stop('Acción no válida.')
 return {'ok':True}
def pick(d):
 """Lo que un celular debe mostrar. Se identifica con su propia dirección de push, que solo conocen él y el servidor."""
 with multibar.platform() as c:
  s=c.execute('SELECT * FROM push_subs WHERE endpoint=?',(str(d.get('endpoint') or '')[:1000],)).fetchone()
  if not s: raise Stop('No encontrado.',404)
  p=prefs(c,(s['bar_id'],s['user_id'])); found=c.execute('SELECT * FROM push_notes WHERE sub=? ORDER BY created',(s['id'],)).fetchall(); c.execute('DELETE FROM push_notes WHERE sub=?',(s['id'],))
 bar=multibar.get(s['bar_id']); live=(s['bar_id'],s['user_id']) in active()
 return {'items':[{'tag':r['tag'],'title':r['title'],'body':r['body'],'quiet':bool(r['quiet']) or not p['sound'],'vibrate':p['vibrate'] and not r['quiet']} for r in found] if live else [],'url':('' if s['bar_id']==1 else '/bar/'+bar['slug'])+'/pos'}

# ---------- envío ----------
def active():
 import mensajeros
 return {(x['bar'],x['id']) for x in mensajeros.roster()}
def notify(people,tag,title,body,quiet=False,force=False):
 """Deja el aviso listo y despierta los celulares. Devuelve a cuántas personas se les envió."""
 live=active(); now=int(time.time()); out=[]
 with multibar.platform() as c:
  for who in set(people)&live:
   if not force and not prefs(c,who)['push']: continue
   for s in c.execute('SELECT id,endpoint FROM push_subs WHERE bar_id=? AND user_id=?',who).fetchall():
    c.execute('INSERT OR REPLACE INTO push_notes VALUES(?,?,?,?,?,?)',(s['id'],tag,title[:80],body[:300],1 if quiet else 0,now)); out.append((who,s['id'],s['endpoint']))
  c.execute('DELETE FROM push_notes WHERE created<?',(now-86400,))
 for _,sid,e in out: pool.submit(push,sid,e,tag)
 return len({w for w,_,_ in out})
def push(sid,endpoint,tag):
 r=urllib.request.Request(endpoint,data=b'',method='POST',headers={'TTL':'1800','Urgency':'high','Topic':re.sub(r'[^A-Za-z0-9_-]','',tag)[:32],'Content-Length':'0'})
 try:
  r.add_header('Authorization',passport(endpoint)); code=urllib.request.build_opener(NoJump).open(r,timeout=12).status
  with multibar.platform() as c: c.execute('UPDATE push_subs SET sent=? WHERE id=?',(int(time.time()),sid))
 except urllib.error.HTTPError as e:
  code=e.code
  if code in (404,410):   # la persona quitó el permiso o cambió de celular
   with multibar.platform() as c: c.execute('DELETE FROM push_subs WHERE id=?',(sid,)); c.execute('DELETE FROM push_notes WHERE sub=?',(sid,))
 except Exception as e: code=type(e).__name__
 if code not in (200,201,202,204,404,410): print('Push:',urllib.parse.urlsplit(endpoint).hostname,code,flush=True)
class NoJump(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a): return None
