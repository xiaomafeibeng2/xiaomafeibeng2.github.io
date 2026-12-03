(function(){
  var root=document.documentElement;
  var saved=null;
  try{saved=localStorage.getItem('theme');}catch(e){}
  var sysDark=window.matchMedia&&window.matchMedia('(prefers-color-scheme: dark)').matches;
  var theme=saved||(sysDark?'dark':'light');
  root.setAttribute('data-theme',theme);
  var btn=document.getElementById('theme');
  function paint(){if(btn){btn.textContent=root.getAttribute('data-theme')==='dark'?'☾':'☀';}}
  paint();
  if(btn){btn.addEventListener('click',function(){
    var t=root.getAttribute('data-theme')==='dark'?'light':'dark';
    root.setAttribute('data-theme',t);
    try{localStorage.setItem('theme',t);}catch(e){}
    paint();
  });}
  var bar=document.getElementById('bar');
  if(bar){
    window.addEventListener('scroll',function(){
      var h=document.documentElement.scrollHeight-window.innerHeight;
      bar.style.width=(h>0?(window.scrollY/h*100):0)+'%';
    },{passive:true});
  }
})();
