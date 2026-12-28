"""Planes, suscripciones y pagos de NEBULA CLUB. Todo vive en plataforma.db, con bar_id.
Un pago solo cuenta cuando Nequi o Wompi lo confirman al servidor (siempre con consulta directa) o cuando el
superadministrador registra un pago manual. Lo que diga el navegador nunca activa nada. No se guardan datos de tarjetas."""
import calendar, hashlib, hmac, html, json, os, re, secrets, sqlite3, time, urllib.parse, urllib.request
import multibar, nequi
from multibar import Stop

DAY=86400
STATES={'prueba':'Prueba gratuita','activa':'Activa','pendiente':'Pendiente de pago','vencida':'Vencida','suspendida':'Suspendida','sin_plan':'Sin plan','finalizada':'Prueba finalizada'}
PAY_STATES={'creado':'Iniciado','pendiente':'En proceso','aprobado':'Aprobado','rechazado':'Rechazado','anulado':'Anulado','abandonado':'Vencido','revisar':'Por revisar'}
CYCLES={'mensual':('monthly','month_days'),'anual':('yearly','year_days')}
PUBLIC=os.environ.get('WOMPI_PUBLIC_KEY',''); PRIVATE=os.environ.get('WOMPI_PRIVATE_KEY','')
INTEGRITY=os.environ.get('WOMPI_INTEGRITY_SECRET',''); EVENTS=os.environ.get('WOMPI_EVENTS_SECRET','')
SANDBOX=PUBLIC.startswith('pub_test_')
API=os.environ.get('WOMPI_API_URL','https://sandbox.wompi.co/v1' if SANDBOX else 'https://production.wompi.co/v1')
CHECKOUT='https://checkout.wompi.co/p/'
own_trial=trial_over=lambda *a:False   # autorregistro.py las conecta: solo cambian los bares que se registraron solos
notify=None   # app.py la conecta con el envío de correos: notify(bar_id, asunto, texto)
def ready(): return bool(PUBLIC and INTEGRITY and EVENTS)

SEED=(('basico','BÁSICO','Música y servicio a las mesas',('songs','services','orders','tv'),['Solicitud de canciones desde el celular','Pantalla de televisión con la cola','Llamar al mesero y repetir tanda','Clientes y créditos']),
 ('profesional','PROFESIONAL','Todo el bar en un solo sistema',('songs','services','orders','tv','games','parques','pos'),['Todo lo del plan Básico','Punto de venta, inventario y caja','Juegos, trivia y Ruleta Loca','Parqués entre mesas']),
 ('premium','PREMIUM','La experiencia completa',tuple(multibar.MODULES),['Todo lo del plan Profesional','Solos y Solas: chat privado con moderación','Todos los módulos habilitados']))

def setup():
 with multibar.platform() as c:
  first=not c.execute("SELECT 1 FROM sqlite_master WHERE name='subscriptions'").fetchone()
  c.executescript('''CREATE TABLE IF NOT EXISTS plans(id INTEGER PRIMARY KEY AUTOINCREMENT,code TEXT NOT NULL UNIQUE,name TEXT NOT NULL,tagline TEXT NOT NULL DEFAULT '',monthly INTEGER NOT NULL DEFAULT 0 CHECK(monthly>=0),yearly INTEGER NOT NULL DEFAULT 0 CHECK(yearly>=0),month_days INTEGER NOT NULL DEFAULT 30 CHECK(month_days BETWEEN 1 AND 366),year_days INTEGER NOT NULL DEFAULT 365 CHECK(year_days BETWEEN 1 AND 1100),trial_days INTEGER NOT NULL DEFAULT 0 CHECK(trial_days BETWEEN 0 AND 180),discount INTEGER NOT NULL DEFAULT 0 CHECK(discount BETWEEN 0 AND 90),discount_until INTEGER NOT NULL DEFAULT 0,benefits TEXT NOT NULL DEFAULT '[]',modules TEXT NOT NULL DEFAULT '',active INTEGER NOT NULL DEFAULT 0,sort INTEGER NOT NULL DEFAULT 0);
  CREATE TABLE IF NOT EXISTS subscriptions(bar_id INTEGER PRIMARY KEY REFERENCES bars(id),plan_id INTEGER REFERENCES plans(id),cycle TEXT NOT NULL DEFAULT 'mensual' CHECK(cycle IN ('mensual','anual')),trial INTEGER NOT NULL DEFAULT 0,exempt INTEGER NOT NULL DEFAULT 0,starts INTEGER NOT NULL DEFAULT 0,expires INTEGER NOT NULL DEFAULT 0,suspended INTEGER NOT NULL DEFAULT 0,hold_until INTEGER NOT NULL DEFAULT 0,noticed TEXT NOT NULL DEFAULT '');
  CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY AUTOINCREMENT,reference TEXT NOT NULL UNIQUE,bar_id INTEGER NOT NULL,plan_id INTEGER NOT NULL,cycle TEXT NOT NULL CHECK(cycle IN ('mensual','anual')),amount INTEGER NOT NULL CHECK(amount>0),method TEXT NOT NULL,status TEXT NOT NULL CHECK(status IN ('creado','pendiente','aprobado','rechazado','anulado','abandonado','revisar')),provider_id TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',created INTEGER NOT NULL,paid_at INTEGER NOT NULL DEFAULT 0,period_from INTEGER NOT NULL DEFAULT 0,period_to INTEGER NOT NULL DEFAULT 0);
  CREATE INDEX IF NOT EXISTS payments_bar ON payments(bar_id,id);
  CREATE UNIQUE INDEX IF NOT EXISTS payments_provider ON payments(provider_id) WHERE provider_id!='';
  CREATE TABLE IF NOT EXISTS payment_events(checksum TEXT PRIMARY KEY,reference TEXT NOT NULL,provider_id TEXT NOT NULL,status TEXT NOT NULL,result TEXT NOT NULL,created INTEGER NOT NULL);
  -- Datos del envío a Nequi. Se guardan ANTES de llamar a Nequi para no perder nunca un cobro.
  CREATE TABLE IF NOT EXISTS nequi_requests(payment_id INTEGER PRIMARY KEY REFERENCES payments(id),message_id TEXT NOT NULL UNIQUE,phone TEXT NOT NULL,checked INTEGER NOT NULL DEFAULT 0);
  CREATE UNIQUE INDEX IF NOT EXISTS payments_one_nequi ON payments(bar_id) WHERE method LIKE 'Nequi%' AND status IN ('creado','pendiente');
  CREATE TABLE IF NOT EXISTS platform_settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
  CREATE TRIGGER IF NOT EXISTS payments_bar_new BEFORE INSERT ON payments WHEN NOT EXISTS(SELECT 1 FROM bars WHERE id=NEW.bar_id) BEGIN SELECT RAISE(ABORT,'bar inexistente'); END;
  -- Un pago no cambia de bar, de valor ni de referencia, y uno aprobado solo puede anularse.
  CREATE TRIGGER IF NOT EXISTS payments_fixed BEFORE UPDATE OF reference,bar_id,plan_id,cycle,amount ON payments BEGIN SELECT RAISE(ABORT,'pago inmutable'); END;
  CREATE TRIGGER IF NOT EXISTS payments_final BEFORE UPDATE OF status ON payments WHEN OLD.status='aprobado' AND NEW.status NOT IN ('aprobado','anulado') BEGIN SELECT RAISE(ABORT,'pago aprobado'); END;
  CREATE TRIGGER IF NOT EXISTS payments_keep BEFORE DELETE ON payments BEGIN SELECT RAISE(ABORT,'los pagos no se borran'); END;''')
  if not c.execute('SELECT 1 FROM plans').fetchone():
   for i,(code,name,tag,mods,benefits) in enumerate(SEED): c.execute('INSERT INTO plans(code,name,tagline,modules,benefits,sort) VALUES(?,?,?,?,?,?)',(code,name,tag,','.join(mods),json.dumps(benefits,ensure_ascii=False),i))
  # Los bares que ya existían siguen igual: con todos sus módulos y sin vencimiento, hasta que se les asigne un plan.
  if first: c.execute('INSERT OR IGNORE INTO subscriptions(bar_id,exempt,starts) SELECT id,1,created FROM bars')

