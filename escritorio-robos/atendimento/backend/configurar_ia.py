"""
Configura a IA do atendimento uma vez só (sem precisar de 'export' no Terminal).

Uso, na pasta escritorio-robos:
  .venv/bin/python atendimento/backend/configurar_ia.py

Pede a chave sem mostrá-la, testa em todos os endereços conhecidos e salva em atendimento/ia.json
(arquivo só do seu computador: não vai para o GitHub). Depois é só iniciar o escritório normalmente.
"""
import getpass
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import provedor_compat as pc  # noqa: E402


def salvar(cfg: dict):
    with open(pc.ARQUIVO_IA, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    try:
        os.chmod(pc.ARQUIVO_IA, 0o600)          # só o seu usuário lê
    except OSError:
        pass
    print(f"\nPronto! Configuração salva em {pc.ARQUIVO_IA}")
    print("Agora inicie o escritório normalmente:  bash iniciar.command")
    print("Para conferir a qualquer hora:          .venv/bin/python atendimento/backend/testar_ia.py\n")


def pedir_chave(nome: str) -> str:
    chave = getpass.getpass(f"Cole a chave do {nome} e aperte Enter (ela não aparece na tela): ")
    return chave.strip().strip('"').strip("'").strip()


def qwen():
    chave = pedir_chave("Qwen")
    pista = pc.pista_da_chave(chave)
    if pista:
        print("Atenção: a chave " + pista)
    modelo = input("Modelo de texto [qwen-plus]: ").strip() or "qwen-plus"
    print(f"\nTestando a chave (começa com '{chave[:3]}…', {len(chave)} caracteres) nos endereços do Qwen...")
    url, modelo_ok, relatorio = pc.resolver_qwen(chave, modelo)
    for r in relatorio:
        print("  ·", r)
    if url:
        salvar({"provedor": "qwen", "chave": chave, "base_url": url, "modelo": modelo_ok})
        return
    if any("ACEITA" in r for r in relatorio):
        print("\nA chave é aceita, mas nenhum modelo de texto testado funcionou. Rode de novo e digite o nome de um modelo"
              " de texto que aparece no console do seu plano.")
    else:
        print("\nA chave não funcionou em nenhum endereço. No console do Qwen Cloud, gere uma chave NOVA dentro do"
              " workspace do seu plano (ex.: Token Plan Individual), copie com o botão de copiar e rode de novo.")
    outro = input("\nSe o console mostrar outro endereço (Base URL), cole aqui para testar, ou Enter para sair: ").strip()
    if outro:
        ok, detalhe = pc.testar_endereco(outro, chave, modelo)
        print(f"  {'OK ' if ok else '-- '} {outro}: {detalhe}")
        if ok:
            salvar({"provedor": "qwen", "chave": chave, "base_url": outro.rstrip("/"), "modelo": modelo})
            return
    sys.exit(1)


def claude():
    chave = pedir_chave("Claude (Anthropic)")
    try:
        import anthropic
        anthropic.Anthropic(api_key=chave).models.list()      # confere a chave sem gastar créditos
        print("Chave do Claude conferida.")
    except Exception as erro:
        print(f"A chave não funcionou: {type(erro).__name__}: {str(erro)[:160]}")
        sys.exit(1)
    salvar({"provedor": "claude", "chave": chave})


def main():
    print(__doc__)
    atual = pc.ler_config_ia()
    if atual:
        print(f"Configuração atual: {atual.get('provedor')} · {atual.get('modelo', '')} · {atual.get('base_url', '')}\n")
    op = input("Qual IA o atendimento vai usar?  1 = Qwen   2 = Claude   0 = nenhuma (modo demonstração): ").strip()
    if op == "1":
        qwen()
    elif op == "2":
        claude()
    elif op == "0":
        if os.path.exists(pc.ARQUIVO_IA):
            os.remove(pc.ARQUIVO_IA)
        print("IA desligada: o atendimento usa o menu de demonstração.")
    else:
        print("Opção inválida.")


if __name__ == "__main__":
    main()
