# Aula Pronta — "Sem tempo? Sem ideias? A solução está aqui."

Plataforma para professores criarem planos de aula e sequências didáticas pela **BNCC** e pelo **Currículo da Cidade de São Paulo**, com **DUA** (Desenho Universal para a Aprendizagem), acessibilidade, vídeos curtos, jogos educativos e um acervo de fontes e referências.

## O que tem

| Aba | O que faz |
|---|---|
| ⚡ 1 clique | O professor cadastra a turma uma vez (ano, componente, necessidades). Depois é só tocar: aula de amanhã, atividade em 3 níveis, adaptação para inclusão, prova + rubrica, relatório descritivo (o nome não sai do aparelho), recado às famílias, dinâmicas de foco, aula vaga, sondagem e vídeo do tema. |
| 📺 Videoaulas prontas | 8 videoaulas (4 para pequenos, 4 para grandes) com narração, legenda, tela cheia e pausas automáticas para a turma responder. |
| 📋 Criar plano | Segmento, ano, componente, tema e nº de aulas → sequência aula a aula com habilidades BNCC, Matriz de Saberes, ODS, DUA, acessibilidade, avaliação, ilustrações vetoriais sugeridas, fontes e educadores de referência. Imprime/salva em PDF. |
| 📚 Sequências prontas | 6 sequências completas (Ed. Infantil, alfabetização, frações, ciclo da água, migrações em SP, célula). |
| 💡 Crie a sua | Guia em 6 passos, sorteio de estratégias ativas e checklist DUA. |
| 🎬 Vídeo curto | Roteiro por cenas e, com um clique, a **videoaula em MP4** feita pelo motor próprio (`video/`): narração, imagens com licença aberta ou desenhos por código, legenda, visual por matéria (Fund 1 lúdico, Fund 2 editorial) e espaço para o intérprete de Libras. O professor baixa o MP4 e a legenda do vídeo que ele mesmo gerou. |
| 📖 Acervo | Documentos oficiais, acervos por matéria, acessibilidade (ARASAAC, VLibras, DIVERSA) e obras de Paulo Freire, Magda Soares, Zabala, Jo Boaler e outros. |
| 🎮 Jogos | Caça-frações, Sílabas mágicas e Ciclo da água (com voz, teclado e alto contraste). |
| ⭐ Meus planos | Planos salvos no navegador. |

Barra de acessibilidade em todas as páginas: letra maior/menor, alto contraste, ouvir o texto. Fonte Atkinson Hyperlegible (feita para baixa visão).

## Videoaulas offline (48 horas, sem download)

O botão **📥 Deixar offline (2 dias)** guarda a videoaula dentro do app (IndexedDB e Cache do navegador, via service worker em `web/sw.js`), e não como arquivo na pasta de downloads. O app abre e toca sem internet. Depois de 48 horas, a videoaula é apagada automaticamente: a limpeza roda sempre que o app abre, a cada 5 minutos com ele aberto e, quando o navegador permite, em segundo plano. O professor não tem botão para baixar roteiro, legenda ou vídeo.
Limites: no servidor real, precisa de HTTPS (em `localhost` funciona sem). Se o aparelho ficar desligado, o conteúdo vencido não toca mais e é apagado na próxima vez que o app abrir. Nenhum site impede 100% que alguém com conhecimento técnico copie o que está no navegador. Para vídeos MP4 de verdade, o próximo passo de proteção é usar streaming com DRM (Widevine/FairPlay).

## Ligar

Precisa só do Python 3.9 ou mais novo (nada para instalar).

```bash
cd aula-pronta
python3 servidor.py            # abre em http://localhost:8100
```
No Windows: dois cliques em `iniciar.bat`. No Mac: `bash iniciar.command`.

## Teste com professores (opinião e resultados)