# ---------- ajustes de la plataforma ----------
SETTINGS={'grace_days':'5','auto_suspend':'0','public_prices':'0','whatsapp':'','email':'','legal_name':'','legal_id':'','legal_address':''}
def settings():
 with multibar.platform() as c: return {**SETTINGS,**{r['key']:r['value'] for r in c.execute('SELECT key,value FROM platform_settings') if r['key'] in SETTINGS}}
def save_settings(d):
 out={}
 for k in SETTINGS:
  if k in d: out[k]=multibar.clean(d[k],100)
 if 'grace_days' in out and not re.fullmatch(r'\d{1,2}',out['grace_days']): raise Stop('Los días de plazo deben ser un número entre 0 y 99.')
 for k in ('auto_suspend','public_prices'):
  if k in out: out[k]='1' if d[k] in (True,'1',1) else '0'
 if out.get('whatsapp'):
  n=re.sub(r'\D','',out['whatsapp']); n='57'+n if len(n)==10 and n.startswith('3') else n
  if not 11<=len(n)<=15: raise Stop('Escribe un WhatsApp válido, por ejemplo 300 123 4567.')
  out['whatsapp']=n
 if out.get('email') and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',out['email']): raise Stop('El correo de contacto no es válido.')
 with multibar.platform() as c:
  for k,v in out.items(): c.execute('INSERT INTO platform_settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(k,v))
  multibar.audit(c,None,'Cambió los ajustes de la plataforma',', '.join(out))
 return {'ok':True}

# ---------- planes ----------
CANCELLED='Cancelado por el propietario'
def pay_name(p): return 'Cancelado' if p['status']=='rechazado' and p['note']==CANCELLED else PAY_STATES[p['status']]
def modules_of(plan): return [m for m in str(plan['modules']).split(',') if m in multibar.MODULES]
def price(plan,cycle,now=None):
 base=plan[CYCLES[cycle][0]]; now=now or time.time()
 if plan['discount'] and (not plan['discount_until'] or now<plan['discount_until']): return int(round(base*(100-plan['discount'])/100,-2)) or base
 return base
def public_plan(r):
 p=dict(r); p['modules']=modules_of(p); p['benefits']=json.loads(p['benefits'])
 p['price']={k:price(r,k) for k in CYCLES}; return p
def plans(only_active=False):
 with multibar.platform() as c: return [public_plan(r) for r in c.execute('SELECT * FROM plans'+(' WHERE active=1' if only_active else '')+' ORDER BY sort,id')]
def offered():
 """Planes de la página comercial. Con precios internos salen sin ningún valor."""
 keys=('id','code','name','tagline','trial_days','benefits')
 if settings()['public_prices']=='1': return [{k:p[k] for k in keys+('monthly','yearly','price','discount')} for p in plans(True)]
 return [{k:p[k] for k in keys} for p in plans() if p['active'] or p['code'] in ('basico','profesional','premium')]
def payable(bar_id):
 """Planes que un bar puede pagar en línea. Con precios internos, solo el que tiene asignado."""
 if settings()['public_prices']=='1': return plans(True)
 with multibar.platform() as c: s=c.execute('SELECT plan_id FROM subscriptions WHERE bar_id=?',(bar_id,)).fetchone()
 return [p for p in plans() if s and p['id']==s['plan_id'] and (p['monthly'] or p['yearly'])]
def whole(v,label,low,high):
 if type(v) is not int or not low<=v<=high: raise Stop('%s: escribe un número entre %s y %s.'%(label,f'{low:,}'.replace(',','.'),f'{high:,}'.replace(',','.')))
 return v
def save_plan(d):
 name=multibar.clean(d.get('name'),30)
 if len(name)<3: raise Stop('Escribe el nombre del plan.')
 if not isinstance(d.get('modules'),list) or not isinstance(d.get('benefits'),list): raise Stop('Solicitud no válida.')
 until=0
 if d.get('discount_until'):
  try: until=int(calendar.timegm(time.strptime(str(d['discount_until']),'%Y-%m-%d')))+18000+DAY   # hasta el final de ese día en Colombia
  except ValueError: raise Stop('La fecha del descuento no es válida.')
 row={'name':name,'tagline':multibar.clean(d.get('tagline'),80),'monthly':whole(d.get('monthly'),'Precio mensual',0,50000000),'yearly':whole(d.get('yearly'),'Precio anual',0,500000000),
  'month_days':whole(d.get('month_days',30),'Duración mensual en días',1,366),'year_days':whole(d.get('year_days',365),'Duración anual en días',1,1100),'trial_days':whole(d.get('trial_days'),'Días de prueba',0,180),
  'discount':whole(d.get('discount'),'Descuento',0,90),'discount_until':until,'benefits':json.dumps([b for b in (multibar.clean(x,90) for x in d['benefits'][:12]) if b],ensure_ascii=False),
  'modules':','.join(m for m in multibar.MODULES if m in d['modules']),'active':1 if d.get('active') is True else 0}
 if row['active'] and not (row['monthly'] or row['yearly']): raise Stop('Para publicar el plan escribe al menos un precio.')
 with multibar.platform() as c:
  if d.get('plan'):
   if not c.execute('UPDATE plans SET %s WHERE id=?'%','.join(k+'=?' for k in row),list(row.values())+[d['plan'] if type(d['plan']) is int else 0]).rowcount: raise Stop('Plan no encontrado.',404)
  else:
   code=multibar.slugify(name) or 'plan'
   if c.execute('SELECT 1 FROM plans WHERE code=?',(code,)).fetchone(): raise Stop('Ya existe un plan con ese nombre.',409)
   row.update(code=code,sort=c.execute('SELECT COALESCE(MAX(sort),0)+1 FROM plans').fetchone()[0]); c.execute('INSERT INTO plans(%s) VALUES(%s)'%(','.join(row),','.join('?'*len(row))),list(row.values()))
  multibar.audit(c,None,'Guardó el plan',name+' · mensual $%d · anual $%d'%(row['monthly'],row['yearly']))
 return {'ok':True}

# ---------- suscripciones ----------
def status(s,now=None,grace=None):
 now=now or int(time.time())
 if not s: return 'sin_plan'
 if trial_over(s,now): return 'finalizada'
 if s['suspended']: return 'suspendida'
 if s['exempt']: return 'activa'
 if not s['plan_id']: return 'sin_plan'
 if s['expires']>now: return 'prueba' if s['trial'] else 'activa'
 grace=int(settings()['grace_days']) if grace is None else grace
 return 'pendiente' if now<max(s['expires']+grace*DAY,s['hold_until']) else 'vencida'
def summary(bar_id):
 """Suscripción de un bar para mostrar. Los pagos van sin datos del pagador."""
 with multibar.platform() as c:
  s=c.execute('SELECT s.*,p.name AS plan,p.modules FROM subscriptions s LEFT JOIN plans p ON p.id=s.plan_id WHERE s.bar_id=?',(bar_id,)).fetchone()
  bar=c.execute('SELECT status FROM bars WHERE id=?',(bar_id,)).fetchone()
  pays=[dict(r) for r in c.execute('SELECT y.id,y.reference,y.cycle,y.amount,y.method,y.status,y.note,y.created,y.paid_at,y.period_from,y.period_to,p.name AS plan FROM payments y LEFT JOIN plans p ON p.id=y.plan_id WHERE y.bar_id=? ORDER BY y.id DESC LIMIT 24',(bar_id,))]
 state='suspendida' if bar and bar['status']!='active' and not (s and s['suspended'] and trial_over(s)) else status(s)
 for p in pays:
  p['status_name']=pay_name(p)
  if p['method']=='Manual': p['note']=''   # la nota del pago manual es interna
 return {'state':state,'state_name':STATES[state],'plan':s['plan'] if s else None,'plan_id':s['plan_id'] if s else None,'cycle':s['cycle'] if s else 'mensual','exempt':bool(s and s['exempt']),'by_payment':bool(s and s['suspended']),
  'starts':s['starts'] if s else 0,'expires':s['expires'] if s and not s['exempt'] else 0,'payments':pays}
def plan_row(c,plan_id):
 r=c.execute('SELECT * FROM plans WHERE id=?',(plan_id if type(plan_id) is int else 0,)).fetchone()
 if not r: raise Stop('Elige un plan.',404)
 return r
def assign(bar_id,plan_id,cycle='mensual',trial=True):
 """El superadministrador asigna o cambia el plan. Sin prueba, el bar queda pendiente de pago."""
 if cycle not in CYCLES: raise Stop('Elige mensual o anual.')
 now=int(time.time())
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); p=plan_row(c,plan_id); s=c.execute('SELECT * FROM subscriptions WHERE bar_id=?',(bar_id,)).fetchone()
  if s and not s['exempt'] and s['plan_id'] and s['expires']>now:   # cambio de plan: conserva la fecha pagada
   c.execute('UPDATE subscriptions SET plan_id=?,cycle=? WHERE bar_id=?',(p['id'],cycle,bar_id)); detail=p['name']+' · conserva el vencimiento'
  else:
   days=p['trial_days'] if trial else 0
   c.execute("INSERT INTO subscriptions(bar_id,plan_id,cycle,trial,starts,expires) VALUES(?,?,?,?,?,?) ON CONFLICT(bar_id) DO UPDATE SET plan_id=excluded.plan_id,cycle=excluded.cycle,trial=excluded.trial,exempt=0,starts=excluded.starts,expires=excluded.expires,noticed=''",(bar_id,p['id'],cycle,1 if days else 0,now,now+days*DAY))
   if days: lift(c,bar_id)
   detail=p['name']+(' · prueba de %d días'%days if days else ' · pendiente de pago')
  multibar.audit(c,bar_id,'Asignó plan',detail)
 return {'ok':True}
