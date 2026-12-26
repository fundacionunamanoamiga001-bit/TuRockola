"""Código QR en SVG, sin dependencias: modo binario, corrección M, versiones 1 a 6 (hasta 106 caracteres)."""
SPEC={1:(16,10,1,()),2:(28,16,1,(6,18)),3:(44,26,1,(6,22)),4:(64,18,2,(6,26)),5:(86,24,2,(6,30)),6:(108,16,4,(6,34))}   # datos, corrección por bloque, bloques, alineación
EXP=[0]*512; LOG=[0]*256; _x=1
for _i in range(255):
 EXP[_i]=_x; LOG[_x]=_i; _x<<=1
 if _x&256: _x^=0x11d
for _i in range(255,512): EXP[_i]=EXP[_i-255]
def mul(a,b): return EXP[LOG[a]+LOG[b]] if a and b else 0
def correction(data,n):
 gen=[1]
 for i in range(n): gen=[(gen[j] if j<len(gen) else 0)^(mul(gen[j-1],EXP[i]) if j else 0) for j in range(len(gen)+1)]
 rest=list(data)+[0]*n
 for i in range(len(data)):
  k=rest[i]
  if k:
   for j,g in enumerate(gen): rest[i+j]^=mul(g,k)
 return rest[-n:]
MASKS=(lambda r,c:(r+c)%2==0,lambda r,c:r%2==0,lambda r,c:c%3==0,lambda r,c:(r+c)%3==0,lambda r,c:(r//2+c//3)%2==0,lambda r,c:r*c%2+r*c%3==0,lambda r,c:(r*c%2+r*c%3)%2==0,lambda r,c:((r+c)%2+r*c%3)%2==0)
def matrix(text):
 raw=text.encode(); version=next((v for v in SPEC if SPEC[v][0]>=len(raw)+2),None)
 if not version: raise ValueError('texto demasiado largo')
 total,ecc,blocks,align=SPEC[version]
 bits='0100'+format(len(raw),'08b')+''.join(format(b,'08b') for b in raw); bits+='0'*min(4,total*8-len(bits)); bits+='0'*(-len(bits)%8)
 data=[int(bits[i:i+8],2) for i in range(0,len(bits),8)]; pad=(236,17); data+=[pad[i%2] for i in range(total-len(data))]
 size=total//blocks; parts=[data[i*size:(i+1)*size] for i in range(blocks)]; fix=[correction(p,ecc) for p in parts]
 stream=[p[i] for i in range(size) for p in parts]+[f[i] for i in range(ecc) for f in fix]; bits=''.join(format(b,'08b') for b in stream)+'0'*(0 if version==1 else 7)
 n=17+4*version; grid=[[None]*n for _ in range(n)]
 def finder(r,c):
  for y in range(-1,8):
   for x in range(-1,8):
    if 0<=r+y<n and 0<=c+x<n: grid[r+y][c+x]=int(0<=y<=6 and 0<=x<=6 and (y in (0,6) or x in (0,6) or 2<=y<=4 and 2<=x<=4))
 finder(0,0); finder(0,n-7); finder(n-7,0)
 for r in align:
  for c in align:
   if grid[r][c] is None:
    for y in range(-2,3):
     for x in range(-2,3): grid[r+y][c+x]=int(max(abs(y),abs(x))!=1)
 for i in range(8,n-8): grid[6][i]=grid[i][6]=int(i%2==0)
 spots=[([(8,i) for i in (0,1,2,3,4,5,7,8)]+[(i,8) for i in (7,5,4,3,2,1,0)]),([(n-1-i,8) for i in range(7)]+[(8,n-8+i) for i in range(8)])]
 for group in spots:
  for r,c in group: grid[r][c]=0
 grid[n-8][8]=1; free=[]; c=n-1; up=True
 while c>0:
  if c==6: c-=1
  for r in (range(n-1,-1,-1) if up else range(n)):
   for x in (c,c-1):
    if grid[r][x] is None: free.append((r,x))
  up=not up; c-=2
 best=None
 for k,mask in enumerate(MASKS):
  g=[row[:] for row in grid]
  for (r,x),b in zip(free,bits): g[r][x]=int(b)^int(mask(r,x))
  code=k; rest=code<<10   # nivel M = 00
  for i in range(14,9,-1):
   if rest>>i&1: rest^=0x537<<(i-10)
  form=format((code<<10|rest)^0x5412,'015b')
  for group in spots:
   for (r,x),b in zip(group,form): g[r][x]=int(b)
  g[n-8][8]=1; s=score(g)
  if best is None or s<best[0]: best=(s,g)
 return best[1]
def score(g):
 n=len(g); s=0
 for lines in (g,list(zip(*g))):
  for line in lines:
   run=1
   for i in range(1,n+1):
    if i<n and line[i]==line[i-1]: run+=1
    else: s+=run-2 if run>=5 else 0; run=1
   text=''.join(map(str,line)); s+=40*(text.count('10111010000')+text.count('00001011101'))
 s+=3*sum(g[r][c]==g[r+1][c]==g[r][c+1]==g[r+1][c+1] for r in range(n-1) for c in range(n-1))
 dark=sum(map(sum,g))*100/n/n; return s+10*int(abs(dark-50)//5)
def svg(text):
 g=matrix(text); n=len(g)+8
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" shape-rendering="crispEdges"><path fill="#fff" d="M0 0h%dv%dH0z"/><path d="%s"/></svg>'%(n,n,n,n,''.join('M%d %dh1v1h-1z'%(c+4,r+4) for r,row in enumerate(g) for c,v in enumerate(row) if v))
