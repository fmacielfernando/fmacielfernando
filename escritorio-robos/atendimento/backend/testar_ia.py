"""
Testa a IA do atendimento sem abrir a página: manda 3 perguntas de cliente e mostra as respostas,
as ferramentas usadas e, se der problema, o ERRO EXATO devolvido pela API.

Uso (na pasta escritorio-robos, no mesmo Terminal onde você definiu as variáveis):
  export ATENDIMENTO_PROVEDOR=qwen
  export QWEN_API_KEY=sk-...
  .venv/bin/python atendimento/backend/testar_ia.py
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agenda import Agenda  # noqa: E402
from atendente import Atendente  # noqa: E402

PERGUNTAS = [
    "Oi! Vocês têm estacionamento?",
    "Quanto custa pintar o cabelo? Ele bate no ombro.",
    "Tem horário pra corte masculino amanhã de manhã?",
]


def main():
    neg = json.load(open(Path(__file__).resolve().parent.parent / "negocio.json", encoding="utf-8"))
    ag = Agenda(":memory:", neg)                      # agenda de teste, não mexe na de verdade
    at = Atendente(neg, ag)
    print(f"\nIA configurada: {at.provedor}")
    if at.compat:
        c = at.compat
        print(f"Endereço: {c.base_url}  ·  chave: ...{c.chave[-4:]}")
    if at.modo != "ia":
        print("\nA IA NÃO está ligada:", at.erro_ia or "nenhuma chave encontrada.")
        print("Confira se rodou os 'export' neste mesmo Terminal (ATENDIMENTO_PROVEDOR=qwen e QWEN_API_KEY=...).")
        sys.exit(1)

    executar = at._executar
    def mostrar(telefone, nome, ferramenta, entrada):
        print(f"   (usou a ferramenta {ferramenta} {json.dumps(entrada, ensure_ascii=False)})")
        return executar(telefone, nome, ferramenta, entrada)
    at._executar = mostrar

    for pergunta in PERGUNTAS:
        erro_antes = at.ultimo_erro
        print(f"\nCliente: {pergunta}")
        resposta = at.responder("teste-ia", "Cliente Teste", pergunta)
        if at.ultimo_erro is not erro_antes or at.modo != "ia":
            print(f"\nERRO DA IA: {(at.ultimo_erro or {}).get('texto') or at.erro_ia}")
            print("(o cliente teria recebido o menu de demonstração)")
            sys.exit(1)
        print(f"{neg.get('atendente', 'Bia')}: {resposta}")
    print("\nTudo certo: a IA respondeu as 3 perguntas.\n")


if __name__ == "__main__":
    main()