def exempt(bar_id):
 with multibar.platform() as c:
  c.execute('INSERT INTO subscriptions(bar_id,exempt,starts) VALUES(?,1,?) ON CONFLICT(bar_id) DO UPDATE SET exempt=1,trial=0',(bar_id,int(time.time()))); multibar.audit(c,bar_id,'Dejó sin vencimiento (cortesía)')
 return {'ok':True}
def extend(bar_id,days):
 whole(days,'Días',1,366); now=int(time.time())
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); s=c.execute('SELECT * FROM subscriptions WHERE bar_id=?',(bar_id,)).fetchone()
  if not s or s['exempt'] or not s['plan_id']: raise Stop('Primero asígnale un plan.',409)
  c.execute("UPDATE subscriptions SET expires=?,noticed='' WHERE bar_id=?",(max(now,s['expires'])+days*DAY,bar_id)); multibar.audit(c,bar_id,'Extendió la suscripción','%d días'%days); lift(c,bar_id)
 return {'ok':True}
def lift(c,bar_id):
 """Reactiva solo lo que se suspendió por falta de pago; una suspensión manual se respeta."""
 if c.execute('UPDATE subscriptions SET suspended=0 WHERE bar_id=? AND suspended=1',(bar_id,)).rowcount:
  # Un pago que llega tarde nunca revive un bar archivado: eso lo decide el súper administrador.
  if c.execute("UPDATE bars SET status='active' WHERE id=? AND status='suspended'",(bar_id,)).rowcount: multibar.audit(c,bar_id,'Reactivó el bar','suscripción al día')
def manual_status(bar_id,active):
 """El superadministrador suspendió o activó a mano: deja de contar como suspensión por pago."""
 with multibar.platform() as c: c.execute('UPDATE subscriptions SET suspended=0,hold_until=? WHERE bar_id=?',(int(time.time())+7*DAY if active else 0,bar_id))