A aba **💬 Opinião** tem o formulário do teste (14 perguntas, quase todas de tocar), e cada resultado gerado pergunta "Isso te ajudou? 👍 👎". As respostas ficam em `dados/opinioes.json` (fora do Git), uma por aparelho. Para ver os resultados (gráficos de preço, NPS, ferramentas, comentários e contatos), abra o endereço que o servidor mostra ao ligar: `http://localhost:8100/app?chave=...#resultados`. Para fixar a chave: `ADMIN_CHAVE=uma-chave-sua python3 servidor.py`. O roteiro do teste está no documento "Roteiro de teste — Aula Pronta".

## Ligar a IA Qwen

Sem chave, tudo funciona no **modo modelo** (planos montados a partir de uma estrutura de sequência didática). Com a chave do Qwen (Alibaba Model Studio), a IA escreve planos sob medida:

```bash
export QWEN_API_KEY=sk-...
export QWEN_MODELO=qwen-plus        # ou qwen-flash (mais barato)
python3 servidor.py
```
Ou crie `aula-pronta/ia.json` com `{"chave": "sk-...", "modelo": "qwen-plus"}` (esse arquivo não vai para o Git).

**Chave do Token Plan (Qwen Cloud):** ela usa outro endereço e outros nomes de modelo. Exemplo que funciona:
`{"chave": "sk-sp-...", "modelo": "qwen3.8-flash", "base_url": "https://token-plan.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1"}`.
Os modelos liberados aparecem em `GET <base_url>/models` (`qwen-plus` não existe nesse plano).

**Velocidade:** o "raciocínio" do modelo fica desligado por padrão (`"pensar": false`). Ligado, um plano leva cerca de 2 minutos;
desligado, de 25 a 60 s no `qwen3.8-flash` (testado em 03/12/2026, cerca de 7 mil tokens por plano).

**Ferramentas de 1 clique:** podem usar outro modelo com `"modelo_ferramentas": "qwen3.7-plus"` (ou `QWEN_MODELO_FERRAMENTAS`).
São textos curtos (7 a 25 s cada) e o `plus` acerta melhor rimas, ciências e o tom do bilhete às famílias que o `flash`.
Sem essa chave, as ferramentas usam o mesmo modelo dos planos. Os códigos de habilidade que a IA citar são conferidos
com a lista oficial; se algum não existir, aparece um aviso.

**Travas de qualidade:** a IA só pode usar os códigos de habilidade de `dados/curriculo.json` e os links de `dados/acervo.json`; o servidor descarta qualquer código ou link fora dessas listas. Em temas afro e indígenas, a IA recebe também os livros conferidos de `dados/diversidade.json` (só pode citar esses) e os cuidados "evite → faça".

## Arquivos

- `servidor.py` — servidor e API (`/api/plano`, `/api/video/roteiro`, `/api/video/enviar`...)
- `gerador.py` — monta planos e roteiros (IA ou modo modelo)
- `ia.py` — cliente do Qwen
- `ferramentas.py` — ferramentas de 1 clique (modelo pronto + IA)
- `DORES_E_SOLUCOES.md` — dores do professor e como o app resolve
- `dados/` — currículo (BNCC + Matriz de Saberes + ODS), sequências prontas, acervo
- `web/` — páginas (inicial, app, viabilidade, jogos)
- `ESTUDO_PRECO.md` — a conta dos R$ 39,90
- `video/LEIA-ME.md` — o motor de videoaulas (instalação, visual, imagens, Libras)
- `INTEGRACAO_VIDEO.md` — como ligar um programa de vídeo externo (opcional)

## Próximos passos

1. Ampliar `dados/curriculo.json` com todas as habilidades da BNCC e os objetivos do Currículo da Cidade (os códigos de SP precisam vir do caderno oficial da SME).
2. Login de professor, assinatura (Asaas/Mercado Pago) e limites de uso.
3. Banco de imagens curado (`dados/imagens/`), sobretudo para temas afro-brasileiros e indígenas, e troca de imagem pelo professor antes de gerar o vídeo.
4. Mais jogos e mais sequências prontas por matéria.
