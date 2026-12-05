# Motor de videoaulas da Aula Pronta

Transforma um roteiro em JSON numa videoaula MP4 (1920×1080) com narração, legenda e espaço para o intérprete de Libras.
Tudo é feito por código: desenhos gerados, banco de imagens e moldes visuais. **Nenhuma IA é obrigatória.**

Um vídeo de 2 minutos sai em cerca de 2 minutos num computador comum, com as animações.

## Instalar (uma vez)

```bash
cd aula-pronta/video
python3 -m venv .venv && .venv/bin/pip install -r requisitos.txt
.venv/bin/playwright install chromium     # só se ainda não houver um Chromium do Playwright no computador
```

Também precisa do `ffmpeg` (`sudo apt install ffmpeg`).

## Fazer um vídeo

```bash
.venv/bin/python motor.py exemplos/fracoes-4ano.json saida/fracoes
.venv/bin/python motor.py exemplos/reinos-africanos-7ano.json saida/reinos --formato cheio
.venv/bin/python motor.py roteiro.json saida/x --so-previa     # só os quadros, para conferir antes
```

Na pasta de saída ficam:

- `video.mp4`
- `legendas.srt` e `legendas.vtt`
- `info.json`, com os tempos de cada frase, os créditos e a posição da janela de Libras
- `previa.html`, que mostra o vídeo e todos os quadros com o tempo e o crédito de cada um: confira antes de publicar
- `zona-libras.png`, que marca o espaço reservado ao intérprete

O formato do roteiro está explicado no começo de `motor.py`. Os dois exemplos em `exemplos/` mostram todos os tipos de cena.

## Visual

O visual de cada matéria fica em `temas.py`. Para ver todos os temas lado a lado: `.venv/bin/python galeria.py saida/galeria`.

| | Fund 1 (e Educação Infantil) | Fund 2 |
|---|---|---|
| Estilo | lúdico: fundo de cor viva, quadro branco de cantos bem arredondados | editorial, de documentário: fundo escuro com luz na cor da matéria, painéis escuros, cantos retos |
| Cores | vivas, uma por matéria | profundas, uma por matéria, com um destaque forte |
| Letra dos títulos | Nunito (redonda) | Lexend (feita para leitura fácil), rótulos em maiúsculas |
| Detalhes | selo "4º ano · Matéria", textura de quadradinhos | número da cena ("02") no título, barra lateral na cor de destaque, textura de pontos |
| Voz | Francisca, um pouco mais devagar | Antonio, ritmo normal |

Os dois segmentos têm em comum:

- **Fundo:** nunca é chapado. É um degradê com luzes suaves e uma textura quase invisível.
- **Quadro:** fica à esquerda (ou no centro, sem intérprete) e mostra a imagem de cada frase. A imagem troca no momento em que a narração fala dela.
- **Legenda:** sempre em Atkinson Hyperlegible (criada para baixa visão), numa faixa escura de alto contraste.

As letras estão em `fontes/`. Todas usam a licença aberta SIL OFL, que permite usá-las e distribuí-las de graça.

## Pela aba 🎬 do app

Com este ambiente instalado, a aba **🎬 Vídeo curto** do app ganha o botão **Fazer o vídeo**:
o professor escolhe "com espaço para Libras" ou "tela cheia", acompanha o andamento e recebe o MP4, a legenda e a prévia quadro a quadro.

- A fila fica em `videos.py`: um vídeo por vez, no máximo 6 esperando e os 40 mais recentes guardados em `video/saida/app/`.
- A IA escreve, para cada cena, um termo de busca em inglês para o Commons ou um desenho.
- Antes de fazer o vídeo, o professor vê a imagem de cada cena e pode **trocar**: escolher outra entre 8 do banco, procurar outra palavra ou deixar a cena **sem imagem**, só com o cartão de texto.
  A escolha vai ao motor pelo nome exato do arquivo (`"commons": "File:..."`), e mesmo assim passa de novo pelo filtro de licença e de conteúdo.
- Cena sem imagem confiável vira um cartão com o texto da tela, e "Pause e responda" vira o quadro de pergunta.

## Lousa animada (acervo do KlipBolt)

Uma cena pode mostrar uma **lousa** em vez de foto. Os desenhos são traçados no quadro, traço a traço, e depois pintados.
Cada desenho surge na frase da narração que fala dele ("o **sol** aquece…" → o sol aparece nessa hora), e a lousa vai se completando.

- Os desenhos vêm do acervo do KlipBolt, que é só lido, nunca alterado nem copiado para este repositório:
  - `biblioteca_v3`: traços vetoriais;
  - `biblioteca_auto`: ícones de licença MIT, Apache ou ISC, com crédito;
  - `biblioteca_figuras`: figuras recortadas.
  - A pasta fica em `KLIPBOLT_BIBLIOTECA` ou, se essa variável não estiver definida, em `~/projetos/klipbolt/runtime/prototipo-boneco`.
  - Sem essa pasta, a lousa só não aparece; foto, cartão e desenhos de matemática continuam funcionando.