def daily(plan,cycle): return plan[CYCLES[cycle][0]]/plan[CYCLES[cycle][1]]
def grant(c,pay,now):
 """Suma el período pagado. Al cambiar de plan, lo que quedaba se convierte según el valor diario de cada plan."""
 p=c.execute('SELECT * FROM plans WHERE id=?',(pay['plan_id'],)).fetchone(); s=c.execute('SELECT * FROM subscriptions WHERE bar_id=?',(pay['bar_id'],)).fetchone()
 left=max(0,s['expires']-now) if s and not s['exempt'] else 0
 if left and s['plan_id']!=p['id']:
  old=c.execute('SELECT * FROM plans WHERE id=?',(s['plan_id'],)).fetchone(); new=daily(p,pay['cycle'])
  left=0 if s['trial'] or not old or not new else int(left*min(1,daily(old,s['cycle'])/new))
 start=now+left; end=start+p[CYCLES[pay['cycle']][1]]*DAY
 c.execute("INSERT INTO subscriptions(bar_id,plan_id,cycle,starts,expires) VALUES(?,?,?,?,?) ON CONFLICT(bar_id) DO UPDATE SET plan_id=excluded.plan_id,cycle=excluded.cycle,trial=0,exempt=0,starts=CASE WHEN subscriptions.trial=1 OR subscriptions.exempt=1 OR subscriptions.expires<excluded.starts THEN excluded.starts ELSE subscriptions.starts END,expires=excluded.expires,hold_until=0,noticed=''",(pay['bar_id'],p['id'],pay['cycle'],now,end))
 lift(c,pay['bar_id']); return start,end

# ---------- pagos ----------
def new_payment(c,bar_id,plan,cycle,amount,method,state,note=''):
 ref='NC%d-%s'%(bar_id,secrets.token_hex(8))
 c.execute('INSERT INTO payments(reference,bar_id,plan_id,cycle,amount,method,status,note,created) VALUES(?,?,?,?,?,?,?,?,?)',(ref,bar_id,plan['id'],cycle,amount,method,state,note,int(time.time()))); return ref
def quote(c,bar_id,plan_id,cycle,private):
 """Plan y valor que el bar puede pagar. El valor sale siempre del servidor."""
 p=plan_row(c,plan_id); s=c.execute('SELECT plan_id FROM subscriptions WHERE bar_id=?',(bar_id,)).fetchone()
 if (private or not p['active']) and not (s and s['plan_id']==p['id']): raise Stop('Ese plan no está disponible.',409)
 amount=price(p,cycle)
 if not amount: raise Stop('Ese plan no tiene pago '+cycle+'.',409)
 return p,amount
def checkout(bar_id,plan_id,cycle,email,back):
 """Prepara el pago en la página de Wompi. El valor y la firma salen del servidor."""
 if not ready(): raise Stop('Los pagos en línea todavía no están activados. Escríbenos para pagar por otro medio.',503)
 if cycle not in CYCLES: raise Stop('Elige pago mensual o anual.')
 private=settings()['public_prices']!='1'
 with multibar.platform() as c:
  p,amount=quote(c,bar_id,plan_id,cycle,private)
  if c.execute("SELECT 1 FROM payments WHERE bar_id=? AND method LIKE 'Nequi%' AND status='pendiente'",(bar_id,)).fetchone(): raise Stop('Ya tienes un cobro de Nequi esperando tu aprobación. Apruébalo o cancélalo antes de pagar por otro medio.',409)
  ref=new_payment(c,bar_id,p,cycle,amount,'Wompi','creado')
 until=time.strftime('%Y-%m-%dT%H:%M:%S.000Z',time.gmtime(time.time()+DAY)); cents=str(amount*100)
 sign=hashlib.sha256((ref+cents+'COP'+until+INTEGRITY).encode()).hexdigest()
 q={'public-key':PUBLIC,'currency':'COP','amount-in-cents':cents,'reference':ref,'signature:integrity':sign,'expiration-time':until,'redirect-url':back}
 if email: q['customer-data:email']=email
 return {'url':CHECKOUT+'?'+urllib.parse.urlencode(q),'reference':ref}
def manual(bar_id,plan_id,cycle,amount,note):
 """Transferencia o efectivo que el superadministrador ya verificó."""
 if cycle not in CYCLES: raise Stop('Elige mensual o anual.')
 whole(amount,'Valor recibido',1,500000000); note=multibar.clean(note,120)
 if len(note)<3: raise Stop('Escribe cómo pagó (por ejemplo: transferencia Bancolombia 4821).')
 now=int(time.time())
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); ref=new_payment(c,bar_id,plan_row(c,plan_id),cycle,amount,'Manual','creado',note)
  pay=c.execute('SELECT * FROM payments WHERE reference=?',(ref,)).fetchone(); a,b=grant(c,pay,now)
  c.execute("UPDATE payments SET status='aprobado',paid_at=?,period_from=?,period_to=? WHERE id=?",(now,a,b,pay['id'])); multibar.audit(c,bar_id,'Registró pago manual','$%d · %s'%(amount,note))
 return {'ok':True}
MAP={'APPROVED':'aprobado','DECLINED':'rechazado','ERROR':'rechazado','VOIDED':'anulado','PENDING':'pendiente','EXPIRED':'abandonado'}
def settle(tx):
 """Aplica una transacción ya confirmada con Nequi o Wompi. Repetirla no suma dos veces."""
 ref=str(tx.get('reference',''))[:80]; new=MAP.get(tx.get('status')); pid=str(tx.get('id',''))[:80]; now=int(time.time()); mail=None
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); pay=c.execute('SELECT * FROM payments WHERE reference=?',(ref,)).fetchone()
  if not pay or not new or not pid: return 'desconocido'
  old=pay['status']
  if new=='aprobado' and old in ('aprobado','anulado'): return 'repetido'
  if old in ('aprobado','anulado') and new!='anulado' or old=='anulado': return 'ignorado'
  if tx.get('currency')!='COP' or tx.get('amount_in_cents')!=pay['amount']*100:
   if old!='aprobado': c.execute("UPDATE payments SET status='revisar',provider_id=?,note='El valor no coincide' WHERE id=?",(pid,pay['id']))
   multibar.security(c,'pago no coincide',ref); return 'revisar'
  if new=='aprobado':
   a,b=grant(c,pay,now); c.execute("UPDATE payments SET status='aprobado',provider_id=?,paid_at=?,period_from=?,period_to=? WHERE id=?",(pid,now,a,b,pay['id']))
   multibar.audit(c,pay['bar_id'],'Pago aprobado','%s · $%d · %s'%(pay['method'],pay['amount'],ref)); mail=(pay['bar_id'],'Recibimos tu pago','Confirmamos tu pago de $%s. Tu suscripción está activa hasta el %s. Referencia: %s. En tu portal puedes ver e imprimir el comprobante.'%(money(pay['amount']),date(b),ref))
  elif new=='anulado':
   c.execute("UPDATE payments SET status='anulado',provider_id=? WHERE id=?",(pid,pay['id']))
   if old=='aprobado':
    c.execute('UPDATE subscriptions SET expires=MAX(0,expires-?) WHERE bar_id=? AND exempt=0',(pay['period_to']-pay['period_from'],pay['bar_id'])); multibar.audit(c,pay['bar_id'],'Pago anulado','$%d · %s'%(pay['amount'],ref))
  else:
   c.execute('UPDATE payments SET status=?,provider_id=? WHERE id=?',(new,pid,pay['id']))
   if new!=old: multibar.audit(c,pay['bar_id'],'Pago '+PAY_STATES[new].lower(),'%s · $%d · %s'%(pay['method'],pay['amount'],ref))
 if mail and notify: notify(*mail)
 return new
