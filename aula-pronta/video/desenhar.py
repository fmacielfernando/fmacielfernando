"""Transforma o HTML de cada quadro em PNG 1920x1080 com um único Chromium aberto (rápido)."""
from __future__ import annotations

import glob
import os
from pathlib import Path

from temas import ALTURA, LARGURA


def _chromium() -> str | None:
    """Usa o Chromium que o Playwright já baixou (qualquer versão), ou o indicado em CHROMIUM."""
    if os.environ.get("CHROMIUM"):
        return os.environ["CHROMIUM"]
    achados = sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome")))
    return achados[-1] if achados else None


class Desenhista:
    def __enter__(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        exe = _chromium()
        self._nav = self._pw.chromium.launch(executable_path=exe, args=["--no-sandbox", "--hide-scrollbars"]) if exe \
            else self._pw.chromium.launch()
        self._pag = self._nav.new_page(viewport={"width": LARGURA, "height": ALTURA})
        return self

    def png(self, html: str, destino: Path) -> Path:
        destino = Path(destino).resolve()
        fonte = destino.with_suffix(".html")
        fonte.write_text(html, encoding="utf-8")
        for tentativa in range(3):  # às vezes o Chromium demora a carregar as letras: tenta de novo
            try:
                self._pag.goto(fonte.as_uri(), wait_until="load")
                self._pag.evaluate("document.fonts.ready")
                self._pag.screenshot(path=str(destino), type="png", timeout=20000)
                return destino
            except Exception:
                if tentativa == 2:
                    raise
                self._pag.close()
                self._pag = self._nav.new_page(viewport={"width": LARGURA, "height": ALTURA})
        return destino

    def __exit__(self, *a):
        self._nav.close()
        self._pw.stop()
