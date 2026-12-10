"""
Atualização do app pelo GitHub (igual ao programa do PC).

A cada versão nova (nucleo/versao.py) que chega na branch main, o GitHub gera os dois APKs e
publica uma Release "vX.Y.Z" com eles anexados (.github/workflows/gerar-apk.yml).
Ao abrir, o app consulta a última Release; se for mais nova, oferece baixar o APK desta
versão (Teste ou Oficial). O Android baixa e pede para instalar por cima — os dados ficam.
"""

import re

from .config import TESTE
from .versao import __version__

REPOSITORIO = "cristiancrocha85/controle-financeiro-celular"
URL_ULTIMA = f"https://api.github.com/repos/{REPOSITORIO}/releases/latest"
PAGINA = f"https://github.com/{REPOSITORIO}/releases/latest"
NOME_APK = "app-controle-financeiro-teste.apk" if TESTE else "app-controle-financeiro-oficial.apk"


def versao(texto):
    """'v1.0.2' -> (1, 0, 2). Nada reconhecível -> None."""
    m = re.search(r"\d+(?:\.\d+){1,3}", str(texto or ""))
    if not m:
        return None
    partes = [int(p) for p in m.group(0).split(".")]
    return tuple((partes + [0, 0, 0])[:3])


def interpretar(release, atual=__version__):
    """Resposta da API do GitHub -> {"versao", "url", "notas"} se houver versão mais nova; senão None."""
    if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
        return None
    nova, minha = versao(release.get("tag_name")), versao(atual)
    if nova is None or minha is None or nova <= minha:
        return None
    for a in release.get("assets", []) or []:
        if a.get("name") == NOME_APK and a.get("browser_download_url"):
            return {
                "versao": ".".join(map(str, nova)),
                "url": a["browser_download_url"],
                "notas": (release.get("body") or "").strip(),
            }
    return None


def verificar(sessao):
    """Consulta o GitHub (sessao = nucleo.http.Sessao()). Erros de rede viram None."""
    try:
        r = sessao.get(URL_ULTIMA, headers={"Accept": "application/vnd.github+json",
                                            "User-Agent": "ControleFinanceiro-celular"}, timeout=15)
        if r.status_code != 200:
            return None
        return interpretar(r.json())
    except Exception:
        return None