def ask(path):
 req=urllib.request.Request(API+path,headers={'Accept':'application/json','Authorization':'Bearer '+(PRIVATE or PUBLIC),'User-Agent':'NebulaClub/1.0'})
 with urllib.request.urlopen(req,timeout=12) as r: return json.load(r).get('data')
def confirm(provider_id):
 """Consulta la transacción directamente en Wompi: esa respuesta es la única verdad."""
 if not re.fullmatch(r'[A-Za-z0-9_-]{5,80}',str(provider_id)): raise Stop('Pago no válido.')
 tx=ask('/transactions/'+provider_id)
 if not isinstance(tx,dict) or tx.get('id')!=provider_id: raise ValueError('respuesta inesperada')
 return tx
def valid_event(d):
 try:
  text=''
  for path in d['signature']['properties']:
   v=d['data']
   for k in str(path).split('.'): v=v[k]
   text+=str(v)
  return hmac.compare_digest(hashlib.sha256((text+str(d['timestamp'])+EVENTS).encode()).hexdigest(),str(d['signature']['checksum']).lower())
 except (KeyError,TypeError,ValueError): return False
def event(d,ip=''):
 """Notificación de Wompi. Devuelve (código, resultado); un código distinto de 200 hace que Wompi la repita."""
 if not ready(): return 503,'sin configurar'
 if not valid_event(d) or d.get('environment')!=('test' if SANDBOX else 'prod'):
  with multibar.platform() as c: multibar.security(c,'notificación de pago rechazada','firma no válida',ip)
  return 403,'firma no válida'
 if d.get('event')!='transaction.updated': return 200,'ignorado'
 tx=d['data'].get('transaction') or {}; checksum=str(d['signature']['checksum']).lower()
 with multibar.platform() as c:
  if c.execute('SELECT 1 FROM payment_events WHERE checksum=?',(checksum,)).fetchone(): return 200,'repetido'
 # La firma no siempre cubre la referencia: antes de aplicar se consulta la transacción en Wompi.
 try: real=confirm(str(tx.get('id','')))
 except Stop: return 400,'no válido'
 except Exception as e: print('Wompi no respondió al confirmar un evento:',type(e).__name__,getattr(e,'code',''),flush=True); return 503,'reintentar'
 result=settle(real)
 with multibar.platform() as c: c.execute('INSERT OR IGNORE INTO payment_events VALUES(?,?,?,?,?,?)',(checksum,str(real.get('reference',''))[:80],str(real.get('id',''))[:80],str(real.get('status',''))[:20],result,int(time.time())))
 return 200,result
def returned(bar_id,provider_id):
 """El propietario volvió de Wompi: el identificador solo sirve para preguntarle a Wompi, y debe ser de su bar."""
 if not ready(): raise Stop('Los pagos en línea no están activados.',503)
 try: tx=confirm(provider_id)
 except Stop: raise
 except Exception: raise Stop('Todavía no podemos confirmar el pago con Wompi. Se actualizará solo en unos minutos; no pagues de nuevo.',502)
 with multibar.platform() as c: mine=c.execute('SELECT 1 FROM payments WHERE reference=? AND bar_id=?',(str(tx.get('reference','')),bar_id)).fetchone()
 if not mine: raise Stop('Ese pago no es de tu establecimiento.',404)
 settle(tx); ref=tx['reference']
 with multibar.platform() as c: s=c.execute('SELECT status FROM payments WHERE reference=?',(ref,)).fetchone()['status']
 return {'status':s,'status_name':PAY_STATES[s]}
def reconcile(bar_id=0):
 """Vuelve a preguntar por los pagos abiertos. Devuelve los bares con algún pago cuyo estado real no se pudo saber."""
 now=int(time.time()); unknown=set()
 with multibar.platform() as c:
  c.execute("UPDATE payments SET status='abandonado' WHERE status='creado' AND provider_id='' AND method='Wompi' AND created<?",(now-3*DAY,))
  waiting=[] if not ready() else [dict(r) for r in c.execute("SELECT * FROM payments WHERE status IN ('creado','pendiente') AND method='Wompi' AND created>?"+(' AND bar_id=%d'%bar_id if bar_id else ''),(now-10*DAY,))]
 for p in waiting:
  try:
   if p['provider_id']: settle(confirm(p['provider_id']))
   elif PRIVATE:
    for tx in ask('/transactions?'+urllib.parse.urlencode({'reference':p['reference']})) or []:
     if tx.get('reference')==p['reference']: settle(tx)
   elif p['created']>now-DAY: unknown.add(p['bar_id'])
  except Exception as e: unknown.add(p['bar_id']); print('Wompi no respondió al revisar un pago:',type(e).__name__,getattr(e,'code',''),flush=True)
 nequi_poll(bar_id,force=True)
 with multibar.platform() as c: unknown|={r['bar_id'] for r in c.execute("SELECT bar_id FROM payments WHERE status='pendiente' OR (status='creado' AND method LIKE 'Nequi%')")}
 return unknown
