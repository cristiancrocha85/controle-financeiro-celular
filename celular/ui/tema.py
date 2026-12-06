"""Cores do app (claro e escuro), iguais às telas aprovadas, e detecção do tema do celular."""

from kivy.utils import get_color_from_hex as hexa

CLARO = {
    "fundo": "#F4F6F8", "card": "#FFFFFF", "card2": "#E5E7EB", "borda": "#E5E7EB", "separador": "#F1F3F5",
    "texto": "#111827", "fraco": "#4B5563", "fraco2": "#6B7280",
    "verde": "#15803D", "verde_txt": "#15803D", "verde_claro": "#DCFCE7",
    "azul": "#1D4ED8", "azul_claro": "#DBEAFE",
    "despesa": "#B91C1C", "despesa_claro": "#FEE2E2",
    "pendente": "#92400E", "pendente_claro": "#FEF3C7",
    "erro": "#B91C1C", "erro_claro": "#FEE2E2",
    "aviso": "#C2410C", "aviso_claro": "#FFF7ED",
    "tecla": "#FFFFFF", "nav": "#FFFFFF",
}

ESCURO = {
    "fundo": "#0F141A", "card": "#1A212B", "card2": "#232B36", "borda": "#2A3340", "separador": "#232B36",
    "texto": "#F3F4F6", "fraco": "#9CA3AF", "fraco2": "#8B93A1",
    "verde": "#15803D", "verde_txt": "#4ADE80", "verde_claro": "#14361F",
    "azul": "#93C5FD", "azul_claro": "#1E2A44",
    "despesa": "#F87171", "despesa_claro": "#3B1A1A",
    "pendente": "#FBBF24", "pendente_claro": "#3A2A0A",
    "erro": "#F87171", "erro_claro": "#3B1A1A",
    "aviso": "#FB923C", "aviso_claro": "#2A1C10",
    "tecla": "#1F2733", "nav": "#151B23",
}


class Tema:
    def __init__(self, escolha: str):
        self.escuro = (escolha == "escuro") or (escolha == "automatico" and celular_no_modo_escuro())
        self.hex = ESCURO if self.escuro else CLARO

    def __getitem__(self, chave):
        return hexa(self.hex[chave])

    def h(self, chave):
        return self.hex[chave]


def celular_no_modo_escuro() -> bool:
    """Lê o 'tema escuro' do Android. Fora do Android (ou se der erro): claro."""
    try:
        from jnius import autoclass
        atividade = autoclass("org.kivy.android.PythonActivity").mActivity
        modo = atividade.getResources().getConfiguration().uiMode
        return (modo & 0x30) == 0x20          # UI_MODE_NIGHT_MASK / UI_MODE_NIGHT_YES
    except Exception:
        return False


def pintar_barras_do_android(tema: Tema) -> None:
    """Barra de status e de navegação na cor do app (se o Android deixar)."""
    try:
        from android.runnable import run_on_ui_thread
        from jnius import autoclass
    except Exception:
        return

    @run_on_ui_thread
    def aplicar():
        try:
            Cor = autoclass("android.graphics.Color")
            View = autoclass("android.view.View")
            janela = autoclass("org.kivy.android.PythonActivity").mActivity.getWindow()
            janela.setStatusBarColor(Cor.parseColor(tema.h("fundo")))
            janela.setNavigationBarColor(Cor.parseColor(tema.h("nav")))
            flags = 0 if tema.escuro else (View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | 0x10)
            janela.getDecorView().setSystemUiVisibility(flags)
        except Exception:
            pass

    try:
        aplicar()
    except Exception:
        pass
