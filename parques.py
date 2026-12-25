"""Parqués multijugador (2 a 12). Todo se decide en el servidor: dados, movimientos, turnos y ganador.
No toca la música ni los créditos."""
import datetime, json, re, secrets, time
import clientes

SEG,SEATS=7,12
TRACK=SEG*SEATS            # 84 casillas comunes
LANE_AT,GOAL=TRACK-1,TRACK-1+5   # rel 0..82 pista, 83..87 recta final, 88 meta
SAFE={s*SEG+k for s in range(SEATS) for k in (0,4)}
CAPACITIES=(2,4,6,8,10,12)
QUICK=['¡Hola a todos!','¡Buena jugada!','¡Te comí! 😈','Uy, casi…','¡Apúrate! ⏳','¡Salud! 🍻','Revancha 🔁','😂','🔥','👏','😎','🎉','😭','🤞']
RULES={'exit':'pares','exit_count':2,'exact':True,'capture_bonus':20,'goal_bonus':10,'three_pairs':'meta','barriers':False,'turn_seconds':40,'to_win':4}
ONLINE,IDLE=20,1800

class Stop(Exception):
 def __init__(self,message,status=400): super().__init__(message); self.status=status

def setup(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS pq_rooms(id INTEGER PRIMARY KEY AUTOINCREMENT,status TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,created INTEGER NOT NULL,updated INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS pq_seen(room INTEGER NOT NULL,phone TEXT NOT NULL,seen INTEGER NOT NULL,PRIMARY KEY(room,phone));
 CREATE TABLE IF NOT EXISTS pq_chat(id INTEGER PRIMARY KEY AUTOINCREMENT,room INTEGER NOT NULL,phone TEXT NOT NULL,name TEXT NOT NULL,text TEXT NOT NULL,created INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS pq_results(id INTEGER PRIMARY KEY AUTOINCREMENT,room INTEGER NOT NULL,phone TEXT NOT NULL,name TEXT NOT NULL,won INTEGER NOT NULL,created INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS pq_invites(room INTEGER NOT NULL,phone TEXT NOT NULL,sender TEXT NOT NULL,created INTEGER NOT NULL,PRIMARY KEY(room,phone));''')
 c.execute("INSERT OR IGNORE INTO settings VALUES('pq_on','1')")

def setting(c,k):
 r=c.execute('SELECT value FROM settings WHERE key=?',(k,)).fetchone(); return r[0] if r else ''
def put(c,k,v): c.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(k,v))
def enabled(c): return setting(c,'pq_on')=='1'
def rules(c):
 try: saved=json.loads(setting(c,'pq_rules') or '{}')
 except ValueError: saved={}
 return {**RULES,**saved}
def rows(c,sql,*a): return [dict(r) for r in c.execute(sql,a)]
def short(name):
 w=str(name or 'Jugador').split()
 return (w[0][:14]+(' '+w[1][0]+'.' if len(w)>1 else ''))

# ---------- motor ----------
def die(): return 1+secrets.randbelow(6)
def square(p,rel): return (p['seat']*SEG+rel)%TRACK
def active(s): return [i for i,p in enumerate(s['players']) if not p['left']]
def say(s,text): s['events']=(s['events']+[text])[-10:]

def blocked_at(s,a):
 return any(sum(1 for r in p['pieces'] if 0<=r<LANE_AT and square(p,r)==a)>=2 for p in s['players'])

def target(s,p,rel,steps):
 if rel<0 or rel>=GOAL: return None
 to=rel+steps
 if to>GOAL:
  if s['rules']['exact']: return None
  to=GOAL
 if s['rules']['barriers'] and any(blocked_at(s,square(p,r)) for r in range(rel+1,min(to,LANE_AT-1)+1)): return None
 return to

def legal(s):
 """Lista de movimientos permitidos para quien tiene el turno."""
 if s['phase']!='move': return []
 p=s['players'][s['turn']]; out=[]
 def steps(value,kind):
  seen=set()
  for i,rel in enumerate(p['pieces']):
   to=target(s,p,rel,value)
   if to is not None and rel not in seen: seen.add(rel); out.append({'id':'%s%d-%d'%(kind,i,value),'piece':i,'steps':value,'to':to,'bonus':kind=='b'})
 if s['bonus']: steps(s['bonus'][0],'b'); return out
 dice=s['dice']; jailed=p['pieces'].count(-1)
 if jailed:
  if s['rules']['exit']=='pares':
   if len(dice)==2 and dice[0]==dice[1]: return [{'id':'exit','exit':True,'count':min(jailed,s['rules']['exit_count']),'use':list(dice)}]
  else:
   if 5 in dice: return [{'id':'exit','exit':True,'count':1,'use':[5]}]
   if len(dice)==2 and sum(dice)==5: return [{'id':'exit','exit':True,'count':1,'use':list(dice)}]
 for value in sorted(set(dice)): steps(value,'d')
 return out

def send_home(s,mover,a):
 """Captura las fichas rivales que estén en la casilla a."""
 n=0
 for p in s['players']:
  if p is mover: continue
  for i,r in enumerate(p['pieces']):
   if 0<=r<LANE_AT and square(p,r)==a:
    p['pieces'][i]=-1; n+=1; say(s,'💥 %s mandó a la cárcel una ficha de %s'%(mover['name'],p['name']))
 return n

def next_turn(s):
 order=active(s)
 if not order: return
 later=[i for i in order if i>s['turn']]
 s.update(turn=(later or order)[0],phase='roll',dice=[],bonus=[],pairs=0,tries=0,pair=False)

def settle(s):
 """Descarta lo que no se puede jugar y decide si repite o pasa el turno."""
 while s['bonus'] and not legal(s): s['bonus'].pop(0)
 if s['bonus']: return
 if s['dice'] and legal(s): return
 if s['dice']: say(s,'%s no puede mover %s'%(s['players'][s['turn']]['name'],' y '.join(map(str,s['dice']))))
 s['dice']=[]
 if s['pair']: s['phase']='roll'; s['pair']=False
 else: next_turn(s)

def roll(s):
 if s['status']!='playing' or s['phase']!='roll': raise Stop('Ya lanzaste los dados.',409)
 p=s['players'][s['turn']]; d=[die(),die()]; pair=d[0]==d[1]; s['rolls']+=1; s['last']=d; s['lastBy']=s['turn']
 say(s,'🎲 %s sacó %d y %d'%(p['name'],d[0],d[1]))
 home=all(r<0 or r>=GOAL for r in p['pieces'])
 s.update(dice=list(d),pair=pair,phase='move',bonus=[])
 if pair and not home:
  s['pairs']+=1
  if s['pairs']>=3:
   onboard=[i for i,r in enumerate(p['pieces']) if 0<=r<GOAL]
   if onboard and s['rules']['three_pairs']!='nada':
    i=max(onboard,key=lambda i:p['pieces'][i])
    if s['rules']['three_pairs']=='meta': p['pieces'][i]=GOAL; say(s,'✨ Tres pares: una ficha de %s llega a la meta'%p['name'])
    else: p['pieces'][i]=-1; say(s,'🚔 Tres pares: una ficha de %s vuelve a la cárcel'%p['name'])
    if finished(s): return
    return next_turn(s)
 if home and not legal_exit(s):
  s['dice']=[]; s['tries']+=1; s['pair']=False
  if s['tries']<3: s['phase']='roll'
  else: next_turn(s)
  return
 settle(s)

def legal_exit(s): return any(m.get('exit') for m in legal(s))

def finished(s):
 p=s['players'][s['turn']]
 if sum(r>=GOAL for r in p['pieces'])>=s['rules'].get('to_win',4):
  s.update(status='finished',winner=s['turn'],phase='end',dice=[],bonus=[]); say(s,'🏆 ¡%s ganó la partida!'%p['name']); return True
 return False

def move(s,move_id):
 if s['status']!='playing': raise Stop('La partida no está en juego.',409)
 m=next((m for m in legal(s) if m['id']==move_id),None)
 if not m: raise Stop('Ese movimiento no está permitido.',409)
 p=s['players'][s['turn']]; bonus=s['rules']['capture_bonus']
 if m.get('exit'):
  out=[i for i,r in enumerate(p['pieces']) if r<0][:m['count']]
  for i in out: p['pieces'][i]=0
  say(s,'🔓 %s sacó %d ficha(s)'%(p['name'],len(out)))
  n=send_home(s,p,square(p,0))
  if bonus: s['bonus']+=[bonus]*n
  for v in m['use']: s['dice'].remove(v)
 else:
  i=m['piece']; p['pieces'][i]=m['to']
  if m['bonus']: s['bonus'].pop(0)
  else: s['dice'].remove(m['steps'])
  if m['to']<LANE_AT and square(p,m['to']) not in SAFE:
   n=send_home(s,p,square(p,m['to']))
   if bonus: s['bonus']+=[bonus]*n
  if m['to']>=GOAL:
   say(s,'🏁 Una ficha de %s llegó a la meta'%p['name'])
   if s['rules']['goal_bonus']: s['bonus'].append(s['rules']['goal_bonus'])
 if finished(s): return
 settle(s)

def auto(s):
 """Juega solo cuando se acaba el tiempo: así nadie frena la mesa y no pierde su posición."""
 if s['phase']=='roll': return roll(s)
 options=legal(s)
 if not options: return settle(s)
 p=s['players'][s['turn']]
 def value(m):
  if m.get('exit'): return 1000
  eats=m['to']<LANE_AT and square(p,m['to']) not in SAFE and any(o is not p and any(0<=r<LANE_AT and square(o,r)==square(p,m['to']) for r in o['pieces']) for o in s['players'])
  return 500*eats+300*(m['to']>=GOAL)+100*(m['to']>=LANE_AT)+p['pieces'][m['piece']]
 move(s,max(options,key=value)['id'])

def start(s):
 n=len(s['players'])
 for i,p in enumerate(s['players']): p.update(seat=i*SEATS//n,pieces=[-1]*4,left=False,away=0,ready=True)
 s.update(status='playing',turn=0,phase='roll',dice=[],bonus=[],pairs=0,tries=0,pair=False,winner=None,rolls=0,last=[],lastBy=None,recorded=False,events=['¡Comenzó la partida! Turno de %s'%s['players'][0]['name']])

# ---------- salas ----------
def load(c,rid):
 r=c.execute("SELECT * FROM pq_rooms WHERE id=?",(rid,)).fetchone()
 if not r or r['status']=='closed': raise Stop('Esa mesa ya no existe.',404)
 return r['id'],json.loads(r['state'])

def save(c,rid,s,clock=True):
 now=int(time.time())
 if s['status']=='playing' and clock:
  away=s['players'][s['turn']]['away']
  s['deadline']=now+(6 if away else s['rules']['turn_seconds'])
 if s['status']=='finished' and not s.get('recorded'):
  s['recorded']=True; s['ended']=now
  if s['rolls']>=10:
   for i,p in enumerate(s['players']): c.execute('INSERT INTO pq_results(room,phone,name,won,created) VALUES(?,?,?,?,?)',(rid,p['phone'],p['name'],int(i==s['winner']),now))
 c.execute('UPDATE pq_rooms SET status=?,state=?,version=version+1,updated=? WHERE id=?',(s['status'],json.dumps(s,ensure_ascii=False),now,rid))

def close(c,rid): c.execute("UPDATE pq_rooms SET status='closed',version=version+1,updated=? WHERE id=?",(int(time.time()),rid)); c.execute('DELETE FROM pq_invites WHERE room=?',(rid,))

def new_room(c,name,capacity,private,host,player=None):
 if capacity not in CAPACITIES: raise Stop('Elige 2, 4, 6, 8, 10 o 12 jugadores.')
 name=' '.join(str(name).split())[:30]
 s={'name':name or ('Mesa de %s'%player['name'] if player else 'Mesa del bar'),'capacity':capacity,'private':bool(private),'code':'%05d'%secrets.randbelow(100000) if private else '',
  'host':host,'status':'waiting','players':[player] if player else [],'banned':[],'events':[]}
 now=int(time.time())
 return c.execute("INSERT INTO pq_rooms(status,state,created,updated) VALUES('waiting',?,?,?)",(json.dumps(s,ensure_ascii=False),now,now)).lastrowid

def open_rooms(c): return [(r['id'],json.loads(r['state'])) for r in c.execute("SELECT * FROM pq_rooms WHERE status!='closed' ORDER BY id DESC")]
def index_of(s,phone): return next((i for i,p in enumerate(s['players']) if p['phone']==phone and not p['left']),None)
def my_room(c,phone): return next((rid for rid,s in open_rooms(c) if s['status']!='finished' and index_of(s,phone) is not None),None)
def person(phone,name): return {'phone':phone,'name':short(name),'ready':False,'left':False,'away':0,'seat':0,'pieces':[-1]*4}

def remove(c,rid,s,i,why):
 p=s['players'][i]; say(s,'🚪 %s %s'%(p['name'],why))
 if s['status']=='playing':
  turn=s['turn']==i
  p.update(left=True,pieces=[-1]*4)
  rest=active(s)
  if len(rest)<2:
   s.update(status='finished',winner=rest[0] if rest else None,phase='end',dice=[],bonus=[])
   if rest: say(s,'🏆 %s gana: no quedan rivales'%s['players'][rest[0]]['name'])
   if not rest: s['recorded']=True
  elif turn: next_turn(s)
  if s['host']==p['phone'] and rest: s['host']=s['players'][rest[0]]['phone']
  save(c,rid,s,clock=turn)
 elif s['status']=='waiting':
  s['players'].pop(i)
  if s['host']==p['phone']: s['host']=s['players'][0]['phone'] if s['players'] else ''
  if not s['players'] and not s.get('by_admin'): close(c,rid)
  else: save(c,rid,s)
 else:
  p['left']=True; save(c,rid,s)

def tick(c,rid,s):
 """Expulsa a quien quedó bloqueado, juega el turno vencido y cierra mesas abandonadas."""
 for i,p in reversed(list(enumerate(s['players']))):
  u=c.execute('SELECT blocked,off FROM customers WHERE phone=?',(p['phone'],)).fetchone()
  if not p['left'] and s['status']!='finished' and (not u or u['blocked'] or 'games' in clientes.off(u['off'])): remove(c,rid,s,i,'fue retirado')
 if s['status']=='playing' and time.time()>s['deadline']:
  p=s['players'][s['turn']]; p['away']+=1; auto(s); save(c,rid,s)

def clean(c):
 now=time.time()
 for r in c.execute("SELECT id,status,updated FROM pq_rooms WHERE status!='closed'").fetchall():
  seen=c.execute('SELECT MAX(seen) FROM pq_seen WHERE room=?',(r['id'],)).fetchone()[0] or 0
  if now-max(r['updated'] if r['status']!='playing' else 0,seen)>(600 if r['status']=='finished' else IDLE): close(c,r['id'])

def view(c,rid,s,phone=None,admin=False):
 now=time.time(); me=index_of(s,phone) if phone else None
 seen={r['phone']:r['seen'] for r in c.execute('SELECT phone,seen FROM pq_seen WHERE room=?',(rid,))}
 players=[{'name':p['name'],'seat':p['seat'] if s['status']!='waiting' else i*SEATS//max(len(s['players']),1),'ready':p['ready'],'left':p['left'],'away':p['away']>0,
  'host':p['phone']==s['host'],'online':seen.get(p['phone'],0)>now-ONLINE,'pieces':p['pieces']} for i,p in enumerate(s['players'])]
 v={'id':rid,'name':s['name'],'capacity':s['capacity'],'private':s['private'],'code':s['code'] if me is not None or admin else '','status':s['status'],'players':players,'you':me,'host':bool(phone and s['host']==phone),'events':s['events']}
 if s['status']!='waiting':
  v.update(step=step(s),turn=s['turn'],phase=s['phase'],dice=s['dice'],last=s['last'],lastBy=s['lastBy'],winner=s['winner'],bonus=s['bonus'][:1],rules=s['rules'],
   left=max(0,int(s.get('deadline',now)-now)),moves=legal(s) if s['status']=='playing' and me==s['turn'] else [])
 v['chat']=[{'name':m['name'],'text':m['text'],'mine':m['phone']==phone,'id':m['id']} for m in reversed(c.execute('SELECT * FROM pq_chat WHERE room=? ORDER BY id DESC LIMIT 25',(rid,)).fetchall())]
 return v

def summary(rid,s,phone):
 n=len([p for p in s['players'] if not p['left']])
 return {'id':rid,'name':s['name'],'capacity':s['capacity'],'players':n,'free':s['capacity']-n if s['status']=='waiting' else 0,'status':s['status'],'private':s['private'],'mine':index_of(s,phone) is not None,'names':[p['name'] for p in s['players'] if not p['left']]}

def periods():
 local=datetime.datetime.utcnow()-datetime.timedelta(hours=5)
 day=local.replace(hour=0,minute=0,second=0,microsecond=0)
 utc=lambda d:int((d+datetime.timedelta(hours=5)-datetime.datetime(1970,1,1)).total_seconds())
 return {'day':utc(day),'week':utc(day-datetime.timedelta(days=day.weekday())),'month':utc(day.replace(day=1)),'all':0}

def ranking(c):
 def top(since,order): return rows(c,'SELECT MAX(name) AS name,SUM(won) AS wins,COUNT(*) AS played FROM pq_results WHERE created>=? GROUP BY phone HAVING %s>0 ORDER BY %s DESC,%s LIMIT 5'%(order,order,'played' if order=='wins' else 'wins DESC'),since)
 p=periods()
 return {'day':top(p['day'],'wins'),'week':top(p['week'],'wins'),'month':top(p['month'],'wins'),'wins':top(0,'wins'),'played':top(0,'played')}

# ---------- entradas web ----------
def user_of(h,c):
 dev=h.device(c)
 if not dev or not dev['active'] or dev['status']!='ok': raise Stop('Primero entra con tu número en TuRockola.',401)
 u=c.execute('SELECT rowid AS ref,phone,name,blocked,off FROM customers WHERE phone=?',(dev['phone'],)).fetchone()
 if u['blocked']: raise Stop('Tu cuenta está bloqueada.',403)
 if 'games' in clientes.off(u['off']): raise Stop('El administrador deshabilitó los juegos para tu cuenta.',403)
 if not enabled(c): raise Stop('El Parqués está cerrado por ahora.',403)
 clientes.touch(c,u['phone'])
 return u

def heartbeat(c,rid,phone):
 now=int(time.time())
 r=c.execute('SELECT seen FROM pq_seen WHERE room=? AND phone=?',(rid,phone)).fetchone()
 if not r or r['seen']<now-4: c.execute('INSERT OR REPLACE INTO pq_seen VALUES(?,?,?)',(rid,phone,now))

def number(v): return v if type(v) is int and 0<v<10**9 else 0

def get(h,c,path,args):
 try:
  c.execute('BEGIN IMMEDIATE'); clean(c); arg=lambda k:(args.get(k) or [''])[0]
  rid=int(arg('room')) if re.fullmatch(r'\d{1,9}',arg('room')) else 0
  if path=='/api/parques/admin':
   if not h.auth(): return 401,{'error':'Solo el administrador.'}
   for i,s in open_rooms(c): tick(c,i,s)
   if rid: return 200,{'room':view(c,*load(c,rid),admin=True)}
   q=lambda sql,*a:c.execute(sql,a).fetchone()[0]; p=periods()
   return 200,{'on':enabled(c),'rules':rules(c),'rooms':[summary(i,s,None) for i,s in open_rooms(c)],'ranking':ranking(c),
    'stats':{'Partidas hoy':q('SELECT COUNT(*) FROM pq_results WHERE won=1 AND created>=?',p['day']),'Partidas este mes':q('SELECT COUNT(*) FROM pq_results WHERE won=1 AND created>=?',p['month']),'Partidas en total':q('SELECT COUNT(*) FROM pq_results WHERE won=1'),'Jugadores distintos':q('SELECT COUNT(DISTINCT phone) FROM pq_results')}}
  u=user_of(h,c)
  if path=='/api/parques/lobby':
   mine=my_room(c,u['phone']); rooms=open_rooms(c)
   invites=[{'room':r['room'],'from':r['sender']} for r in c.execute("SELECT i.room,i.sender FROM pq_invites i JOIN pq_rooms r ON r.id=i.room WHERE i.phone=? AND r.status='waiting' ORDER BY i.created DESC",(u['phone'],))]
   return 200,{'me':short(u['name']),'mine':mine,'invites':invites,'rooms':[summary(i,s,u['phone']) for i,s in rooms if s['status']!='finished' and (not s['private'] or index_of(s,u['phone']) is not None)],'ranking':ranking(c),'quick':QUICK}
  if path=='/api/parques/room':
   _,s=load(c,rid)
   if index_of(s,u['phone']) is None and not (s['status']=='finished' and any(p['phone']==u['phone'] for p in s['players']) and u['phone'] not in s['banned']): raise Stop('No estás en esa mesa.',403)
   heartbeat(c,rid,u['phone']); tick(c,rid,s)
   return 200,{'room':view(c,*load(c,rid),phone=u['phone'])}
  if path=='/api/parques/online':
   return 200,{'clients':[{'ref':r['ref'],'name':short(r['name'])} for r in c.execute('SELECT u.rowid AS ref,u.name,u.off FROM customers u WHERE u.blocked=0 AND u.seen>? AND u.phone!=? AND EXISTS(SELECT 1 FROM devices d WHERE d.phone=u.phone AND d.active=1) ORDER BY u.name LIMIT 60',(int(time.time())-clientes.ONLINE,u['phone'])) if 'games' not in clientes.off(r['off'])]}
  return 404,{'error':'No encontrado'}
 except Stop as e: return e.status,{'error':str(e)}

def post(h,c,path,d):
 try:
  c.execute('BEGIN IMMEDIATE')
  if path.startswith('/api/parques/admin/'):
   if not h.auth(): return 401,{'error':'Solo el administrador.'}
   return admin_post(c,path.rsplit('/',1)[1],d)
  u=user_of(h,c); phone=u['phone']; action=path.rsplit('/',1)[1]; rid=number(d.get('room'))
  if action=='create':
   if my_room(c,phone): raise Stop('Ya estás en una mesa. Sal de ella primero.',409)
   if len(open_rooms(c))>=40: raise Stop('Hay demasiadas mesas abiertas.',429)
   rid=new_room(c,d.get('name',''),d.get('capacity'),d.get('private'),phone,person(phone,u['name']))
   heartbeat(c,rid,phone); return 200,{'room':rid}
  if action=='join':
   if not rid:
    code=str(d.get('code','')).strip()
    rid=next((i for i,s in open_rooms(c) if s['private'] and s['status']=='waiting' and secrets.compare_digest(s['code'].encode(),code.encode())),0)
    if not rid: raise Stop('No hay una mesa con ese código.',404)
    invited=True
   else: invited=bool(c.execute('SELECT 1 FROM pq_invites WHERE room=? AND phone=?',(rid,phone)).fetchone())
   _,s=load(c,rid)
   if index_of(s,phone) is not None: return 200,{'room':rid}
   if my_room(c,phone): raise Stop('Ya estás en otra mesa. Sal de ella primero.',409)
   if s['private'] and not invited: raise Stop('Esa mesa es privada: pide el código.',403)
   if phone in s['banned']: raise Stop('No puedes volver a entrar a esa mesa.',403)
   if s['status']!='waiting': raise Stop('Esa partida ya comenzó.',409)
   if len(s['players'])>=s['capacity']: raise Stop('La mesa está llena.',409)
   s['players'].append(person(phone,u['name'])); s['host']=s['host'] or phone; say(s,'👋 Entró %s'%short(u['name']))
   c.execute('DELETE FROM pq_invites WHERE room=? AND phone=?',(rid,phone)); save(c,rid,s); heartbeat(c,rid,phone); return 200,{'room':rid}
  _,s=load(c,rid); i=index_of(s,phone)
  if i is None: raise Stop('No estás en esa mesa.',403)
  heartbeat(c,rid,phone)
  if action=='leave': remove(c,rid,s,i,'salió de la mesa')
  elif action=='ready':
   if s['status']!='waiting': raise Stop('La partida ya comenzó.',409)
   s['players'][i]['ready']=bool(d.get('ready')); save(c,rid,s)
  elif action in ('start','again'):
   if s['host']!=phone: raise Stop('Solo quien creó la mesa puede iniciar.',403)
   if action=='again':
    if s['status']!='finished': raise Stop('La partida no ha terminado.',409)
    s['players']=[person(p['phone'],p['name']) for p in s['players'] if not p['left']]; s.update(status='waiting',events=['🔁 Revancha: marquen “Estoy listo”']); save(c,rid,s)
   else:
    if s['status']!='waiting': raise Stop('La partida ya comenzó.',409)
    if len(s['players'])<2: raise Stop('Se necesitan al menos 2 jugadores.')
    if any(not p['ready'] for p in s['players'] if p['phone']!=phone): raise Stop('Todavía hay jugadores sin marcar “Estoy listo”.')
    s['rules']=rules(c); start(s); save(c,rid,s)
  elif action in ('roll','move'):
   if s['status']!='playing': raise Stop('La partida no está en juego.',409)
   if s['turn']!=i: raise Stop('No es tu turno.',403)
   s['players'][i]['away']=0
   # "step" identifica el estado que vio el jugador: un doble toque no repite la jugada.
   if d.get('step')!=step(s): raise Stop('La jugada ya cambió. Intenta otra vez.',409)
   roll(s) if action=='roll' else move(s,str(d.get('move','')))
   save(c,rid,s)
  elif action=='chat':
   quick=d.get('quick')
   if type(quick) is int and 0<=quick<len(QUICK): text=QUICK[quick]
   else: text=' '.join(str(d.get('text','')).split())[:140]
   if not text: raise Stop('Escribe un mensaje.')
   if c.execute('SELECT COUNT(*) FROM pq_chat WHERE phone=? AND created>?',(phone,int(time.time())-10)).fetchone()[0]>=5: raise Stop('Espera unos segundos antes de escribir más.',429)
   c.execute('INSERT INTO pq_chat(room,phone,name,text,created) VALUES(?,?,?,?,?)',(rid,phone,short(u['name']),text,int(time.time())))
  elif action=='invite':
   if s['status']!='waiting': raise Stop('La partida ya comenzó.',409)
   r=c.execute('SELECT phone FROM customers WHERE rowid=? AND blocked=0',(number(d.get('ref')),)).fetchone()
   if not r or r['phone']==phone: raise Stop('Ese cliente no está disponible.',404)
   c.execute('INSERT OR REPLACE INTO pq_invites VALUES(?,?,?,?)',(rid,r['phone'],short(u['name']),int(time.time())))
  else: return 404,{'error':'No encontrado'}
  return 200,{'ok':True}
 except Stop as e: return e.status,{'error':str(e)}

def step(s): return '%d:%s:%d:%d:%d'%(s.get('rolls',0),s.get('phase',''),s.get('turn',0),len(s.get('dice',[])),sum(r for p in s['players'] for r in p['pieces']))

def admin_post(c,action,d):
 rid=number(d.get('room'))
 if action=='toggle': put(c,'pq_on','1' if d.get('on') else '0')
 elif action=='rules':
  new=rules(c)
  for k,ok in (('exit',('pares','cinco')),('exit_count',(1,2,4)),('exact',(True,False)),('capture_bonus',(0,10,20)),('goal_bonus',(0,10)),('three_pairs',('meta','carcel','nada')),('barriers',(True,False)),('turn_seconds',(20,30,40,60,90)),('to_win',(1,2,4))):
   if k in d:
    if d[k] not in ok or type(d[k]) is not type(ok[0]): return 400,{'error':'Valor de regla no válido.'}
    new[k]=d[k]
  put(c,'pq_rules',json.dumps(new))
 elif action=='create':
  rid=new_room(c,d.get('name',''),d.get('capacity'),False,'')
  _,s=load(c,rid); s['by_admin']=True; save(c,rid,s); c.execute('INSERT OR REPLACE INTO pq_seen VALUES(?,?,?)',(rid,'',int(time.time())))
 elif action=='close': load(c,rid); close(c,rid)
 elif action=='restart':
  _,s=load(c,rid)
  s['players']=[p for p in s['players'] if not p['left']]
  if len(s['players'])<2: return 400,{'error':'Se necesitan al menos 2 jugadores para reiniciar.'}
  s['rules']=rules(c); start(s); say(s,'🔄 El administrador reinició la partida'); save(c,rid,s)
 elif action in ('kick','ban'):
  _,s=load(c,rid); i=d.get('player')
  if type(i) is not int or not 0<=i<len(s['players']) or s['players'][i]['left']: return 404,{'error':'Jugador no encontrado.'}
  phone=s['players'][i]['phone']; s['banned'].append(phone)
  remove(c,rid,s,i,'fue retirado por el administrador')
  if action=='ban':
   u=c.execute('SELECT off FROM customers WHERE phone=?',(phone,)).fetchone()
   if u: clientes.set_functions(c,phone,clientes.off(u['off'])+['games'])
 else: return 404,{'error':'No encontrado'}
 return 200,{'ok':True}
