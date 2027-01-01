import os, re, json, sqlite3, secrets, hashlib, hmac, time, urllib.request, urllib.parse, threading, zlib
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from http.cookies import SimpleCookie
from pathlib import Path
import party, music, catalog, chat, pos, ruleta, clientes, parques, radio, multibar, owners, billing, sitio, vendedores, productos, perfiles, servicio, cuentas, bajas, rescate, edicion, botones, autorregistro, vigencia, mensajeros, avisos, geo, inscripciones, colaboradores, despachos, vista
ROOT=Path(__file__).resolve().parent
DB=os.environ.get('DB_PATH',str(ROOT/'rockola.db'))
KEY=os.environ.get('YOUTUBE_API_KEY','')
PASSWORD=os.environ.get('ADMIN_PASSWORD','')
SECURE=os.environ.get('COOKIE_SECURE','0')=='1'
if len(PASSWORD)<8: raise SystemExit('Configura ADMIN_PASSWORD con al menos 8 caracteres.')
def backup_saas():
 # Copia única de la plataforma y de la base de cada bar antes de agregar planes y pagos.
 folder=Path(DB).resolve().parent
 for path in [folder/'plataforma.db',Path(DB),*sorted(folder.glob('bares/*/rockola.db'))]:
  target=str(path)+'.antes-saas.bak'
  if not path.exists() or os.path.exists(target): continue
  source=sqlite3.connect(path); copy=sqlite3.connect(target+'.tmp'); source.backup(copy); copy.close(); source.close(); os.replace(target+'.tmp',target)
  print('Copia previa a suscripciones creada:',target,flush=True)
backup_saas()
multibar.init(DB); owners.setup(); billing.setup(); sitio.setup(); vendedores.setup(); productos.setup(); perfiles.setup(); bajas.setup()
def db():
 c=sqlite3.connect(multibar.path(),timeout=15); c.row_factory=sqlite3.Row; return c
def backup_multibar():
 if not os.path.exists(DB) or os.path.exists(DB+'.antes-multibar.bak'): return
 source=sqlite3.connect(DB); copy=sqlite3.connect(DB+'.antes-multibar.bak'); source.backup(copy); copy.close(); source.close()
 print('Copia previa a multibar creada:',DB+'.antes-multibar.bak',flush=True)
backup_multibar()
def backup():
 # Copia de seguridad única antes de ampliar una base existente.
 if not os.path.exists(DB) or os.path.exists(DB+'.antes-mesas.bak'): return
 with db() as c:
  if 'mesa' in [r['name'] for r in c.execute('PRAGMA table_info(customers)')]: return
  copy=sqlite3.connect(DB+'.antes-mesas.bak'); c.backup(copy); copy.close()
backup()
def backup_pos():
 # Copia única antes de agregar el punto de venta a una base existente.
 if not os.path.exists(DB) or os.path.exists(DB+'.antes-pos.bak'): return
 with db() as c:
  if c.execute("SELECT 1 FROM sqlite_master WHERE name='pos_sales'").fetchone() or not c.execute("SELECT 1 FROM sqlite_master WHERE name='orders'").fetchone(): return
  copy=sqlite3.connect(DB+'.antes-pos.bak'); c.backup(copy); copy.close()
backup_pos()
def backup_accounts():
 # Copia única antes de agregar correo y contraseña.
 if not os.path.exists(DB) or os.path.exists(DB+'.antes-claves.bak'): return
 with db() as c:
  columns=[r['name'] for r in c.execute('PRAGMA table_info(customers)')]
  if not columns or 'password' in columns: return
  copy=sqlite3.connect(DB+'.antes-claves.bak'); c.backup(copy); copy.close()
