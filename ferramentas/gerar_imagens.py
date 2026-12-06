"""
Gera as imagens do app do celular (rode no PC ou aqui; precisa de Pillow e rsvg-convert
para os ícones; o logo usa só o Pillow):

    python ferramentas/gerar_imagens.py

- Logo: se existir celular/assets/logo_origem.png (o ícone do programa do PC em PNG),
  ele é usado. Senão, desenha a carteira com moeda verde.
- Gera: ícone oficial e de teste (com faixa TESTE), tela de abertura (presplash)
  oficial e de teste, e os ícones da interface (brancos; o app pinta na cor do tema).
"""

import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parent.parent
ASSETS = RAIZ / "celular" / "assets"
ICONES = ASSETS / "icones"
FONTE = ASSETS / "fontes" / "Inter-SemiBold.ttf"
VERDE = "#15803D"
AMBAR = "#B45309"
FUNDO_ICONE = "#FFFFFF"
TEXTO = "#111827"

# Carteira com moeda verde (o mesmo desenho das telas aprovadas)
LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
<rect x="3" y="12" width="36" height="28" rx="6" fill="#1E293B"/>
<path d="M7 12 L29 5.5 a3 3 0 0 1 3.8 2 L34 12 Z" fill="#475569"/>
<rect x="27" y="20" width="14" height="11" rx="3" fill="#334155"/>
<circle cx="35" cy="34" r="10.5" fill="#16A34A" stroke="#FFFFFF" stroke-width="2.5"/>
<path d="M35 27.6v12.8M38.2 30.6c-.6-1-1.8-1.6-3.2-1.6-1.9 0-3.2 1-3.2 2.4 0 3.4 6.6 1.6 6.6 5 0 1.5-1.4 2.5-3.4 2.5-1.5 0-2.8-.6-3.4-1.7"
 stroke="#FFFFFF" stroke-width="1.8" stroke-linecap="round" fill="none"/>