def money(n): return f'{n:,}'.replace(',','.')
def date(t): return time.strftime('%d/%m/%Y',time.gmtime(t-18000))
def tick():
 """Revisión periódica: confirma pagos, avisa vencimientos y, solo si está activado, suspende lo vencido."""
 unknown=reconcile(); conf=settings(); now=int(time.time()); grace=int(conf['grace_days'])
 with multibar.platform() as c: subs=[dict(r) for r in c.execute("SELECT s.*,b.status AS bar_status FROM subscriptions s JOIN bars b ON b.id=s.bar_id WHERE s.exempt=0 AND s.plan_id IS NOT NULL AND s.suspended=0 AND b.status='active'")]
 for s in subs:
  state=status(s,now,grace); left=s['expires']-now
  key='%d:%s'%(s['expires'],'fin' if left<=0 else '1' if left<=DAY else '5' if left<=5*DAY else '')
  if s['trial'] and own_trial(s['bar_id']): continue   # las pruebas de 24 horas tienen sus propios avisos y su cierre
  if not key.endswith(':') and key!=s['noticed'] and s['expires']!=s['starts']:
   with multibar.platform() as c: c.execute('UPDATE subscriptions SET noticed=? WHERE bar_id=?',(key,s['bar_id']))
   if notify: notify(s['bar_id'],'Tu mensualidad venció' if left<=0 else 'Tu mensualidad vence en 1 día' if left<=DAY else 'Tu mensualidad vence en 5 días' if left>4*DAY else 'Tu mensualidad vence pronto','Tu suscripción %s el %s. Entra a tu portal y toca PAGAR MI MENSUALIDAD para renovarla.'%('venció' if left<=0 else 'vence',date(s['expires'])))
  if state=='vencida' and conf['auto_suspend']=='1' and s['bar_id'] not in unknown:
   with multibar.platform() as c:
    c.execute('BEGIN IMMEDIATE')
    if status(c.execute('SELECT * FROM subscriptions WHERE bar_id=?',(s['bar_id'],)).fetchone(),now,grace)=='vencida':
     c.execute('UPDATE subscriptions SET suspended=1 WHERE bar_id=?',(s['bar_id'],)); c.execute("UPDATE bars SET status='suspended' WHERE id=?",(s['bar_id'],)); multibar.audit(c,s['bar_id'],'Suspendió por falta de pago','venció el '+date(s['expires']))
# ---------- Nequi ----------
def nequi_setup():
 """Estado de la configuración para el superadministrador. Nunca incluye claves."""
 return {'ready':nequi.ready(),'sandbox':nequi.SANDBOX,'missing':nequi.missing(),'hook':nequi.hook_ready(),'test_bars':sorted(nequi.TEST_BARS)}
def bill(bar_id):
 """Lo que el bar debe pagar hoy: su plan asignado y su forma de pago."""
 with multibar.platform() as c:
  s=c.execute('SELECT * FROM subscriptions WHERE bar_id=?',(bar_id,)).fetchone(); p=c.execute('SELECT * FROM plans WHERE id=?',(s['plan_id'],)).fetchone() if s and s['plan_id'] else None
  o=c.execute("SELECT y.*,n.phone FROM payments y JOIN nequi_requests n ON n.payment_id=y.id WHERE y.bar_id=? AND y.status IN ('creado','pendiente')",(bar_id,)).fetchone()
 cycle=s['cycle'] if s else 'mensual'
 if p and not price(p,cycle): cycle='mensual'
 return {'ready':nequi.open_for(bar_id),'sandbox':nequi.SANDBOX,'plan':p['name'] if p else None,'cycle':cycle,'amount':price(p,cycle) if p else 0,
  'open':{'reference':o['reference'],'amount':o['amount'],'sent':o['status']=='pendiente','phone':'*** *** '+o['phone'][-4:],'until':o['created']+nequi.EXPIRES} if o else None}
def nequi_start(bar_id,phone,expected):
 """Envía el cobro a la app Nequi del propietario. El bar, el plan y el valor salen del servidor."""
 if not nequi.open_for(bar_id): raise Stop('El pago con Nequi todavía no está habilitado. Escríbenos para pagar por otro medio.',503)
 phone=re.sub(r'\D','',str(phone or '')); phone=phone[2:] if len(phone)==12 and phone.startswith('57') else phone
 if not re.fullmatch(r'3\d{9}',phone): raise Stop('Escribe el celular de tu cuenta Nequi, por ejemplo 300 123 4567.')
 nequi_poll(bar_id,force=True); b=bill(bar_id)
 if b['open']: raise Stop('Ya hay un cobro de Nequi en proceso. Apruébalo en tu app o cancélalo; no se envía otro para no cobrarte dos veces.',409)
 with multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE'); s=c.execute('SELECT * FROM subscriptions WHERE bar_id=?',(bar_id,)).fetchone()
  if not s or s['exempt'] or not s['plan_id']: raise Stop('Tu bar no tiene una mensualidad por pagar.',409)
  if c.execute("SELECT 1 FROM payments WHERE bar_id=? AND status='pendiente'",(bar_id,)).fetchone(): raise Stop('Ya tienes un pago en proceso. Espera su confirmación; no pagues de nuevo.',409)
  p,amount=quote(c,bar_id,s['plan_id'],b['cycle'],True)
  if expected!=amount: raise Stop('El valor de tu plan cambió. Revisa el nuevo valor y vuelve a intentar.',409)
  try: ref=new_payment(c,bar_id,p,b['cycle'],amount,nequi.METHOD,'creado')
  except sqlite3.IntegrityError: raise Stop('Ya hay un cobro de Nequi en proceso.',409)
  pid=c.execute('SELECT id FROM payments WHERE reference=?',(ref,)).fetchone()['id']; mid=nequi.message_id()
  c.execute('INSERT INTO nequi_requests(payment_id,message_id,phone) VALUES(?,?,?)',(pid,mid,phone)); multibar.audit(c,bar_id,'Envió cobro a Nequi','$%d · %s'%(amount,ref)); bar=c.execute('SELECT name FROM bars WHERE id=?',(bar_id,)).fetchone()['name']
 def failed(note):
  with multibar.platform() as c: c.execute("UPDATE payments SET status='rechazado',note=? WHERE id=? AND status='creado'",(note,pid)); multibar.audit(c,bar_id,'Nequi no recibió el cobro',note+' · '+ref)
 try: tx=nequi.push(phone,amount,mid,ref,'Mensualidad '+multibar.clean(bar,25),p['name'])
 except nequi.Refused as e:
  failed('Nequi: %s'%str(e)[:80])
  if e.code=='20-08A': raise Stop('Ese celular no tiene cuenta Nequi. Revisa el número.',409)
  print('Nequi rechazó un cobro:',e.code,flush=True); raise Stop('Nequi no recibió el cobro. No se te cobró nada; intenta más tarde o paga por otro medio.',502)
 except nequi.Unknown as e:
  print('Nequi no confirmó un envío:',e,flush=True)
  return {'reference':ref,'sent':False,'message':'Nequi no nos confirmó el envío. Si te llega la notificación, no la apruebes todavía. Lo revisamos solos y te avisamos aquí.'}
 with multibar.platform() as c: c.execute("UPDATE payments SET status='pendiente',provider_id=? WHERE id=? AND status='creado'",(tx,pid))
 return {'reference':ref,'sent':True}
