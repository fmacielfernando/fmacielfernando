import json, re, sys, collections
import pymupdf
pdf, saida = sys.argv[1], sys.argv[2]
doc = pymupdf.open(pdf)
COD = re.compile(r"\((E[FI]\d{2}[A-Z]{2}\d{2})\)")
achados = collections.defaultdict(list)
for pno, page in enumerate(doc):
    blocos = [b for b in page.get_text("blocks") if b[6] == 0]
    for i, b in enumerate(blocos):
        t = b[4]
        partes = COD.split(t)
        # partes: [antes, cod1, txt1, cod2, txt2...]
        for j in range(1, len(partes), 2):
            cod, txt = partes[j], partes[j + 1]
            txt = " ".join(txt.split())
            if len(txt) < 15 and i + 1 < len(blocos):  # texto no bloco seguinte
                nxt = blocos[i + 1][4]
                if not COD.search(nxt):
                    txt = (txt + " " + " ".join(nxt.split())).strip()
            achados[cod].append({"pag": pno + 1, "texto": txt})
json.dump(achados, open(saida, "w"), ensure_ascii=False, indent=0)
print(len(achados))