</svg>"""

# Ícones da interface (traço, viewBox 24)
ICONES_SVG = {
    "inicio": '<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
    "historico": '<path d="M4 6h16M4 12h16M4 18h10"/>',
    "mais": '<path d="M12 5v14M5 12h14"/>',
    "config": '<path d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 0 0 2.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 0 0 1.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 0 0-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 0 0-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 0 0-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 0 0-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 0 0 1.066-2.573c-.94-1.543.826-3.31 2.37-2.37c1 .608 2.296.07 2.572-1.065z"/><circle cx="12" cy="12" r="3"/>',
    "voltar": '<path d="M15 6l-6 6 6 6"/>',
    "avancar": '<path d="M9 6l6 6-6 6"/>',
    "editar": '<path d="M4 20h4L19 9l-4-4L4 16z"/>',
    "lixeira": '<path d="M4 7h16M10 11v6M14 11v6M5 7l1 12a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/>',
    "nuvem_ok": '<path d="M7 18a5 5 0 0 1-.6-9.96A6 6 0 0 1 18 9a4.5 4.5 0 0 1-.5 9H7z"/><path d="M9.5 13l2 2 3.5-3.5"/>',
    "nuvem_off": '<path d="M7 18a5 5 0 0 1-.6-9.96A6 6 0 0 1 18 9a4.5 4.5 0 0 1-.5 9H7z"/><path d="M4 4l16 16"/>',
    "seta_cima": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "seta_baixo": '<path d="M12 5v14M6 13l6 6 6-6"/>',
    "transferir": '<path d="M4 9h14l-4-4M20 15H6l4 4"/>',
    "relogio": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "apagar": '<path d="M21 5H9l-6 7 6 7h12z"/><path d="M17 9l-5 6M12 9l5 6"/>',
    "alerta": '<path d="M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/>',
    "check": '<path d="M5 12l5 5L20 7"/>',
    "cartao": '<rect x="2.5" y="5" width="19" height="14" rx="2.5"/><path d="M2.5 10h19"/>',
}


def svg_para_png(svg: str, destino: Path, largura: int) -> None:
    tmp = destino.with_suffix(".svg")
    tmp.write_text(svg, encoding="utf-8")
    subprocess.run(["rsvg-convert", "-w", str(largura), "-h", str(largura), "-o", str(destino), str(tmp)],
                   check=True)
    tmp.unlink()


def logo_base(tamanho: int) -> Image.Image:
    origem = ASSETS / "logo_origem.png"
    if origem.exists():
        img = Image.open(origem).convert("RGBA")
        return img.resize((tamanho, tamanho), Image.LANCZOS)
    tmp = ASSETS / "_logo_tmp.png"
    svg_para_png(LOGO_SVG, tmp, tamanho)
    img = Image.open(tmp).convert("RGBA")
    img.load()
    tmp.unlink()
    return img


def icone_app(logo: Image.Image) -> Image.Image:
    """Ícone do celular: a carteira num quadrado branco de cantos arredondados."""
    w = 512
    img = Image.new("RGBA", (w, w), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle([0, 0, w - 1, w - 1], radius=int(w * 7 / 32), fill=FUNDO_ICONE)
    lado = int(w * 0.78)
    menor = logo.resize((lado, lado), Image.LANCZOS)
    img.paste(menor, ((w - lado) // 2, (w - lado) // 2 - 10), menor)
    return img


def com_faixa_teste(img: Image.Image) -> Image.Image:
    img = img.copy()
    w, h = img.size
    d = ImageDraw.Draw(img)
    altura = int(h * 0.26)
    d.rectangle([0, h - altura, w, h], fill=AMBAR)
    f = ImageFont.truetype(str(FONTE), int(altura * 0.62))
    txt = "TESTE"
    bx = d.textbbox((0, 0), txt, font=f)
    d.text(((w - (bx[2] - bx[0])) / 2 - bx[0], h - altura + (altura - (bx[3] - bx[1])) / 2 - bx[1]),
           txt, fill="white", font=f)
    # cantos arredondados para a faixa acompanhar o ícone
    mascara = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mascara).rounded_rectangle([0, 0, w - 1, h - 1], radius=int(w * 7 / 32), fill=255)
    fundo = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fundo.paste(img, (0, 0), mascara)
    return fundo


def presplash(logo: Image.Image, teste: bool) -> Image.Image:
    w, h = 720, 720
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    lado = 300
    menor = logo.resize((lado, lado), Image.LANCZOS)
    img.paste(menor, ((w - lado) // 2, 150), menor)
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(str(FONTE), 52)
    txt = "Controle Financeiro"
    bx = d.textbbox((0, 0), txt, font=f)
    d.text(((w - (bx[2] - bx[0])) / 2, 490), txt, fill=TEXTO, font=f)
    if teste:
        f2 = ImageFont.truetype(str(FONTE), 30)
        t2 = "Versão de Teste"
        bx = d.textbbox((0, 0), t2, font=f2)
        largura = bx[2] - bx[0] + 40
        x0 = (w - largura) // 2
        d.rounded_rectangle([x0, 575, x0 + largura, 625], radius=25, fill="#FEF3C7")
        d.text((x0 + 20 - bx[0], 600 - (bx[3] + bx[1]) / 2), t2, fill="#92400E", font=f2)
    return img


def main():
    ICONES.mkdir(parents=True, exist_ok=True)
    logo = logo_base(512)
    logo.save(ASSETS / "logo.png")
    icone = icone_app(logo)
    icone.save(ASSETS / "icone_oficial.png")
    com_faixa_teste(icone).save(ASSETS / "icone_teste.png")
    presplash(logo, False).save(ASSETS / "abertura_oficial.png")
    presplash(logo, True).save(ASSETS / "abertura_teste.png")
    for nome, corpo in ICONES_SVG.items():
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#fff" '
               'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' + corpo + "</svg>")
        svg_para_png(svg, ICONES / f"{nome}.png", 96)
    print("Imagens geradas em", ASSETS)


if __name__ == "__main__":
    main()