def nequi_row(where,*a):
 with multibar.platform() as c: r=c.execute("SELECT y.*,n.message_id,n.phone,n.checked FROM payments y JOIN nequi_requests n ON n.payment_id=y.id WHERE "+where,a).fetchone()
 return dict(r) if r else None
def nequi_check(pay):
 """Le pregunta a Nequi por un cobro y aplica la respuesta: esa consulta es la única verdad."""
 with multibar.platform() as c: c.execute('UPDATE nequi_requests SET checked=? WHERE payment_id=?',(int(time.time()),pay['id']))
 said,value=nequi.status(pay['provider_id'])
 return settle({'id':pay['provider_id'],'reference':pay['reference'],'status':said,'currency':'COP','amount_in_cents':(value if said=='APPROVED' else pay['amount'])*100})
def nequi_close(pay,status_,note):
 with multibar.platform() as c:
  if c.execute("UPDATE payments SET status=?,note=? WHERE id=? AND status IN ('creado','pendiente')",(status_,note,pay['id'])).rowcount: multibar.audit(c,pay['bar_id'],'Cobro de Nequi cerrado',note+' · '+pay['reference'])
def nequi_poll(bar_id=0,force=False):
 """Revisa los cobros abiertos aunque el propietario haya cerrado la página y aunque no llegue ningún aviso."""
 if not nequi.ready(): return
 now=int(time.time())
 with multibar.platform() as c:
  c.execute("UPDATE payments SET status='revisar',note='Quedó abierto al cambiar de ambiente' WHERE method LIKE 'Nequi%' AND method!=? AND status IN ('creado','pendiente') AND created<?",(nequi.METHOD,now-DAY))
  rows=[dict(r) for r in c.execute("SELECT y.*,n.message_id,n.phone,n.checked FROM payments y JOIN nequi_requests n ON n.payment_id=y.id WHERE y.status IN ('creado','pendiente') AND y.method=?"+(' AND y.bar_id=%d'%bar_id if bar_id else ''),(nequi.METHOD,))]
 for p in rows:
  age=now-p['created']; wait=0 if force else 15 if age<600 else 60 if age<7200 else 1800
  if now-p['checked']<wait: continue
  try:
   if p['provider_id']:
    if nequi_check(p)=='pendiente' and age>DAY: nequi_close(p,'revisar','Nequi lo reporta pendiente después de un día')
   elif age>nequi.EXPIRES+120:
    # Envío sin respuesta y ya vencido: se pide el reverso, como exige Nequi, por si alcanzó a cobrarse.
    with multibar.platform() as c: c.execute('UPDATE nequi_requests SET checked=? WHERE payment_id=?',(now,p['id']))
    try: nequi.reverse(p['phone'],p['amount'],p['message_id']); nequi_close(p,'abandonado','Envío sin confirmar. Se pidió el reverso a Nequi')
    except nequi.Refused as e:
     if e.code in ('token','conexion'): raise
     nequi_close(p,'revisar','Envío sin confirmar y reverso no aceptado (%s)'%e.code[:20])
  except (nequi.Unknown,nequi.Refused) as e:
   print('Nequi no respondió al revisar un cobro:',type(e).__name__,e,flush=True)
   if age>2*DAY: nequi_close(p,'revisar','Nequi no dio un estado claro en dos días')
def nequi_state(bar_id,reference):
 """Estado para la pantalla del propietario. Consulta a Nequi como máximo cada 4 segundos."""
 p=nequi_row('y.reference=? AND y.bar_id=?',str(reference)[:80],bar_id)
 if not p: raise Stop('Ese pago no es de tu establecimiento.',404)
 if p['status']=='pendiente' and nequi.ready() and time.time()-p['checked']>=4:
  try: nequi_check(p)
  except (nequi.Unknown,nequi.Refused): pass   # sigue pendiente: no se inventa un resultado
  p=nequi_row('y.id=?',p['id'])
 return {'reference':p['reference'],'status':p['status'],'status_name':pay_name(p)}
def nequi_cancel(bar_id,reference):
 p=nequi_row('y.reference=? AND y.bar_id=?',str(reference)[:80],bar_id)
 if not p: raise Stop('Ese pago no es de tu establecimiento.',404)
 if p['status']!='pendiente': return nequi_state(bar_id,reference)
 done=False
 try: nequi.cancel(p['phone'],p['provider_id']); done=True
 except (nequi.Unknown,nequi.Refused) as e: print('Nequi no canceló un cobro:',type(e).__name__,e,flush=True)
 # Antes de cerrarlo se pregunta el estado: pudo aprobarse justo antes de cancelar.
 try: now=nequi_check(p)
 except (nequi.Unknown,nequi.Refused): now='desconocido'
 if done and now in ('pendiente','rechazado'):
  if now=='pendiente': nequi_close(p,'rechazado',CANCELLED)
  else:
   with multibar.platform() as c: c.execute("UPDATE payments SET note=? WHERE id=? AND status='rechazado'",(CANCELLED,p['id']))
 out=nequi_state(bar_id,reference)
 if out['status']=='pendiente': raise Stop('Nequi todavía no confirma la cancelación. Recházalo desde tu app Nequi o espera unos minutos.',502)
 return out
def nequi_event(raw,given,ip=''):
 """Aviso (webhook) de Nequi. Debe traer nuestra clave, y aun así solo sirve para saber qué cobro consultar:
 nada de lo que diga el mensaje renueva una suscripción."""
 if not nequi.ready() or not nequi.hook_ready(): return 503,'sin configurar'
 if not any(hmac.compare_digest(str(g).encode(),nequi.HOOK.encode()) for g in given):
  multibar.security_event('aviso de Nequi rechazado','clave no válida',ip); return 403,'clave no válida'
 try: d=json.loads(raw)
 except ValueError: return 400,'no válido'
 words=[]
 def walk(v,deep=0):
  if len(words)>200 or deep>12: return
  if isinstance(v,(dict,list)):
   for x in (v.values() if isinstance(v,dict) else v): walk(x,deep+1)
  elif isinstance(v,(str,int)) and 5<=len(str(v))<=80: words.append(str(v))
 walk(d); p=None
 for w in words: p=p or nequi_row('y.reference=? OR (y.provider_id=? AND y.provider_id!=\'\')',w,w)
 if not p: return 200,'desconocido'
 if not p['provider_id']:
  # El envío quedó sin respuesta: se acepta el identificador solo si termina en nuestro propio número de mensaje.
  tx=next((w for w in words if re.fullmatch(r'[A-Za-z0-9_-]{5,80}',w) and w.endswith('-'+p['message_id'])),'')
  if not tx: return 200,'sin identificador'
  with multibar.platform() as c: c.execute("UPDATE payments SET provider_id=?,status=CASE status WHEN 'creado' THEN 'pendiente' ELSE status END WHERE id=? AND provider_id=''",(tx,p['id']))
  p=nequi_row('y.id=?',p['id'])
 if p['status'] in ('aprobado','anulado'): result='repetido'
 else:
  try: result=nequi_check(p)
  except (nequi.Unknown,nequi.Refused) as e: print('Nequi no respondió al confirmar un aviso:',e,flush=True); return 503,'reintentar'
 with multibar.platform() as c: c.execute('INSERT OR IGNORE INTO payment_events VALUES(?,?,?,?,?,?)',(hashlib.sha256(raw).hexdigest(),p['reference'],p['provider_id'],'aviso Nequi',result,int(time.time())))
 return 200,result

