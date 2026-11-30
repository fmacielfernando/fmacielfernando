# Modelo dos robôs

`RobotExpressive.glb`: modelo de [Tomás Laulhé (Quaternius)](https://quaternius.com), licença **CC0 1.0** (domínio público),
com expressões faciais adicionadas por Don McCurdy. É o mesmo modelo usado nos exemplos do three.js.

Animações: Idle, Walking, Running, Sitting, Standing, Dance, Jump, WalkJump, Wave, Yes, No, ThumbsUp, Punch, Death.
Expressões (morph targets): Angry, Surprised, Sad.

`robo-modelo.js` é o mesmo arquivo em base64, para a página funcionar abrindo o `index.html` direto (sem servidor).
Para trocar de modelo, gere de novo:

```
node -e "const b=require('fs').readFileSync('modelos/SEU.glb').toString('base64');require('fs').writeFileSync('modelos/robo-modelo.js','window.ROBO_GLB_B64=\"'+b+'\";')"
```

Se o modelo novo tiver outros nomes de animação, ajuste `animarRobo`, `cerebro` e `aoFechar` no `index.html`.
