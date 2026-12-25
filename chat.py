"""SOLOS Y SOLAS: chat privado y voluntario. Todo permiso y bloqueo se valida en el servidor."""
import secrets, time, hashlib
import clientes

SUSPENDED='Tu acceso a SOLOS Y SOLAS ha sido suspendido por el administrador'
ONLINE=20        # segundos sin consultar para darlo por desconectado
KEEP=86400       # los mensajes duran 24 horas
ADMIN='Administrador'

def setup(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS chat_members(id INTEGER PRIMARY KEY AUTOINCREMENT,phone TEXT UNIQUE NOT NULL,alias TEXT NOT NULL,inside INTEGER NOT NULL DEFAULT 0,joined INTEGER NOT NULL DEFAULT 0,seen INTEGER NOT NULL DEFAULT 0,banned INTEGER NOT NULL DEFAULT 0,until INTEGER NOT NULL DEFAULT 0,banned_at INTEGER,banned_by TEXT);
 CREATE TABLE IF NOT EXISTS chat_messages(id INTEGER PRIMARY KEY AUTOINCREMENT,member INTEGER NOT NULL,text TEXT NOT NULL,created INTEGER NOT NULL,deleted INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS chat_marks(mark TEXT NOT NULL,member INTEGER NOT NULL,PRIMARY KEY(mark,member));
 CREATE TABLE IF NOT EXISTS chat_blocks(member INTEGER NOT NULL,other INTEGER NOT NULL,PRIMARY KEY(member,other));
 CREATE TABLE IF NOT EXISTS chat_reports(id INTEGER PRIMARY KEY AUTOINCREMENT,reporter INTEGER NOT NULL,member INTEGER NOT NULL,message TEXT NOT NULL,message_id INTEGER,created INTEGER NOT NULL,done INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS chat_log(id INTEGER PRIMARY KEY AUTOINCREMENT,action TEXT NOT NULL,alias TEXT NOT NULL,mesa TEXT NOT NULL,detail TEXT NOT NULL,actor TEXT NOT NULL,created INTEGER NOT NULL);
 INSERT OR IGNORE INTO settings VALUES('chat_on','0');''')

def rows(c,sql,*a): return [dict(r) for r in c.execute(sql,a)]
def one(c,sql,*a): return c.execute(sql,a).fetchone()
def enabled(c): return one(c,"SELECT value FROM settings WHERE key='chat_on'")[0]=='1'
def words(v,n): return ' '.join(str(v).split())[:n]
def hashed(mark): return hashlib.sha256(mark.encode()).hexdigest()

def customer(h,c):
 dev=h.device(c)
 if not dev or not dev['active'] or dev['status']!='ok': return None
 return one(c,'SELECT phone,mesa,blocked FROM customers WHERE phone=?',dev['phone'])

def suspension(c,user,mark):
 """Texto del aviso si la persona (o este celular) está bloqueada o expulsada; None si puede entrar."""
 now=int(time.time())
 found=rows(c,'SELECT banned,until FROM chat_members WHERE phone=? OR id IN (SELECT member FROM chat_marks WHERE mark=?)',user['phone'],hashed(mark) if mark else '')
 if user['blocked'] or any(m['banned'] for m in found): return SUSPENDED+'.'
 until=max([m['until'] for m in found],default=0)
 if until>now: return SUSPENDED+'. Podrás volver en %d min.'%((until-now+59)//60)
 return None

def state(h,c,user):
 out={'on':enabled(c),'status':'out','notice':'','alias':'','messages':[],'people':[],'hidden':[]}
 me=one(c,'SELECT * FROM chat_members WHERE phone=?',user['phone'])
 if me: out['alias']=me['alias']
 notice=suspension(c,user,h.cookie('chatmark'))
 if not notice and 'solos' in clientes.off(one(c,'SELECT off FROM customers WHERE phone=?',user['phone'])['off']): notice='El administrador deshabilitó SOLOS Y SOLAS para tu cuenta.'
 if notice: return dict(out,status='banned',notice=notice)
 if not out['on']: return dict(out,status='off',notice='El chat SOLOS Y SOLAS está desactivado en este momento.')
 if not me or not me['inside']: return out
 now=int(time.time()); c.execute('UPDATE chat_members SET seen=? WHERE id=?',(now,me['id']))
 hidden='(SELECT other FROM chat_blocks WHERE member=%d UNION SELECT member FROM chat_blocks WHERE other=%d)'%(me['id'],me['id'])
 last=rows(c,'SELECT m.id,m.member,u.alias,m.text,m.created FROM chat_messages m JOIN chat_members u ON u.id=m.member WHERE m.deleted=0 AND u.banned=0 AND m.created>=? AND m.member NOT IN '+hidden+' ORDER BY m.id DESC LIMIT 60',max(me['joined'],now-KEEP))
 for x in last: x['mine']=x['member']==me['id']
 return dict(out,status='in',messages=last[::-1],
  people=rows(c,'SELECT id,alias FROM chat_members WHERE inside=1 AND banned=0 AND until<=? AND seen>? AND id<>? AND id NOT IN '+hidden+' ORDER BY alias COLLATE NOCASE',now,now-ONLINE,me['id']),
  hidden=rows(c,'SELECT u.id,u.alias FROM chat_blocks b JOIN chat_members u ON u.id=b.other WHERE b.member=?',me['id']))

def get(h,c,path):
 if path=='/api/chat/admin':
  if not h.auth(): return 401,{'error':'Inicia sesión como administrador.'}
  return 200,panel(c)
 if path!='/api/chat/state': return 404,{'error':'No encontrado'}
 user=customer(h,c)
 if not user: return 401,{'error':'Ingresa con tu número.'}
 return 200,state(h,c,user)

def post(h,c,path,d):
 """Devuelve (estado, datos) o (estado, datos, cookie)."""
 c.execute('BEGIN IMMEDIATE')
 action=path.rsplit('/',1)[1]
 if path.startswith('/api/chat/admin/'):
  if not h.auth(): return 401,{'error':'Inicia sesión como administrador.'}
  return admin(c,action,d)
 user=customer(h,c)
 if not user: return 401,{'error':'Ingresa con tu número.'}
 me=one(c,'SELECT * FROM chat_members WHERE phone=?',user['phone'])
 if action=='leave':
  if me: c.execute('UPDATE chat_members SET inside=0 WHERE id=?',(me['id'],))
  return 200,{'ok':True}
 mark=h.cookie('chatmark'); notice=suspension(c,user,mark)
 if notice: return 403,{'error':notice}
 if not enabled(c): return 403,{'error':'El chat SOLOS Y SOLAS está desactivado en este momento.'}
 now=int(time.time())
 if action=='join':
  alias=words(d.get('alias',''),20)
  if d.get('adult') is not True: return 400,{'error':'El chat es solo para mayores de 18 años. Confirma tu edad.'}
  if len(alias)<2: return 400,{'error':'Escribe un apodo de 2 a 20 letras.'}
  if alias.casefold() in ('admin',ADMIN.casefold()) or any(r['alias'].casefold()==alias.casefold() and r['phone']!=user['phone'] for r in rows(c,'SELECT alias,phone FROM chat_members')): return 409,{'error':'Ese apodo ya está en uso. Elige otro.'}
  c.execute('DELETE FROM chat_messages WHERE created<?',(now-KEEP,))
  if me: c.execute('UPDATE chat_members SET alias=?,inside=1,joined=?,seen=? WHERE id=?',(alias,now,now,me['id'])); mid=me['id']
  else: mid=c.execute('INSERT INTO chat_members(phone,alias,inside,joined,seen) VALUES(?,?,1,?,?)',(user['phone'],alias,now,now)).lastrowid
  # Marca del celular: un bloqueado no evade entrando con otro número desde el mismo navegador.
  mark=mark or secrets.token_urlsafe(24)
  c.execute('INSERT OR IGNORE INTO chat_marks VALUES(?,?)',(hashed(mark),mid))
  return 200,{'ok':True},'chatmark='+mark+'; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000'
 if not me or not me['inside']: return 403,{'error':'Primero entra al chat.'}
 if action=='send':
  text=words(d.get('text',''),300)
  if not text: return 400,{'error':'Escribe un mensaje.'}
  if one(c,'SELECT COUNT(*) FROM chat_messages WHERE member=? AND created>?',me['id'],now-10)[0]>=5: return 429,{'error':'Vas muy rápido. Espera unos segundos.'}
  c.execute('INSERT INTO chat_messages(member,text,created) VALUES(?,?,?)',(me['id'],text,now))
  return 200,{'ok':True}
 other=one(c,'SELECT id FROM chat_members WHERE id=?',d.get('member') if type(d.get('member')) is int else 0)
 if not other or other['id']==me['id']: return 404,{'error':'Participante no encontrado.'}
 if action=='block':
  if d.get('on') is False: c.execute('DELETE FROM chat_blocks WHERE member=? AND other=?',(me['id'],other['id']))
  else: c.execute('INSERT OR IGNORE INTO chat_blocks VALUES(?,?)',(me['id'],other['id']))
  return 200,{'ok':True}
 if action=='report':
  msg=one(c,'SELECT id,text FROM chat_messages WHERE id=? AND member=?',d.get('message') if type(d.get('message')) is int else 0,other['id'])
  if one(c,'SELECT COUNT(*) FROM chat_reports WHERE reporter=? AND done=0',me['id'])[0]>=10: return 429,{'error':'Ya tienes varios reportes pendientes.'}
  c.execute('INSERT INTO chat_reports(reporter,member,message,message_id,created) VALUES(?,?,?,?,?)',(me['id'],other['id'],msg['text'] if msg else '',msg['id'] if msg else None,now))
  return 200,{'ok':True}
 return 404,{'error':'No encontrado'}

# ---- Administrador ----
def panel(c):
 now=int(time.time())
 members=rows(c,'SELECT m.id,m.alias,u.mesa,m.inside,m.seen,m.banned,m.until,m.banned_at,m.banned_by,u.blocked FROM chat_members m JOIN customers u ON u.phone=m.phone')
 for x in members:
  x['banned']=bool(x['banned'] or x.pop('blocked'))
  x['kicked']=x['until']>now and not x['banned']
  x['online']=bool(x.pop('inside')) and x.pop('seen')>now-ONLINE and not x['banned'] and not x['kicked']
 members.sort(key=lambda x:(not x['online'],x['alias'].casefold()))
 return {'on':enabled(c),'members':members,
  'messages':rows(c,'SELECT m.id,m.member,u.alias,m.text,m.created FROM chat_messages m JOIN chat_members u ON u.id=m.member WHERE m.deleted=0 AND m.created>? ORDER BY m.id DESC LIMIT 80',now-KEEP),
  'reports':rows(c,'SELECT r.id,r.member,r.message,r.message_id,r.created,u.alias,f.alias AS reporter FROM chat_reports r JOIN chat_members u ON u.id=r.member JOIN chat_members f ON f.id=r.reporter WHERE r.done=0 ORDER BY r.id DESC'),
  'log':rows(c,'SELECT action,alias,mesa,detail,actor,created FROM chat_log ORDER BY id DESC LIMIT 100')}

def log(c,action,member=None,detail=''):
 who=one(c,'SELECT m.alias,u.mesa FROM chat_members m JOIN customers u ON u.phone=m.phone WHERE m.id=?',member) if member else None
 c.execute('INSERT INTO chat_log(action,alias,mesa,detail,actor,created) VALUES(?,?,?,?,?,?)',(action,who['alias'] if who else '',who['mesa'] if who else '',detail,ADMIN,int(time.time())))

def admin(c,action,d):
 now=int(time.time()); n=d.get('id') if type(d.get('id')) is int else 0
 if action=='toggle':
  on=d.get('on') is True
  c.execute("UPDATE settings SET value=? WHERE key='chat_on'",('1' if on else '0',))
  if not on: c.execute('UPDATE chat_members SET inside=0')
  log(c,'Activó el chat' if on else 'Desactivó el chat'); return 200,{'ok':True}
 if action=='delete':
  m=one(c,'SELECT member,text FROM chat_messages WHERE id=? AND deleted=0',n)
  if not m: return 404,{'error':'Mensaje no encontrado.'}
  c.execute('UPDATE chat_messages SET deleted=1 WHERE id=?',(n,)); c.execute('UPDATE chat_reports SET done=1 WHERE message_id=?',(n,))
  log(c,'Eliminó un mensaje',m['member'],m['text']); return 200,{'ok':True}
 if action=='resolve':
  c.execute('UPDATE chat_reports SET done=1 WHERE id=?',(n,)); return 200,{'ok':True}
 if not one(c,'SELECT 1 FROM chat_members WHERE id=?',n): return 404,{'error':'Participante no encontrado.'}
 if action=='ban':
  c.execute('UPDATE chat_members SET banned=1,inside=0,until=0,banned_at=?,banned_by=? WHERE id=?',(now,ADMIN,n)); log(c,'Bloqueó',n)
 elif action=='kick':
  minutes=d.get('minutes')
  if type(minutes) is not int or not 1<=minutes<=1440: return 400,{'error':'Indica entre 1 y 1440 minutos.'}
  c.execute('UPDATE chat_members SET inside=0,until=?,banned_at=?,banned_by=? WHERE id=?',(now+minutes*60,now,ADMIN,n)); log(c,'Expulsó',n,'%d min'%minutes)
 elif action=='unban':
  c.execute('UPDATE chat_members SET banned=0,until=0,banned_at=NULL,banned_by=NULL WHERE id=?',(n,))
  # Levanta también a las cuentas del mismo celular que sigan bloqueadas por la marca compartida.
  c.execute('UPDATE chat_members SET banned=0,until=0 WHERE id IN (SELECT member FROM chat_marks WHERE mark IN (SELECT mark FROM chat_marks WHERE member=?))',(n,))
  log(c,'Desbloqueó',n)
 else: return 404,{'error':'No encontrado'}
 c.execute('UPDATE chat_reports SET done=1 WHERE member=?',(n,))
 return 200,{'ok':True}