# ---------- comprobante ----------
def receipt(reference,bar_id=None):
 """Comprobante digital de un pago aprobado. Con bar_id, solo si es de ese bar."""
 with multibar.platform() as c: p=c.execute("SELECT y.*,b.name AS bar,p.name AS plan FROM payments y JOIN bars b ON b.id=y.bar_id JOIN plans p ON p.id=y.plan_id WHERE y.reference=? AND y.status IN ('aprobado','anulado')",(str(reference)[:80],)).fetchone()
 if not p or (bar_id is not None and p['bar_id']!=bar_id): raise Stop('Comprobante no encontrado.',404)
 conf=settings(); e=lambda v:html.escape(str(v)); mark='PAGO DE PRUEBA, SIN VALOR' if p['method']=='Nequi pruebas' else 'PAGO ANULADO' if p['status']=='anulado' else ''
 rows=[('Comprobante No.','%06d'%p['id']),('Establecimiento',p['bar']),('Concepto','Plan %s, pago %s'%(p['plan'],p['cycle'])),('Período','%s al %s'%(date(p['period_from']),date(p['period_to']))),('Fecha de pago',time.strftime('%d/%m/%Y %H:%M',time.gmtime(p['paid_at']-18000))),('Medio de pago',p['method']),('Referencia',p['reference'])]
 if p['provider_id']: rows.append(('Transacción',p['provider_id']))
 who=' · '.join(e(x) for x in (conf['legal_name'],'NIT '+conf['legal_id'] if conf['legal_id'] else '',conf['email']) if x)
 return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Comprobante %06d · NEBULA CLUB</title><style>@font-face{font-family:Montserrat;src:url(/nebula/montserrat.woff) format("woff");font-weight:100 900}body{margin:0;background:#f4edff;color:#22104f;font:16px/1.5 Montserrat,system-ui,sans-serif}main{max-width:520px;margin:24px auto;background:#fff;border-radius:18px;padding:26px 22px}img{height:40px}h1{font-size:20px;margin:18px 0 0}.v{font-size:36px;font-weight:800;margin:4px 0 14px}dl{margin:0}dl div{display:flex;justify-content:space-between;gap:16px;border-top:1px solid #e2d3fb;padding:9px 0}dt{color:#5d4a86;flex:none}dd{margin:0;text-align:right;overflow-wrap:anywhere;min-width:0;font-weight:600}.m{background:#7f1d1d;color:#fff;padding:8px 12px;border-radius:10px;font-weight:700}small{display:block;color:#5d4a86;margin-top:16px}button{font:inherit;font-weight:700;min-height:48px;width:100%%;border:0;border-radius:14px;background:#5b21d6;color:#fff;margin-top:18px}@media print{body{background:#fff}button{display:none}main{margin:0 auto}}</style></head><body><main><img src="/nebula/logo-oscuro.svg?v=2" alt="NEBULA CLUB"><h1>Comprobante de pago</h1><p class="v">$%s</p>%s<dl>%s</dl><small>%s</small><small>Comprobante interno de pago. No reemplaza la factura electrónica.</small><button onclick="print()">Imprimir o guardar en PDF</button></main></body></html>'%(p['id'],money(p['amount']),'<p class="m">%s</p>'%mark if mark else '',''.join('<div><dt>%s</dt><dd>%s</dd></div>'%(e(k),e(v)) for k,v in rows),who or 'NEBULA CLUB')).encode()
def panel():
 """Datos comerciales del panel central."""
 now=int(time.time()); grace=int(settings()['grace_days'])
 with multibar.platform() as c:
  subs={}
  for r in c.execute('SELECT s.*,p.name AS plan,b.status AS bar_status FROM subscriptions s JOIN bars b ON b.id=s.bar_id LEFT JOIN plans p ON p.id=s.plan_id'):
   st='suspendida' if r['bar_status']!='active' else status(r,now,grace)
   subs[r['bar_id']]={'state':st,'state_name':STATES[st],'plan':r['plan'],'plan_id':r['plan_id'],'cycle':r['cycle'],'exempt':bool(r['exempt']),'by_payment':bool(r['suspended']),'starts':r['starts'],'expires':0 if r['exempt'] else r['expires']}
  pays=[dict(r) for r in c.execute('SELECT y.id,y.reference,y.bar_id,b.name AS bar,p.name AS plan,y.cycle,y.amount,y.method,y.status,y.note,y.created,y.paid_at,y.period_to FROM payments y JOIN bars b ON b.id=y.bar_id LEFT JOIN plans p ON p.id=y.plan_id ORDER BY y.id DESC LIMIT 300')]
  day=(now-18000)//DAY*DAY+18000; month=day-(time.gmtime(now-18000).tm_mday-1)*DAY   # hora de Colombia
  took=lambda since:dict(c.execute("SELECT COUNT(*) AS count,COALESCE(SUM(amount),0) AS total FROM payments WHERE status='aprobado' AND method!='Nequi pruebas' AND paid_at>=?",(since,)).fetchone())
  got={'all':took(0),'today':took(day),'month':took(month),'open':dict(c.execute("SELECT COUNT(*) AS count,COALESCE(SUM(amount),0) AS total FROM payments WHERE status='pendiente' OR (status='creado' AND method LIKE 'Nequi%')").fetchone())}
 for p in pays: p['status_name']=pay_name(p)
 return {'plans':plans(),'subs':subs,'payments':pays,'income_month':got['month']['total'],'collected':got,'nequi':nequi_setup(),'pay_ready':ready(),'pay_sandbox':SANDBOX,'settings':settings(),'states':STATES}
