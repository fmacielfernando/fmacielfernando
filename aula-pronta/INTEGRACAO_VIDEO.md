# Ligando o seu programa de vídeo (narração + imagens + desenho vetorial)

A aba **🎬 Vídeo curto** gera um roteiro por cenas. O professor não baixa o roteiro: ele vai do servidor direto para o seu programa.

1. **Enviar direto**: ligue o servidor com o endereço do seu programa e o botão "Enviar ao programa de vídeo" manda o roteiro por POST:

```bash
VIDEO_WEBHOOK_URL=http://localhost:5000/novo-video python3 servidor.py
```

## O que o seu programa recebe

```json
{
  "titulo": "Ciclo da água em 1 minuto",
  "ano": "5º ano", "comp": "Ciências",
  "voz": "feminina, calma, ritmo lento",
  "formato": "vertical 9:16 ou horizontal 16:9",
  "cenas": [
    {"n": 1, "duracao_s": 12,
     "narracao": "texto que a voz vai ler",
     "imagem": "Ilustração vetorial plana, alto contraste: ...",
     "texto_na_tela": "frase curta grande",
     "audiodescricao": "descrição da imagem para acessibilidade"}
  ],
  "fontes": [{"nome": "...", "url": "..."}],
  "srt": "legenda pronta no formato SRT"
}
```

- `narracao` → a voz do seu programa.
- `imagem` → o pedido para o seu desenho vetorial (ou para o gerador de imagens).
- `texto_na_tela` e `srt` → legenda e título de cada cena.
- `fontes` → coloque na última tela ("Fontes:").

## Vídeo pronto e modo offline

Quando o seu programa devolver o vídeo, coloque o endereço em cada cena (`"video_url"` ou `"audio"` e `"imagem_url"`). O botão **📥 Deixar offline (2 dias)** já guarda esses arquivos no cache interno do app e apaga tudo depois de 48 horas. O professor não recebe arquivo para baixar.

## O que eu preciso saber do seu programa para ligar de vez

Mande para mim (ou mostre o código/a documentação):

1. Ele tem API (endereço que recebe pedidos) ou só funciona por tela?
2. Que formato ele espera (JSON, texto, arquivo)? Algum exemplo de pedido.
3. Como ele devolve o vídeo pronto: link, arquivo ou aviso (webhook)?
4. Precisa de chave/senha?
5. Quanto custa cada vídeo (voz e imagens)? Isso entra na conta do preço (ver ESTUDO_PRECO.md).

Com isso eu adapto o envio em `servidor.py` (rota `/api/video/enviar`) e faço a plataforma mostrar o vídeo pronto para o professor baixar.
