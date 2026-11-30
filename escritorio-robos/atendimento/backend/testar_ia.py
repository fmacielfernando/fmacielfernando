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
import provedor_compat as pc  # noqa: E402

PERGUNTAS = [
    "Oi! Vocês têm estacionamento?",
    "Quanto custa pintar o cabelo? Ele bate no ombro.",
    "Tem horário pra corte masculino amanhã de manhã?",
]


def diagnosticar_chave():
    """A chave foi recusada: testa a mesma chave em cada região do Model Studio e diz o que usar."""
    chave = next((os.environ[k] for k in ("QWEN_API_KEY", "DASHSCOPE_API_KEY", "ATENDIMENTO_API_KEY") if os.environ.get(k)), "")
    chave = chave.strip().strip('"').strip("'").strip()
    modelo = os.environ.get("ATENDIMENTO_MODELO", "qwen-plus")
    print(f"\nDiagnóstico da chave (começa com '{chave[:3]}…', {len(chave)} caracteres):")
    pista = pc.pista_da_chave(chave)
    if pista:
        print("  A chave " + pista)
    funcionou, modelo_recusado = None, False
    for regiao, url in pc.ENDERECOS_QWEN.items():
        ok, detalhe = pc.testar_endereco(url, chave, modelo)
        print(f"  {'OK ' if ok else '-- '} {regiao}: {detalhe}")
        if ok and not funcionou:
            funcionou = url
        if not ok and detalhe.startswith(("400", "404")) and "model" in detalhe.lower():
            modelo_recusado = True
    if funcionou:
        print(f"\nA chave funciona neste endereço. Rode antes de iniciar:\n  export ATENDIMENTO_BASE_URL={funcionou}\n")
    elif modelo_recusado:
        print(f"\nAlgum endereço aceitou a chave mas recusou o modelo '{modelo}'. Veja no console quais modelos de texto o seu"
              " plano libera e rode, por exemplo:  export ATENDIMENTO_MODELO=qwen-max\n")
    else:
        print("\nA chave não funcionou em nenhuma região. Confira no site do Model Studio (Alibaba Cloud) se a chave"
              " está ativa, se a conta tem saldo/cota gratuita e se o modelo está liberado; ou crie uma chave nova.\n")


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
            erro = (at.ultimo_erro or {}).get("texto") or at.erro_ia or ""
            print(f"\nERRO DA IA: {erro}")
            print("(o cliente teria recebido o menu de demonstração)")
            if "recusada" in erro or " 401" in erro or "401:" in erro or "403" in erro:
                diagnosticar_chave()
            sys.exit(1)
        print(f"{neg.get('atendente', 'Bia')}: {resposta}")
    print("\nTudo certo: a IA respondeu as 3 perguntas.\n")


if __name__ == "__main__":
    main()
