"""
Alertas do Radar Cripto no Telegram do dono.

  - alertas de preço: "avise quando o BTC chegar em 64.200" (dispara uma vez, ou toda vez se "repetir");
  - avisos automáticos: quando uma moeda começa a testar um suporte ou resistência, rompe ou perde um nível,
    ou forma um padrão novo (diário e/ou semanal), sem repetir o mesmo aviso por 3 dias;
  - resumo do dia: todo dia no horário escolhido, o resumo das moedas (o mesmo da tela), pronto para postar.

Usa o mesmo Telegram dos outros avisos do sistema (telegram.json). Tudo fica em radar_alertas.json.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import avisos
import mercado
import radar_analise as ra

PADRAO = {
    "precos": [],
    "eventos": {"ligado": True, "tfs": ["1d"], "tipos": ["testando", "rompimento", "padrao"]},
    "resumo": {"ligado": True, "hora": 8, "tfs": ["1d"]},
    "ultimo_resumo": "", "vistos": {}, "base": [],
    "regras_estado": {},        # "id|moeda" -> {"estado", "vela"}: a última situação vista de cada regra vigiada
}
MS_TF = {"4h": 4 * 3600_000, "1d": 86_400_000, "1w": 7 * 86_400_000}
NOME_TF = {"1d": "diário", "1w": "semanal", "1M": "mensal"}
# uma frase de "como é conhecido" para os avisos (a explicação completa fica no Radar, em "O que é isso?")
GUIA_CURTA = {
    "testando_sup": "Suporte é uma faixa onde, no passado, as quedas pararam; o preço pode respeitá-la de novo ou rompê-la.",
    "testando_res": "Resistência é uma faixa onde, no passado, as altas pararam; o preço pode ser rejeitado de novo ou rompê-la.",
    "rompeu_res": "Fechamento acima de uma resistência é chamado de rompimento; rompimentos falsos (o preço volta para baixo) também são comuns.",
    "perdeu_sup": "Fechamento abaixo de um suporte é o rompimento para baixo; também há muitos casos em que o preço volta para cima do nível.",
    "triangulo_asc": "Na literatura clássica, é descrito em geral como padrão de continuação, mais associado a altas; há muitos casos de saída para baixo.",
    "triangulo_desc": "Na literatura clássica, é descrito em geral como padrão de continuação, mais associado a quedas; há muitos casos de saída para cima.",
    "triangulo_sim": "Descrito como padrão de indecisão: a faixa encolhe e o desenho em si não aponta o lado da saída.",
    "topo_duplo": "Conhecido como possível padrão de reversão depois de uma alta; só é considerado confirmado com fechamento abaixo do vale entre os topos.",
    "fundo_duplo": "Conhecido como possível padrão de reversão depois de uma queda; só é considerado confirmado com fechamento acima do pico entre os fundos.",
    "canal_alta": "É a definição clássica de tendência de alta na Teoria de Dow, considerada em vigor até aparecer um fundo mais baixo.",
    "canal_baixa": "É a definição clássica de tendência de baixa na Teoria de Dow, considerada em vigor até aparecer um topo mais alto.",
    "lateral": "Também chamada de consolidação: período de equilíbrio que, em si, não indica o lado do próximo movimento.",
}


def link(caminho: str = "/radar/app") -> str:
    base = (os.environ.get("ESCRITORIO_URL") or "").rstrip("/")
    return f"\n{base}{caminho}" if base else ""


def tipo_evento(pid: str) -> str:
    if pid.startswith("testando"):
        return "testando"
    if pid in ("rompeu_res", "perdeu_sup"):
        return "rompimento"
    return "padrao"


def linhas_resumo(moedas: list[dict]) -> list[tuple[str, str]]:
    """O mesmo resumo da tela, em texto."""
    ok = [m for m in moedas if not m.get("erro")]
    out = []

    def com(cond):
        return [m for m in ok if any(cond(p) for p in m.get("padroes") or [])]

    def nivel(m, pid):
        p = next(x for x in m["padroes"] if x["id"] == pid)
        z = p["texto"].split("zona de ")[-1].split(" ")[0] if "zona de" in p["texto"] else ""
        return f"{m['moeda']} ({z})" if z else m["moeda"]
    for pid, titulo in (("testando_sup", "Testando suporte"), ("testando_res", "Testando resistência")):
        l = [nivel(m, pid) for m in com(lambda p, pid=pid: p["id"] == pid)]
        if l:
            out.append((titulo, ", ".join(l)))
    for pid, titulo in (("rompeu_res", "Fecharam acima de uma resistência"), ("perdeu_sup", "Fecharam abaixo de um suporte")):
        l = [m["moeda"] for m in com(lambda p, pid=pid: p["id"] == pid)]
        if l:
            out.append((titulo, ", ".join(l)))
    nomes: dict[str, list[str]] = {}
    for m in ok:
        for p in m.get("padroes") or []:
            if tipo_evento(p["id"]) == "padrao":
                nomes.setdefault(p["nome"], []).append(m["moeda"])
    out += [(n, ", ".join(l)) for n, l in nomes.items()]
    com_media = [m for m in ok if "200" in (m.get("acima_media") or {})]
    if com_media:
        out.append(("Acima da média de 200 velas", f"{sum(1 for m in com_media if m['acima_media']['200'])} de {len(com_media)} moedas"))
    return out


class Alertas:
    def __init__(self, pasta: Path, motor: ra.Radar):
        self.arq = pasta / "radar_alertas.json"
        self.motor = motor
        self.trava = threading.Lock()
        self.ultimo_preco: dict[str, float] = {}
        self.prox_eventos = 0.0
        self.prox_regras = 0.0
        self.lab = None                 # radar_lab.Laboratorio (ligado pelo radar.py)
        self.erro = ""

    # ---------- dados ----------
    def ler(self) -> dict:
        try:
            c = json.loads(self.arq.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            c = {}
        out = json.loads(json.dumps(PADRAO))
        out.update({k: v for k, v in c.items() if k in PADRAO})
        return out

    def salvar(self, c: dict):
        tmp = self.arq.with_name(self.arq.name + ".tmp")
        tmp.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.arq)

    # ---------- Telegram ----------
    @staticmethod
    def telegram() -> dict | None:
        return avisos.ler_config()

    def enviar(self, texto: str) -> str:
        tg = self.telegram()
        if not tg:
            return "Telegram não configurado"
        try:
            avisos._post(tg["token"], "sendMessage", {"chat_id": tg["chat_id"], "text": texto, "disable_web_page_preview": "true"})
            return ""
        except Exception as e:
            self.erro = f"Telegram: {e}"
            return self.erro

    @staticmethod
    def conectar_telegram(token: str) -> dict:
        """Confere o token, acha a conversa (a pessoa precisa ter mandado um 'oi' para o bot) e salva."""
        try:
            eu = avisos._post(token, "getMe", {})["result"]
        except Exception:
            return {"ok": False, "mensagem": "O Telegram não aceitou esse token. Copie de novo a mensagem do @BotFather (o código com dois pontos no meio)."}
        chat = None
        for _ in range(4):
            upd = avisos._post(token, "getUpdates", {"timeout": 2})
            for u in reversed(upd.get("result", [])):
                m = u.get("message") or u.get("edited_message") or {}
                if m.get("chat", {}).get("id"):
                    chat = m["chat"]["id"]
                    break
            if chat:
                break
            time.sleep(1)
        if not chat:
            return {"ok": False, "mensagem": f"Achei o bot @{eu.get('username')}, mas ninguém mandou mensagem para ele ainda. "
                                             f"Abra o @{eu.get('username')} no Telegram, mande \"oi\" e toque em Conectar de novo."}
        os.makedirs(os.path.dirname(avisos.ARQUIVO), exist_ok=True)
        with open(avisos.ARQUIVO, "w", encoding="utf-8") as f:
            json.dump({"token": token, "chat_id": chat}, f)
        os.chmod(avisos.ARQUIVO, 0o600)
        avisos._post(token, "sendMessage", {"chat_id": chat, "text": "📡 Radar Cripto conectado! Os seus alertas e o resumo do dia vão chegar aqui."})
        return {"ok": True, "mensagem": f"Conectado ao bot @{eu.get('username')}. Mandamos uma mensagem de teste.", "bot": eu.get("username")}

    # ---------- alertas de preço ----------
    def novo_preco(self, moeda: str, preco: float, nota: str = "", repetir: bool = False) -> dict:
        atual = mercado.precos([moeda + "USDT"])[moeda + "USDT"]
        a = {"id": uuid.uuid4().hex[:10], "moeda": moeda, "preco": preco, "direcao": "acima" if preco > atual else "abaixo",
             "nota": nota[:120], "repetir": repetir, "criado": datetime.now().strftime("%Y-%m-%d %H:%M"), "disparos": 0,
             "ultimo": "", "armado": True, "preco_criacao": atual}
        with self.trava:
            c = self.ler(); c["precos"].append(a); self.salvar(c)
        return a

    def apagar(self, aid: str):
        with self.trava:
            c = self.ler(); c["precos"] = [a for a in c["precos"] if a["id"] != aid]; self.salvar(c)

    def checar_precos(self):
        c = self.ler()
        ativos = [a for a in c["precos"] if a.get("armado")]
        repetidos = [a for a in c["precos"] if a.get("repetir") and not a.get("armado")]
        if not ativos and not repetidos:
            return
        moedas = sorted({a["moeda"] for a in ativos + repetidos})
        p = mercado.precos([m + "USDT" for m in moedas])
        mudou = False
        for a in c["precos"]:
            atual = p.get(a["moeda"] + "USDT")
            if atual is None:
                continue
            bateu = atual >= a["preco"] if a["direcao"] == "acima" else atual <= a["preco"]
            if a.get("armado") and bateu:
                f = ra.formatar
                txt = (f"🔔 {a['moeda']} chegou em US$ {f(a['preco'])}\n"
                       f"Preço agora: US$ {f(atual)} ({'subiu até' if a['direcao'] == 'acima' else 'desceu até'} o seu alerta)"
                       + (f"\nNota: {a['nota']}" if a.get("nota") else "") + link())
                self.enviar(txt)
                a.update(armado=False, disparos=a.get("disparos", 0) + 1, ultimo=datetime.now().strftime("%Y-%m-%d %H:%M"))
                mudou = True
            elif a.get("repetir") and not a.get("armado"):
                # rearma quando o preço se afastar 1,5% do nível para o lado de onde veio
                longe = atual < a["preco"] * .985 if a["direcao"] == "acima" else atual > a["preco"] * 1.015
                if longe:
                    a["armado"] = True; mudou = True
        if mudou:
            with self.trava:
                atual_cfg = self.ler()
                ids = {a["id"]: a for a in c["precos"]}
                atual_cfg["precos"] = [ids.get(a["id"], a) for a in atual_cfg["precos"]]
                self.salvar(atual_cfg)

    # ---------- avisos automáticos ----------
    def checar_eventos(self, forcar_base=False):
        c = self.ler()
        ev = c["eventos"]
        if not ev.get("ligado") or not self.telegram():
            return 0
        hoje = datetime.now()
        vistos = {k: v for k, v in c["vistos"].items() if v >= (hoje - timedelta(days=7)).strftime("%Y-%m-%d")}
        novos = []
        for tf in ev.get("tfs", ["1d"]):
            visao = self.motor.visao_geral(tf)
            primeira = tf not in c["base"] or forcar_base
            for m in visao["moedas"]:
                for p in m.get("padroes") or []:
                    tipo = tipo_evento(p["id"])
                    if tipo not in ev.get("tipos", []):
                        continue
                    chave = f"{m['moeda']}|{tf}|{p['id']}|{p['texto'][:60]}"
                    recente = vistos.get(chave, "") >= (hoje - timedelta(days=3)).strftime("%Y-%m-%d")
                    vistos[chave] = vistos.get(chave) if recente else hoje.strftime("%Y-%m-%d")
                    if not recente and not primeira:
                        novos.append((m, tf, p))
            if tf not in c["base"]:
                c["base"].append(tf)
        for m, tf, p in novos[:12]:            # no máximo 12 avisos de uma vez
            icone = {"testando": "🎯", "rompimento": "⚡", "padrao": "📐"}[tipo_evento(p["id"])]
            guia = GUIA_CURTA.get(p["id"])
            self.enviar(f"{icone} {m['moeda']} · gráfico {NOME_TF[tf]}\n{p['nome']}: {p['texto']}.\n"
                        f"Preço: US$ {ra.formatar(m['preco'])}" + (f"\nℹ️ {guia}" if guia else "") + link())
        with self.trava:
            atual = self.ler(); atual["vistos"] = vistos; atual["base"] = c["base"]; self.salvar(atual)
        return len(novos)

    # ---------- regras salvas do laboratório ----------
    @staticmethod
    def ultima_vela_fechada(tf: str) -> int:
        ms, agora = MS_TF[tf], int(time.time() * 1000)
        desloc = 4 * 86_400_000 if tf == "1w" else 0          # as velas semanais da Binance abrem na segunda-feira
        return (agora - desloc) // ms * ms + desloc - ms

    def regras_vigiadas(self) -> list[dict]:
        return [r for r in (self.lab.salvas() if self.lab else []) if (r.get("alerta") or {}).get("ligado")]

    def moedas_da_regra(self, r: dict) -> list[str]:
        return self.motor.moedas() if r["alerta"].get("todas") else [r["moeda"]]

    @staticmethod
    def texto_situacao(r: dict, s: dict, nome_tf: str) -> str | None:
        f, p = ra.formatar, lambda x: f"{x * 100:+.1f}%".replace(".", ",")
        data = s["data"][8:10] + "/" + s["data"][5:7]
        cab = f"🧪 Sua regra \"{r['nome']}\" · {s['moeda']} ({nome_tf})\n"
        if s["estado"] == "sinal_compra":
            return cab + (f"Sinal de COMPRA no fechamento de {data} (US$ {f(s['fechamento'])}).\n"
                          "Pela regra, a compra seria na abertura da próxima vela.")
        if s["estado"] == "sinal_venda":
            return cab + (f"Sinal de VENDA no fechamento de {data} (US$ {f(s['fechamento'])}).\n"
                          f"Operação simulada desde {s['desde'][8:10]}/{s['desde'][5:7]} a US$ {f(s['entrada'])}: {p(s['resultado'])} até agora.")
        if s["estado"] == "saiu":
            motivo = {"stop": "Bateu o STOP", "alvo": "Bateu o ALVO", "tempo": "Acabou o tempo máximo"}[s["motivo"]]
            return cab + f"{motivo} em {data} (US$ {f(s['preco'])}). Operação simulada desde {s['desde'][8:10]}/{s['desde'][5:7]}: {p(s['resultado'])}."
        return None

    def checar_regras(self, forcar=False) -> int:
        if not self.lab or not self.telegram():
            return 0
        import radar_lab
        enviados = 0
        with self.trava:
            estados = self.ler()["regras_estado"]
        for r in self.regras_vigiadas():
            nome_tf = radar_lab.TEMPOS_LAB[r["tf"]][0].lower()
            ultima = self.ultima_vela_fechada(r["tf"])
            for m in self.moedas_da_regra(r):
                chave = f"{r['id']}|{m}"
                antes = estados.get(chave)
                if antes and antes.get("vela", 0) >= ultima and not forcar:
                    continue                                   # nada fechou desde a última conferência
                try:
                    s = self.lab.situacao(r, m)
                except Exception:
                    continue
                if s.get("estado") == "sem_dados":
                    continue
                novo = {"estado": s["estado"], "vela": s["vela"]}
                if antes and (antes.get("vela") != s["vela"]):   # vela nova: avisa se virou sinal
                    txt = self.texto_situacao(r, s, nome_tf)
                    if txt:
                        self.enviar(txt + "\nSimulação da sua regra, não é recomendação." + link("/radar/lab"))
                        enviados += 1
                estados[chave] = novo
        with self.trava:
            c = self.ler()
            ids = {r["id"] for r in self.regras_vigiadas()}
            c["regras_estado"] = {k: v for k, v in estados.items() if k.split("|")[0] in ids}
            self.salvar(c)
        return enviados

    def situacoes(self, r: dict) -> list[dict]:
        from concurrent.futures import ThreadPoolExecutor

        def uma(m):
            try:
                return self.lab.situacao(r, m)
            except Exception as e:
                return {"moeda": m, "estado": "erro", "erro": str(e)[:80]}
        with ThreadPoolExecutor(6) as ex:
            return list(ex.map(uma, self.moedas_da_regra(r)))

    def ativar_regra(self, r: dict) -> list[dict]:
        """Ao ligar o alerta: guarda a situação de agora (sem avisar de novo depois) e manda um resumo."""
        import radar_lab
        nome_tf = radar_lab.TEMPOS_LAB[r["tf"]][0].lower()
        linhas = []
        sits = self.situacoes(r)
        nomes = {"fora": "aguardando sinal", "comprado": "comprado (simulação)", "sinal_compra": "sinal de compra agora",
                 "sinal_venda": "sinal de venda agora", "saiu": "acabou de sair", "sem_dados": "sem histórico", "erro": "erro"}
        with self.trava:
            c = self.ler()
            for s in sits:
                if s.get("vela"):
                    c["regras_estado"][f"{r['id']}|{s['moeda']}"] = {"estado": s["estado"], "vela": s["vela"]}
            self.salvar(c)
        for s in sits:
            extra = f" desde {s['desde'][8:10]}/{s['desde'][5:7]} ({s['resultado'] * 100:+.1f}%)".replace(".", ",") if s.get("estado") in ("comprado", "sinal_venda") else ""
            linhas.append(f"• {s['moeda']}: {nomes.get(s['estado'], s['estado'])}{extra}")
        if self.telegram():
            self.enviar(f"🧪 Alerta ligado: \"{r['nome']}\" ({nome_tf})\nVou avisar quando a regra der sinal de compra ou de venda, "
                        f"ou bater stop/alvo, a cada vela fechada.\n\nAgora:\n" + "\n".join(linhas[:25]) + link("/radar/lab"))
        return sits

    # ---------- resumo do dia ----------
    def texto_resumo(self, tf: str) -> str:
        visao = self.motor.visao_geral(tf)
        l = linhas_resumo(visao["moedas"])
        data = datetime.now().strftime("%d/%m")
        return (f"📡 Radar das top {len(visao['moedas'])} criptos · gráfico {NOME_TF[tf]} · {data}\n\n"
                + "\n".join(f"• {a}: {b}" for a, b in l)
                + "\n\nNíveis calculados automaticamente a partir dos topos e fundos do gráfico."
                  "\nConteúdo informativo, não é recomendação de investimento." + link())

    def mandar_resumo(self) -> str:
        c = self.ler()
        erros = [self.enviar(self.texto_resumo(tf)) for tf in c["resumo"].get("tfs", ["1d"])]
        return next((e for e in erros if e), "")

    def checar_resumo(self):
        c = self.ler()
        r = c["resumo"]
        agora = datetime.now()
        hoje = agora.strftime("%Y-%m-%d")
        hora = int(r.get("hora", 8))
        # só na janela de 3 horas depois do horário (ligar o sistema às 23h não manda o resumo da manhã atrasado)
        if not r.get("ligado") or c.get("ultimo_resumo") == hoje or not (hora <= agora.hour < hora + 3) or not self.telegram():
            return
        if not self.mandar_resumo():
            with self.trava:
                atual = self.ler(); atual["ultimo_resumo"] = hoje; self.salvar(atual)

    # ---------- laço ----------
    def rodar(self):
        while True:
            try:
                self.checar_precos()
            except Exception as e:
                self.erro = f"preços: {e}"
            try:
                if time.time() >= self.prox_regras:
                    self.prox_regras = time.time() + 5 * 60
                    self.checar_regras()
                if time.time() >= self.prox_eventos:
                    self.prox_eventos = time.time() + 15 * 60
                    self.checar_eventos()
                self.checar_resumo()
            except Exception as e:
                self.erro = f"eventos: {e}"
            time.sleep(60)

    def iniciar(self):
        threading.Thread(target=self.rodar, daemon=True, name="radar-alertas").start()