backup_accounts()
def setup_schema():
 with db() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY AUTOINCREMENT,video TEXT NOT NULL,title TEXT NOT NULL,thumb TEXT NOT NULL,mesa TEXT NOT NULL,status TEXT NOT NULL,created INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,expires INTEGER); CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT); CREATE TABLE IF NOT EXISTS blocked(video TEXT PRIMARY KEY); CREATE TABLE IF NOT EXISTS customers(phone TEXT PRIMARY KEY,created INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS devices(id INTEGER PRIMARY KEY AUTOINCREMENT,token TEXT UNIQUE NOT NULL,phone TEXT NOT NULL,status TEXT NOT NULL,created INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS credits(id INTEGER PRIMARY KEY AUTOINCREMENT,phone TEXT NOT NULL,delta INTEGER NOT NULL,reason TEXT NOT NULL,request INTEGER,created INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS favorites(phone TEXT NOT NULL,video TEXT NOT NULL,title TEXT NOT NULL,thumb TEXT NOT NULL,PRIMARY KEY(phone,video)); CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT,mesa TEXT NOT NULL,items TEXT NOT NULL,status TEXT NOT NULL,origin TEXT NOT NULL,phone TEXT,created INTEGER NOT NULL,accepted INTEGER,closed INTEGER); CREATE TABLE IF NOT EXISTS services(id INTEGER PRIMARY KEY AUTOINCREMENT,mesa TEXT NOT NULL,status TEXT NOT NULL,phone TEXT,created INTEGER NOT NULL,closed INTEGER); CREATE TABLE IF NOT EXISTS tables(mesa TEXT PRIMARY KEY,last_order INTEGER NOT NULL);''')
  # Bases creadas antes de los créditos: se agrega la columna sin borrar datos.
  if 'phone' not in [r['name'] for r in c.execute('PRAGMA table_info(requests)')]: c.execute('ALTER TABLE requests ADD COLUMN phone TEXT')
  for table,column,kind in (('customers','name',"TEXT NOT NULL DEFAULT ''"),('customers','blocked','INTEGER NOT NULL DEFAULT 0'),('devices','active','INTEGER NOT NULL DEFAULT 1'),('customers','mesa',"TEXT NOT NULL DEFAULT ''"),('services','kind',"TEXT NOT NULL DEFAULT 'servicio'"),('services','message',"TEXT NOT NULL DEFAULT ''"),('requests','seconds','INTEGER NOT NULL DEFAULT 0'),('requests','started','INTEGER NOT NULL DEFAULT 0'),('customers','email',"TEXT NOT NULL DEFAULT ''"),('customers','password',"TEXT NOT NULL DEFAULT ''")):
   if column not in [r['name'] for r in c.execute('PRAGMA table_info(%s)'%table)]: c.execute('ALTER TABLE %s ADD COLUMN %s %s'%(table,column,kind))
  c.execute("CREATE UNIQUE INDEX IF NOT EXISTS customers_email ON customers(email) WHERE email!=''")
  # Ya no existe la aprobación: las solicitudes sin verificar se descartan (esas personas entran con su celular).
  c.execute("DELETE FROM devices WHERE status!='ok'")
  c.execute('UPDATE devices SET active=0 WHERE phone IN (SELECT phone FROM customers WHERE blocked=1)')
  c.execute("INSERT OR IGNORE INTO settings VALUES('cost','1')")
  c.execute("INSERT OR IGNORE INTO settings VALUES('contact','')")
  c.execute("INSERT OR IGNORE INTO settings VALUES('paused','0')")
  c.execute("INSERT OR IGNORE INTO settings VALUES('current','')")
  c.execute("INSERT OR IGNORE INTO settings VALUES('approval','1')")
  c.execute("INSERT OR IGNORE INTO settings VALUES('room','NEBULA CLUB')")
  # Las sesiones se guardan cifradas (huella); las abiertas antes del cambio siguen sirviendo.
  for r in c.execute('SELECT token FROM sessions WHERE LENGTH(token)=43').fetchall(): c.execute('UPDATE OR REPLACE sessions SET token=? WHERE token=?',(hashlib.sha256(r['token'].encode()).hexdigest(),r['token']))
WELCOME=int(os.environ.get('WELCOME_CREDITS','20'))  # créditos con los que arranca cada cliente
def welcome_credits(c,phone):
 if WELCOME>0: movement(c,phone,WELCOME,'bienvenida')
def welcome_existing(c):
 # Una sola vez: quien ya estaba registrado y tiene menos, queda con 20. A nadie se le quitan créditos.
 if WELCOME<=0 or c.execute("SELECT 1 FROM settings WHERE key='welcome_done'").fetchone(): return
 c.execute('BEGIN IMMEDIATE'); n=0
 for r in c.execute('SELECT phone FROM customers').fetchall():
  missing=WELCOME-balance(c,r['phone'])
  if missing>0: movement(c,r['phone'],missing,'bienvenida'); n+=1
 c.execute("INSERT INTO settings VALUES('welcome_done','1')")
 print('Créditos de bienvenida completados a',n,'clientes',flush=True)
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
BLOCKED='Tu cuenta está bloqueada. Habla con el administrador.'
def balance(c,phone): return c.execute('SELECT COALESCE(SUM(delta),0) FROM credits WHERE phone=?',(phone,)).fetchone()[0]
def movement(c,phone,delta,reason,request=None):
 c.execute('INSERT INTO credits(phone,delta,reason,request,created) VALUES(?,?,?,?,?)',(phone,delta,reason,request,int(time.time())))
def refund(c,where,value):
 # Devuelve el crédito de canciones que aún no sonaban; llamar antes de rechazarlas.
 for r in c.execute("SELECT id,phone FROM requests WHERE status IN ('pending','queued') AND phone IS NOT NULL AND "+where+"=?",(value,)).fetchall():
  paid=-c.execute('SELECT COALESCE(SUM(delta),0) FROM credits WHERE request=?',(r['id'],)).fetchone()[0]
  if paid>0: movement(c,r['phone'],paid,'devolución',r['id'])
def setting(c,k): return c.execute('SELECT value FROM settings WHERE key=?',(k,)).fetchone()[0]
def setval(c,k,v): c.execute('UPDATE settings SET value=? WHERE key=?',(v,k))
def clean(row): return dict(row) if row else None
def play(c,rid,actor='sistema'):
 c.execute("UPDATE requests SET status='playing',started=? WHERE id=?",(int(time.time()),rid)); setval(c,'current',str(rid)); setval(c,'paused','0')
 r=c.execute('SELECT mesa,priority FROM requests WHERE id=?',(rid,)).fetchone()
 if r['mesa']=='DJ': actor='DJ automático'
 elif r['mesa']=='Barra': actor='Administrador'
 music.log(c,rid,'reproducida',actor)
def stop(c,status,action,actor='Administrador'):
 # Retira la canción actual (saltada o eliminada) y continúa con la siguiente.
 cur=setting(c,'current')
 if cur:
  c.execute('UPDATE requests SET status=? WHERE id=?',(status,cur)); music.log(c,int(cur),action,actor); setval(c,'current','')
 nextsong(c)
def video_info(video):
 items=catalog.api('videos',{'part':'snippet,status,contentDetails','id':video,'key':KEY}).get('items',[])
 if not items or rescate.problem(items[0]): return None
 x=items[0]['snippet']; m=re.fullmatch(r'P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?',items[0].get('contentDetails',{}).get('duration','') or 'PT0S')
 d,h,mi,sec=(int(v or 0) for v in m.groups()) if m else (0,0,0,0)
 return {'title':x['title'][:250],'artist':music.artist(x.get('channelTitle','')),'thumb':x['thumbnails'].get('medium',{}).get('url',''),'seconds':d*86400+h*3600+mi*60+sec}
def nextsong(c):
 r=c.execute("SELECT id FROM requests WHERE status='queued' ORDER BY "+music.ORDER+" LIMIT 1").fetchone()
 rid=r['id'] if r else music.pick(c)
 if rid: play(c,rid)
 else: setval(c,'current','')
def advance(c):
 cur=setting(c,'current')
 if cur and rescate.waiting(c,int(cur)): r=c.execute('SELECT * FROM requests WHERE id=?',(cur,)).fetchone(); return give_up(c,r,'YouTube no dejó mostrar el video')   # ocupó su turno, pero no se oyó
 if cur: c.execute("UPDATE requests SET status='done' WHERE id=?",(cur,))
 nextsong(c)
def full_name(v):
 n=' '.join(str(v).split())[:60]
 return n if len(n)>=3 else ''
def youtube_error(e):
 # Se registra el motivo (nunca la clave) para poder diagnosticar en Railway.
 kind=getattr(e,'kind',''); print('Error de YouTube:',kind or type(e).__name__,getattr(e,'code',''),getattr(e,'reason',''),getattr(e,'limit',''),flush=True)
 if kind=='cuota': return 'Se agotó la cuota diaria de búsquedas de YouTube. Vuelve a las %s Mientras tanto, elige en Canciones populares.'%catalog.reset_text()
 if kind=='clave': return 'YouTube rechazó la clave del servidor. Avisa al administrador.'
 if kind=='ocupado': return 'YouTube está ocupado en este momento. Espera un minuto e intenta de nuevo.'
 if kind=='red': return 'No hay conexión con YouTube. Ya lo intentamos varias veces; prueba de nuevo en un minuto.'
 return 'No se pudo completar la consulta a YouTube. Intenta de nuevo.'
def find_songs(q):
 """Busca en YouTube. Si no responde, ofrece las canciones que el bar ya conoce y lo dice."""
 try: return 200,{'items':yt(q)}
 except Exception as e:
  error=youtube_error(e)
  with db() as c: items=catalog.known(c,q)
  return (200,{'items':items,'aviso':error+' Estas son canciones que ya conocemos.'}) if items else (502,{'error':error})
def rows(c,sql,*a): return [dict(r) for r in c.execute(sql,a)]
def table(v): return pos.mesa_name(v)   # "Mesa 05", "05" y "5" son la misma mesa
def order_items(v):
 if not isinstance(v,list) or not 1<=len(v)<=30: return None
 out=[]
 for x in v:
  if not isinstance(x,dict): return None
  name=' '.join(str(x.get('name','')).split())[:60]; qty=x.get('qty')
  if not name or type(qty) is not int or not 1<=qty<=99: return None
  out.append({'name':name,'qty':qty})
 return out
def orders(c,where='',*a):
 data=rows(c,'SELECT o.*,u.name FROM (SELECT * FROM orders '+where+') o LEFT JOIN customers u ON u.phone=o.phone ORDER BY o.id DESC LIMIT 100',*a)
 for x in data:
  x['items']=json.loads(x['items'])
  for k in servicio.SECRET: x.pop(k,None)
 return data
def own_orders(c,where,*a):
 """Lo que ve un cliente: sin direcciones ni teléfonos de domicilios."""
 return [{k:v for k,v in x.items() if k not in ('address','note','contact')} for x in orders(c,where,*a)]
def yt(q):
 data=catalog.api('search',{'part':'snippet','type':'video','videoEmbeddable':'true','videoSyndicated':'true','maxResults':15,'q':q,'key':KEY},catalog.ASKED)
 return [{'video':x['id']['videoId'],'title':x['snippet']['title'],'thumb':x['snippet']['thumbnails'].get('medium',{}).get('url','')} for x in data.get('items',[]) if 'videoId' in x.get('id',{})]
# Equipos que están dando sonido en cada bar: {bar: {equipo: última señal}}. Solo en memoria.
sound_on={}
def sound_mark(name,on=True):
 seen=sound_on.setdefault(multibar.current_id(),{})
 if on and (name in seen or len(seen)<50): seen[name]=time.time()
 elif not on: seen.pop(name,None)
def sound_where(me=''):
 # Dónde suena, sin contar el equipo que pregunta: 'tv', 'equipo' o ''.
 now=time.time(); seen=sound_on.get(multibar.current_id(),{})
 for name in [n for n,t in list(seen.items()) if now-t>8]: seen.pop(name,None)
 return 'tv' if 'tv' in seen else 'equipo' if any(n!=me for n in list(seen)) else ''
def admin_song(c,video,info,mode,by='Administrador'):
 """La solicitud del administrador entra a la fila, después de las de clientes. Nunca corta lo que suena.
 mode: 'next' la pone de primera entre las del administrador; 'priority' (o 'replace', de páginas abiertas antes del cambio) la deja al final."""
 c.execute('BEGIN IMMEDIATE')
 cur=c.execute('SELECT * FROM requests WHERE id=?',(setting(c,'current') or 0,)).fetchone()
 if cur and cur['video']==video: return 409,{'error':'Esa canción ya está sonando.'}
 row=c.execute("SELECT id,mesa FROM requests WHERE video=? AND status='queued' AND mesa!='DJ' ORDER BY "+music.ORDER,(video,)).fetchone()
 if row and (row['mesa']!='Barra' or mode!='next'):
  return 409,{'error':'Esa canción ya está en la fila, en el puesto %d: %s.'%(music.place(c,row['id']),'la pediste tú' if row['mesa']=='Barra' else 'la pidió la mesa '+row['mesa'])}
 if row: rid=row['id']
 else:
  if c.execute("SELECT COUNT(*) FROM requests WHERE mesa='Barra' AND status='queued'").fetchone()[0]>=100: return 429,{'error':'Ya tienes 100 canciones en la fila.'}
  rid=c.execute("INSERT INTO requests(video,title,thumb,mesa,status,created,seconds,artist,priority,asked_by) VALUES(?,?,?,'Barra','queued',?,?,?,1,?)",(video,info['title'],info['thumb'],int(time.time()),info['seconds'],info['artist'],by[:60])).lastrowid
 if mode=='next': music.first(c,rid)
 music.log(c,rid,'puesta de primera del administrador' if mode=='next' else 'agregada a la fila',by)
 if not cur: nextsong(c)
 return 200,{'ok':True,'playing':setting(c,'current')==str(rid),'position':music.place(c,rid)}
tv_slots=threading.Semaphore(100)
ROOT_LOGO=(ROOT/'logo.jpg').read_bytes()   # el logo de NEBULA CLUB BAR, el primer bar; ningún otro lo usa
TV_MODES=('logo','limpia','franja')   # logo sobre el video, sin logo, o logo en una franja fuera del video
def tv_brand():
 """Marca del bar de esta solicitud, tal como está en su perfil. 'logo' es la huella del archivo: cambia cuando cargan otro."""
 b=multibar.get(multibar.current_id()); logo=multibar.logo() if b['logo'] else (ROOT_LOGO,'') if b['id']==1 and b['name'].strip().lower()=='nebula club bar' else None
 return {'id':b['id'],'name':b['name'],'logo':'%08x'%zlib.crc32(logo[0]) if logo else '','whatsapp':b['phone2'],'phone':b['phone'],'address':', '.join(x for x in (b['address'],b['city']) if x)}
def tv_state():
 # Solo reproducción y mesa de cada solicitud: nada de nombres, celulares, créditos ni claves de clientes.
 marca=tv_brand()
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if not setting(c,'current'): nextsong(c)
  cur=c.execute("SELECT id,video,title,artist,thumb,mesa,genre,dedication FROM requests WHERE id=? AND status='playing'",(setting(c,'current') or 0,)).fetchone()
  queue=music.marked(rows(c,"SELECT id,title,artist,thumb,mesa FROM requests WHERE status='queued' ORDER BY "+music.ORDER)) if music.on(c,'show_next') else None
  return {'bar':marca,'screen':{'mode':setting(c,'tv_mode'),'info':music.on(c,'tv_info')},'room':setting(c,'room'),'paused':setting(c,'paused')=='1','current':clean(cur),'next':queue[0]['title'] if queue else None,'queue':queue,'auto':radio.info(c),'promos':[r['text'] for r in c.execute('SELECT text FROM promos ORDER BY id')],'contest':party.contest(c,public=True),'ranking':party.ranking(c)[:3] if party.flags(c)['on'] else []}
def kick():
 # Si todo estaba en silencio, arranca apenas hay música lista.
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if not setting(c,'current'): nextsong(c)
broken=[]; asked={}
def give_up(c,r,reason):
 """No hubo cómo ponerla: se le dice al cliente, se le devuelve el crédito y sigue la fila en el mismo orden."""
 paid=-c.execute('SELECT COALESCE(SUM(delta),0) FROM credits WHERE request=?',(r['id'],)).fetchone()[0] if r['phone'] else 0
 if paid>0: movement(c,r['phone'],paid,'devolución',r['id'])
 c.execute("UPDATE requests SET status='rejected',note=?,note_at=? WHERE id=?",('No fue posible reproducirla: %s.%s'%(reason,' Te devolvimos %d %s.'%(paid,'crédito' if paid==1 else 'créditos') if paid>0 else ''),int(time.time()),r['id']))
 music.log(c,r['id'],'no disponible en YouTube','sistema')
 if setting(c,'current')==str(r['id']): setval(c,'current',''); nextsong(c)
def rescue(r,reason,sure):
 """La canción r no se puede reproducir. Automática: sigue otra. Solicitada: otra versión autorizada en su mismo puesto o, si no hay, se avisa."""
 now=int(time.time()); active="SELECT * FROM requests WHERE id=? AND video=? AND status IN ('queued','playing')"
 if r['mesa']=='DJ':
  with db() as c:
   c.execute('BEGIN IMMEDIATE')
   if not c.execute(active,(r['id'],r['video'])).fetchone() or setting(c,'current')!=str(r['id']): return False
   if sure: c.execute('INSERT OR REPLACE INTO no_disponible VALUES(?,?,?)',(r['video'],reason,now))
   radio.strike(c,r['video']); rescate.fault(c,r,reason,'omitida'); stop(c,'skipped','no disponible en YouTube','sistema')
  return True
 other=None
 if r['swaps']<rescate.SWAPS:
  with db() as c:
   skip={r['video']}|{x[0] for x in c.execute("SELECT video FROM blocked UNION SELECT video FROM no_disponible UNION SELECT video FROM music_fallas WHERE request=? UNION SELECT video FROM requests WHERE status IN ('queued','playing') AND mesa!='DJ'",(r['id'],))}
   library=rows(c,'SELECT DISTINCT video,title,artist FROM auto_library WHERE '+radio.USABLE)
  other=rescate.version(r,skip,library,KEY,youtube_error)
 with db() as c:
  c.execute('BEGIN IMMEDIATE'); live=c.execute(active,(r['id'],r['video'])).fetchone()
  if not live: return False
  if not other: rescate.fault(c,r,reason,'sin alternativa'); give_up(c,live,reason); return True
  rescate.fault(c,r,reason,'reemplazada',other['title'])
  # Es la misma solicitud, en el mismo puesto: solo cambia el video.
  c.execute("UPDATE requests SET video=?,title=?,artist=?,thumb=?,seconds=?,swaps=swaps+1,checked=?,note=?,note_at=?,started=CASE status WHEN 'playing' THEN ? ELSE started END WHERE id=?",(other['video'],other['title'],other['artist'],other['thumb'],other['seconds'],now,'El video que elegiste no está disponible: pusimos otra versión de la misma canción.',now,now,r['id']))
  music.log(c,r['id'],'reemplazada por otra versión disponible','sistema')
 return True
def tv_failed(rid,code):
 """La pantalla avisa que YouTube no pudo con el video. Como la TV es pública, primero se le pregunta a YouTube; si él no lo confirma, hay un tope."""
 now=time.time(); bar=multibar.current_id(); code=code if code in rescate.ERRORS else 150
 with db() as c: r=c.execute("SELECT * FROM requests WHERE id=? AND status='playing'",(rid,)).fetchone(); cur=setting(c,'current')
 if not r or cur!=str(rid) or now-r['started']<2: return False
 r=dict(r); key=(bar,rid,r['video'])
 with lock:
  if key in asked: return False   # un solo intento por video: después se espera a que termine su tiempo
  for k in [k for k,t in asked.items() if now-t>21600]: asked.pop(k)
  asked[key]=now
 reason=''
 try: reason=rescate.reason_of(rescate.consult([r['video']],KEY).get(r['video'])) if KEY else ''
 except Exception as e: youtube_error(e)
 if reason: return rescue(r,reason,True)
 reason=rescate.ERRORS[code]
 with lock:
  broken[:]=[t for t in broken if now-t[1]<600]; full=sum(t[0]==bar for t in broken)>=5
  act=code not in (0,153) and now-r['started']<=90 and not full
  if act: broken.append((bar,now))
 if act: return rescue(r,reason,False)
 with db() as c: rescate.fault(c,r,reason,'en espera' if full and code not in (0,153) else 'observada')
 return False
cleaned=[0]
def review_songs():
 """Antes de que les toque el turno, comprueba las solicitudes en fila y, una vez al día, la música automática."""
 if time.time()-cleaned[0]>86400: cleaned[0]=time.time(); vigencia.clean_platform()
 if not KEY: return
 for b in multibar.all_bars():
  if b['status']!='active': continue
  with multibar.use(b['id']):
   try:
    with db() as c: found=rescate.due(c)
    if found:
     seen=rescate.consult([r['video'] for r in found],KEY)
     with db() as c: c.executemany('UPDATE requests SET checked=? WHERE id=?',[(int(time.time()),r['id']) for r in found])
     if seen or len(found)==1:   # una respuesta vacía para varias a la vez no es creíble
      for r in found:
       why=rescate.reason_of(seen.get(r['video']))
       if why: rescue(r,why,True)
    rescate.review(db,KEY); vigencia.review(db,KEY)
   except Exception as e: youtube_error(e)
def tv_ended(rid):
 # La TV es pública: solo se acepta el final si ya pasó la duración real del video.
 with db() as c: r=c.execute("SELECT video,seconds,started FROM requests WHERE id=? AND status='playing'",(rid,)).fetchone()
 if not r: return False
 seconds=r['seconds']
 if not seconds:
  try: seconds=(video_info(r['video']) or {}).get('seconds',0)
  except Exception as e: youtube_error(e); return False
  with db() as c: c.execute('UPDATE requests SET seconds=? WHERE id=?',(seconds,rid))
 if time.time()-r['started']<(seconds or 240)-5: return False   # sin duración conocida no se queda pegada para siempre
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if setting(c,'current')!=str(rid): return False
  advance(c)
 return True
def init_bar(bar_id):
 """Crea o actualiza las tablas de un bar en su propia base."""
 with multibar.use(bar_id):
  setup_schema()
  with db() as c:
   c.execute("INSERT OR IGNORE INTO settings VALUES('installed',?)",(time.strftime('%Y-%m-%d %H:%M:%S UTC',time.gmtime()),))
  with db() as c: party.setup(c); music.setup(c); rescate.setup(c); catalog.setup(c); vigencia.setup(c); chat.setup(c); pos.setup(c); ruleta.setup(c); clientes.setup(c); parques.setup(c); radio.setup(c); perfiles.setup_bar(c); geo.setup(c)
  with db() as c:
   if bar_id>1:
    name=multibar.get(bar_id)['name']
    c.execute("UPDATE settings SET value=? WHERE key='room' AND value IN ('TuRockola','NEBULA CLUB')",(name,))
    c.execute("UPDATE settings SET value=? WHERE key='pos_name' AND value='NEBULA CLUB BAR'",(name,))
  with db() as c: welcome_existing(c)
  with db() as c:
   # Sin datos personales: sirve para comprobar en los registros que la base persiste.
   counts=c.execute('SELECT (SELECT COUNT(*) FROM customers),(SELECT COUNT(*) FROM credits),(SELECT COALESCE(SUM(delta),0) FROM credits),(SELECT COUNT(*) FROM requests)').fetchone()
   print('Bar',bar_id,'| base:',multibar.path(),'| clientes: %d | movimientos: %d | créditos: %d | solicitudes: %d'%tuple(counts),flush=True)
for _bar in multibar.all_bars(): init_bar(_bar['id'])
avisos.setup(); mensajeros.setup(); despachos.setup(); mensajeros.start(); cuentas.setup(); productos.start(); rescate.setup_platform(); edicion.setup(); autorregistro.setup(); autorregistro.start(); geo.start(); inscripciones.setup()
def daily_backup():
 while True:
  try:
   for bar in multibar.all_bars(): pos.backup(multibar.path(bar['id']))
   folder=os.path.join(multibar.folder(),'backups-plataforma'); os.makedirs(folder,exist_ok=True)
   target=os.path.join(folder,'plataforma-%s.db'%time.strftime('%Y%m%d',time.gmtime(time.time()-18000)))
   if not os.path.exists(target):
    with multibar.platform() as source:
     copy=sqlite3.connect(target); source.backup(copy); copy.close()
   for old in sorted(os.listdir(folder))[:-7]: os.remove(os.path.join(folder,old))
  except Exception as e: print('No se pudo hacer la copia de seguridad:',type(e).__name__,flush=True)
  time.sleep(3600)
threading.Thread(target=daily_backup,daemon=True).start()
def billing_loop():
 while True:
  try: billing.tick()
  except Exception as e: print('Revisión de suscripciones:',type(e).__name__,flush=True)
  time.sleep(1800)
def nequi_loop():
 # Confirma los cobros de Nequi en segundos, sin depender del navegador ni del aviso.
 while True:
  time.sleep(15)
  try: billing.nequi_poll()
  except Exception as e: print('Revisión de Nequi:',type(e).__name__,flush=True)
def page(path):
 # Cada dirección recibe solo su interfaz: el cliente nunca descarga el panel.
 html=(ROOT/'index.html').read_text(encoding='utf-8')
 for k in (('C',) if path in ('/admin','/player') else ('A',)):
  html=re.sub(r'<!--%s-->.*?<!--/%s-->|/\*%s\*/.*?/\*/%s\*/'%(k,k,k,k),'',html,flags=re.S)
 return html.encode()
def page_owners(): return (ROOT/'propietarios.html').read_bytes()
def page_sellers(): return (ROOT/'vendedores.html').read_bytes()
def page_super(): return (ROOT/'super.html').read_bytes()
def page_parques(): return (ROOT/'parques.html').read_bytes()
def owner_summary(bar_id,allowed):
 """Resumen del bar para su propietario: solo lo que sus permisos dejan ver."""
 out={}; now=int(time.time()); day=(now-18000)//86400*86400+18000
 with multibar.use(bar_id), db() as c:
  one=lambda sql,*a:c.execute(sql,a).fetchone()[0] or 0
  asked="SELECT COUNT(*) FROM requests WHERE status!='rejected' AND mesa NOT IN ('DJ','Barra')"
  if 'clientes' in allowed: out['clients']={'total':one('SELECT COUNT(*) FROM customers'),'online':one('SELECT COUNT(*) FROM customers WHERE blocked=0 AND seen>?',now-clientes.ONLINE),'credits':one('SELECT SUM(delta) FROM credits')}
  if 'musica' in allowed:
   cur=c.execute("SELECT title,artist,mesa FROM requests WHERE id=? AND status='playing'",(setting(c,'current') or 0,)).fetchone()
   out['music']={'now':clean(cur),'paused':setting(c,'paused')=='1','queue':one("SELECT COUNT(*) FROM requests WHERE status='queued'"),'today':one(asked+' AND created>=?',day)}
  if 'pos' in allowed:
   out['pos']={'sales':one("SELECT COUNT(*) FROM pos_sales WHERE status='paid' AND paid_at>=?",day),'money':one('SELECT SUM(amount) FROM pos_payments WHERE created>=?',day),'open':one("SELECT COUNT(*) FROM pos_sales WHERE status='open'"),'cash':bool(pos.open_cash(c))}
  if 'mensajes' in allowed: out['messages']={'services':one("SELECT COUNT(*) FROM services WHERE status='pending'"),'orders':one("SELECT COUNT(*) FROM orders WHERE status='pending'")}
  if 'estadisticas' in allowed: out['stats']={'week':one(asked+' AND created>=?',day-6*86400),'total':one(asked),'used':-one('SELECT SUM(delta) FROM credits WHERE request IS NOT NULL'),'top':rows(c,"SELECT title,COUNT(*) AS times FROM requests WHERE status!='rejected' AND mesa NOT IN ('DJ','Barra') AND created>=? GROUP BY video ORDER BY times DESC,MAX(id) DESC LIMIT 3",day-6*86400)}
 return out
def library():
 """Llena la música automática de cada bar, de a una búsqueda por turno. La cuota diaria de YouTube se reparte."""
 bars=[b['id'] for b in multibar.all_bars() if b['status']=='active']
 radio.DAILY=max(1,radio.BUDGET//max(len(bars),1)); again=bool(KEY)
 while again:
  again=False
  for bar in bars:
   with multibar.use(bar):
    try:
     if radio.load(db,KEY,music.artist,youtube_error): kick(); again=True
    except Exception as e: print('Biblioteca automática:',type(e).__name__,flush=True)
# El panel abre estas páginas dentro de sí mismo para no cortar la música. Ningún otro sitio puede hacerlo.
FRAMED=('/pos','/geo','/parques','/propietarios','/super')
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a): pass
 def send(self,status,data,ctype='application/json; charset=utf-8',cookie=None,cache='no-store'):
  raw=json.dumps(data,ensure_ascii=False).encode() if ctype.startswith('application/json') else data
  if ctype.startswith('text/html') and not getattr(self,'raw_page',False): raw=multibar.render(raw)
  used=getattr(self,'owner_used',None)
  if used and status==200 and self.command=='POST':
   self.owner_used=None; owners.log_use(used,urllib.parse.urlparse(self.path).path,getattr(self,'body',{}))
  cookies=cookie if isinstance(cookie,list) else [cookie] if cookie else []   # una lista ya trae los nombres definitivos
  if isinstance(cookie,str) and not cookie.startswith('superadmin='): cookies=[multibar.cookie_header(cookie)]
  self.send_response(status); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(raw))); self.send_header('Cache-Control',cache); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','strict-origin-when-cross-origin'); own=status==200 and ctype.startswith('text/html') and self.command=='GET' and urllib.parse.urlparse(self.path).path.rstrip('/') in FRAMED
  self.send_header('X-Frame-Options','SAMEORIGIN' if own else 'DENY'); self.send_header('Content-Security-Policy',"frame-ancestors %s; base-uri 'self'; object-src 'none'"%("'self'" if own else "'none'"))
  if SECURE: self.send_header('Strict-Transport-Security','max-age=31536000')
  for value in cookies: self.send_header('Set-Cookie',value)
  self.end_headers(); self.wfile.write(raw)
 def ip(self):
  # Detrás del proxy de Railway todas las conexiones llegan desde la misma IP.
  return (ON_RAILWAY and self.headers.get('X-Real-IP')) or self.client_address[0]
 def cookie(self,name):
  try: return SimpleCookie(self.headers.get('Cookie',''))[name if name in ('superadmin','propietario','vendedor') else multibar.cookie_name(name)].value
  except Exception: return ''
 def device(self,c):
  token=self.cookie('device')
  return c.execute('SELECT * FROM devices WHERE token=?',(digest(token),)).fetchone() if token else None
 def admin_session(self):
  try:
   token=self.cookie('session')
   if not token: return False
   with db() as c: return bool(c.execute('SELECT 1 FROM sessions WHERE token=? AND expires>?',(digest(token),int(time.time()))).fetchone())
  except (KeyError,ValueError): return False
 def only_employee(self,cookie):
  """Al entrar un empleado se cierran en ese navegador las sesiones de administrador, propietario y plataforma."""
  tail='=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0'+('; Secure' if SECURE else ''); out=[multibar.cookie_header(cookie)+('; Secure' if SECURE else '')]
  if self.cookie('session'):
   with db() as c: c.execute('DELETE FROM sessions WHERE token=?',(digest(self.cookie('session')),))
   out.append(multibar.cookie_name('session')+tail)
  if self.cookie('propietario'): owners.close(self.cookie('propietario')); out.append('propietario'+tail)
  if self.cookie('superadmin'):
   with multibar.platform() as c: c.execute('DELETE FROM super_sessions WHERE token=?',(multibar.digest(self.cookie('superadmin')),))
   out.append('superadmin'+tail)
  return out
 def owner(self):
  """Propietario con sesión en ESTE bar. Un propietario de otro bar es un desconocido aquí."""
  if not hasattr(self,'owner_row'): self.owner_row=owners.find(self.cookie('propietario'))
  o=self.owner_row
  return o if o and o['bar_id']==multibar.current_id() and not o['must_change'] else None
 def pos_boss(self):
  """Quien administra a los empleados de este bar, o None."""
  with db() as c: user=pos.current(self,c)
  return user if user and user['role']=='administrador' else None
 def auth(self):
  """Administrador del bar, o su propietario si tiene permiso para esta dirección."""
  if self.admin_session(): return True
  o=self.owner()
  if not o or not owners.allowed(o,urllib.parse.urlparse(self.path).path): return False
  self.owner_used=o; return True
 def limited(self,box,key,most,seconds):
  now=time.time()
  with lock:
   found=[t for t in box.get(key,[]) if now-t<seconds]; box[key]=found
   return len(found)>=most
 def session(self,c,phone,token):
  old=self.device(c)
  if old: c.execute('DELETE FROM devices WHERE id=?',(old['id'],))
  c.execute("INSERT INTO devices(token,phone,status,created) VALUES(?,?,'ok',?)",(digest(token),phone,int(time.time())))
 def welcome(self,token):
  return self.send(200,{'ok':True,'status':'ok'},cookie='device='+token+'; Path=/; HttpOnly; SameSite=Strict; Max-Age='+str(DEVICE_AGE)+('; Secure' if SECURE else ''))
 def account(self,d):
  """Entrada de clientes: celular, nombre y mesa. Sin contraseña, sin correo y sin aprobación."""
  ip=self.ip(); token=secrets.token_urlsafe(32)
  phone=phone_number(d.get('phone','')); name=full_name(d.get('name','')); mesa=table(d.get('mesa',''))
  if not phone: return self.send(400,{'error':'Escribe un número de celular válido, por ejemplo 300 123 4567.'})
  if not name: return self.send(400,{'error':'Escribe tu nombre.'})
  if not mesa:
   with db() as c: away=d.get('delivery') is True and servicio.delivers(c)   # pide desde afuera: no tiene mesa
   if not away: return self.send(400,{'error':'Escribe tu número de mesa.'})
  if self.limited(signups,ip,60,600): return self.send(429,{'error':'Demasiados intentos. Espera unos minutos.'})
  with lock: signups.setdefault(ip,[]).append(time.time())
  with db() as c:
   c.execute('BEGIN IMMEDIATE')
   user=c.execute('SELECT blocked,clave FROM customers WHERE phone=?',(phone,)).fetchone()
   if user and user['blocked']: return self.send(403,{'error':BLOCKED})
   if user and user['clave']:
    # Solo quien puso contraseña en su perfil la necesita para entrar.
    given=str(d.get('clave') or '')[:100]; key='cliente:%d:%s'%(multibar.current_id(),phone)
    if not given: return self.send(403,{'error':'Este número tiene contraseña. Escríbela para entrar.','clave':True})
    if owners.hit(key,8,900): return self.send(429,{'error':'Demasiados intentos. Espera quince minutos.','clave':True})
    if not owners.matches(given,user['clave']): return self.send(403,{'error':'La contraseña no es correcta. Si la olvidaste, pide en la barra que te la quiten.','clave':True})
    owners.forgive(key)
   if not user:
    c.execute('INSERT INTO customers(phone,created,name,mesa) VALUES(?,?,?,?)',(phone,int(time.time()),name,mesa)); welcome_credits(c,phone)
   else: c.execute("UPDATE customers SET name=CASE WHEN name='' THEN ? ELSE name END,mesa=? WHERE phone=?",(name,mesa,phone))
   self.session(c,phone,token)
  return self.welcome(token)
 def tv_events(self):
  if not tv_slots.acquire(blocking=False): return self.send(503,{'error':'Demasiadas pantallas conectadas.'})
  try:
   self.send_response(200); self.send_header('Content-Type','text/event-stream; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('X-Accel-Buffering','no'); self.end_headers()
   last=None; quiet=0
   # La conexión se renueva cada 10 minutos; el navegador reconecta solo.
   for _ in range(600):
    if quiet and quiet%10==0 and (multibar.get(multibar.current_id()) or {}).get('status')!='active': break
    data=json.dumps(tv_state(),ensure_ascii=False)
    if data!=last: self.wfile.write(('data: '+data+'\n\n').encode()); last=data; quiet=0
    elif quiet>=15: self.wfile.write(b': ok\n\n'); quiet=0
    self.wfile.flush(); time.sleep(1); quiet+=1
  except (BrokenPipeError,ConnectionResetError): pass
  finally: tv_slots.release()
 def route(self,method):
  """Decide a qué bar pertenece la solicitud antes de tocar cualquier dato."""
  u=urllib.parse.urlparse(self.path); p=u.path; multibar.enter(1); self.raw_page=False
  if p in ('/super','/super/manual','/super/comprobante') or p.startswith('/api/super/'): return self.super_area(method,p)
  if p in ('/entrar','/entrar/','/cuenta','/cuenta/') or p.startswith('/api/entrar'): return self.login_area(method,p)
  if p.startswith('/unirse/') or p.startswith('/api/unirse'): return self.join_area(method,p)
  if p=='/avisos-sw.js' and method=='GET': return self.send(200,(ROOT/'nebula'/'avisos-sw.js').read_bytes(),'text/javascript; charset=utf-8')
  if p=='/api/avisos' and method=='POST':   # lo pide el celular al recibir un push; vale por su propia dirección de push
   d=self.body_json(4000)
   try: return self.send(200,avisos.pick(d or {}))
   except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
  if p=='/favicon.ico': self.path=p='/nebula/favicon.svg'
  if p=='/salud': return self.send(200,{'ok':True}) if method=='GET' else self.send(405,{'error':'Solo GET'})
  if p=='/api/pagos/wompi': return self.wompi(method)
  if p=='/api/pagos/nequi' or p.startswith('/api/pagos/nequi/'): return self.nequi(method,p)
  if sitio.owns(p,self.headers.get('Host','')): return self.site(method,p)
  # La portada es la pantalla de ingreso. Un cliente que ya entró al primer bar sigue llegando directo a su menú.
  if method=='GET' and p=='/' and not self.is_client(): return self.login_area(method,'/entrar')
  if p in ('/propietarios','/propietarios/','/propietarios/comprobante') or p.startswith('/api/owner/'): return self.owner_area(method,p)
  if p in ('/vendedores','/vendedores/') or p.startswith('/api/vendedor/'): return self.seller_area(method,p)
  prefix=''; bar_id=1
  m=re.match(r'^/bar/([a-z0-9-]{1,40})(/.*)?$',p)
  if m:
   bar=multibar.get(m[1])
   if not bar: return self.send_error_page(404,'Ese establecimiento no existe.',p)
   bar_id=bar['id']; prefix='/bar/'+bar['slug']; p=m[2] or '/'
   self.path=p+('?'+u.query if u.query else '')
  bar=multibar.get(bar_id); multibar.enter(bar_id,prefix)
  if bar['status']=='active' and autorregistro.expire(bar_id): bar=multibar.get(bar_id)   # el segundo en que se cumplen las 24 horas
  ended=autorregistro.message(bar_id) if bar['status']=='suspended' else None
  if ended: return self.send_error_page(503,ended,p,'/propietarios','Entrar a mi portal')
  if bar['status']!='active': return self.send_error_page(503,'Este establecimiento ya no está en funcionamiento.' if bar['status']=='archived' else 'Este establecimiento está suspendido. Comunícate con el administrador de la plataforma.',p,'/entrar','Ir a la entrada de NEBULA')
  off=multibar.module_off(bar,p)
  if off: return self.send_error_page(403,'Este módulo no está habilitado en este bar: %s.'%off.lower(),p)
  if method=='GET' and p=='/api/logo':   # el logo es público; aquí solo se dice de quién es y si el bar ya cargó el suyo
   return self.send(200,{'name':bar['name'],'has':bool(bar['logo']) or bar['id']==1})
  # Sin permiso: respuesta clara. (El POS y la entrada de empleados deciden aparte.)
  if owners.required(p) and not p.startswith('/api/pos/') and self.owner() and not self.admin_session() and not owners.allowed(self.owner(),p):
   return self.send_error_page(403,'Tu cuenta de propietario no tiene permiso para esta sección.',p)
  if method=='GET' and p=='/logo.jpg':
   logo=multibar.logo()
   if logo: return self.send(200,*logo)
  return self.get_bar() if method=='GET' else self.post_bar()
 def send_error_page(self,status,text,p,link='',label=''):
  if self.command=='POST':
   # Se descarta el cuerpo antes de responder para que el navegador reciba el mensaje.
   n=self.headers.get('Content-Length','0')
   if n.isdigit(): self.rfile.read(min(int(n),600000))
  if '/api/' in p: return self.send(status,{'error':text})
  self.raw_page=True
  return self.send(status,('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><body style="background:#0c0818;color:#fff;font:18px system-ui;padding:40px;text-align:center"><p>%s</p>%s'%(text,'<p><a href="%s" style="color:#ffd166">%s</a></p>'%(link,label) if link else '')).encode(),'text/html; charset=utf-8')
 def do_GET(self): self.route('GET')
 def do_POST(self): self.route('POST')
 def body_json(self,most):
  """Cuerpo JSON con tope de tamaño, o None."""
  try:
   n=int(self.headers.get('Content-Length','0'))
   if n>most or n<0: return None
   d=json.loads(self.rfile.read(n)); return d if isinstance(d,dict) else None
  except Exception: return None
 def is_client(self):
  if not self.cookie('device') or multibar.get(1)['status']!='active': return False   # si el primer bar no opera, la portada sigue abriendo para todos
  with db() as c: dev=self.device(c)
  return bool(dev and dev['active'] and dev['status']=='ok')
 def open_bars(self):
  """Bares activos para que el cliente elija dónde está: solo nombre, ciudad y si lleva domicilios."""
  out=[]
  for b in multibar.all_bars():
   if b['status']!='active' or autorregistro.info(b['id']): continue   # un bar en prueba sin revisar no sale en la lista pública: sus clientes entran con su QR
   with multibar.use(b['id']), db() as c: out.append({'name':b['name'],'city':b['city'],'base':'' if b['id']==1 else '/bar/'+b['slug'],'delivery':bool(servicio.delivers(c))})
  return out
 def login_area(self,method,p):
  """Entrada única: correo y contraseña de cualquier cuenta. Cada una llega a su propio panel, con su propia sesión."""
  self.raw_page=True
  if method=='GET':
   if p=='/api/entrar/bares': return self.send(200,{'items':self.open_bars()})
   if p.startswith('/api/'): return self.send(404,{'error':'No encontrado'})
   return self.send(200,(ROOT/('cuenta.html' if p.startswith('/cuenta') else 'entrar.html')).read_bytes(),'text/html; charset=utf-8')
  if not self.headers.get('Content-Type','').startswith('application/json'): return self.send(415,{'error':'Se requiere JSON'})
  d=self.body_json(4000)
  if d is None: return self.send(400,{'error':'Solicitud inválida'})
  try:
   if p=='/api/entrar/recuperar':
    if not multibar.configured(PASSWORD): raise multibar.Stop('Falta configurar SUPERADMIN_PASSWORD en Railway.',503)
    return self.send(200,cuentas.recover_super(d,self.ip()))
   if p=='/api/entrar/crear': return self.send(200,cuentas.register(d,self.ip()))
   if p=='/api/entrar/credenciales': return self.send(200,cuentas.renew(d,self.ip()))
   if p!='/api/entrar': return self.send(404,{'error':'No encontrado'})
   a=cuentas.login(d,self.ip())
   if 'change' in a: return self.send(200,a)
   if a['kind']=='super' and not multibar.configured(PASSWORD): raise multibar.Stop('Falta configurar SUPERADMIN_PASSWORD en Railway.',503)
   name,token,seconds,url=cuentas.open_session(a)
  except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
  tail='; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d'+('; Secure' if SECURE else '')
  with multibar.use(a['bar_id'] or 1):
   if a['kind']=='empleado': return self.send(200,{'ok':True,'url':url},cookie=self.only_employee('pos=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d'%(token,seconds)))
   cookies=[(multibar.cookie_name(name) if name=='session' else name)+'='+token+tail%seconds]
   if name=='propietario' and self.cookie('session'):   # manda la cuenta del propietario, no una sesión de administrador anterior
    with db() as c: c.execute('DELETE FROM sessions WHERE token=?',(digest(self.cookie('session')),))
    cookies.append(multibar.cookie_name('session')+'='+tail%0)
  if a['kind']=='super': multibar.security_event('ingreso al control central','',self.ip())
  return self.send(200,{'ok':True,'url':url},cookie=cookies)
 def join_area(self,method,p):
  """Autorregistro de empleados: aquí solo se deja una solicitud. No abre sesión ni da acceso a ningún bar."""
  self.raw_page=True
  if method=='GET': return self.send(404,{'error':'No encontrado'}) if p.startswith('/api/') else self.send(200,(ROOT/'unirse.html').read_bytes(),'text/html; charset=utf-8')
  if not self.headers.get('Content-Type','').startswith('application/json'): return self.send(415,{'error':'Se requiere JSON'})
  d=self.body_json(4000)
  if d is None: return self.send(400,{'error':'Solicitud inválida'})
  try:
   if p=='/api/unirse/enlace': return self.send(200,inscripciones.public(d.get('token')))
   if p=='/api/unirse/estado': return self.send(200,inscripciones.follow(d))
   if p=='/api/unirse': return self.send(200,inscripciones.apply(d,self.ip()))
   return self.send(404,{'error':'No encontrado'})
  except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
 def wompi(self,method):
  """Notificaciones de Wompi. No usa sesión: vale por su firma y por la consulta directa a Wompi."""
  if method!='POST': return self.send(405,{'error':'Solo POST'})
  if self.limited(attempts,'wompi:'+self.ip(),120,60): return self.send(429,{'error':'Demasiadas solicitudes'})
  with lock: attempts.setdefault('wompi:'+self.ip(),[]).append(time.time())
  d=self.body_json(30000)
  if d is None: return self.send(400,{'error':'Solicitud inválida'})
  code,result=billing.event(d,self.ip()); return self.send(code,{'result':result})
 def nequi(self,method,p):
  """Avisos de Nequi. Exige nuestra clave y luego consulta el estado directamente en Nequi."""
  if method!='POST': return self.send(405,{'error':'Solo POST'})
  if self.limited(attempts,'nequi:'+self.ip(),120,60): return self.send(429,{'error':'Demasiadas solicitudes'})
  with lock: attempts.setdefault('nequi:'+self.ip(),[]).append(time.time())
  n=self.headers.get('Content-Length','0')
  if not n.isdigit() or int(n)>30000: return self.send(400,{'error':'Solicitud inválida'})
  code,result=billing.nequi_event(self.rfile.read(int(n)),(p[len('/api/pagos/nequi/'):],self.headers.get('x-api-key','')),self.ip()); return self.send(code,{'result':result})
 def receipt(self,bar_id=None):
  ref=(urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get('ref') or [''])[0]
  try: return self.send(200,billing.receipt(ref,bar_id),'text/html; charset=utf-8')
  except multibar.Stop as e: return self.send_error_page(e.status,str(e),'/comprobante')
 def site(self,method,p):
  """Página comercial, privacidad y solicitudes. Es pública y no toca datos de ningún bar."""
  self.raw_page=True
  if method=='GET':
   code,data,ctype,cache=sitio.get(p); return self.send(code,data,ctype,cache=cache)
  if not self.headers.get('Content-Type','').startswith('application/json'): return self.send(415,{'error':'Se requiere JSON'})
  if p=='/api/sitio/registro': return self.self_register()
  d=self.body_json(4000)
  if d is None: return self.send(400,{'error':'Solicitud inválida'})
  try: return self.send(200,sitio.post(p,d,self.ip()))
  except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
 def self_register(self):
  """Un propietario crea su bar desde la página comercial y queda con su sesión abierta."""
  d=self.body_json(450000)   # incluye el logo
  if d is None: return self.send(400,{'error':'Solicitud inválida o logo demasiado pesado.'})
  try: data,token=autorregistro.register(d,self.ip(),init_bar)
  except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
  old=self.cookie('propietario')
  if old: owners.close(old)
  return self.send(200,data,cookie='propietario=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d%s'%(token,owners.SESSION,'; Secure' if SECURE else ''))
 def owner_area(self,method,p):
  """Portal para propietarios: aparte del acceso de clientes, de /admin y de /super."""
  self.raw_page=True; token=self.cookie('propietario'); action=p.rsplit('/',1)[1]
  if method=='GET':
   if p=='/propietarios/comprobante':
    owner=owners.find(token)
    return self.receipt(owner['bar_id']) if owner and not owner['must_change'] else self.send_error_page(401,'Entra primero a tu portal.',p,'/propietarios','Entrar')
   if not p.startswith('/api/'): return self.send(200,page_owners(),'text/html; charset=utf-8')
   owner=owners.find(token)
   if action in ('perfil','perfil_bar'): return self.owner_profile(owner,action,None) if owner and not owner['must_change'] else self.send(401,{'error':'Ingresa con tu cuenta.'})
   if action=='domiciliario': return self.send(200,mensajeros.of_bar(owner['bar_id'])) if owner and not owner['must_change'] else self.send(401,{'error':'Ingresa con tu cuenta.'})
   if action!='state': return self.send(404,{'error':'No encontrado'})
   if not owner: return self.send(401,{'error':'Ingresa con tu cuenta.','mail':owners.mail_ready()})
   return self.send(200,owners.state(owner,owner_summary))
  if not self.headers.get('Content-Type','').startswith('application/json'): return self.send(415,{'error':'Se requiere JSON'})
  try:
   n=int(self.headers.get('Content-Length','0'))
   # Solo el cambio de logo, con sesión válida, admite un envío grande.
   if n>(700000 if action in ('brand','perfil','perfil_bar') and owners.find(token) else 2000) or n<0: raise ValueError()
   d=json.loads(self.rfile.read(n)); assert isinstance(d,dict)
  except Exception: return self.send(400,{'error':'Solicitud inválida'})
  if action in ('perfil','perfil_bar'):
   owner=owners.find(token)
   if not owner or owner['must_change']: return self.send(401,{'error':'Ingresa con tu cuenta.'})
   return self.owner_profile(owner,action,d)
  try: data,fresh,bar_id=owners.post(action,d,token,self.ip())
  except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
  if fresh is None: return self.send(200,data)
  if fresh and token and action=='login': owners.close(token)
  tail='; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d'+('; Secure' if SECURE else '')
  cookies=['propietario='+fresh+tail%(owners.SESSION if fresh else 0)]
  if action=='login':
   # En este navegador manda la cuenta del propietario, no una sesión de administrador anterior.
   with multibar.use(bar_id):
    old=self.cookie('session')
    if old:
     with db() as c: c.execute('DELETE FROM sessions WHERE token=?',(digest(old),))
     cookies.append(multibar.cookie_name('session')+'='+tail%0)
  return self.send(200,data,cookie=cookies)
 def seller_area(self,method,p):
  """Vendedores comerciales: su sesión no abre ningún bar ni el Control Central."""
  self.raw_page=True; token=self.cookie('vendedor'); action=p.rsplit('/',1)[1]
  if method=='GET':
   if not p.startswith('/api/'): return self.send(200,page_sellers(),'text/html; charset=utf-8')
   me=vendedores.find(token)
   if action=='perfil': return self.seller_profile(me,None) if me and not me['must_change'] else self.send(401,{'error':'Ingresa con tu usuario y contraseña.'})
   if action!='state': return self.send(404,{'error':'No encontrado'})
   return self.send(200,vendedores.state(me)) if me else self.send(401,{'error':'Ingresa con tu usuario y contraseña.'})
  if not self.headers.get('Content-Type','').startswith('application/json'): return self.send(415,{'error':'Se requiere JSON'})
  me=vendedores.find(token) if action=='perfil' else None
  d=self.body_json(200000 if me else 4000)
  if d is None: return self.send(400,{'error':'Solicitud inválida'})
  if action=='perfil': return self.seller_profile(me,d) if me and not me['must_change'] else self.send(401,{'error':'Tu sesión terminó. Vuelve a ingresar.'})
  try: data,fresh=vendedores.post(action,d,token,self.ip())
  except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
  if fresh is None: return self.send(200,data)
  return self.send(200,data,cookie=['vendedor=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d%s'%(fresh,vendedores.SESSION if fresh else 0,'; Secure' if SECURE else '')])
 def prove_super(self,d):
  """Cambiar credenciales ajenas exige escribir otra vez la clave del superadministrador: no basta la sesión abierta."""
  key='super:'+self.ip(); now=time.time(); given=str(d.pop('auth',''))[:100]
  with lock:
   a=[t for t in attempts.get(key,[]) if now-t<900]; attempts[key]=a
   if len(a)>=5: raise multibar.Stop('Demasiados intentos. Espera quince minutos.',429)
   good=multibar.check_main('super',given)
   if good: attempts.pop(key,None)
   else: a.append(now)
  if not good: multibar.security_event('clave de superadministrador incorrecta','al restablecer accesos',self.ip()); raise multibar.Stop('Tu contraseña de superadministrador no es correcta.',403)
 # ---------- EDITAR PERFIL: cada ruta saca la cuenta de su propia sesión ----------
 def profile_of(self,p):
  """(tipo, referencia) de quien tiene la sesión que pide esa ruta, o None."""
  who=p.rsplit('/',1)[1]
  if who=='bar': who='admin'; bar=True
  else: bar=False
  if who=='cliente':
   with db() as c:
    dev=self.device(c)
    if not dev or not dev['active'] or dev['status']!='ok': return None
    if c.execute('SELECT blocked FROM customers WHERE phone=?',(dev['phone'],)).fetchone()[0]: return None
    return 'cliente',dev['phone']
  if who=='empleado':
   token=self.cookie('pos')
   if not token: return None
   with db() as c: r=c.execute('SELECT u.id FROM pos_sessions s JOIN pos_users u ON u.id=s.user WHERE s.token=? AND s.expires>? AND u.active=1',(digest(token),int(time.time()))).fetchone()
   return ('empleado',r['id']) if r else None
  if who!='admin': return None
  if self.admin_session():
   if bar: return 'bar',multibar.current_id()
   with db() as c: r=c.execute('SELECT who FROM session_who WHERE token=?',(digest(self.cookie('session')),)).fetchone()
   n=r['who'] if r else None
   if n is None: return 'vieja',0
   if n==-1: return 'invitado',0
   return ('administrador',n) if n else ('admin',0)
  o=self.owner()
  if not o: return None
  if bar: return ('bar',o['bar_id']) if 'configuracion' in o['perms'] else None
  return 'propietario',o['id']
 PROFILE_NOTE={'vieja':'Sal y vuelve a entrar con tu usuario para editar tu perfil.','invitado':'Entraste desde el Control Central. Tu perfil se edita allá.'}
 def profile_get(self,p):
  found=self.profile_of(p)
  if not found: return self.send(401,{'error':'Entra con tu cuenta para ver tu perfil.'})
  kind,ref=found
  if kind in self.PROFILE_NOTE: return self.send(409,{'error':self.PROFILE_NOTE[kind]})
  if kind=='bar': return self.send(200,perfiles.bar_view(ref))
  try:
   with (db() if kind in ('cliente','empleado') else multibar.platform()) as c: data=perfiles.view(c,kind,ref)
  except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
  if kind=='cliente': data['bar']=perfiles.bar_card()
  if self.profile_of('/bar'): data=perfiles.with_logo(data,multibar.current_id()) if kind in ('admin','administrador','propietario') else data
  return self.send(200,data)
 def profile_post(self,p,d):
  found=self.profile_of(p)
  if not found: return self.send(401,{'error':'Entra con tu cuenta para editar tu perfil.'})
  kind,ref=found
  if kind in self.PROFILE_NOTE: return self.send(409,{'error':self.PROFILE_NOTE[kind]})
  try:
   if kind=='propietario': return self.owner_profile(self.owner(),'perfil',d)
   if kind=='bar':
    o=None if self.admin_session() else self.owner(); changed=perfiles.bar_save(ref,d,o['name'] if o else 'Administrador')
    if o and changed: owners.log(o,'Editó los datos del bar',', '.join(changed))
    return self.send(200,{'ok':True})
   if kind in ('cliente','empleado'):
    with db() as c:
     c.execute('BEGIN IMMEDIATE'); now,changed=perfiles.save(c,kind,ref,d,number=phone_number)
     if 'contraseña' in changed:
      if kind=='cliente': c.execute('UPDATE devices SET active=0 WHERE phone=? AND token!=?',(now,digest(self.cookie('device'))))
      else: c.execute('DELETE FROM pos_sessions WHERE user=? AND token!=?',(ref,digest(self.cookie('pos'))))
     if changed and kind=='cliente': c.execute('INSERT INTO admin_log(actor,action,phone,detail,created) VALUES(?,?,?,?,?)',('Cliente','Editó su perfil',now,', '.join({'phone':'número (antes %s)'%ref,'name':'nombre','email':'correo'}.get(x,x) for x in changed),int(time.time())))
     if changed and kind=='empleado': pos.log(c,{'name':c.execute('SELECT name FROM pos_users WHERE id=?',(ref,)).fetchone()[0]},'Editó su perfil',', '.join(changed))
     if kind=='empleado': who=c.execute('SELECT email,username FROM pos_users WHERE id=?',(ref,)).fetchone()
    if kind=='empleado': cuentas.note_change(kind,multibar.current_id(),who['email'] or who['username'],changed,self.ip())
    return self.send(200,{'ok':True})
   logo=perfiles.take_logo(d)
   with multibar.platform() as c:
    _,changed=perfiles.save(c,kind,ref,d)
    if changed: multibar.audit(c,multibar.current_id(),'Un administrador editó su perfil',', '.join(changed))
    who=perfiles.row(c,kind,ref)
   cuentas.note_change(kind,multibar.current_id(),who['email'] or who['username'],changed,self.ip())
   if logo: perfiles.bar_save(multibar.current_id(),{'logo':logo},'Administrador')
   if 'contraseña' in changed:
    # Se cierran sus otras sesiones; las de los demás administradores siguen abiertas.
    with db() as c: c.execute('DELETE FROM sessions WHERE token!=? AND (token IN (SELECT token FROM session_who WHERE who=?) OR token NOT IN (SELECT token FROM session_who))',(digest(self.cookie('session')),ref))
   return self.send(200,{'ok':True})
  except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
 def owner_profile(self,owner,action,d):
  try:
   if action=='perfil_bar':
    if 'configuracion' not in owner['perms']: raise multibar.Stop('Tu cuenta no tiene permiso para cambiar los datos del bar.',403)
    if d is None: return self.send(200,perfiles.bar_view(owner['bar_id']))
    changed=perfiles.bar_save(owner['bar_id'],d,owner['name'])
    if changed: owners.log(owner,'Editó los datos del bar',', '.join(changed))
    return self.send(200,{'ok':True})
   mine='configuracion' in owner['perms']; logo=perfiles.take_logo(d) if d and mine else None
   with multibar.platform() as c:
    if d is None: data=perfiles.view(c,'propietario',owner['id']); return self.send(200,perfiles.with_logo(data,owner['bar_id']) if mine else data)
    _,changed=perfiles.save(c,'propietario',owner['id'],d); fresh=owners.open_session(c,owner['id'],owner['bar_id']) if 'contraseña' in changed else None
   if logo: changed+=perfiles.bar_save(owner['bar_id'],{'logo':logo},owner['name'])
   if changed: owners.log(owner,'Editó su perfil',', '.join(changed))
   cuentas.note_change('propietario',owner['bar_id'],owners.email_of(d.get('email')) or owner['email'] or owner['username'],changed,self.ip())
   return self.send(200,{'ok':True},cookie=['propietario=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d%s'%(fresh,owners.SESSION,'; Secure' if SECURE else '')] if fresh else None)
  except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
 def seller_profile(self,me,d):
  try:
   with multibar.platform() as c:
    if d is None: return self.send(200,perfiles.view(c,'vendedor',me['id']))
    _,changed=perfiles.save(c,'vendedor',me['id'],d); fresh=None
    if 'contraseña' in changed: c.execute('DELETE FROM seller_sessions WHERE seller=?',(me['id'],)); fresh=vendedores.open_session(c,me['id'])
    if changed: vendedores.log(c,me['id'],me['name'],'Editó su perfil',', '.join(changed))
    who=perfiles.row(c,'vendedor',me['id'])
   cuentas.note_change('vendedor',0,who['email'] or who['username'],changed,self.ip())
   return self.send(200,{'ok':True},cookie=['vendedor=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d%s'%(fresh,vendedores.SESSION,'; Secure' if SECURE else '')] if fresh else None)
  except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
 def super_profile(self,kind,ref,d):
  """El superadministrador edita la ficha de otra cuenta. Las contraseñas ajenas se restablecen aparte, con su clave."""
  if kind not in ('propietario','administrador','vendedor','bar') or not re.fullmatch(r'\d{1,9}',str(ref)): raise multibar.Stop('Cuenta no encontrada.',404)
  ref=int(ref)
  if kind=='bar':
   if not multibar.get(ref): raise multibar.Stop('Bar no encontrado.',404)
   if d is None: return perfiles.bar_view(ref)
   perfiles.bar_save(ref,d,'Superadministrador'); return {'ok':True}
  logo=perfiles.take_logo(d) if d else None
  with multibar.platform() as c:
   r=perfiles.row(c,kind,ref); bar=r.get('bar_id')
   if d is None: data=perfiles.view(c,kind,ref,own=False); return perfiles.with_logo(data,bar) if bar else data
   _,changed=perfiles.save(c,kind,ref,d,own=False)
   if changed: multibar.audit(c,r.get('bar_id') or 0,'Editó el perfil de un '+kind,'%s · %s'%(r['username'],', '.join(changed)))
   if changed and kind=='vendedor': vendedores.log(c,ref,vendedores.BOSS,'Editó el perfil',', '.join(changed))
  if logo and bar: perfiles.bar_save(bar,{'logo':logo},'Superadministrador')
  return {'ok':True}
 def super_area(self,method,p):
  self.raw_page=True
  token=self.cookie('superadmin'); ok=multibar.is_super(token,PASSWORD); secure='; Secure' if SECURE else ''
  if method=='GET':
   if p=='/super': return self.send(200,page_super(),'text/html; charset=utf-8')
   if p=='/super/manual' and ok: return self.send(200,sitio.manual('MANUAL-SUPERADMIN','/super'),'text/html; charset=utf-8')
   if p=='/super/comprobante' and ok: return self.receipt()
   if p in ('/super/manual','/super/comprobante'): return self.send_error_page(401,'Entra primero al Control Central.',p,'/super','Entrar')
   if not ok: return self.send(401,{'error':'Solo el superadministrador.','configured':multibar.configured(PASSWORD)})
   if p=='/api/super/state': return self.send(200,{**multibar.overview(),'owners':owners.listing(),'owner_perms':owners.PERMS,'mail':owners.mail_ready(),**billing.panel(),**vendedores.panel(),'leads':sitio.leads(),'registros':len(cuentas.requests()),'inscripciones':inscripciones.waiting(),'security':multibar.security_items(),'public_host':sitio.HOST})
   if p=='/api/super/catalog': return self.send(200,productos.panel())
   if p=='/api/super/autorregistros': autorregistro.tick(); return self.send(200,autorregistro.listing())
   if p=='/api/super/autorregistro_logo':
    who=(urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get('bar') or [''])[0]; raw=autorregistro.logo(int(who)) if re.fullmatch(r'\d{1,6}',who) else None
    return self.send(200,raw,'image/png' if raw[:4]==b'\x89PNG' else 'image/jpeg') if raw else self.send(404,{'error':'Sin logo.'})
   if p=='/api/super/bajas': return self.send(200,{'items':bajas.listing()})
   if p=='/api/super/bar_check':
    who=(urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get('bar') or [''])[0]
    try: return self.send(200,bajas.check(int(who) if re.fullmatch(r'\d{1,6}',who) else 0))
    except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
   if p=='/api/super/colaboradores': return self.send(200,colaboradores.listing())
   if p=='/api/super/colaborador_foto':
    q=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query); whole=lambda k:int(q[k][0]) if re.fullmatch(r'\d{1,9}',(q.get(k) or [''])[0]) else -1
    try: raw=colaboradores.picture((q.get('kind') or [''])[0],whole('bar'),whole('ref'))
    except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
    return self.send(200,raw,'image/png' if raw[:4]==b'\x89PNG' else 'image/webp' if raw[8:12]==b'WEBP' else 'image/jpeg')
   if p in ('/api/super/domicilios_negocios','/api/super/domicilios_negocio','/api/super/negocio_logo'):
    q=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query); whole=lambda k:int(q[k][0]) if re.fullmatch(r'\d{1,9}',(q.get(k) or [''])[0]) else 0
    if p.endswith('negocios'): return self.send(200,despachos.listing())
    if p.endswith('_logo'):
     b=multibar.get(whole('bar')); raw=bytes(b['logo']) if b and b['logo'] else None
     return self.send(200,raw,'image/png' if raw[:4]==b'\x89PNG' else 'image/jpeg') if raw else self.send(404,{'error':'Sin logo.'})
    try: return self.send(200,despachos.one(whole('bar'),whole('before')))
    except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
   if p=='/api/super/domicilios': return self.send(200,mensajeros.policy())
   if p=='/api/super/inscripciones': return self.send(200,inscripciones.listing())
   if p=='/api/super/usuarios': return self.send(200,{**cuentas.listing(),'changes':edicion.recent()})
   if p=='/api/super/ficha':
    q=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query); whole=lambda k:int(q[k][0]) if re.fullmatch(r'\d{1,9}',(q.get(k) or [''])[0]) else -1
    try: return self.send(200,edicion.sheet((q.get('kind') or [''])[0],whole('bar'),max(whole('ref'),0)))
    except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
   args=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
   if p=='/api/super/perfil':
    with multibar.platform() as c: return self.send(200,perfiles.with_logo(perfiles.view(c,'super',0),1))
   if p=='/api/super/perfil_de':
    try: return self.send(200,self.super_profile((args.get('tipo') or [''])[0],(args.get('id') or [''])[0],None))
    except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
   if p=='/api/super/owner_log':
    who=(args.get('owner') or [''])[0]
    return self.send(200,{'items':owners.history(int(who)) if re.fullmatch(r'\d{1,9}',who) else []})
   if p=='/api/super/seller':
    who=(args.get('id') or [''])[0]
    try: return self.send(200,vendedores.detail(int(who) if re.fullmatch(r'\d{1,9}',who) else 0))
    except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
   if p=='/api/super/sales':
    bar=(args.get('bar') or [''])[0]; period=(args.get('period') or ['dia'])[0]
    bar=multibar.get(int(bar)) if re.fullmatch(r'\d{1,6}',bar) else None
    if not bar or period not in pos.PERIODS: return self.send(404,{'error':'Bar o período no válido.'})
    with multibar.use(bar['id']), db() as c: return self.send(200,{'bar':bar['name'],**pos.sales_of(c,period),'open':[p for p in pos.board(c)+pos.pending(c) if p['state']!='libre']})
   if p=='/api/super/clients':
    bar=(args.get('bar') or [''])[0]
    bar=multibar.get(int(bar)) if re.fullmatch(r'\d{1,6}',bar) else None
    if not bar: return self.send(404,{'error':'Bar no encontrado.'})
    with multibar.use(bar['id']), db() as c: items=clientes.listing(c)['items']
    return self.send(200,{'items':items})
   return self.send(404,{'error':'No encontrado'})
  if not self.headers.get('Content-Type','').startswith('application/json'): return self.send(415,{'error':'Se requiere JSON'})
  try:
   n=int(self.headers.get('Content-Length','0'))
   if n>(900000 if ok else 2000) or n<0: raise ValueError()
   d=json.loads(self.rfile.read(n)); assert isinstance(d,dict)
  except Exception: return self.send(400,{'error':'Solicitud inválida o imagen demasiado grande.'})
  if p=='/api/super/login':
   if not multibar.configured(PASSWORD): return self.send(503,{'error':'Falta configurar la variable SUPERADMIN_PASSWORD en Railway (mínimo 10 caracteres, distinta de la del administrador).'})
   key='super:'+self.ip(); now=time.time()
   with lock:
    a=[t for t in attempts.get(key,[]) if now-t<900]; attempts[key]=a
    if len(a)>=5: return self.send(429,{'error':'Espera quince minutos.'})
    good=multibar.check_main('super',str(d.get('password',''))[:100])&multibar.is_main('super',d.get('username'))
    if not good: a.append(now); multibar.security_event('ingreso fallido al control central','',self.ip()); return self.send(403,{'error':'Usuario o contraseña incorrectos.'})
    attempts.pop(key,None)
   multibar.security_event('ingreso al control central','',self.ip()); cuentas.seen('super',0,0)
   token=secrets.token_urlsafe(32)
   with multibar.platform() as c:
    c.execute('DELETE FROM super_sessions WHERE expires<?',(int(now),)); c.execute('INSERT INTO super_sessions VALUES(?,?)',(multibar.digest(token),int(now)+14400))
   return self.send(200,{'ok':True},cookie='superadmin='+token+'; Path=/; HttpOnly; SameSite=Strict; Max-Age=14400'+secure)
  if not ok: return self.send(401,{'error':'Solo el superadministrador.'})
  action=p.rsplit('/',1)[1]
  if action=='logout':
   with multibar.platform() as c: c.execute('DELETE FROM super_sessions WHERE token=?',(multibar.digest(token),))
   return self.send(200,{'ok':True},cookie='superadmin=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0'+secure)
  try:
   if action in ('enter','credits'):
    bar=multibar.get(d.get('bar')) if type(d.get('bar')) is int else None
    if not bar: raise multibar.Stop('Bar no encontrado.',404)
    if action=='enter':
     if bar['status']!='active': raise multibar.Stop('Activa el bar antes de entrar a su panel.',409)
     session=secrets.token_urlsafe(32)
     with multibar.use(bar['id']):
      with db() as c: c.execute('INSERT INTO sessions VALUES(?,?)',(digest(session),int(time.time())+14400)); c.execute('INSERT OR REPLACE INTO session_who VALUES(?,-1)',(digest(session),))
      name=multibar.cookie_name('session')
     with multibar.platform() as c: multibar.audit(c,bar['id'],'Entró al panel del bar')
     self.send_response(200); body=json.dumps({'url':'/bar/%s/admin'%bar['slug']}).encode()
     self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store')
     self.send_header('Set-Cookie',name+'='+session+'; Path=/; HttpOnly; SameSite=Strict; Max-Age=14400'+secure); self.end_headers(); self.wfile.write(body); return
    amount=d.get('amount'); phone=phone_number(d.get('phone',''))
    if type(amount) is not int or not 0<abs(amount)<=1000: return self.send(400,{'error':'Cantidad entre 1 y 1000.'})
    with multibar.use(bar['id']), db() as c:
     c.execute('BEGIN IMMEDIATE')
     if not c.execute('SELECT 1 FROM customers WHERE phone=?',(phone,)).fetchone(): return self.send(404,{'error':'Cliente no encontrado en ese bar.'})
     if balance(c,phone)+amount<0: return self.send(400,{'error':'El saldo no puede quedar negativo.'})
     movement(c,phone,amount,'administrador')
     c.execute('INSERT INTO admin_log(actor,action,phone,detail,created) VALUES(?,?,?,?,?)',('Superadministrador','Agregó créditos' if amount>0 else 'Descontó créditos',phone,'%+d · saldo %d'%(amount,balance(c,phone)),int(time.time())))
    with multibar.platform() as c: multibar.audit(c,bar['id'],'Ajustó créditos','%+d'%amount)
    return self.send(200,{'ok':True})
   if action=='perfil':
    logo=perfiles.take_logo(d)
    with multibar.platform() as c:
     _,changed=perfiles.save(c,'super',0,d)
     if {'contraseña','username','email'}&set(changed): c.execute('DELETE FROM super_sessions WHERE token!=?',(multibar.digest(token),)); multibar.security(c,'cambió el acceso del superadministrador',', '.join(x for x in changed if x in ('contraseña','username','email')),self.ip())
     if changed: multibar.audit(c,0,'Editó su perfil',', '.join(changed))
    cuentas.sync(); cuentas.note_change('super',0,multibar.main_account('super')['email'] or multibar.super_user(),changed,self.ip())
    if logo: perfiles.bar_save(1,{'logo':logo},'Superadministrador')
    return self.send(200,{'ok':True})
   if action=='perfil_de': return self.send(200,self.super_profile(d.get('tipo'),d.get('id'),d))
   if action in ('bar_archive','bar_delete'): self.prove_super(d); return self.send(200,{'bar_archive':bajas.archive,'bar_delete':bajas.remove}[action](d))
   if action=='bar_restore': return self.send(200,bajas.restore(d))
   if action in ('owner_password','owner_temp','owner_invite','admin_reset'): self.prove_super(d)
   if action.startswith('usuario_'):
    if action in ('usuario_clave','usuario_eliminar','usuario_mover','usuario_codigo'): self.prove_super(d)
    if action=='usuario_eliminar' and d.get('confirm') is not True: raise multibar.Stop('Confirma que quieres eliminar la cuenta.')
    before=cuentas.get(str(d.get('kind')),cuentas.number(d.get('bar')),cuentas.number(d.get('ref'))) if action in edicion.ACTS and action!='usuario_crear' else None
    out=cuentas.manage(action,d,self.ip()); edicion.acted(action,d,out,before,self.ip()); return self.send(200,out)
   if action=='domicilios_control': return self.send(200,despachos.change(d))
   if action=='domicilios_reintentos': return self.send(200,mensajeros.configure(d))
   if action.startswith('inscripcion_'): return self.send(200,inscripciones.manage(action,d,self.ip()))
   if action=='ficha_guardar':
    if edicion.sensitive(d): self.prove_super(d)
    return self.send(200,edicion.save(d,self.ip()))
   if action.startswith('owner_'): return self.send(200,owners.manage(action,d,self.ip()))
   if action.startswith('seller_'): return self.send(200,vendedores.manage(action,d))
   if action=='onboard': return self.send(200,owners.onboard(d,init_bar))
   if action=='plan_save': return self.send(200,billing.save_plan(d))
   if action=='settings_save': return self.send(200,billing.save_settings(d))
   if action=='catalog_source': return self.send(200,productos.source(d))
   if action=='catalog_save': return self.send(200,productos.save(d))
   if action=='lead_status': return self.send(200,sitio.lead_status(d))
   if action=='pay_reconcile':
    if not billing.ready() and not billing.nequi.ready(): raise multibar.Stop('Los pagos en línea todavía no están configurados.',503)
    return self.send(200,{'ok':True,'unknown':len(billing.reconcile())})
   if action.startswith('sub_'):
    bar=multibar.get(d.get('bar')) if type(d.get('bar')) is int else None
    if not bar: raise multibar.Stop('Bar no encontrado.',404)
    if action=='sub_assign': return self.send(200,billing.assign(bar['id'],d.get('plan'),d.get('cycle','mensual'),d.get('trial') is not False))
    if action=='sub_exempt': return self.send(200,billing.exempt(bar['id']))
    if action=='sub_extend': return self.send(200,billing.extend(bar['id'],d.get('days')))
    if action=='sub_pay': return self.send(200,billing.manual(bar['id'],d.get('plan'),d.get('cycle'),d.get('amount'),d.get('note')))
    raise multibar.Stop('No encontrado.',404)
   result=multibar.action(action,d,init_bar)
   return self.send(200,result)
  except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
 def panel_buttons(self,d,portal=False):
  """Posición de los botones del panel, solo de la cuenta que tiene la sesión."""
  who=botones.key(self.admin_session(),self.owner(),portal)
  if not who: return self.send(401,{'error':'Inicia sesión como administrador.'})
  with db() as c:
   if d is not None and not botones.save(c,who,d.get('orden')): return self.send(400,{'error':'El orden no es válido.'})
   return self.send(200,{'orden':botones.read(c,who)})
 def get_bar(self):
  u=urllib.parse.urlparse(self.path); p=u.path; args=urllib.parse.parse_qs(u.query)
  if p.startswith('/api/perfil/'): return self.profile_get(p)
  if p=='/api/panel/botones': return self.panel_buttons(None,args.get('panel')==['portal'])
  if p=='/pos': return self.send(200,(ROOT/'pos.html').read_bytes(),'text/html; charset=utf-8')
  if p=='/avisos.webmanifest':
   base='' if multibar.current_id()==1 else '/bar/'+multibar.get(multibar.current_id())['slug']
   return self.send(200,json.dumps({'name':'NEBULA Domicilios','short_name':'NEBULA','id':base+'/pos','start_url':base+'/pos','scope':'/','display':'standalone','background_color':'#080c1c','theme_color':'#0a0e1f','lang':'es','icons':[{'src':'/nebula/icono-%d.png'%n,'sizes':'%dx%d'%(n,n),'type':'image/png','purpose':'any'} for n in (192,512)]}).encode(),'application/manifest+json')
  if p=='/geo': return self.send(200,(ROOT/'geo.html').read_bytes(),'text/html; charset=utf-8')
  if p.startswith('/api/geo/'):
   with db() as c: result=geo.get(self,c,p,args)
   return self.send(*result)
  if p=='/api/pos/backup':
   if not self.auth(): return self.send(401,{'error':'Solo el administrador.'})
   import tempfile
   with tempfile.NamedTemporaryFile(suffix='.db') as f:
    with db() as c:
     copy=sqlite3.connect(f.name); c.backup(copy); copy.close()
    data=Path(f.name).read_bytes()
   self.send_response(200); self.send_header('Content-Type','application/octet-stream'); self.send_header('Content-Disposition','attachment; filename="copia-nebula-club.db"'); self.send_header('Content-Length',str(len(data))); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(data); return
  if p=='/api/pos/photo':
   pid,cat=((args.get(k) or ['0'])[0] for k in ('id','cat')); whole=lambda v:int(v) if re.fullmatch(r'\d{1,9}',v) else 0
   with db() as c: data=pos.photo(self,c,whole(pid),whole(cat))
   if not data: return self.send(404,{'error':'Sin imagen'})
   return self.send(200,data,'image/png' if data[:4]==b'\x89PNG' else 'image/jpeg',cache='private, max-age=86400')
  if p=='/api/pos/registros':
   if not self.pos_boss(): return self.send(403,{'error':'Solo el administrador.'})
   return self.send(200,{'items':cuentas.requests(multibar.current_id())})
  if p.startswith('/api/pos/'):
   with db() as c: result=pos.get(self,c,p,args)
   return self.send(*result)
  if p=='/parques': return self.send(200,page_parques(),'text/html; charset=utf-8')
  if p.startswith('/api/parques/'):
   with db() as c: result=parques.get(self,c,p,args)
   return self.send(*result)
  if p=='/api/menu/photo':   # foto de un producto de la carta: pública, como la carta
   v=(args.get('id') or [''])[0]
   with db() as c: r=c.execute('SELECT f.data FROM pos_photos f JOIN pos_products x ON x.id=f.product WHERE x.id=? AND x.active=1',(int(v) if re.fullmatch(r'\d{1,9}',v) else 0,)).fetchone()
   if not r: return self.send(404,{'error':'Sin imagen'})
   raw=bytes(r['data']); return self.send(200,raw,'image/png' if raw[:4]==b'\x89PNG' else 'image/jpeg',cache='public, max-age=86400')
  if p=='/api/carta':   # VER CARTA sin registrarse: solo lectura
   with db() as c: out={'items':pos.menu(c)} if servicio.menu_open() else None
   return self.send(200,out) if out else self.send(403,{'error':servicio.NO_MENU})
  if p=='/api/menu':
   with db() as c:
    d=self.device(c)
    if not d or not d['active'] or d['status']!='ok': return self.send(401,{'error':'Ingresa con tu número.'})
    try: servicio.menu_needed(c)
    except pos.Stop as e: return self.send(e.status,{'error':str(e)})
    out={'items':pos.menu(c),**servicio.terms(c)}
   return self.send(200,out)
  if p=='/api/my/deliveries':
   with db() as c:
    d=self.device(c)
    if not d or not d['active'] or d['status']!='ok': return self.send(401,{'error':'Ingresa con tu número.'})
    items=servicio.mine(c,d)
   return self.send(200,{'items':items})
  if p=='/logo.jpg': return self.send(200,(ROOT/'logo.jpg').read_bytes(),'image/jpeg')
  if p=='/tv': return self.send(200,(ROOT/'tv.html').read_bytes(),'text/html; charset=utf-8')
  if p=='/api/tv/state': return self.send(200,tv_state())
  if p=='/api/tv/alive': sound_mark('tv'); return self.send(200,{'ok':True})
  if p=='/api/tv/events': return self.tv_events()
  if p=='/cliente' and 'vista' in urllib.parse.parse_qs(u.query,keep_blank_values=True):   # el dueño prueba su página pública
   if not (self.owner() or self.admin_session()): return self.send_error_page(401,'Entra a tu portal para ver tu negocio como cliente.',p,'/propietarios','Entrar')
   return self.send(200,vista.page(page(p)),'text/html; charset=utf-8')
  if p=='/api/vista/carta':
   if not (self.owner() or self.admin_session()): return self.send(401,{'error':'Entra a tu portal.'})
   try:
    with db() as c: result=vista.menu(c,WELCOME)
   except pos.Stop as e: return self.send(e.status,{'error':str(e)})
   return self.send(200,result)
  if p in ('/','/cliente','/pedir','/admin','/player'):
   return self.send(200,page(p),'text/html; charset=utf-8')
  if p=='/api/state':
   admin=self.auth()
   with db() as c:
    d=self.device(c); me=None
    if d and d['active']:
     clientes.touch(c,d['phone'])
     u=c.execute('SELECT name,blocked,mesa,off FROM customers WHERE phone=?',(d['phone'],)).fetchone(); ok=d['status']=='ok'
     me={'phone':d['phone'],'mesa':u['mesa'] if ok else '','name':u['name'] if ok else '','blocked':bool(u['blocked']) if ok else False,'status':d['status'],'ref':d['id'],'invites':c.execute("SELECT COUNT(*) FROM pq_invites i JOIN pq_rooms r ON r.id=i.room WHERE i.phone=? AND r.status='waiting'",(d['phone'],)).fetchone()[0],'off':clientes.off(u['off']),'credits':balance(c,d['phone']) if ok else None,'delivery':servicio.live(c,d['phone']) if ok else None,'song_note':clean(c.execute("SELECT id,title,note,note_at FROM requests WHERE phone=? AND note!='' AND note_at>? ORDER BY note_at DESC LIMIT 1",(d['phone'],int(time.time())-1800)).fetchone()) if ok else None}
    queue=music.marked(rows(c,"SELECT id,video,title,artist,thumb,mesa,genre,status FROM requests WHERE status IN ('queued','playing') ORDER BY status='playing' DESC,"+music.ORDER))
    data={'carta':servicio.menu_open(),'delivery':servicio.delivers(c),'parques':parques.enabled(c),'party':party.flags(c),'me':me,'admin':admin,'room':setting(c,'room'),'approval':False,'autodj':music.on(c,'autodj'),'auto':radio.info(c),'show_next':music.on(c,'show_next'),'tv_mode':setting(c,'tv_mode'),'tv_info':music.on(c,'tv_info'),'cost':int(setting(c,'cost')),'current':setting(c,'current'),'paused':setting(c,'paused')=='1','requests':[r for r in queue if admin or r['status']!='pending'],'key_configured':bool(KEY)}
    if admin:
     data['delivery_off']=servicio.off(); me=args.get('equipo',[''])[0]
     if re.fullmatch(r'e[a-z0-9]{6,20}',me): sound_mark(me,args.get('suena')==['1'])
     data['sound']=sound_where(me)
     one=lambda sql:c.execute(sql).fetchone()[0]
     data['pendingOrders']=one("SELECT COUNT(*) FROM orders WHERE status='pending'")
     data['pendingServices']=one("SELECT COUNT(*) FROM services WHERE status='pending'")
     owner=None if self.admin_session() else self.owner()
     if owner: data['owner']={'name':owner['name'],'perms':owner['perms']}
     see=lambda perm:not owner or perm in owner['perms']
     if not see('mensajes'): data['pendingOrders']=data['pendingServices']=None
     data['dash']={'clients':None,'tables':None} if not see('clientes') else {'clients':one('SELECT COUNT(*) FROM customers'),'tables':one("SELECT COUNT(DISTINCT mesa) FROM customers WHERE mesa!=''")}
   return self.send(200,data)
  if p.startswith('/api/chat/'):
   with db() as c: result=chat.get(self,c,p)
   return self.send(*result)
  if p=='/api/wheel' or p.startswith('/api/wheel/'):
   with db() as c: reason=clientes.denied(c,self.device(c),p,{})
   if reason: return self.send(403,{'error':reason})
   with db() as c: result=ruleta.get(self,c,p)
   return self.send(*result)
  if p.startswith('/api/party/'):
   with db() as c: result=party.get(self,c,p)
   return self.send(*result)
  if p=='/api/my/requests':
   with db() as c:
    d=self.device(c)
    if not d or not d['active'] or d['status']!='ok': return self.send(401,{'error':'Ingresa con tu número.'})
    items=music.mine(c,d['phone'])
   return self.send(200,{'items':items})
  if p=='/api/admin/genre':
   if not self.auth(): return self.send(401,{'error':'Inicia sesión como administrador.'})
   with db() as c: data=radio.panel(c,KEY)
   return self.send(200,data)
  if p=='/api/admin/music':
   if not self.auth(): return self.send(401,{'error':'Inicia sesión como administrador.'})
   with db() as c: data=music.panel(c)
   return self.send(200,data)
  if p=='/api/catalog':
   with db() as c: data={'categories':catalog.categories(c)}
   return self.send(200,data)
  if p=='/api/catalog/songs' or p=='/api/admin/catalog':
   admin=p.startswith('/api/admin/')
   if admin and not self.auth(): return self.send(401,{'error':'Inicia sesión como administrador.'})
   try: cid=int(args.get('id',['0'])[0])
   except ValueError: cid=0
   found=catalog.songs(db,cid,KEY,music.artist,youtube_error) if cid else None
   if admin:
    with db() as c: data={'categories':catalog.categories(c,True),'top':catalog.top(c,limit=15),'week':catalog.top(c,int(time.time())-604800,10),'songs':found['items'] if found else []}
    return self.send(200,data)
   if not found: return self.send(404,{'error':'Categoría no encontrada.'})
   return self.send(200,found)
  if p=='/api/popular':
   with db() as c: items=rows(c,"SELECT video,MAX(title) AS title,MAX(thumb) AS thumb,COUNT(*) AS times FROM requests WHERE status!='rejected' AND title!='Canción no disponible' AND mesa NOT IN ('DJ','Barra') AND video NOT IN (SELECT video FROM blocked) GROUP BY video ORDER BY times DESC,MAX(id) DESC LIMIT 15")
   return self.send(200,{'items':items})
  if p=='/api/my/table':
   with db() as c:
    d=self.device(c)
    if not d or not d['active'] or d['status']!='ok': return self.send(401,{'error':'Ingresa con tu número.'})
    data={'orders':own_orders(c,'WHERE phone=? AND created>?',d['phone'],int(time.time())-43200)[:5],'services':rows(c,'SELECT * FROM services WHERE phone=? AND created>? ORDER BY id DESC LIMIT 8',d['phone'],int(time.time())-43200)}
   return self.send(200,data)
  if p in ('/api/my/history','/api/my/songs'):
   with db() as c:
    d=self.device(c)
    if not d or not d['active'] or d['status']!='ok': return self.send(401,{'error':'Ingresa con tu número.'})
    if p=='/api/my/songs': items=rows(c,'SELECT video,title,thumb FROM favorites WHERE phone=? ORDER BY rowid DESC',d['phone'])
    else:
     items=rows(c,'SELECT m.delta,m.reason,m.created,r.title FROM credits m LEFT JOIN requests r ON r.id=m.request WHERE m.phone=? ORDER BY m.id DESC LIMIT 100',d['phone'])
     mesa=c.execute('SELECT mesa FROM customers WHERE phone=?',(d['phone'],)).fetchone()[0]
     last=c.execute('SELECT last_order FROM tables WHERE mesa=?',(mesa,)).fetchone()
     # Lo que pidió este cliente, más el consumo actual de su mesa.
     consumed=own_orders(c,"WHERE status IN ('accepted','served') AND (phone=? OR (mesa!='' AND mesa=? AND id>? AND created>?))",d['phone'],mesa,last[0] if last else 0,int(time.time())-43200)
     return self.send(200,{'items':items,'orders':consumed})
   return self.send(200,{'items':items})
  if p.startswith('/api/admin/'):
   if not self.auth(): return self.send(401,{'error':'Inicia sesión como administrador.'})
   with db() as c:
    if p=='/api/admin/clients': data=clientes.listing(c)
    elif p=='/api/admin/client_detail':
     data=clientes.detail(c,phone_number(args.get('phone',[''])[0]))
     if not data: return self.send(404,{'error':'Cliente no encontrado.'})
    elif p=='/api/admin/alerts': data=servicio.alerts(c)
    elif p=='/api/admin/orders': data={'orders':orders(c),'services':rows(c,"SELECT s.*,u.name FROM services s LEFT JOIN customers u ON u.phone=s.phone ORDER BY s.id DESC LIMIT 100")}
    elif p=='/api/admin/history': data={'items':rows(c,'SELECT m.delta,m.reason,m.created,m.phone,u.name,r.title FROM credits m JOIN customers u ON u.phone=m.phone LEFT JOIN requests r ON r.id=m.request ORDER BY m.id DESC LIMIT 200')}
    elif p=='/api/admin/stats':
     one=lambda sql:c.execute(sql).fetchone()[0]
     data={'clients':one('SELECT COUNT(*) FROM customers'),'blocked':one('SELECT COUNT(*) FROM customers WHERE blocked=1'),
      'songs':one("SELECT COUNT(*) FROM requests WHERE status!='rejected' AND mesa NOT IN ('DJ','Barra')"),
      'today':one("SELECT COUNT(*) FROM requests WHERE status!='rejected' AND mesa NOT IN ('DJ','Barra') AND date(created,'unixepoch','-5 hours')=date('now','-5 hours')"),
      'given':one("SELECT COALESCE(SUM(delta),0) FROM credits WHERE reason='administrador' AND delta>0"),
      'taken':-one("SELECT COALESCE(SUM(delta),0) FROM credits WHERE reason='administrador' AND delta<0"),
      'used':-one("SELECT COALESCE(SUM(delta),0) FROM credits WHERE request IS NOT NULL"),
      'balance':one('SELECT COALESCE(SUM(delta),0) FROM credits'),
      'top':rows(c,"SELECT u.name,u.phone,COUNT(*) AS times FROM requests r JOIN customers u ON u.phone=r.phone WHERE r.status!='rejected' GROUP BY u.phone ORDER BY times DESC LIMIT 5")}
    else: return self.send(404,{'error':'No encontrado'})
   return self.send(200,data)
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
   return self.send(*find_songs(q))
  return self.send(404,{'error':'No encontrado'})
 def post_bar(self):
  p=urllib.parse.urlparse(self.path).path
  # JSON-only requests prevent cross-site form submissions; no CORS is enabled.
  if not self.headers.get('Content-Type','').startswith('application/json'): return self.send(415,{'error':'Se requiere JSON'})
  try:
   n=int(self.headers.get('Content-Length','0'))
   # Solo el personal con sesión puede enviar la foto de un producto.
   if n>(160000 if p in ('/api/pos/product','/api/pos/user','/api/pos/category') and (self.cookie('pos') or self.auth()) else 700000 if p.startswith('/api/perfil/') and self.profile_of(p) else 8192) or n<0: raise ValueError()
   d=json.loads(self.rfile.read(n)); assert isinstance(d,dict); self.body=d
  except Exception: return self.send(400,{'error':'Solicitud inválida'})
  if p.startswith('/api/') and clientes.needed(p,d):
   with db() as c: reason=clientes.denied(c,self.device(c),p,d)
   if reason: return self.send(403,{'error':reason})
  if p.startswith('/api/perfil/'): return self.profile_post(p,d)
  if p=='/api/panel/botones': return self.panel_buttons(d,d.get('panel')=='portal')
  if p=='/api/pos/login':
   ip=self.ip(); now=time.time()
   with lock:
    a=[t for t in attempts.get(ip,[]) if now-t<300]; attempts[ip]=a
    if len(a)>=10: return self.send(429,{'error':'Espera cinco minutos.'})
  if p=='/api/pos/registro':
   # El bar sale de la sesión: aquí solo se aprueban empleados que pidieron entrar a este bar.
   user=self.pos_boss()
   if not user: return self.send(403,{'error':'Solo el administrador.'})
   try: return self.send(200,cuentas.approve(d,user['name'],self.ip(),multibar.current_id(),user['admin']) if d.get('approve') is True else cuentas.reject(d.get('id'),user['name'],self.ip(),multibar.current_id()))
   except multibar.Stop as e: return self.send(e.status,{'error':str(e)})
  if p.startswith('/api/pos/'):
   with db() as c: result=pos.post(self,c,p,d,(lambda secret:multibar.check_main('admin',secret)) if multibar.current_id()==1 else None)
   if result[0]==200 and p in ('/api/pos/product','/api/pos/category','/api/pos/category_assign','/api/pos/category_remove'): productos.changed(multibar.current_id())   # el catálogo aprende después, aparte de la operación del bar
   if p=='/api/pos/login' and result[0]==403:
    with lock: attempts.setdefault(self.ip(),[]).append(time.time())
    multibar.security_event('ingreso fallido de empleado','bar %d'%multibar.current_id(),self.ip())
   if p=='/api/pos/login' and result[0]==200: return self.send(200,result[1],cookie=self.only_employee(result[2]))
   return self.send(result[0],result[1],cookie=(result[2]+('; Secure' if SECURE else '')) if len(result)>2 else None)
  if p.startswith('/api/geo/'):
   with db() as c: result=geo.post(self,c,p,d)
   return self.send(*result)
  if p.startswith('/api/parques/'):
   with db() as c: result=parques.post(self,c,p,d)
   return self.send(*result)
  if p=='/api/vista/pedido':
   if not (self.owner() or self.admin_session()): return self.send(401,{'error':'Entra a tu portal.'})
   try:
    with db() as c: result=vista.check(c,d)
   except pos.Stop as e: return self.send(e.status,{'error':str(e)})
   return self.send(200,result)
  if p=='/api/menu/order':
   try:
    with db() as c:
     c.execute('BEGIN IMMEDIATE')
     dev=self.device(c)
     if not dev or not dev['active'] or dev['status']!='ok': return self.send(401,{'error':'Ingresa con tu número.'})
     user=c.execute('SELECT blocked,mesa FROM customers WHERE phone=?',(dev['phone'],)).fetchone()
     if user['blocked']: return self.send(403,{'error':'Tu cuenta está bloqueada.'})
     delivery=d.get('delivery') if isinstance(d.get('delivery'),dict) else None
     if not user['mesa'] and delivery is None: return self.send(400,{'error':'Primero indica tu número de mesa.'})
     total=pos.client_order(c,dev['phone'],user['mesa'],d.get('items'),delivery,dev['id'])
     if delivery is not None: geo.from_order(c,d.get('geo'))   # solo si el cliente quiso compartirla
   except pos.Stop as e: return self.send(e.status,{'error':str(e)})
   return self.send(200,{'ok':True,'total':total})
  if p=='/api/tv/ended':
   rid=d.get('id') if type(d.get('id')) is int else 0
   return self.send(200,{'advanced':(d.get('error') is True and tv_failed(rid,d.get('code') if type(d.get('code')) is int else 150)) or tv_ended(rid)})
  if p=='/api/admin/play':
   if not self.auth(): return self.send(401,{'error':'Inicia sesión como administrador.'})
   video=str(d.get('video','')); mode=d.get('mode','next')
   if not re.fullmatch(r'[A-Za-z0-9_-]{11}',video) or mode not in ('next','priority','replace'): return self.send(400,{'error':'Solicitud inválida'})
   try: info=video_info(video)
   except Exception as e: return self.send(502,{'error':youtube_error(e)})
   if not info: return self.send(400,{'error':'YouTube no permite reproducir ese video aquí. Elige otra versión.'})
   with db() as c: result=admin_song(c,video,info,mode,'Administrador' if self.admin_session() else self.owner()['name'])
   return self.send(*result)
  if p=='/api/admin/genre':
   if not self.auth(): return self.send(401,{'error':'Inicia sesión como administrador.'})
   with db() as c: c.execute('BEGIN IMMEDIATE'); result=radio.admin(c,d)
   if result[0]==200: radio.wake.set(); kick()
   return self.send(*result)
  if p=='/api/admin/catalog':
   if not self.auth(): return self.send(401,{'error':'Inicia sesión como administrador.'})
   info=None
   if d.get('action')=='feature':
    video=str(d.get('video',''))
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}',video): return self.send(400,{'error':'Video inválido'})
    try: info=video_info(video)
    except Exception as e: return self.send(502,{'error':youtube_error(e)})
    if not info: return self.send(400,{'error':'YouTube no permite reproducir ese video aquí. Elige otra versión.'})
   with db() as c: result=catalog.admin(c,d,info,music.artist)
   return self.send(*result)
  if p=='/api/admin/playlist':
   if not self.auth(): return self.send(401,{'error':'Inicia sesión como administrador.'})
   video=str(d.get('video',''))
   if not re.fullmatch(r'[A-Za-z0-9_-]{11}',video): return self.send(400,{'error':'Video inválido'})
   if d.get('action')=='remove':
    with db() as c: c.execute('DELETE FROM auto_songs WHERE video=?',(video,))
    return self.send(200,{'ok':True})
   try: info=video_info(video)
   except Exception as e: return self.send(502,{'error':youtube_error(e)})
   if not info: return self.send(400,{'error':'YouTube no permite reproducir ese video aquí. Elige otra versión.'})
   with db() as c: c.execute('INSERT OR IGNORE INTO auto_songs VALUES(?,?,?,?,?,?)',(video,info['title'],info['artist'],info['thumb'],info['seconds'],int(time.time())))
   return self.send(200,{'ok':True})
  if p.startswith('/api/chat/'):
   with db() as c: result=chat.post(self,c,p,d)
   return self.send(result[0],result[1],cookie=(result[2]+('; Secure' if SECURE else '')) if len(result)>2 else None)
  if p.startswith('/api/wheel/'):
   with db() as c: result=ruleta.post(self,c,p,d)
   return self.send(*result)
  if p.startswith('/api/party/'):
   with db() as c: result=party.post(self,c,p,d)
   return self.send(*result)
  if p in ('/api/access','/api/register','/api/enter'): return self.account(d)
  if p=='/api/leave':
   with db() as c:
    old=self.device(c)
    if old: c.execute('DELETE FROM devices WHERE id=?',(old['id'],)); c.execute('UPDATE customers SET seen=0 WHERE phone=?',(old['phone'],))
   return self.send(200,{'ok':True},cookie='device=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0'+('; Secure' if SECURE else ''))
  if p in ('/api/repeat','/api/service','/api/my/mesa'):
   now=int(time.time())
   with db() as c:
    c.execute('BEGIN IMMEDIATE')
    dev=self.device(c)
    if not dev or not dev['active'] or dev['status']!='ok': return self.send(401,{'error':'Regístrate o ingresa con tu número.'})
    user=c.execute('SELECT blocked,mesa FROM customers WHERE phone=?',(dev['phone'],)).fetchone()
    if p=='/api/my/mesa':
     mesa=table(d.get('mesa',''))
     if not mesa: return self.send(400,{'error':'Escribe tu número de mesa.'})
     c.execute('UPDATE customers SET mesa=? WHERE phone=?',(mesa,dev['phone'])); return self.send(200,{'ok':True})
    if user['blocked']: return self.send(403,{'error':'Tu cuenta está bloqueada. Habla con el administrador.'})
    mesa=user['mesa']
    if not mesa: return self.send(400,{'error':'Primero indica tu número de mesa.'})
    if p=='/api/service':
     kind=d.get('kind','servicio'); message=' '.join(str(d.get('message','')).split())[:200]
     if kind not in ('servicio','cuenta','limpieza','otra'): return self.send(400,{'error':'Solicitud no válida.'})
     if kind=='otra' and len(message)<3: return self.send(400,{'error':'Escribe qué necesitas.'})
     if c.execute("SELECT 1 FROM services WHERE mesa=? AND kind=? AND status='pending'",(mesa,kind)).fetchone(): return self.send(409,{'error':'Tu mesa ya tiene esa solicitud pendiente.'})
     c.execute("INSERT INTO services(mesa,status,phone,created,kind,message) VALUES(?,'pending',?,?,?,?)",(mesa,dev['phone'],now,kind,message if kind=='otra' else ''))
     return self.send(200,{'ok':True})
    if c.execute("SELECT 1 FROM orders WHERE mesa=? AND status='pending'",(mesa,)).fetchone(): return self.send(409,{'error':'Ya hay una tanda de esta mesa esperando confirmación.'})
    last=c.execute('SELECT last_order FROM tables WHERE mesa=?',(mesa,)).fetchone()
    # Solo pedidos confirmados desde que se abrió la mesa y de las últimas 12 horas.
    prev=c.execute("SELECT items FROM orders WHERE mesa=? AND status IN ('accepted','served') AND created>? AND id>? ORDER BY id DESC LIMIT 1",(mesa,now-43200,last[0] if last else 0)).fetchone()
    if not prev: return self.send(404,{'error':'La mesa '+mesa+' no tiene un pedido anterior. Toca Servicio para pedir al personal.'})
    gone=servicio.missing(c,json.loads(prev['items']))
    if gone: return self.send(409,{'error':'Agotado: '+', '.join(gone)+'. Pide lo demás desde la carta.'})
    c.execute("INSERT INTO orders(mesa,items,status,origin,phone,created) VALUES(?,?,'pending','tanda',?,?)",(mesa,prev['items'],dev['phone'],now))
   return self.send(200,{'ok':True,'items':json.loads(prev['items'])})
  if p=='/api/my/songs':
   video=str(d.get('video',''))
   if not re.fullmatch(r'[A-Za-z0-9_-]{11}',video): return self.send(400,{'error':'Video inválido'})
   with db() as c:
    dev=self.device(c)
    if not dev or not dev['active'] or dev['status']!='ok': return self.send(401,{'error':'Ingresa con tu número.'})
    if d.get('action')=='remove': c.execute('DELETE FROM favorites WHERE phone=? AND video=?',(dev['phone'],video))
    else:
     if c.execute('SELECT count(*) FROM favorites WHERE phone=?',(dev['phone'],)).fetchone()[0]>=200: return self.send(429,{'error':'Tu lista está llena.'})
     thumb=str(d.get('thumb',''))[:200]
     if not thumb.startswith('https://i.ytimg.com/'): thumb=''
     c.execute('INSERT OR IGNORE INTO favorites VALUES(?,?,?,?)',(dev['phone'],video,str(d.get('title',''))[:250] or 'Canción',thumb))
   return self.send(200,{'ok':True})
  if p=='/api/login':
   ip=self.ip(); now=time.time()
   with lock:
    a=[t for t in attempts.get(ip,[]) if now-t<300]; attempts[ip]=a
    if len(a)>=10: return self.send(429,{'error':'Espera cinco minutos.'})
    username=str(d.get('username','')).strip(); password=str(d.get('password',''))[:100]
    # La clave de Railway solo abre el primer bar; los demás entran con su usuario.
    # La cuenta principal también puede tener usuario, si su dueño se lo puso en EDITAR PERFIL.
    first=multibar.current_id()==1; main=first and (not username or multibar.is_main('admin',username))
    boss=main and multibar.check_main('admin',password); account=0 if boss else multibar.find_admin(username,password); good=boss or account
    if not good:
     a.append(now); multibar.security_event('ingreso fallido de administrador','bar %d'%multibar.current_id(),self.ip()); return self.send(403,{'error':'Usuario o contraseña incorrectos' if username else 'Contraseña incorrecta'})
    attempts.pop(ip,None)
   who=('admin' if boss else 'administrador',multibar.current_id(),account)
   if cuentas.must(*who): return self.send(403,{'error':'Debes crear tu propia contraseña: entra con tu correo.'})
   cuentas.seen(*who); token=secrets.token_urlsafe(32)
   with db() as c:
    c.execute('DELETE FROM sessions WHERE expires<?',(int(now),)); c.execute('INSERT INTO sessions VALUES(?,?)',(digest(token),int(now)+43200))
    c.execute('DELETE FROM session_who WHERE token NOT IN (SELECT token FROM sessions)'); c.execute('INSERT OR REPLACE INTO session_who VALUES(?,?)',(digest(token),account))
   return self.send(200,{'ok':True},cookie='session='+token+'; Path=/; HttpOnly; SameSite=Strict; Max-Age=43200'+('; Secure' if SECURE else ''))
  if p=='/api/request':
   video=str(d.get('video',''))
   with db() as c:
    dev=self.device(c)
    if not dev or not dev['active']: return self.send(401,{'error':'Regístrate o ingresa con tu número.'})
    if dev['status']!='ok': return self.send(403,{'error':'Vuelve a iniciar sesión.'})
    if c.execute('SELECT blocked FROM customers WHERE phone=?',(dev['phone'],)).fetchone()[0]: return self.send(403,{'error':'Tu cuenta está bloqueada. Habla con el administrador.'})
    mesa=c.execute('SELECT mesa FROM customers WHERE phone=?',(dev['phone'],)).fetchone()[0]
    if not mesa: return self.send(400,{'error':'Primero indica tu número de mesa.'})
    if balance(c,dev['phone'])<int(setting(c,'cost')): return self.send(402,{'error':'No tienes créditos. Pídelos al administrador.'})
   if not re.fullmatch(r'[A-Za-z0-9_-]{11}',video) : return self.send(400,{'error':'Video inválido'})
   if not KEY: return self.send(503,{'error':'Falta configurar YouTube.'})
   # Verify metadata and embedding availability on the server, not from client input.
   try:
    info=video_info(video)
    if not info: return self.send(400,{'error':'YouTube no permite reproducir ese video aquí. Elige otra versión.'})
    title,thumb=info['title'],info['thumb']
   except Exception as e: return self.send(502,{'error':youtube_error(e)})
   with db() as c:
    c.execute('BEGIN IMMEDIATE')
    if c.execute('SELECT 1 FROM blocked WHERE video=?',(video,)).fetchone(): return self.send(403,{'error':'Video bloqueado por el administrador.'})
    if c.execute("SELECT 1 FROM requests WHERE video=? AND status='playing'",(video,)).fetchone(): return self.send(409,{'error':'Esta canción está sonando ahora.'})
    if c.execute("SELECT 1 FROM requests WHERE video=? AND mesa NOT IN ('DJ','Barra') AND status IN ('pending','queued')",(video,)).fetchone(): return self.send(409,{'error':'Esta canción ya está solicitada.'})
    if c.execute("SELECT count(*) FROM requests WHERE mesa=? AND status IN ('pending','queued','playing')",(mesa,)).fetchone()[0]>=3: return self.send(429,{'error':'Máximo tres solicitudes activas por mesa.'})
    if c.execute("SELECT count(*) FROM requests WHERE mesa NOT IN ('DJ','Barra') AND status IN ('pending','queued','playing')").fetchone()[0]>=100: return self.send(429,{'error':'La fila está llena.'})
    status='queued'
    # Se vuelve a validar dentro de la transacción para no gastar el mismo crédito dos veces.
    dev=self.device(c)
    cost=int(setting(c,'cost'))
    if not dev or not dev['active'] or dev['status']!='ok' or c.execute('SELECT blocked FROM customers WHERE phone=?',(dev['phone'],)).fetchone()[0]: return self.send(403,{'error':'Tu cuenta no puede pedir canciones ahora.'})
    if balance(c,dev['phone'])<cost: return self.send(402,{'error':'No tienes créditos. Pídelos al administrador.'})
    rid=c.execute('INSERT INTO requests(video,title,thumb,mesa,status,created,phone,seconds) VALUES(?,?,?,?,?,?,?,?)',(video,title,thumb,mesa,status,int(time.time()),dev['phone'],info['seconds'])).lastrowid
    c.execute('UPDATE requests SET artist=?,dedication=? WHERE id=?',(info['artist'],' '.join(str(d.get('dedication','')).split())[:80],rid))
    name=c.execute('SELECT name FROM customers WHERE phone=?',(dev['phone'],)).fetchone()['name']
    music.log(c,rid,'solicitada',name or '+'+dev['phone'])
    if cost: movement(c,dev['phone'],-cost,'canción',rid)
    # Si el administrador ya la tenía en la fila, queda solo la del cliente, que va antes: no suena dos veces.
    for x in c.execute("SELECT id FROM requests WHERE video=? AND mesa='Barra' AND status='queued'",(video,)).fetchall():
     c.execute("UPDATE requests SET status='rejected' WHERE id=?",(x['id'],)); music.log(c,x['id'],'unida a la solicitud de un cliente','sistema')
   with db() as c:
    queue=[r['id'] for r in c.execute("SELECT id FROM requests WHERE status='queued' ORDER BY "+music.ORDER)]
   return self.send(200,{'ok':True,'status':status,'position':queue.index(rid)+1 if rid in queue else 0})
  if not self.auth(): return self.send(401,{'error':'Inicia sesión como administrador.'})
  try: return self.admin_post(p,d)
  except pos.Stop as e: return self.send(e.status,{'error':str(e)})
 def admin_post(self,p,d):
  with db() as c:
   c.execute('BEGIN IMMEDIATE')
   if p=='/api/logout':
    c.execute('DELETE FROM sessions WHERE token=?',(digest(self.cookie('session')),))
    if self.owner(): owners.close(self.cookie('propietario'))
    return self.send(200,{'ok':True},cookie='session=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict')
   if p=='/api/settings':
    if 'tv_mode' in d:
     if d['tv_mode'] not in TV_MODES: return self.send(400,{'error':'Elige cómo se ve la pantalla de TV.'})
     setval(c,'tv_mode',d['tv_mode'])
    for key in ('autodj','show_next','tv_info'):
     if key in d: setval(c,key,'1' if d[key] else '0')
    if 'delivery' in d and not servicio.blocked(): setval(c,'domicilios','1' if d['delivery'] else '0')
    if 'room' in d: setval(c,'room',str(d['room']).strip()[:60] or 'NEBULA CLUB')
    if 'cost' in d:
     if type(d['cost']) is not int or not 0<=d['cost']<=100: return self.send(400,{'error':'El costo debe ser un número entre 0 y 100.'})
     setval(c,'cost',str(d['cost']))
   elif p=='/api/admin/promo':
    if d.get('action')=='remove': c.execute('DELETE FROM promos WHERE id=?',(d.get('id') if type(d.get('id')) is int else 0,))
    else:
     text=' '.join(str(d.get('text','')).split())[:120]
     if len(text)<3 or c.execute('SELECT COUNT(*) FROM promos').fetchone()[0]>=10: return self.send(400,{'error':'Escribe la promoción (máximo 10).'})
     c.execute('INSERT INTO promos(text,created) VALUES(?,?)',(text,int(time.time())))
   elif p=='/api/admin/order':
    mesa=table(d.get('mesa','')); items=order_items(d.get('items'))
    if not mesa or not items: return self.send(400,{'error':'Escribe la mesa y al menos un producto (cantidad de 1 a 99).'})
    c.execute("INSERT INTO orders(mesa,items,status,origin,created,accepted) VALUES(?,?,'accepted','barra',?,?)",(mesa,json.dumps(items,ensure_ascii=False),int(time.time()),int(time.time())))
    pos.sync_order(c,c.execute('SELECT last_insert_rowid()').fetchone()[0])
   elif p=='/api/admin/alert':
    owner=None if self.admin_session() else self.owner(); servicio.attend(c,{**pos.ADMIN,'name':owner['name']} if owner else pos.ADMIN,d)
   elif p=='/api/admin/attend':
    kind=d.get('kind'); action=d.get('action'); rid=d.get('id') if type(d.get('id')) is int else 0; now=int(time.time())
    if kind=='order' and action=='accept': n=c.execute("UPDATE orders SET status='accepted',accepted=? WHERE id=? AND status='pending'",(now,rid)).rowcount
    elif kind=='order' and action=='reject': n=c.execute("UPDATE orders SET status='rejected',closed=? WHERE id=? AND status='pending'",(now,rid)).rowcount
    elif kind=='order' and action=='serve': n=c.execute("UPDATE orders SET status='served',closed=? WHERE id=? AND status='accepted'",(now,rid)).rowcount
    elif kind=='order' and action=='onway': n=c.execute("UPDATE orders SET stage='onway' WHERE id=? AND status='accepted' AND delivery=1",(rid,)).rowcount
    elif kind=='service' and action=='serve': n=c.execute("UPDATE services SET status='served',closed=? WHERE id=? AND status='pending'",(now,rid)).rowcount
    else: n=0
    if not n: return self.send(409,{'error':'Ese pedido ya cambió de estado.'})
    if kind=='order': pos.sync_order(c,rid)
   elif p=='/api/admin/client':
    phone=phone_number(d.get('phone','')); name=full_name(d.get('name',''))
    if not phone or not name: return self.send(400,{'error':'Escribe nombre completo y un celular válido.'})
    if c.execute('SELECT 1 FROM customers WHERE phone=?',(phone,)).fetchone(): return self.send(409,{'error':'Ese número ya está registrado.'})
    c.execute('INSERT INTO customers(phone,created,name,mesa) VALUES(?,?,?,?)',(phone,int(time.time()),name,table(d.get('mesa',''))))
    welcome_credits(c,phone); clientes.log(c,phone,'Registró al cliente',name)
   elif p=='/api/admin/unlock':
    phone=phone_number(d.get('phone',''))
    if not c.execute("UPDATE customers SET clave='' WHERE phone=?",(phone,)).rowcount: return self.send(404,{'error':'Cliente no encontrado.'})
    clientes.log(c,phone,'Quitó la contraseña')
   elif p=='/api/admin/functions':
    if not isinstance(d.get('off'),list): return self.send(400,{'error':'Solicitud no válida.'})
    if not clientes.set_functions(c,phone_number(d.get('phone','')),d['off']): return self.send(404,{'error':'Cliente no encontrado.'})
   elif p=='/api/admin/enable':
    # Habilitar cliente: quita el bloqueo y activa todas sus funciones.
    phone=phone_number(d.get('phone',''))
    if not c.execute('UPDATE customers SET blocked=0 WHERE phone=?',(phone,)).rowcount: return self.send(404,{'error':'Cliente no encontrado.'})
    clientes.set_functions(c,phone,[]); clientes.log(c,phone,'Habilitó la cuenta')
   elif p=='/api/admin/credits_set':
    phone=phone_number(d.get('phone','')); total=d.get('total')
    if type(total) is not int or not 0<=total<=100000: return self.send(400,{'error':'Escribe un número entero entre 0 y 100000.'})
    if not c.execute('SELECT 1 FROM customers WHERE phone=?',(phone,)).fetchone(): return self.send(404,{'error':'Cliente no encontrado.'})
    have=balance(c,phone)
    if total!=have: movement(c,phone,total-have,'administrador'); clientes.log(c,phone,'Fijó créditos','%d → %d'%(have,total))
   elif p=='/api/admin/mesa':
    if not c.execute('UPDATE customers SET mesa=? WHERE phone=?',(table(d.get('mesa','')),phone_number(d.get('phone','')))).rowcount: return self.send(404,{'error':'Cliente no encontrado.'})
    clientes.log(c,phone_number(d.get('phone','')),'Cambió la mesa',table(d.get('mesa','')) or 'sin mesa')
   elif p=='/api/admin/free':
    mesa=table(d.get('mesa',''))
    if not mesa: return self.send(400,{'error':'Mesa no válida.'})
    if pos.busy(c,mesa): return self.send(409,{'error':'La mesa tiene una cuenta sin pagar en el POS.'})
    c.execute("UPDATE customers SET mesa='' WHERE mesa=?",(mesa,))
    party.free(c,mesa)
    c.execute('INSERT OR REPLACE INTO tables VALUES(?,(SELECT COALESCE(MAX(id),0) FROM orders))',(mesa,))
   elif p=='/api/admin/block':
    phone=phone_number(d.get('phone',''))
    if not c.execute('UPDATE customers SET blocked=? WHERE phone=?',(1 if d.get('blocked') else 0,phone)).rowcount: return self.send(404,{'error':'Cliente no encontrado.'})
    if d.get('blocked'):
     # Cierra sus sesiones de inmediato.
     c.execute('UPDATE devices SET active=0 WHERE phone=?',(phone,))
     refund(c,'phone',phone); c.execute("UPDATE requests SET status='rejected' WHERE phone=? AND status IN ('pending','queued')",(phone,))
    clientes.log(c,phone,'Bloqueó' if d.get('blocked') else 'Desbloqueó')
   elif p=='/api/credits':
    phone=phone_number(d.get('phone','')); amount=d.get('amount')
    if type(amount) is not int or amount==0 or abs(amount)>1000: return self.send(400,{'error':'La cantidad debe ser un número entero entre -1000 y 1000, distinto de cero.'})
    if not c.execute('SELECT 1 FROM customers WHERE phone=?',(phone,)).fetchone(): return self.send(404,{'error':'Cliente no encontrado.'})
    if balance(c,phone)+amount<0: return self.send(400,{'error':'El saldo no puede quedar negativo.'})
    movement(c,phone,amount,'administrador'); clientes.log(c,phone,'Agregó créditos' if amount>0 else 'Descontó créditos','%+d · saldo %d'%(amount,balance(c,phone)))
   elif p=='/api/control':
    action=d.get('action'); rid=d.get('id'); cur=setting(c,'current')
    r=c.execute('SELECT * FROM requests WHERE id=?',(rid,)).fetchone() if rid else None
    if action=='approve' and r and r['status']=='pending': c.execute("UPDATE requests SET status='queued' WHERE id=?",(rid,))
    elif action=='reject' and r and r['status'] in ('pending','queued','playing'):
     if str(r['id'])==cur: stop(c,'rejected','eliminada')
     else: refund(c,'id',r['id']); c.execute("UPDATE requests SET status='rejected' WHERE id=?",(rid,)); music.log(c,rid,'eliminada','Administrador')
    elif action=='block' and r:
     c.execute('INSERT OR IGNORE INTO blocked VALUES(?)',(r['video'],)); refund(c,'video',r['video'])
     for x in c.execute("SELECT id FROM requests WHERE video=? AND status IN ('pending','queued')",(r['video'],)).fetchall(): music.log(c,x['id'],'eliminada','Administrador')
     c.execute("UPDATE requests SET status='rejected' WHERE video=? AND status IN ('pending','queued')",(r['video'],))
     now=c.execute('SELECT video FROM requests WHERE id=?',(cur or 0,)).fetchone()
     if now and now['video']==r['video']: stop(c,'rejected','eliminada')
    elif action=='next': stop(c,'skipped','saltada')
    elif action=='undedicate' and r: c.execute("UPDATE requests SET dedication='' WHERE id=?",(rid,)); music.log(c,rid,'sin dedicatoria','Administrador')
    elif action=='pause': setval(c,'paused','0' if setting(c,'paused')=='1' else '1'); music.log(c,cur or 0,'pausada' if setting(c,'paused')=='1' else 'reanudada','Administrador')
    elif action=='play' and r and r['status']=='queued':
     # Pasa a ser la primera de su grupo. No corta lo que suena; si no hay nada sonando, arranca la fila.
     music.first(c,rid); music.log(c,rid,'adelantada','Administrador')
     if not cur: nextsong(c)
    elif action in ('up','down') and r and r['status']=='queued':
     if music.move(c,rid,-1 if action=='up' else 1): music.log(c,rid,'subida un puesto' if action=='up' else 'bajada un puesto','Administrador')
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
 threading.Thread(target=billing_loop,daemon=True).start()
 threading.Thread(target=nequi_loop,daemon=True).start()
 radio.start(library); rescate.start(review_songs)
 print('NEBULA CLUB: http://localhost:'+os.environ.get('PORT','8000'),flush=True)
 ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8000'))),Handler).serve_forever()