- **Automático:** se a narração de uma cena cita 2 ou mais desenhos do acervo, a cena já começa como lousa.
- **Na aba 🎬:** o professor escolhe por cena entre 📷 Foto, ✏️ Desenho animado ou 🔤 Só texto, tira desenhos e procura outros no acervo (até 6 por cena).
- **No roteiro:** `"visual": "desenho"` e `"lousa": ["v3:sol", "v3:nuvem_chuva"]`. Um desenho escolhido que a fala nunca cita entra aos poucos ao longo da cena.
- Testar a busca: `.venv/bin/python banco_klipbolt.py "O sol aquece a água e forma nuvens de chuva."`
- O acervo ainda não tem nada sobre culturas indígenas ou afro-brasileiras: nesses temas, use fotos e o banco curado.

## Animação

As fotos surgem no quadro branco com um movimento suave, os desenhos são traçados e os tópicos das listas deslizam.
A animação só acontece quando algo novo aparece. Quando só a legenda muda, o quadro fica parado.
`--sem-animacao` faz quadros parados, o que é mais rápido.

## Imagens

Cada frase do roteiro pode trazer uma imagem. Elas vêm de três lugares:

1. **Desenhos por código** (`desenhos.py`): pizza e barra de fração, reta numérica, grupos de bolinhas e palavra em sílabas. Saem sempre certos e nas cores da matéria.
2. **Pasta própria** `dados/imagens/`: é o banco curado da Aula Pronta. Comece por ele nos temas afro-brasileiros e indígenas, porque a busca automática costuma trazer estereótipos.
3. **Wikimedia Commons**: licenças abertas e uso sem chave.
   - Fixe a imagem certa com `"commons": "File:..."`. A busca livre (`"busca"`) erra em termos genéricos.
   - Só entram imagens com licença CC0, CC BY, CC BY-SA ou de domínio público.
   - Uma lista de palavras barra imagens impróprias para crianças.
   - O crédito sai na própria imagem e na tela final.

## Libras

O formato padrão (`libras`) deixa a faixa direita livre: 660 px de largura por 1080 de altura. A NBR 15290 pede pelo menos metade da altura e um quarto da largura da tela, e a faixa passa com folga. Assim o intérprete pode entrar **depois**, no vídeo já pronto:

```bash
python3 libras.py video.mp4 interprete.mp4 final.mp4                   # gravação com fundo verde: o intérprete entra no cenário
python3 libras.py video.mp4 interprete.mp4 final.mp4 --fundo nenhum --moldura   # gravação comum: janela de cantos arredondados
python3 libras.py video.mp4 interprete.mp4 final.mp4 --atraso 0.8      # acerta o início da gravação
```

**Dicas para a gravação do intérprete:**

- Grave em pé, da cintura para cima, com as mãos sempre dentro do quadro.
- Use fundo verde liso e bem iluminado, sem sombras.
- Não use roupa verde. Roupa lisa e escura é a melhor.
- Grave assistindo ao vídeo pronto, para acompanhar o tempo da narração.

Se sobrar verde em volta do intérprete, suba o `--corte` (ex.: 0.24). Se sumir parte da roupa, desça (ex.: 0.12).
Com `--formato cheio` o quadro ocupa a tela toda, para os vídeos que não terão intérprete.

## Narrador, cores e lousa que constrói a ideia

- **Narrador** (escolha na aba 🎬, antes de fazer o vídeo):
  - **Kokoro**: voz neural local, sem internet. Fund 1 usa `pf_dora`, um pouco mais devagar; Fund 2 usa `pm_alex`. Roda no ambiente de voz do KlipBolt (`KOKORO_PYTHON`, `KOKORO_MODELOS`), pelo `voz_kokoro.py`.
  - **Minha voz** (padrão quando existe uma gravação aprovada): o motor de voz próprio (`~/projetos/motor-voz`, fora deste repositório). O Kokoro fala e um conversor de voz (Chatterbox VC) põe o timbre de uma gravação **aprovada** no Laboratório de vozes (http://localhost:8102). Fica cerca de 95% parecida com a voz real e leva uns 3 minutos para cada minuto de vídeo. Variável de ambiente: `MOTOR_VOZ`.
  - **Edge**: as vozes do Microsoft Edge (precisa de internet). É também a reserva se outro narrador falhar.
  - **Minha voz (Qwen)**: a voz clonada do professor, gerada pelo `clona_lote.py` do KlipBolt. Roda no processador e leva cerca de 15 minutos para cada minuto de vídeo.
- **Duração**: 3, 4, 5, 7 ou 10 minutos, como no KlipBolt. A IA escreve cerca de 140 palavras por minuto no Fund 1 e 165 no Fund 2.
- **Gerente de cores** (`cores.py`): pinta cada desenho com as cores de verdade, área por área (sol amarelo, árvore com tronco marrom, morango com folhas verdes…). Um desenho sem paleta fica na cor da matéria.
- **Lousa que constrói a ideia**: a IA escolhe os desenhos de cada cena (`desenhos`) na ordem da fala, para mostrar as partes que formam o todo, analogias (blocos ➜ casa) e etapas. `seta: true` liga uma seta entre um desenho e o seguinte. O professor pode trocar, tirar ou reordenar os desenhos e ligar ou desligar as setas.
