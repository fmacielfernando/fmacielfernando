// Barra de acessibilidade: tamanho da letra, alto contraste, tema, leitura em voz alta.
(function(){
  const raiz=document.documentElement;
  const ler=(k,d)=>{try{return localStorage.getItem(k)??d}catch(e){return d}};
  const gravar=(k,v)=>{try{localStorage.setItem(k,v)}catch(e){}};
  let escala=parseFloat(ler('ap-escala','1'));
  const aplicar=()=>{raiz.style.setProperty('--escala',escala);
    const c=ler('ap-contraste','');c?raiz.setAttribute('data-contraste',c):raiz.removeAttribute('data-contraste');
    const t=ler('ap-tema','');t?raiz.setAttribute('data-theme',t):raiz.removeAttribute('data-theme');};
  aplicar();
  window.addEventListener('DOMContentLoaded',()=>{
    const alvo=document.querySelector('.acess');if(!alvo)return;
    alvo.innerHTML=`<button class="btn peq" data-a="menos" aria-label="Diminuir letra">A−</button>
      <button class="btn peq" data-a="mais" aria-label="Aumentar letra">A+</button>
      <button class="btn peq" data-a="contraste" aria-label="Alto contraste">◐ Contraste</button>
      <button class="btn peq" data-a="ouvir" aria-label="Ouvir o conteúdo principal">🔊 Ouvir</button>`;
    alvo.addEventListener('click',e=>{const a=e.target.closest('button')?.dataset.a;if(!a)return;
      if(a==='mais')escala=Math.min(1.6,escala+.1);
      if(a==='menos')escala=Math.max(.8,escala-.1);
      gravar('ap-escala',escala);
      if(a==='contraste')gravar('ap-contraste',ler('ap-contraste','')?'':'alto');
      if(a==='ouvir'){speechSynthesis.cancel();const el=document.querySelector('.painel.ativo, main');
        const u=new SpeechSynthesisUtterance((el?.innerText||'').slice(0,4000));u.lang='pt-BR';u.rate=.95;speechSynthesis.speak(u);}
      aplicar();});
  });
})();
