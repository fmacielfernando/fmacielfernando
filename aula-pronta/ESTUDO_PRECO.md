# R$ 39,90 por mês dá lucro?

**Resposta curta: dá, com folga, desde que os vídeos tenham limite mensal.** Cada assinante deixa cerca de **R$ 30 por mês** depois de taxas, impostos e IA. Com R$ 700/mês de custos fixos, a plataforma empata com **24 assinantes**. Somando R$ 1.500/mês de marketing, empata com **73**. Com 200 assinantes, o lucro fica perto de **R$ 3.900/mês**. Para simular outros números, abra `web/viabilidade.html` (ou `/viabilidade.html` com o servidor ligado).

> Todos os valores abaixo são estimativas. Confira as taxas do seu gateway, a tabela de preços do Qwen no console da Alibaba e o enquadramento tributário com um contador.

## Quanto custa cada assinante por mês

| Item | Estimativa | De onde vem |
|---|---|---|
| Mensalidade | R$ 39,90 | |
| Gateway de pagamento (cartão recorrente) | − R$ 2,50 | cerca de 5% + R$ 0,50 (Mercado Pago, Asaas, Pagar.me ficam nessa faixa; Pix sai mais barato) |
| Imposto (Simples Nacional, Anexo III) | − R$ 2,39 | 6% na faixa inicial. **Atenção:** se a folha/pró-labore for menor que 28% do faturamento (fator R), cai no Anexo V, com 15,5%, e o imposto vira R$ 6,18 |
| IA Qwen para planos e roteiros | − R$ 0,64 | 15 planos/mês. Cada plano gasta cerca de 4 mil tokens de entrada e 3 mil de saída. No qwen-plus, a tabela internacional mostra US$ 0,40 por milhão de tokens de entrada e US$ 1,20 de saída, o que dá menos de R$ 0,04 por plano |
| Vídeos (voz + imagens) | − R$ 4,00 | 4 vídeos × R$ 1,00. **É o item que mais pesa e o mais incerto:** depende do custo do seu programa de vídeo |
| **Sobra por assinante** | **≈ R$ 30,40 (76%)** | |

## O que pode virar prejuízo

1. **Vídeo sem limite.** Um professor que gera 30 vídeos por mês a R$ 1,00 cada custa R$ 30 e zera a margem. Coloque um limite no plano de R$ 39,90 (sugestão: 8 vídeos/mês) e venda pacotes extras. Usar os desenhos vetoriais do seu próprio programa, em vez de gerar imagens por IA a cada cena, derruba esse custo.
2. **Imposto no Anexo V.** Com 15,5% em vez de 6%, a margem cai para cerca de R$ 26,60. Ainda dá lucro, mas vale planejar o pró-labore com o contador para ficar no Anexo III.
3. **Cancelamento alto.** Professor assina em fevereiro (planejamento) e cancela em julho ou dezembro. Com 8% de cancelamento ao mês, um assinante fica em média 12 meses e vale cerca de **R$ 380**. Então dá para gastar até ~R$ 125 para conquistar cada um (regra LTV/CAC ≥ 3). O **plano anual** resolve boa parte disso.
4. **Concorrência gratuita.** Ferramentas genéricas de IA fazem "um plano de aula" de graça. Algumas plataformas, como a Teachy, têm plano grátis com créditos diários e Premium com preço que varia por país. Por isso o diferencial precisa ser visível: **Currículo da Cidade de SP + DUA + sequências prontas testadas + vídeo + jogos**, e não só "IA que escreve plano".

## O preço cabe no bolso do professor?

O piso nacional do magistério em 2026 é de R$ 5.130,63 ([findskill.ai](https://findskill.ai/pt/blog/ia-para-professores-plano-de-aula-bncc-gratis/), a conferir no MEC). R$ 39,90 é **0,8%** do piso, menos que um lanche por semana. O mercado é grande: o Brasil tem mais de 2 milhões de professores na educação básica (Censo Escolar/INEP), e a rede municipal de São Paulo, sozinha, tem dezenas de milhares.

## Recomendação

- **Mensal R$ 39,90** com 7 dias grátis, planos com IA "ilimitados" com uso justo (60/mês) e **8 vídeos/mês**.
- **Anual R$ 358,80** (equivale a R$ 29,90/mês) para segurar o cancelamento das férias.
- **Pacote extra:** 10 vídeos por R$ 9,90.
- **Escolas e diretorias:** licença por escola (ex.: R$ 290/mês até 15 professores). Uma venda para escola vale por 10 professores e quase não cancela.
- **Lançamento:** preço de fundador (R$ 29,90 vitalício) para os 100 primeiros, em troca de depoimentos e sugestões de sequências.

## Próximos passos técnicos para cobrar

1. Contas de professor (login com e-mail) e banco de dados no servidor.
2. Assinatura recorrente: Asaas ou Mercado Pago (aceitam Pix, boleto e cartão recorrente e mandam aviso de pagamento por webhook).
3. Contador de uso por mês (planos e vídeos) para aplicar os limites.
4. Termos de uso e LGPD: não guardar dados pessoais de alunos nos planos.
