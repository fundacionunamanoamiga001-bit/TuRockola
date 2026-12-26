/* Botón atrás del celular: vuelve a la pantalla anterior en vez de cerrar la aplicación.
   Cada página dice cuántas pantallas hay abiertas (nivel) y cómo se cierra la de encima (volver).
   Aquí se mantiene el historial del navegador con esa misma cantidad de pasos. */
(function(){
var nivel=null,volver=null,armado=false,ajuste=0,cerrando=false,aviso=null,reloj;
var interna=false;try{interna=!!document.referrer&&new URL(document.referrer).origin===location.origin}catch(e){}
var paso=function(){return (history.state&&history.state.atras)|0};
// En la pantalla principal se pide un segundo toque para salir, salvo que se venga de otra página de la aplicación.
var debe=function(){return nivel()+(armado&&!interna?1:0)};
function ajustar(){
 if(!nivel||ajuste||cerrando)return;
 var hay=paso(),d=debe();
 while(hay<d)history.pushState({atras:++hay},'');
 if(hay>d){ajuste=setTimeout(function(){ajuste=0},1000);history.go(d-hay)}
}
function avisar(){
 if(!aviso){aviso=document.createElement('div');aviso.setAttribute('role','status');aviso.id='avisoAtras';aviso.style.cssText='position:fixed;left:50%;bottom:28px;transform:translateX(-50%);z-index:9999;background:#111;color:#fff;border:1px solid #555;border-radius:24px;padding:12px 20px;font:600 15px sans-serif;max-width:90vw;text-align:center;pointer-events:none';document.body.appendChild(aviso)}
 aviso.textContent='Toca atrás otra vez para salir';aviso.style.display='block';clearTimeout(reloj);reloj=setTimeout(function(){aviso.style.display='none'},2500);
}
addEventListener('popstate',function(){
 if(!nivel)return;
 if(ajuste){clearTimeout(ajuste);ajuste=0;ajustar();return}
 if(cerrando||paso()>=debe())return;
 if(!nivel()){armado=false;avisar();return}
 cerrando=true;
 var fin=function(){cerrando=false;ajustar()};
 try{Promise.resolve(volver()).then(fin,fin)}catch(e){fin()}
});
addEventListener('click',function(){if(nivel&&!armado){armado=true;ajustar()}},true);
window.Atras={
 iniciar:function(n,v){nivel=n;volver=v;armado=paso()>0;new MutationObserver(ajustar).observe(document.body,{subtree:true,attributes:true,attributeFilter:['hidden']});ajustar()},
 ajustar:ajustar,
 // Botón "volver" que sale a otra página: regresa a la que la abrió, sin repetirla en el historial.
 salir:function(url){if(interna&&history.length>paso()+1)history.go(-paso()-1);else location.href=url}
};
})();
