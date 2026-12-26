/* Lector de códigos de barras de NEBULA CLUB. Lee EAN-13, UPC-A, EAN-8, UPC-E y Code 128 en una imagen en grises.
   Se usa cuando el navegador no trae BarcodeDetector (iPhone, por ejemplo). Sin dependencias. */
(function(root){
'use strict';
var L=['3211','2221','2122','1411','1132','1231','1114','1312','1213','3112'].map(function(s){return s.split('').map(Number)});
var G=L.map(function(p){return p.slice().reverse()});
var FIRST={LLLLLL:0,LLGLGG:1,LLGGLG:2,LLGGGL:3,LGLLGG:4,LGGLLG:5,LGGGLL:6,LGLGLG:7,LGLGGL:8,LGGLGL:9};
var UPCE={GGGLLL:0,GGLGLL:1,GGLLGL:2,GGLLLG:3,GLGGLL:4,GLLGGL:5,GLLLGG:6,GLGLGL:7,GLGLLG:8,GLLGLG:9};
var C128=('212222 222122 222221 121223 121322 131222 122213 122312 132212 221213 221312 231212 112232 122132 122231 113222 123122 123221 223211 221132 221231 213212 223112 312131 311222 321122 321221 312212 322112 322211 212123 212321 232121 111323 131123 131321 112313 132113 132311 211313 231113 231311 112133 112331 132131 113123 113321 133121 313121 211331 231131 213113 213311 213131 311123 311321 331121 312113 312311 332111 314111 221411 431111 111224 111422 121124 121421 141122 141221 112214 112412 122114 122411 142112 142211 241211 221114 413111 241112 134111 111242 121142 121241 114212 124112 124211 411212 421112 421211 212141 214121 412121 111143 111341 131141 114113 114311 411113 411311 113141 114131 311141 411131 211412 211214 211232').split(' ').map(function(s){return s.split('').map(Number)});
function check(d){var s=0;for(var i=d.length-2,k=3;i>=0;i--,k=4-k)s+=d.charCodeAt(i)*k-48*k;return (10-s%10)%10===d.charCodeAt(d.length-1)-48}
function expand(e){ // UPC-E de 8 dígitos a UPC-A
 var n=e[0],d=e.slice(1,7),c=e[7],x=d[5];
 return x<='2'?n+d.slice(0,2)+x+'0000'+d.slice(2,5)+c:x==='3'?n+d.slice(0,3)+'00000'+d.slice(3,5)+c:x==='4'?n+d.slice(0,4)+'00000'+d[4]+c:n+d.slice(0,5)+'0000'+x+c}
var cost=0;
function digit(r,i,both){ // cuatro franjas = siete módulos
 var s=r[i]+r[i+1]+r[i+2]+r[i+3],k=7/s,a=r[i]*k,b=r[i+1]*k,c=r[i+2]*k,d=r[i+3]*k,best=9,which=-1;
 for(var t=0;t<(both?2:1);t++){var T=t?G:L;for(var n=0;n<10;n++){var p=T[n],e=(a-p[0])*(a-p[0])+(b-p[1])*(b-p[1])+(c-p[2])*(c-p[2])+(d-p[3])*(d-p[3]);if(e<best){best=e;which=n+t*10}}}
 if(best>1.1)return -1;cost+=best;return which}
function guard(r,i,n,m){for(var k=0;k<n;k++)if(r[i+k]<m*.35||r[i+k]>m*2)return false;return true}
function sum(r,a,b){var s=0;for(;a<b;a++)s+=r[a];return s}
function ean(r,i,n){ // i: primera barra
 var m,k,x,d='',par='',w;
 if(i<1||i+59<n+0){m=sum(r,i,i+59)/95;if(r[i-1]>m*4&&(r[i+59]===undefined||r[i+59]>m*4)&&guard(r,i,3,m)&&guard(r,i+27,5,m)&&guard(r,i+56,3,m)){
   cost=0;for(k=0;k<6;k++){w=sum(r,i+3+k*4,i+7+k*4)/m;if(w<5||w>9)break;x=digit(r,i+3+k*4,true);if(x<0)break;par+=x>9?'G':'L';d+=x%10}
   if(k===6&&FIRST[par]!==undefined){d=FIRST[par]+d;for(k=0;k<6;k++){w=sum(r,i+32+k*4,i+36+k*4)/m;if(w<5||w>9)break;x=digit(r,i+32+k*4,false);if(x<0)break;d+=x}
    if(k===6&&cost/12<.45&&check(d))return {code:d,format:'ean_13',need:3}}}}
 if(i+43<n){m=sum(r,i,i+43)/67;if(r[i-1]>m*5&&r[i+43]>m*5&&guard(r,i,3,m)&&guard(r,i+19,5,m)&&guard(r,i+40,3,m)){
   d='';cost=0;for(k=0;k<8;k++){x=digit(r,i+(k<4?3:8)+k*4,false);if(x<0)break;d+=x}
   if(k===8&&cost/8<.3&&check(d))return {code:d,format:'ean_8',need:4}}}
 if(i+33<n){m=sum(r,i,i+33)/51;if(r[i-1]>m*5&&r[i+33]>m*5&&guard(r,i,3,m)&&guard(r,i+27,6,m)){
   d='';par='';cost=0;for(k=0;k<6;k++){w=sum(r,i+3+k*4,i+7+k*4)/m;if(w<5.5||w>8.5)break;x=digit(r,i+3+k*4,true);if(x<0)break;par+=x>9?'G':'L';d+=x%10}
   if(k===6&&cost/6<.25){var inv=par.replace(/./g,function(c){return c==='G'?'L':'G'}),z=UPCE[par]!==undefined?'0'+d+UPCE[par]:UPCE[inv]!==undefined?'1'+d+UPCE[inv]:'';if(z){var full=expand(z);if(check(full))return {code:full,format:'upc_e',need:5}}}}}
 return null}
function sym(r,i){var s=sum(r,i,i+6),k=11/s,best=9,w=-1;for(var n=0;n<106;n++){var p=C128[n],e=0;for(var j=0;j<6&&e<best;j++){var q=r[i+j]*k-p[j];e+=q*q}if(e<best){best=e;w=n}}if(best>1.4)return -1;cost+=best;return w}
function code128(r,i,n){
 if(i+30>n)return null;var m=sum(r,i,i+6)/11;if(!(r[i-1]>m*5)||r[i]<m*1.3)return null;cost=0;
 var v=sym(r,i);if(v<103||v>105)return null;var set='ABC'[v-103],total=v,out='',vals=[],k=1,shift=false;
 for(i+=6;i+6<n+1;i+=6,k++){var w=sum(r,i,i+6)/11;if(w<m*.75||w>m*1.3)return null;m=w;
  if(i+7<=n){var s=sum(r,i,i+7),t=s/13;if(Math.abs(r[i]/t-2)<.8&&Math.abs(r[i+1]/t-3)<.8&&Math.abs(r[i+2]/t-3)<.8&&Math.abs(r[i+3]/t-1)<.6&&Math.abs(r[i+4]/t-1)<.6&&Math.abs(r[i+5]/t-1)<.6&&Math.abs(r[i+6]/t-2)<.8&&(r[i+7]===undefined||r[i+7]>t*4)){
    if(vals.length<2)return null;var c=vals.pop();total-=c*(k-1);if(total%103!==c||cost/k>.6)return null;break}}
  v=sym(r,i);if(v<0||v>102)return null;vals.push(v);total+=v*k;if(vals.length>50)return null}
 if(i+6>=n+1)return null;
 for(k=0;k<vals.length;k++){v=vals[k];var u=shift?(set==='A'?'B':'A'):set;shift=false;
  if(u==='C'){if(v<100)out+=(v<10?'0':'')+v;else if(v===100)set='B';else if(v===101)set='A'}
  else if(v<96)out+=u==='B'||v<64?String.fromCharCode(v+32):'';
  else if(v===98)shift=true;else if(v===99)set='C';else if(v===100&&u==='A')set='B';else if(v===101&&u==='B')set='A'}
 return out.length>=3?{code:out,format:'code_128',need:2}:null}
// Convierte una línea de grises en anchos de franjas, con bordes a mitad de contraste entre picos vecinos.
function runs(p,n){
 var ex=[],i,lo=0,hi=0,dir=0,W=48,mn=new Float32Array(Math.ceil(n/16)+1),mx=new Float32Array(mn.length);
 for(i=0;i<mn.length;i++){var a=255,b=0;for(var j=Math.max(0,i*16-W);j<Math.min(n,i*16+W);j++){if(p[j]<a)a=p[j];if(p[j]>b)b=p[j]}mn[i]=a;mx[i]=b}
 for(i=1;i<n;i++){var d=Math.max(9,(mx[i>>4]-mn[i>>4])*.17);
  if(p[i]>p[hi])hi=i;if(p[i]<p[lo])lo=i;
  if(dir<=0&&p[i]-p[lo]>d){ex.push(lo);dir=1;hi=i}
  else if(dir>=0&&p[hi]-p[i]>d){ex.push(hi);dir=-1;lo=i}}
 ex.push(dir>0?hi:lo);if(ex.length<24)return null;
 var e=[],black=[];
 for(i=0;i+1<ex.length;i++){var x=ex[i],y=ex[i+1],h=(p[x]+p[y])/2,up=p[y]>p[x];for(j=x;j<y;j++)if(up?p[j]<=h&&p[j+1]>h:p[j]>=h&&p[j+1]<h){e.push(j+(h-p[j])/(p[j+1]-p[j]));black.push(!up);break}}
 var r=[ e[0]||0 ];for(i=0;i+1<e.length;i++)r.push(e[i+1]-e[i]);r.push(n-e[e.length-1]);
 return {r:r,first:black[0]?1:2}} // r[first] es la primera barra negra
function line(p,n,add){var q=runs(p,n);if(!q)return;var r=q.r,k=r.length;
 for(var t=0;t<2;t++){var s=t?r.slice().reverse():r,f=t?((k-1-q.first)%2===0?((k-1)%2===q.first%2?1:2):0):q.first;
  if(t){f=(k-1-q.first)%2;if(f===0)f=2}
  for(var i=f;i<k-24;i+=2){if(!(s[i-1]>s[i]*1.5))continue;var c=ean(s,i,k)||code128(s,i,k);if(c)add(c)}}}
var ANGLES=[0,90,8,-8,17,-17,28,-28,45,-45,62,-62,75,-75];
/* gray: Uint8Array de w×h. Devuelve {code,format,votes} o null. */
function decode(gray,w,h,ms){
 var votes={},best=null,t0=Date.now(),R=Math.sqrt(w*w+h*h)/2,buf=new Float32Array(Math.ceil(2*R)+2);
 function add(c){var k=c.format+c.code,v=votes[k]=votes[k]||{code:c.code,format:c.format,need:c.need,votes:0};v.votes++;if(!best||v.votes>best.votes)best=v}
 for(var pass=0;pass<2;pass++)for(var a=0;a<ANGLES.length;a++){
  var th=ANGLES[a]*Math.PI/180,dx=Math.cos(th),dy=Math.sin(th),span=(Math.abs(dy)*w+Math.abs(dx)*h)*.44,step=span/9;
  for(var o=-9+pass*.5;o<=9;o++){
   var ox=w/2-dy*o*step,oy=h/2+dx*o*step,n=0;
   for(var s=-R;s<R;s++){var x=ox+dx*s,y=oy+dy*s;if(x<2||y<2||x>=w-3||y>=h-3){if(n)break;continue}
    var v=0;for(var q=-1;q<=1;q++){var X=x-dy*q,Y=y+dx*q,xi=X|0,yi=Y|0,fx=X-xi,fy=Y-yi,z=yi*w+xi;v+=(gray[z]*(1-fx)+gray[z+1]*fx)*(1-fy)+(gray[z+w]*(1-fx)+gray[z+w+1]*fx)*fy}
    buf[n++]=v/3}
   if(n>60)line(buf,n,add)}
  if(best&&best.votes>=best.need+2)return best;
  if(Date.now()-t0>(ms||60))return best&&best.votes>=best.need?best:null}
 return best&&best.votes>=best.need?best:null}
function toGray(rgba,n){var g=new Uint8Array(n);for(var i=0,j=0;i<n;i++,j+=4)g[i]=(rgba[j]*77+rgba[j+1]*150+rgba[j+2]*29)>>8;return g}
var api={decode:decode,toGray:toGray,check:check,expand:expand};
if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.Lector=api;
})(this);
