"""Vendedores comerciales de NEBULA CLUB: cuentas, prospectos, afiliaciones y comisiones. Todo vive en plataforma.db.
Cada consulta del vendedor filtra por su propia cuenta, que sale de la sesión y nunca del navegador.
Una comisión solo nace de una afiliación aprobada por el superadministrador, con un pago aprobado del bar."""
import datetime, json, re, secrets, time
import multibar, owners
from multibar import Stop, clean

SESSION=43200
FREE=20   # primeras afiliaciones de cada vendedor, sin comisión
SELLER={'activo':'Activo','suspendido':'Suspendido','inactivo':'Desactivado'}
PROSPECT={'interesado':'Interesado','visitado':'Visitado','demostracion':'Demostración hecha','tramite':'Afiliación en trámite','afiliado':'Afiliado','descartado':'Descartado'}
AFFILIATION={'pendiente':'Por aprobar','aprobada':'Aprobada','rechazada':'Rechazada'}
KINDS={'visita':'Visita comercial','demostracion':'Demostración','seguimiento':'Llamada o seguimiento'}

def setup():
 with multibar.platform() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS sellers(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,username TEXT NOT NULL UNIQUE,phone TEXT NOT NULL DEFAULT '',city TEXT NOT NULL DEFAULT '',password TEXT NOT NULL,must_change INTEGER NOT NULL DEFAULT 1,status TEXT NOT NULL DEFAULT 'activo' CHECK(status IN ('activo','suspendido','inactivo')),created INTEGER NOT NULL,last_login INTEGER NOT NULL DEFAULT 0);
  CREATE TABLE IF NOT EXISTS seller_sessions(token TEXT PRIMARY KEY,seller INTEGER NOT NULL REFERENCES sellers(id),expires INTEGER NOT NULL);
  CREATE TABLE IF NOT EXISTS seller_prospects(id INTEGER PRIMARY KEY AUTOINCREMENT,seller INTEGER NOT NULL REFERENCES sellers(id),bar TEXT NOT NULL,owner TEXT NOT NULL,phone TEXT NOT NULL,email TEXT NOT NULL DEFAULT '',city TEXT NOT NULL,address TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',status TEXT NOT NULL DEFAULT 'interesado',consent INTEGER NOT NULL,created INTEGER NOT NULL,updated INTEGER NOT NULL);
  CREATE INDEX IF NOT EXISTS seller_prospects_seller ON seller_prospects(seller,id);
  CREATE TABLE IF NOT EXISTS seller_visits(id INTEGER PRIMARY KEY AUTOINCREMENT,seller INTEGER NOT NULL,prospect INTEGER NOT NULL REFERENCES seller_prospects(id),kind TEXT NOT NULL CHECK(kind IN ('visita','demostracion','seguimiento')),day TEXT NOT NULL,note TEXT NOT NULL,created INTEGER NOT NULL);
  CREATE INDEX IF NOT EXISTS seller_visits_prospect ON seller_visits(prospect,id);
  CREATE TABLE IF NOT EXISTS seller_affiliations(id INTEGER PRIMARY KEY AUTOINCREMENT,seller INTEGER NOT NULL REFERENCES sellers(id),prospect INTEGER NOT NULL REFERENCES seller_prospects(id),plan TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',status TEXT NOT NULL DEFAULT 'pendiente' CHECK(status IN ('pendiente','aprobada','rechazada')),bar_id INTEGER REFERENCES bars(id),reason TEXT NOT NULL DEFAULT '',created INTEGER NOT NULL,decided INTEGER NOT NULL DEFAULT 0,number INTEGER NOT NULL DEFAULT 0,payment INTEGER,paid_amount INTEGER NOT NULL DEFAULT 0,paid_at INTEGER NOT NULL DEFAULT 0);
  CREATE UNIQUE INDEX IF NOT EXISTS seller_affiliations_one ON seller_affiliations(prospect) WHERE status!='rechazada';
  CREATE UNIQUE INDEX IF NOT EXISTS seller_affiliations_bar ON seller_affiliations(bar_id) WHERE status='aprobada';
  CREATE UNIQUE INDEX IF NOT EXISTS seller_affiliations_number ON seller_affiliations(seller,number) WHERE number>0;
  CREATE TABLE IF NOT EXISTS seller_payouts(id INTEGER PRIMARY KEY AUTOINCREMENT,seller INTEGER NOT NULL REFERENCES sellers(id),amount INTEGER NOT NULL CHECK(amount>0),many INTEGER NOT NULL,method TEXT NOT NULL,reference TEXT NOT NULL,created INTEGER NOT NULL);
  CREATE TABLE IF NOT EXISTS seller_commissions(id INTEGER PRIMARY KEY AUTOINCREMENT,seller INTEGER NOT NULL REFERENCES sellers(id),affiliation INTEGER NOT NULL UNIQUE REFERENCES seller_affiliations(id),number INTEGER NOT NULL CHECK(number>20),amount INTEGER NOT NULL CHECK(amount>0),rule TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'pendiente' CHECK(status IN ('pendiente','pagada','anulada')),payout INTEGER REFERENCES seller_payouts(id),reason TEXT NOT NULL DEFAULT '',created INTEGER NOT NULL,updated INTEGER NOT NULL);
  CREATE TABLE IF NOT EXISTS seller_log(id INTEGER PRIMARY KEY AUTOINCREMENT,seller INTEGER NOT NULL,actor TEXT NOT NULL,action TEXT NOT NULL,detail TEXT NOT NULL,created INTEGER NOT NULL);
  CREATE INDEX IF NOT EXISTS seller_log_seller ON seller_log(seller,id);
  -- Ni un error del programa puede cambiar el valor de una comisión, tocar una pagada o borrar un pago.
  CREATE TRIGGER IF NOT EXISTS seller_commission_fixed BEFORE UPDATE OF seller,affiliation,number,amount,rule ON seller_commissions BEGIN SELECT RAISE(ABORT,'comisión inmutable'); END;
  CREATE TRIGGER IF NOT EXISTS seller_commission_final BEFORE UPDATE OF status,payout ON seller_commissions WHEN OLD.status!='pendiente' BEGIN SELECT RAISE(ABORT,'comisión cerrada'); END;
  CREATE TRIGGER IF NOT EXISTS seller_commission_keep BEFORE DELETE ON seller_commissions BEGIN SELECT RAISE(ABORT,'las comisiones no se borran'); END;
  CREATE TRIGGER IF NOT EXISTS seller_payout_fixed BEFORE UPDATE ON seller_payouts BEGIN SELECT RAISE(ABORT,'pago inmutable'); END;
  CREATE TRIGGER IF NOT EXISTS seller_payout_keep BEFORE DELETE ON seller_payouts BEGIN SELECT RAISE(ABORT,'los pagos no se borran'); END;''')

def rows(c,sql,*a): return [dict(r) for r in c.execute(sql,a)]
def one(c,sql,*a): return c.execute(sql,a).fetchone()
def log(c,seller,actor,action,detail=''): c.execute('INSERT INTO seller_log(seller,actor,action,detail,created) VALUES(?,?,?,?,?)',(seller,actor[:60],action,str(detail)[:240],int(time.time())))
def ident(v): return v if type(v) is int and v>0 else 0
def text(v,label,low,most):
 s=clean(v,most)
 if len(s)<low: raise Stop('Escribe %s.'%label)
 return s
def phone_of(v,needed=True):
 n=re.sub(r'\D','',str(v or '')); n=n[2:] if len(n)==12 and n.startswith('57') else n
 if not n and not needed: return ''
 if not re.fullmatch(r'[36]\d{9}',n): raise Stop('Escribe un teléfono de Colombia de 10 números, por ejemplo 300 123 4567.')
 return n
def new_password(v,user):
 p=str(v or '')
 if not 10<=len(p)<=100: raise Stop('La contraseña debe tener al menos 10 caracteres.')
 if user in p.lower(): raise Stop('La contraseña no puede contener el usuario.')
 return p

# ---------- comisiones ----------
def tiers(c):
 r=one(c,"SELECT value FROM platform_settings WHERE key='commission_tiers'"); return json.loads(r['value']) if r else []
def save_tiers(d):
 """Tramos seguidos: empiezan en la afiliación 21 y el último queda abierto, sin límite."""
 out=[]; start=FREE+1; given=d.get('tiers')
 if not isinstance(given,list) or not 1<=len(given)<=20: raise Stop('Agrega al menos un tramo.')
 for i,t in enumerate(given):
  last=i==len(given)-1; t=t if isinstance(t,dict) else {}; to=t.get('to'); kind=t.get('kind'); value=t.get('value')
  if last and to not in (None,0,''): raise Stop('El último tramo debe quedar sin límite: deja vacío «hasta».')
  if not last and (type(to) is not int or to<start or to>1000000): raise Stop('Tramo %d: «hasta» debe ser %d o más.'%(i+1,start))
  if kind not in ('valor','porcentaje') or type(value) is not int or not 1<=value<=(100 if kind=='porcentaje' else 100000000): raise Stop('Tramo %d: escribe un valor en pesos o un porcentaje entre 1 y 100, sin decimales.'%(i+1))
  out.append({'from':start,'to':None if last else to,'kind':kind,'value':value}); start=(to or 0)+1
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); c.execute("INSERT INTO platform_settings VALUES('commission_tiers',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(json.dumps(out),))
  log(c,0,'Superadministrador','Guardó la tabla de comisiones',' | '.join(describe(t) for t in out)); settle(c)
 return {'ok':True}
def pesos(n): return '$'+'{:,}'.format(n).replace(',','.')
def describe(t): return '%s: %s'%('%d a %d'%(t['from'],t['to']) if t['to'] else '%d en adelante'%t['from'],pesos(t['value']) if t['kind']=='valor' else '%d%% del primer pago'%t['value'])
def settle(c):
 """Numera las afiliaciones pagadas y crea sus comisiones. Repetirlo no duplica nada. Necesita una transacción de escritura."""
 now=int(time.time())
 # Aprobada + pago aprobado del bar = afiliación validada. El número se da por orden de pago y no cambia.
 for a in rows(c,"""SELECT a.id,a.seller,p.id AS pay,p.amount,p.paid_at FROM seller_affiliations a JOIN payments p ON p.id=(SELECT id FROM payments WHERE bar_id=a.bar_id AND status='aprobado' AND method!='Nequi pruebas' ORDER BY paid_at,id LIMIT 1)
   WHERE a.status='aprobada' AND a.number=0 ORDER BY p.paid_at,p.id"""):
  n=one(c,'SELECT COALESCE(MAX(number),0)+1 AS n FROM seller_affiliations WHERE seller=?',a['seller'])['n']
  c.execute('UPDATE seller_affiliations SET number=?,payment=?,paid_amount=?,paid_at=? WHERE id=?',(n,a['pay'],a['amount'],a['paid_at'],a['id']))
  log(c,a['seller'],'Sistema','Afiliación pagada y validada','No. %d · %s'%(n,pesos(a['amount'])))
 # Si el pago que la respaldaba se anuló, la comisión pendiente también.
 for m in rows(c,"SELECT m.id,m.seller,m.amount,m.number FROM seller_commissions m JOIN seller_affiliations a ON a.id=m.affiliation JOIN payments p ON p.id=a.payment WHERE m.status='pendiente' AND p.status!='aprobado'"):
  c.execute("UPDATE seller_commissions SET status='anulada',reason='El pago del bar fue anulado',updated=? WHERE id=?",(now,m['id'])); log(c,m['seller'],'Sistema','Comisión anulada','No. %d · %s · el pago del bar fue anulado'%(m['number'],pesos(m['amount'])))
 table=tiers(c)
 if not table: return
 for a in rows(c,"SELECT a.id,a.seller,a.number,a.paid_amount FROM seller_affiliations a JOIN payments p ON p.id=a.payment AND p.status='aprobado' LEFT JOIN seller_commissions m ON m.affiliation=a.id WHERE a.status='aprobada' AND a.number>? AND m.id IS NULL ORDER BY a.id",FREE):
  t=next(t for t in table if a['number']>=t['from'] and (t['to'] is None or a['number']<=t['to']))
  amount=t['value'] if t['kind']=='valor' else a['paid_amount']*t['value']//100
  if amount<1: continue
  c.execute('INSERT INTO seller_commissions(seller,affiliation,number,amount,rule,created,updated) VALUES(?,?,?,?,?,?,?)',(a['seller'],a['id'],a['number'],amount,describe(t),now,now))
  log(c,a['seller'],'Sistema','Comisión generada','No. %d · %s'%(a['number'],pesos(amount)))
def refresh():
 with multibar.platform() as c: c.execute('BEGIN IMMEDIATE'); settle(c)

# ---------- consultas ----------
AFF="""SELECT a.id,a.seller,a.prospect,a.plan,a.note,a.status,a.bar_id,a.reason,a.created,a.decided,a.number,a.paid_amount,a.paid_at,p.bar,p.owner,p.city,b.name AS bar_name,m.amount AS commission,m.status AS commission_status
 FROM seller_affiliations a JOIN seller_prospects p ON p.id=a.prospect LEFT JOIN bars b ON b.id=a.bar_id LEFT JOIN seller_commissions m ON m.affiliation=a.id"""
COMM="SELECT m.id,m.seller,m.number,m.amount,m.rule,m.status,m.reason,m.payout,m.created,p.bar,o.created AS paid_on,o.method,o.reference FROM seller_commissions m JOIN seller_affiliations a ON a.id=m.affiliation JOIN seller_prospects p ON p.id=a.prospect LEFT JOIN seller_payouts o ON o.id=m.payout"
def totals(c,seller=None):
 """Resultados de un vendedor, o de todo el equipo."""
 w,x=(' WHERE seller=?',(seller,)) if seller else ('',()); n=lambda sql:c.execute(sql,x).fetchone()[0]; also=w+' AND ' if w else ' WHERE '
 money=lambda s:n("SELECT COALESCE(SUM(amount),0) FROM seller_commissions"+also+s)
 return {'prospects':n('SELECT COUNT(*) FROM seller_prospects'+w),'visits':n('SELECT COUNT(*) FROM seller_visits'+also+"kind='visita'"),'demos':n('SELECT COUNT(*) FROM seller_visits'+also+"kind='demostracion'"),
  'waiting':n('SELECT COUNT(*) FROM seller_affiliations'+also+"status='pendiente'"),'approved':n('SELECT COUNT(*) FROM seller_affiliations'+also+"status='aprobada'"),'paid':n('SELECT COUNT(*) FROM seller_affiliations'+also+'number>0'),
  'sales':n('SELECT COALESCE(SUM(paid_amount),0) FROM seller_affiliations'+also+'number>0'),'generated':money("status!='anulada'"),'pending':money("status='pendiente'"),'settled':money("status='pagada'")}
def named(items,names,key='status'):
 for x in items: x[key+'_name']=names[x[key]]
 return items
def find(token):
 if not token: return None
 with multibar.platform() as c: r=one(c,"SELECT s.* FROM seller_sessions t JOIN sellers s ON s.id=t.seller WHERE t.token=? AND t.expires>? AND s.status='activo'",multibar.digest(token),int(time.time()))
 return dict(r) if r else None
def state(me):
 out={'me':{k:me[k] for k in ('name','username','city')},'must_change':bool(me['must_change'])}
 if me['must_change']: return out   # hasta crear su contraseña no ve nada más
 refresh(); i=me['id']
 with multibar.platform() as c:
  out.update(totals=totals(c,i),free=FREE,kinds=KINDS,statuses=PROSPECT,plans=[r['name'] for r in c.execute('SELECT name FROM plans ORDER BY sort,id')],table=[describe(t) for t in tiers(c)],
   prospects=named(rows(c,'SELECT id,bar,owner,phone,email,city,address,note,status,created,updated FROM seller_prospects WHERE seller=? ORDER BY updated DESC,id DESC',i),PROSPECT),
   visits=named(rows(c,'SELECT v.id,v.prospect,v.kind,v.day,v.note,v.created,p.bar FROM seller_visits v JOIN seller_prospects p ON p.id=v.prospect WHERE v.seller=? ORDER BY v.day DESC,v.id DESC LIMIT 300',i),KINDS,'kind'),
   affiliations=named(rows(c,AFF+' WHERE a.seller=? ORDER BY a.id DESC',i),AFFILIATION),commissions=rows(c,COMM+' WHERE m.seller=? ORDER BY m.number DESC',i),
   payouts=rows(c,'SELECT id,amount,many,method,reference,created FROM seller_payouts WHERE seller=? ORDER BY id DESC',i),log=rows(c,'SELECT actor,action,detail,created FROM seller_log WHERE seller=? ORDER BY id DESC LIMIT 200',i))
 return out

# ---------- acciones del vendedor ----------
def close(token):
 with multibar.platform() as c: c.execute('DELETE FROM seller_sessions WHERE token=?',(multibar.digest(token),))
def open_session(c,seller):
 token=secrets.token_urlsafe(32); now=int(time.time()); c.execute('DELETE FROM seller_sessions WHERE expires<?',(now,)); c.execute('INSERT INTO seller_sessions VALUES(?,?,?)',(multibar.digest(token),seller,now+SESSION)); return token
def mine(c,me,pid):
 r=one(c,'SELECT * FROM seller_prospects WHERE id=? AND seller=?',ident(pid),me['id'])
 if not r: raise Stop('No encontramos ese establecimiento en tu lista.',404)
 return r
def post(action,d,token,ip):
 """Devuelve (datos, token nuevo | '' para cerrar | None)."""
 if action=='login':
  who=str(d.get('username') or '').strip().lower()[:80]; password=str(d.get('password') or '')[:100]; keys=('vend-ip:'+ip,'vend:'+who)
  if owners.hit(keys[0],15,900) or owners.hit(keys[1],8,900): multibar.security_event('demasiados intentos de vendedor','',ip); raise Stop('Demasiados intentos. Espera quince minutos.',429)
  with multibar.platform() as c: r=one(c,"SELECT * FROM sellers WHERE username=? OR (email!='' AND lower(email)=?) ORDER BY username=? DESC,id LIMIT 1",who,who,who)
  if not owners.matches(password,r['password'] if r else owners.DUMMY) or not r:
   multibar.security_event('ingreso fallido de vendedor','cuenta existente' if r else 'cuenta inexistente',ip); raise Stop('Usuario o contraseña incorrectos.',403)
  if r['status']!='activo': raise Stop('Tu cuenta no está activa. Comunícate con NEBULA CLUB.',403)
  owners.forgive(*keys)
  with multibar.platform() as c: new=open_session(c,r['id']); c.execute('UPDATE sellers SET last_login=? WHERE id=?',(int(time.time()),r['id'])); log(c,r['id'],r['name'],'Inició sesión')
  if token: close(token)
  return {'ok':True},new
 me=find(token)
 if not me: raise Stop('Tu sesión terminó. Vuelve a ingresar.',401)
 if action=='logout':
  close(token)
  with multibar.platform() as c: log(c,me['id'],me['name'],'Cerró sesión')
  return {'ok':True},''
 if action=='password':
  if owners.hit('vend-clave:%d'%me['id'],8,900): raise Stop('Demasiados intentos. Espera quince minutos.',429)
  if not owners.matches(str(d.get('current') or '')[:100],me['password']): raise Stop('La contraseña actual no es correcta.',403)
  p=new_password(d.get('password'),me['username'])
  if p==d.get('current'): raise Stop('La contraseña nueva debe ser distinta.')
  hashed=multibar.hash_password(p)
  with multibar.platform() as c:
   c.execute('UPDATE sellers SET password=?,must_change=0 WHERE id=?',(hashed,me['id'])); c.execute('DELETE FROM seller_sessions WHERE seller=?',(me['id'],)); new=open_session(c,me['id']); log(c,me['id'],me['name'],'Cambió su contraseña'); multibar.audit(c,0,'Cambió su correo o contraseña','%s · Vendedor · contraseña · IP %s'%(me['email'] or me['username'],ip))
  return {'ok':True},new
 if me['must_change']: raise Stop('Primero crea tu propia contraseña.',403)
 now=int(time.time())
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE')
  if action=='prospect':
   v={'bar':text(d.get('bar'),'el nombre del bar',2,60),'owner':text(d.get('owner'),'el nombre del propietario',3,60),'phone':phone_of(d.get('phone')),'email':owners.email_of(d.get('email')),'city':text(d.get('city'),'la ciudad',3,40),'address':text(d.get('address'),'la dirección',4,100),'note':clean(d.get('note'),300)}
   old=mine(c,me,d['id']) if d.get('id') else None
   if old and old['status'] in ('tramite','afiliado'): raise Stop('Ese bar ya tiene una afiliación. Pide el cambio a NEBULA CLUB.',409)
   # El mismo establecimiento no puede estar en dos listas: así no se disputan ni se pagan dos veces.
   key=lambda s:multibar.slugify(s)
   for o in rows(c,"SELECT seller,bar,city,phone FROM seller_prospects WHERE status!='descartado' AND id!=?",old['id'] if old else 0):
    if o['phone']==v['phone'] and key(o['bar'])==key(v['bar']) or key(o['bar'])==key(v['bar']) and key(o['city'])==key(v['city']): raise Stop('Ya tienes registrado ese establecimiento.' if o['seller']==me['id'] else 'Ese establecimiento ya está registrado en NEBULA CLUB. Consulta con tu coordinador.',409)
   if old:
    c.execute('UPDATE seller_prospects SET bar=?,owner=?,phone=?,email=?,city=?,address=?,note=?,updated=? WHERE id=?',(*v.values(),now,old['id'])); log(c,me['id'],me['name'],'Editó establecimiento',v['bar'])
   else:
    if d.get('consent') is not True: raise Stop('Confirma que el propietario autoriza guardar sus datos.')
    c.execute('INSERT INTO seller_prospects(bar,owner,phone,email,city,address,note,seller,consent,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(*v.values(),me['id'],now,now,now)); log(c,me['id'],me['name'],'Registró establecimiento','%s · %s'%(v['bar'],v['city']))
   return {'ok':True},None
  if action=='visit':
   p=mine(c,me,d.get('prospect')); kind=d.get('kind'); note=text(d.get('note'),'qué pasó o qué se acordó',3,300)
   if kind not in KINDS: raise Stop('Elige visita, demostración o seguimiento.')
   try: day=datetime.date.fromisoformat(str(d.get('day')))
   except ValueError: raise Stop('Elige la fecha.')
   today=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(hours=5)).date()
   if not today-datetime.timedelta(days=60)<=day<=today: raise Stop('La fecha debe ser de hoy o de los últimos 60 días.')
   c.execute('INSERT INTO seller_visits(seller,prospect,kind,day,note,created) VALUES(?,?,?,?,?,?)',(me['id'],p['id'],kind,day.isoformat(),note,now))
   new={'visita':'visitado','demostracion':'demostracion'}.get(kind)
   if new and p['status'] in ('interesado','visitado') : c.execute('UPDATE seller_prospects SET status=? WHERE id=?',(new,p['id']))
   c.execute('UPDATE seller_prospects SET updated=? WHERE id=?',(now,p['id'])); log(c,me['id'],me['name'],'Registró '+KINDS[kind].lower(),p['bar']); return {'ok':True},None
  if action=='discard':
   p=mine(c,me,d.get('prospect'))
   if p['status'] in ('tramite','afiliado'): raise Stop('Ese bar ya tiene una afiliación.',409)
   back=p['status']=='descartado'
   if back: raise Stop('Ese establecimiento ya está descartado. Regístralo de nuevo si vuelve a interesarse.',409)
   c.execute("UPDATE seller_prospects SET status='descartado',updated=? WHERE id=?",(now,p['id'])); log(c,me['id'],me['name'],'Descartó establecimiento',p['bar']); return {'ok':True},None
  if action=='affiliate':
   p=mine(c,me,d.get('prospect')); plan=one(c,'SELECT name FROM plans WHERE name=?',str(d.get('plan') or ''))
   if not plan: raise Stop('Elige el plan.')
   if p['status'] in ('tramite','afiliado','descartado'): raise Stop('Ese establecimiento ya tiene una afiliación o está descartado.',409)
   c.execute('INSERT INTO seller_affiliations(seller,prospect,plan,note,created) VALUES(?,?,?,?,?)',(me['id'],p['id'],plan['name'],clean(d.get('note'),300),now))
   c.execute("UPDATE seller_prospects SET status='tramite',updated=? WHERE id=?",(now,p['id'])); log(c,me['id'],me['name'],'Registró afiliación','%s · %s'%(p['bar'],plan['name'])); return {'ok':True},None
 raise Stop('No encontrado.',404)

# ---------- superadministrador ----------
BOSS='Superadministrador'
def panel():
 refresh()
 with multibar.platform() as c:
  team=rows(c,'SELECT id,name,username,email,phone,city,status,must_change,created,last_login FROM sellers ORDER BY status,name')
  for s in team: s['totals']=totals(c,s['id'])
  return {'sellers':{'team':named(team,SELLER),'totals':totals(c),'active':sum(s['status']=='activo' for s in team),'free':FREE,'tiers':tiers(c),
   'affiliations':named(rows(c,AFF+' ORDER BY a.id DESC LIMIT 500'),AFFILIATION),'prospects':named(rows(c,'SELECT p.id,p.seller,p.bar,p.owner,p.phone,p.email,p.city,p.address,p.status,p.created,s.name AS seller_name FROM seller_prospects p JOIN sellers s ON s.id=p.seller ORDER BY p.id DESC LIMIT 1000'),PROSPECT),
   'taken':[r['bar_id'] for r in c.execute("SELECT bar_id FROM seller_affiliations WHERE status='aprobada'")]}}
def detail(seller):
 with multibar.platform() as c:
  if not one(c,'SELECT 1 FROM sellers WHERE id=?',seller): raise Stop('Vendedor no encontrado.',404)
  return {'commissions':rows(c,COMM+' WHERE m.seller=? ORDER BY m.number DESC',seller),'payouts':rows(c,'SELECT * FROM seller_payouts WHERE seller=? ORDER BY id DESC',seller),
   'visits':named(rows(c,'SELECT v.kind,v.day,v.note,p.bar FROM seller_visits v JOIN seller_prospects p ON p.id=v.prospect WHERE v.seller=? ORDER BY v.day DESC,v.id DESC LIMIT 100',seller),KINDS,'kind'),'log':rows(c,'SELECT actor,action,detail,created FROM seller_log WHERE seller=? ORDER BY id DESC LIMIT 200',seller)}
def manage(action,d):
 if action=='seller_tiers': return save_tiers(d)
 now=int(time.time())
 if action in ('seller_create','seller_update'):
  import cuentas
  sid=ident(d.get('seller')) if action=='seller_update' else -1
  with multibar.platform() as c: old=one(c,'SELECT username,email FROM sellers WHERE id=?',sid)
  mail=owners.email_of(d.get('email',old['email'] if old else '')) if old and not old['email'] else cuentas.required(d.get('email',old['email'] if old else '')); cuentas.check_free(mail,'vendedor',0,sid)
  with multibar.platform() as c: login=str(d.get('username') or '').strip().lower() or (old['username'] if old else cuentas.username_for('vendedor',mail,0,c))
  v=(text(d.get('name'),'el nombre completo',3,60),login,phone_of(d.get('phone'),False),clean(d.get('city'),40))
  if not re.fullmatch(r'[a-z0-9._-]{3,30}',v[1]) or v[1]==multibar.super_user(): raise Stop('El usuario debe tener de 3 a 30 letras o números, sin espacios ni tildes.')
 hashed=multibar.hash_password(new_password(d.get('password'),v[1])) if action=='seller_create' else ''
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE')
  if action=='seller_create':
   if one(c,'SELECT 1 FROM sellers WHERE username=?',v[1]): raise Stop('Ese usuario ya existe.',409)
   i=c.execute('INSERT INTO sellers(name,username,phone,city,password,created,email) VALUES(?,?,?,?,?,?,?)',(*v,hashed,now,mail)).lastrowid; log(c,i,BOSS,'Creó la cuenta',v[1]); return {'ok':True,'id':i}
  if action in ('seller_approve','seller_reject'):
   a=one(c,'SELECT a.*,p.bar FROM seller_affiliations a JOIN seller_prospects p ON p.id=a.prospect WHERE a.id=?',ident(d.get('affiliation')))
   if not a: raise Stop('Afiliación no encontrada.',404)
   if a['status']!='pendiente' and not (action=='seller_reject' and a['status']=='aprobada' and not a['number']): raise Stop('Esa afiliación ya fue decidida.',409)
   if action=='seller_reject':
    why=text(d.get('reason'),'el motivo',3,160); c.execute("UPDATE seller_affiliations SET status='rechazada',reason=?,decided=? WHERE id=?",(why,now,a['id'])); c.execute("UPDATE seller_prospects SET status='demostracion',updated=? WHERE id=?",(now,a['prospect']))
    log(c,a['seller'],BOSS,'Rechazó afiliación','%s · %s'%(a['bar'],why)); return {'ok':True}
   bar=one(c,'SELECT id,name FROM bars WHERE id=?',ident(d.get('bar')))
   if not bar: raise Stop('Elige el bar creado en NEBULA CLUB que corresponde a esta afiliación.')
   if one(c,"SELECT 1 FROM seller_affiliations WHERE bar_id=? AND status='aprobada'",bar['id']): raise Stop('Ese bar ya está contado en otra afiliación.',409)
   c.execute("UPDATE seller_affiliations SET status='aprobada',bar_id=?,decided=? WHERE id=?",(bar['id'],now,a['id'])); c.execute("UPDATE seller_prospects SET status='afiliado',updated=? WHERE id=?",(now,a['prospect']))
   log(c,a['seller'],BOSS,'Aprobó afiliación','%s · bar %s'%(a['bar'],bar['name'])); multibar.audit(c,bar['id'],'Aprobó afiliación de vendedor',a['bar']); settle(c); return {'ok':True}
  s=one(c,'SELECT * FROM sellers WHERE id=?',ident(d.get('seller')))
  if not s: raise Stop('Vendedor no encontrado.',404)
  if action=='seller_update':
   if one(c,'SELECT 1 FROM sellers WHERE username=? AND id!=?',v[1],s['id']): raise Stop('Ese usuario ya existe.',409)
   c.execute('UPDATE sellers SET name=?,username=?,phone=?,city=?,email=? WHERE id=?',(*v,mail,s['id'])); log(c,s['id'],BOSS,'Editó la cuenta',v[1]); return {'ok':True}
  if action=='seller_status':
   if d.get('status') not in SELLER: raise Stop('Estado no válido.')
   c.execute('UPDATE sellers SET status=? WHERE id=?',(d['status'],s['id'])); c.execute('DELETE FROM seller_sessions WHERE seller=?',(s['id'],)); log(c,s['id'],BOSS,'Cambió el estado',SELLER[d['status']]); return {'ok':True}
  if action=='seller_password':
   c.execute('UPDATE sellers SET password=?,must_change=1 WHERE id=?',(multibar.hash_password(new_password(d.get('password'),s['username'])),s['id'])); c.execute('DELETE FROM seller_sessions WHERE seller=?',(s['id'],)); log(c,s['id'],BOSS,'Restableció la contraseña'); return {'ok':True}
  if action=='seller_void':
   why=text(d.get('reason'),'el motivo',3,160); m=one(c,"SELECT * FROM seller_commissions WHERE id=? AND seller=? AND status='pendiente'",ident(d.get('commission')),s['id'])
   if not m: raise Stop('Solo se anulan comisiones pendientes.',409)
   c.execute("UPDATE seller_commissions SET status='anulada',reason=?,updated=? WHERE id=?",(why,now,m['id'])); log(c,s['id'],BOSS,'Anuló comisión','No. %d · %s · %s'%(m['number'],pesos(m['amount']),why)); return {'ok':True}
  if action=='seller_pay':
   settle(c); ids=d.get('commissions'); method=text(d.get('method'),'el medio de pago',3,40); ref=text(d.get('reference'),'la referencia o el comprobante',3,80)
   if not isinstance(ids,list) or not 1<=len(ids)<=500 or any(not ident(i) for i in ids) or len(set(ids))!=len(ids): raise Stop('Elige las comisiones que vas a pagar.')
   found=rows(c,"SELECT id,amount FROM seller_commissions WHERE seller=? AND status='pendiente' AND id IN (%s)"%','.join('?'*len(ids)),s['id'],*ids)
   if len(found)!=len(ids): raise Stop('Alguna comisión ya fue pagada o anulada. Actualiza la lista.',409)
   total=sum(m['amount'] for m in found)
   if type(d.get('expected')) is not int or d['expected']!=total: raise Stop('El total cambió. Actualiza la lista y revisa.',409)
   pay=c.execute('INSERT INTO seller_payouts(seller,amount,many,method,reference,created) VALUES(?,?,?,?,?,?)',(s['id'],total,len(found),method,ref,now)).lastrowid
   for m in found: c.execute("UPDATE seller_commissions SET status='pagada',payout=?,updated=? WHERE id=?",(pay,now,m['id']))
   log(c,s['id'],BOSS,'Registró pago de comisiones','%s · %d comisiones · %s · %s'%(pesos(total),len(found),method,ref)); return {'ok':True,'total':total}
 raise Stop('No encontrado.',404)
