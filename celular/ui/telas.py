"""
As telas do app (iguais às aprovadas no canvas):
Início, Lançar (novo lançamento), Histórico, Corrigir e Ajustes.
"""

import threading
import webbrowser
from datetime import date, datetime, timedelta

from kivy.clock import mainthread
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.modalview import ModalView
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivy.utils import escape_markup, get_color_from_hex as hexa

from nucleo import armazenamento as arm
from nucleo import saldo
from nucleo.config import NOMES_SERVICO, NOMES_TEMA, PARCELAS, PASTA_REMOTA, SERVICOS, TEMAS, TESTE
from nucleo.fila import NOMES_TIPO, criar_lancamento
from nucleo.valores import data_br, formatar
from nucleo.versao import NOVIDADES, __version__

from .componentes import (Botao, BotaoIcone, Caixa, Campo, GrupoChips, Icone, PainelAtualizavel,
                          Segmentado, Teclado, Tocavel, caminho, fundo, rotulo, rotulo_linha)

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
         "outubro", "novembro", "dezembro"]


def esc(t):
    return escape_markup(str(t or ""))


def quando_texto(iso):
    """'agora', 'há 5 min', 'há 2 h', 'ontem 18:40'..."""
    if not iso:
        return "nunca"
    try:
        q = datetime.fromisoformat(str(iso)[:19])
    except ValueError:
        return str(iso)
    seg = (datetime.now() - q).total_seconds()
    if seg < 60:
        return "agora"
    if seg < 3600:
        return f"há {int(seg // 60)} min"
    if seg < 6 * 3600:
        return f"há {int(seg // 3600)} h"
    if q.date() == date.today():
        return f"hoje {q:%H:%M}"
    if q.date() == date.today() - timedelta(days=1):
        return f"ontem {q:%H:%M}"
    return f"{q:%d/%m %H:%M}"


def data_curta(iso):
    try:
        return f"{date.fromisoformat(str(iso)[:10]):%d/%m}"
    except (TypeError, ValueError):
        return ""


def titulo_dia(iso):
    try:
        d = date.fromisoformat(str(iso)[:10])
    except (TypeError, ValueError):
        return "SEM DATA"
    if d == date.today():
        return "HOJE"
    if d == date.today() - timedelta(days=1):
        return "ONTEM"
    return f"{d:%d/%m}"


def separador(t):
    sep = Widget(size_hint_y=None, height=dp(1))
    fundo(sep, t["separador"], 0)
    return sep


# ---------------------------------------------------------------------------
# Peças repetidas
# ---------------------------------------------------------------------------
def estilo_item(item, t):
    """(ícone, cor do ícone, fundo do ícone, cor do valor, valor com sinal)."""
    tipo = item.get("tipo")
    v = item.get("valor_centavos", 0)
    if tipo == "receita":
        return "seta_cima", t["verde_txt"], t["verde_claro"], t["verde_txt"], "+ " + formatar(v)
    if tipo == "despesa":
        return "seta_baixo", t["despesa"], t["despesa_claro"], t["despesa"], "− " + formatar(v)
    if tipo == "cartao":
        return "cartao", t["despesa"], t["despesa_claro"], t["despesa"], "− " + formatar(v)
    if tipo == "transferencia":
        return "transferir", t["azul"], t["azul_claro"], t["azul"], formatar(v)
    # correção
    if item.get("acao") == "excluir":
        return "lixeira", t["pendente"], t["pendente_claro"], t["pendente"], "excluir"
    return "editar", t["pendente"], t["pendente_claro"], t["pendente"], "→ " + formatar(v)


def situacao(item):
    """(texto, chave da cor do texto, chave do fundo ou None)."""
    if item.get("erro"):
        return "Recusado pelo PC", "erro", "erro_claro"
    if item.get("pendente"):
        if item.get("origem_item") == "fila":
            return "Na fila do celular", "pendente", "pendente_claro"
        return "Aguardando PC", "pendente", "pendente_claro"
    return "Confirmado", "fraco", None


def linha_lancamento(item, t, ao_tocar=None, com_data=False):
    linha = Tocavel(ao_tocar=ao_tocar, size_hint_y=None, height=dp(64), spacing=dp(12),
                    padding=(0, dp(10)))
    icone, cor_ic, fundo_ic, cor_valor, valor = estilo_item(item, t)
    if item.get("erro"):
        cor_valor = t["erro"]
    caixa_ic = BoxLayout(size_hint=(None, None), size=(dp(36), dp(36)), padding=dp(9),
                         pos_hint={"center_y": 0.5})
    fundo(caixa_ic, fundo_ic, dp(10))
    caixa_ic.add_widget(Icone(icone, cor_ic, 18))
    linha.add_widget(caixa_ic)

    textos = BoxLayout(orientation="vertical", spacing=dp(2))
    textos.add_widget(rotulo_linha(esc(item.get("descricao")) or "—", 14, t["texto"], negrito=True))
    sub = saldo.detalhe(item) if item.get("tipo") != "correcao" else "correção para o PC"
    if com_data and item.get("data"):
        sub = data_curta(item["data"]) + (f" · {sub}" if sub else "")
    textos.add_widget(rotulo_linha(esc(sub), 12, t["fraco"]))
    linha.add_widget(textos)

    direita = BoxLayout(orientation="vertical", size_hint_x=None, width=dp(128), spacing=dp(3))
    direita.add_widget(rotulo_linha(valor, 14, cor_valor, negrito=True, alinhar="right"))
    txt, cor_txt, cor_fundo = situacao(item)
    selo = rotulo_linha(txt, 11, t[cor_txt], negrito=bool(cor_fundo), alinhar="right")
    direita.add_widget(selo)
    linha.add_widget(direita)
    return linha


def selo_teste(t):
    """Selo 'Versão de Teste' (só existe no app de teste)."""
    caixa = BoxLayout(size_hint=(None, None), height=dp(20), padding=(dp(8), 0))
    fundo(caixa, t["pendente_claro"], dp(10))
    lb = rotulo_linha("Versão de Teste", 11, t["pendente"], negrito=True, alinhar="center")
    caixa.add_widget(lb)
    lb.texture_update()
    caixa.width = lb.texture_size[0] + dp(18)
    return caixa


def navegacao(app, atual):
    t = app.tema
    nav = GridLayout(cols=4, size_hint_y=None, height=dp(72), padding=(dp(8), dp(6)))
    fundo(nav, t["nav"], 0)

    def item(nome, icone, destino):
        cor = t["verde_txt"] if atual == destino else t["fraco"]
        caixa = Tocavel(ao_tocar=lambda: app.ir(destino), orientation="vertical", spacing=dp(2))
        caixa.add_widget(Widget())
        if destino == "novo":
            b = BoxLayout(size_hint=(None, None), size=(dp(44), dp(40)), padding=dp(9),
                          pos_hint={"center_x": 0.5})
            fundo(b, t["verde"], dp(14))
            b.add_widget(Icone("mais", (1, 1, 1, 1), 22))
            caixa.add_widget(b)
        else:
            caixa.add_widget(Icone(icone, cor, 24, pos_hint={"center_x": 0.5}))
        caixa.add_widget(rotulo_linha(nome, 11, cor, negrito=atual == destino, alinhar="center",
                                      size_hint_y=None, height=dp(16)))
        caixa.add_widget(Widget())
        return caixa

    nav.add_widget(item("Início", "inicio", "inicio"))
    nav.add_widget(item("Lançar", "mais", "novo"))
    nav.add_widget(item("Histórico", "historico", "historico"))
    nav.add_widget(item("Ajustes", "config", "config"))
    return nav


def topo_com_voltar(app, titulo, voltar_para):
    t = app.tema
    topo = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(4), padding=(dp(4), dp(4), dp(16), dp(4)))
    topo.add_widget(BotaoIcone("voltar", t["texto"], ao_tocar=lambda: app.ir(voltar_para), area=44,
                               pos_hint={"center_y": 0.5}))
    topo.add_widget(rotulo_linha(titulo, 18, t["texto"], negrito=True))
    if TESTE:
        topo.add_widget(rotulo_linha("TESTE", 11, t["pendente"], negrito=True, alinhar="right",
                                     size_hint_x=None, width=dp(50)))
    return topo


def rotulo_secao(texto, t):
    return rotulo(texto.upper(), 12, t["fraco"], negrito=True, altura=24)


class Pergunta(ModalView):
    """Caixa com uma pergunta e botões."""

    def __init__(self, tema, titulo, texto, botoes, **kw):
        super().__init__(size_hint=(0.9, None), auto_dismiss=False, background_color=(0, 0, 0, 0),
                         overlay_color=(0, 0, 0, 0.55), **kw)
        caixa = Caixa(tema["card"], 18, padding=dp(18), spacing=dp(10))
        caixa.add_widget(rotulo(titulo, 17, tema["texto"], negrito=True))
        if texto:
            caixa.add_widget(rotulo(texto, 14, tema["fraco"]))
        for (rot, acao, estilo) in botoes:
            cores = {"principal": (tema["verde"], (1, 1, 1, 1)),
                     "perigo": (tema["erro_claro"], tema["erro"]),
                     "normal": (tema["card2"], tema["texto"])}[estilo]

            def tocar(a=acao):
                self.dismiss()
                if a:
                    a()
            caixa.add_widget(Botao(rot, ao_tocar=tocar, cor_fundo=cores[0], cor_texto=cores[1]))
        caixa.bind(height=lambda w, h: setattr(self, "height", h))
        self.add_widget(caixa)


# Cor do quadradinho de cada banco (o resto fica cinza)
CORES_BANCO = {"nubank": "#820AD1", "inter": "#C2410C", "itaú": "#EC7000", "itau": "#EC7000",
               "bradesco": "#CC092F", "santander": "#CC0000", "caixa": "#005CA9", "c6": "#242424",
               "bb": "#0038A8", "banco do brasil": "#0038A8", "carteira": "#4B5563"}


def selo_banco(nome):
    primeira = (nome or "?").split("·")[0].strip()
    cor = "#4B5563"
    for chave, c in CORES_BANCO.items():
        if primeira.lower().startswith(chave):
            cor = c
            break
    letras = (primeira[:2] if len(primeira) >= 2 else primeira or "?").capitalize()
    caixa = BoxLayout(size_hint=(None, None), size=(dp(30), dp(30)), pos_hint={"center_y": 0.5})
    fundo(caixa, hexa(cor), dp(8))
    caixa.add_widget(rotulo_linha(letras, 12, (1, 1, 1, 1), negrito=True, alinhar="center"))
    return caixa


# ---------------------------------------------------------------------------
# Início
# ---------------------------------------------------------------------------
class TelaInicio(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="inicio", **kw)
        self.app = app
        raiz = BoxLayout(orientation="vertical")
        self.painel = PainelAtualizavel(app.tema, ao_atualizar=lambda: app.sincronizar(manual=True))
        raiz.add_widget(self.painel)
        raiz.add_widget(navegacao(app, "inicio"))
        self.add_widget(raiz)

    def atualizar(self):
        app, t = self.app, self.app.tema
        v = app.visao
        c = self.painel.conteudo
        c.clear_widgets()

        # cabeçalho: ícone, nome, selo de teste e botão de sincronizar
        topo = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(12))
        topo.add_widget(Image(source=caminho("logo.png"), size_hint=(None, None), size=(dp(40), dp(40)),
                              pos_hint={"center_y": 0.5}, fit_mode="contain"))
        nome = BoxLayout(orientation="vertical", spacing=dp(2))
        nome.add_widget(Widget())
        nome.add_widget(rotulo_linha("Controle Financeiro", 18, t["texto"], negrito=True, size_hint_y=None,
                                     height=dp(24)))
        if TESTE:
            nome.add_widget(selo_teste(t))
        nome.add_widget(Widget())
        topo.add_widget(nome)
        servico = app.config_app.servico
        if servico != "nenhum":
            ok = app.nuvem.conectado() and not app.ultimo_erro
            texto = quando_texto(app.ultima_sinc) if ok else "sem conexão"
            chip = Botao(texto, icone="nuvem_ok" if ok else "nuvem_off", tam_icone=16, tam_texto=12,
                         cor_fundo=t["card"], cor_texto=t["verde_txt"] if ok else t["pendente"],
                         raio=12, altura=40, size_hint_x=None, width=dp(110), padding=(dp(6), 0),
                         spacing=dp(4), pos_hint={"center_y": 0.5}, borda=t["borda"],
                         ao_tocar=lambda: app.sincronizar(manual=True))
            chip.rotulo.bind(texture_size=lambda w, val, ch=chip: setattr(ch, "width", val[0] + dp(42)))
            topo.add_widget(chip)
        c.add_widget(topo)

        aviso = app.aviso_conexao()
        if aviso:
            caixa = Caixa(t["pendente_claro"], 14, padding=dp(14), spacing=dp(10))
            caixa.add_widget(rotulo(aviso, 14, t["pendente"]))
            caixa.add_widget(Botao("Abrir Ajustes", ao_tocar=lambda: app.ir("config"),
                                   cor_fundo=t["card"], cor_texto=t["texto"], altura=44))
            c.add_widget(caixa)
        if app.ultimo_erro and servico != "nenhum":
            c.add_widget(rotulo(esc(app.ultimo_erro), 12, t["erro"]))

        # saldo
        card = Caixa(t["card"], 18, borda=t["borda"], padding=dp(18), spacing=dp(6))
        card.add_widget(rotulo("Saldo previsto" if v["n_pendentes"] else "Saldo total", 13, t["fraco"]))
        if not v["tem_resumo"] and not v["n_pendentes"]:
            card.add_widget(rotulo("Sem dados do PC ainda", 22, t["texto"], negrito=True))
            card.add_widget(rotulo("Abra o Controle Financeiro no PC com a sincronização ligada e puxe "
                                   "esta tela para baixo.", 13, t["fraco"]))
        else:
            card.add_widget(rotulo(formatar(v["saldo_total"]), 32, t["texto"], negrito=True))
            linha = BoxLayout(size_hint_y=None, height=dp(24), spacing=dp(8))
            if v["n_pendentes"] and v["diferenca"]:
                pil = BoxLayout(size_hint_x=None, padding=(dp(8), 0))
                fundo(pil, t["pendente_claro"], dp(8))
                lb = rotulo_linha(f"{formatar(v['diferenca'], com_sinal=True)} ainda não sincronizado", 12,
                                  t["pendente"], negrito=True)
                pil.add_widget(lb)
                lb.texture_update()
                pil.width = lb.texture_size[0] + dp(16)
                linha.add_widget(pil)
            elif v["n_pendentes"]:
                linha.add_widget(rotulo_linha(f"{v['n_pendentes']} lançamento(s) aguardando o PC", 12,
                                              t["pendente"], negrito=True))
            else:
                linha.add_widget(rotulo_linha(f"PC atualizou {quando_texto(v['gerado_em'])}", 12, t["fraco"]))
            if v["n_pendentes"] and v["tem_resumo"]:
                linha.add_widget(rotulo_linha(f"PC: {formatar(v['saldo_pc'])}", 12, t["fraco"],
                                              alinhar="right"))
            card.add_widget(linha)
        c.add_widget(card)

        # contas
        lista = Caixa(t["card"], 18, borda=t["borda"], padding=(dp(16), dp(4)))
        for i, conta in enumerate(v["contas"]):
            if i:
                lista.add_widget(separador(t))
            ln = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(10))
            ln.add_widget(selo_banco(conta["nome"]))
            ln.add_widget(rotulo_linha(esc(conta["nome"]), 14, t["texto"]))
            cor = t["pendente"] if conta["pendente"] else t["texto"]
            ln.add_widget(rotulo_linha(formatar(conta["saldo"]) + (" •" if conta["pendente"] else ""), 14, cor,
                                       negrito=True, alinhar="right", size_hint_x=None, width=dp(130)))
            lista.add_widget(ln)
        c.add_widget(lista)

        # cartões
        for cartao in v["cartoes"]:
            if not (cartao["fatura"] or cartao["limite"] or cartao["pendente"]):
                continue
            cx = Caixa(t["card"], 18, borda=t["borda"], padding=(dp(16), dp(14)), spacing=dp(8))
            l1 = BoxLayout(size_hint_y=None, height=dp(24), spacing=dp(8))
            l1.add_widget(Icone("cartao", t["texto"], 18, pos_hint={"center_y": 0.5}))
            l1.add_widget(rotulo_linha(f"Fatura {esc(cartao['nome'])}", 14, t["texto"], negrito=True))
            cor = t["pendente"] if cartao["pendente"] else t["texto"]
            l1.add_widget(rotulo_linha(formatar(cartao["fatura"]), 15, cor, negrito=True, alinhar="right",
                                       size_hint_x=None, width=dp(120)))
            cx.add_widget(l1)
            if cartao["limite"]:
                pct = max(0, min(100, int(cartao["fatura"] * 100 / cartao["limite"])))
                barra = BoxLayout(size_hint_y=None, height=dp(6))
                fundo(barra, t["card2"], dp(3))
                cheio = Widget(size_hint_x=max(pct, 1) / 100)
                fundo(cheio, t["verde"], dp(3))
                barra.add_widget(cheio)
                barra.add_widget(Widget(size_hint_x=max(100 - pct, 0.01) / 100))
                cx.add_widget(barra)
            l3 = BoxLayout(size_hint_y=None, height=dp(18))
            datas = []
            if cartao.get("fechamento"):
                datas.append(f"Fecha {data_curta(cartao['fechamento'])}")
            if cartao.get("vencimento"):
                datas.append(f"vence {data_curta(cartao['vencimento'])}")
            l3.add_widget(rotulo_linha(" · ".join(datas) or "Fatura atual", 12, t["fraco"]))
            if cartao["limite"]:
                l3.add_widget(rotulo_linha(f"{pct}% do limite", 12, t["fraco"], alinhar="right"))
            cx.add_widget(l3)
            c.add_widget(cx)

        # avisos (contas a vencer, vindos do PC)
        if v["avisos"]:
            c.add_widget(rotulo("Avisos", 13, t["fraco"], negrito=True, altura=22))
            for av in v["avisos"][:6]:
                c.add_widget(self._aviso(av, t))

    def _aviso(self, av, t):
        venc = av.get("vencimento")
        texto_venc = ""
        urgente = False
        try:
            d = date.fromisoformat(str(venc)[:10])
            dias = (d - date.today()).days
            urgente = dias <= 1
            if dias < 0:
                texto_venc = "venceu " + f"{d:%d/%m}"
            elif dias == 0:
                texto_venc = "vence hoje"
            elif dias == 1:
                texto_venc = "vence amanhã"
            else:
                texto_venc = f"vence {d:%d/%m}"
        except (TypeError, ValueError):
            pass
        if urgente:
            cx = Caixa(t["aviso_claro"], 12, padding=(dp(12), 0), altura=44, orientation="horizontal",
                       spacing=dp(10))
            cx.add_widget(Icone("alerta", t["aviso"], 18, pos_hint={"center_y": 0.5}))
        else:
            cx = Caixa(t["card"], 12, borda=t["borda"], padding=(dp(12), 0), altura=44,
                       orientation="horizontal", spacing=dp(10))
            cx.add_widget(Icone("relogio", t["fraco"], 18, pos_hint={"center_y": 0.5}))
        desc = esc(av.get("descricao") or "Conta")
        cx.add_widget(rotulo_linha(f"{desc}" + (f" · {texto_venc}" if texto_venc else ""), 13, t["texto"]))
        if av.get("valor_centavos"):
            cx.add_widget(rotulo_linha(formatar(int(av["valor_centavos"])), 13, t["texto"], negrito=True,
                                       alinhar="right", size_hint_x=None, width=dp(100)))
        return cx


# ---------------------------------------------------------------------------
# Lançar
# ---------------------------------------------------------------------------
class TelaNovo(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="novo", **kw)
        self.app = app
        t = app.tema
        raiz = BoxLayout(orientation="vertical", padding=(0, 0, 0, dp(12)), spacing=dp(8))
        raiz.add_widget(topo_com_voltar(app, "Novo lançamento", "inicio"))
        corpo = BoxLayout(orientation="vertical", padding=(dp(16), 0), spacing=dp(10))

        self.seg = Segmentado([("despesa", "Despesa"), ("receita", "Receita"),
                               ("transferencia", "Transf."), ("cartao", "Cartão")], t, self.mudar_tipo)
        corpo.add_widget(self.seg)

        rol = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.form = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8), padding=(0, dp(4)))
        self.form.bind(minimum_height=self.form.setter("height"))
        rol.add_widget(self.form)
        corpo.add_widget(rol)

        self.teclado = Teclado(t, self._valor_mudou, altura_tecla=44)
        corpo.add_widget(self.teclado)
        corpo.add_widget(Botao("Salvar lançamento", ao_tocar=self.salvar, cor_fundo=t["verde"],
                               cor_texto=(1, 1, 1, 1), altura=52, raio=14, tam_texto=16))
        raiz.add_widget(corpo)
        self.add_widget(raiz)

        # peças do formulário (montadas uma vez; mudar_tipo escolhe quais aparecem)
        self.valor_card = Caixa(t["card"], 16, borda=t["borda"], padding=(dp(14), dp(8)), spacing=dp(2))
        self.valor_card.add_widget(rotulo("Valor", 12, t["fraco"], alinhar="center"))
        self.lb_valor = rotulo(formatar(0), 34, t["texto"], negrito=True, alinhar="center")
        self.valor_card.add_widget(self.lb_valor)
        self.valor_card.add_widget(rotulo("Digite só os números: 8500 vira 85,00", 11, t["fraco2"],
                                          alinhar="center"))
        self.linha_data = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        self.data = Campo(t, text=data_br(date.today()), hint_text="dd/mm/aaaa")
        self.linha_data.add_widget(self.data)
        for rot, dias in (("Hoje", 0), ("Ontem", 1)):
            self.linha_data.add_widget(Botao(rot, cor_fundo=t["card2"], cor_texto=t["texto"], tam_texto=13,
                                             altura=46, raio=12, size_hint_x=None, width=dp(72),
                                             ao_tocar=lambda d=dias: self._data(d)))
        self.desc = Campo(t, hint_text="Descrição (ex.: mercado, aluguel)")
        self.tipo = "despesa"
        self.grupos = {}
        self.seg.escolher("despesa")
        self.mudar_tipo("despesa")

    def _data(self, dias):
        self.data.text = data_br(date.today() - timedelta(days=dias))

    def _valor_mudou(self, centavos):
        self.lb_valor.text = formatar(centavos)

    def _cor_valor(self):
        t = self.app.tema
        return {"despesa": t["despesa"], "cartao": t["despesa"], "receita": t["verde_txt"],
                "transferencia": t["azul"]}[self.tipo]

    def _grupo(self, chave, titulo, opcoes, inicial=None, ao_mudar=None):
        t = self.app.tema
        g = GrupoChips(opcoes, t, ao_mudar=ao_mudar)
        if opcoes:
            g.escolher(inicial if inicial in opcoes else opcoes[0])
        self.grupos[chave] = g
        self.form.add_widget(rotulo(titulo, 13, t["fraco"], negrito=True))
        self.form.add_widget(g)
        return g

    def mudar_tipo(self, tipo):
        """Monta o formulário do tipo escolhido, guardando o que já estava marcado."""
        v = self.app.visao
        antes = {k: g.valor for k, g in self.grupos.items()}
        self.tipo = tipo
        self.grupos = {}
        self.form.clear_widgets()
        self.form.add_widget(self.valor_card)
        self.lb_valor.color = self._cor_valor()
        contas = v["nomes_contas"]
        if tipo in ("despesa", "receita"):
            self._grupo("conta", "Conta", contas, antes.get("conta"))
            cats = v["categorias_despesa"] if tipo == "despesa" else v["categorias_receita"]
            self._grupo("categoria", "Categoria", cats, antes.get("categoria") if tipo == "despesa" else None)
            self._grupo("forma", "Forma de pagamento", v["formas"], antes.get("forma"))
        elif tipo == "transferencia":
            de = self._grupo("de", "De", contas, antes.get("conta"), ao_mudar=self._de_mudou)
            para_ini = next((c for c in contas if c != de.valor), None)
            self._grupo("para", "Para", contas, para_ini)
        else:
            self._grupo("cartao", "Cartão", v["nomes_cartoes"])
            self._grupo("parcelas", "Parcelas", PARCELAS)
            self._grupo("categoria", "Categoria", v["categorias_despesa"], antes.get("categoria"))
        self.form.add_widget(rotulo("Data", 13, self.app.tema["fraco"], negrito=True))
        self.form.add_widget(self.linha_data)
        self.form.add_widget(rotulo("Descrição", 13, self.app.tema["fraco"], negrito=True))
        self.form.add_widget(self.desc)

    def _de_mudou(self, de):
        para = self.grupos.get("para")
        if para is not None and para.valor == de:
            outra = next((c for c in para.chips if c != de), None)
            if outra:
                para.escolher(outra)

    def preparar(self):
        """Chamado ao abrir a tela: recarrega as listas (podem ter vindo do PC)."""
        if not self.data.text:
            self._data(0)
        self.mudar_tipo(self.tipo)

    def salvar(self):
        app = self.app
        if app.config_app.servico == "nenhum":
            app.avisar("Sincronização desligada", "Escolha OneDrive ou Dropbox nos Ajustes para poder lançar.")
            return
        g = {k: x.valor for k, x in self.grupos.items()}
        try:
            lanc = criar_lancamento(self.tipo, self.teclado.centavos, self.data.text, self.desc.text,
                                    categoria=g.get("categoria"), conta=g.get("conta"), forma=g.get("forma"),
                                    de=g.get("de"), para=g.get("para"), cartao=g.get("cartao"),
                                    parcelas=g.get("parcelas", 1))
        except ValueError as e:
            app.avisar("Falta alguma coisa", str(e))
            return
        app.fila.adicionar(lanc)
        self.teclado.limpar()
        self.desc.text = ""
        self._data(0)
        app.mensagem(f"{NOMES_TIPO[lanc['tipo']]} salva: {formatar(lanc['valor_centavos'])}"
                     if lanc["tipo"] in ("despesa", "receita", "transferencia")
                     else f"Compra salva: {formatar(lanc['valor_centavos'])}")
        app.ir("inicio")
        app.atualizar_telas()
        app.sincronizar()


# ---------------------------------------------------------------------------
# Histórico
# ---------------------------------------------------------------------------
class TelaHistorico(Screen):
    FILTROS = ("todos", "aguardando", "recusados")

    def __init__(self, app, **kw):
        super().__init__(name="historico", **kw)
        self.app = app
        self.filtro = "todos"
        raiz = BoxLayout(orientation="vertical")
        self.painel = PainelAtualizavel(app.tema, ao_atualizar=lambda: app.sincronizar(manual=True))
        raiz.add_widget(self.painel)
        raiz.add_widget(navegacao(app, "historico"))
        self.add_widget(raiz)

    def _filtrar(self, nome):
        self.filtro = {"Todos": "todos"}.get(nome, "aguardando" if nome.startswith("Aguardando")
                                              else "recusados")
        self.atualizar()

    def atualizar(self):
        app, t, v = self.app, self.app.tema, self.app.visao
        c = self.painel.conteudo
        c.clear_widgets()
        topo = BoxLayout(size_hint_y=None, height=dp(34))
        topo.add_widget(rotulo_linha("Histórico", 22, t["texto"], negrito=True))
        hoje = date.today()
        topo.add_widget(rotulo_linha(f"{MESES[hoje.month - 1].capitalize()} {hoje.year}", 13, t["fraco"],
                                     alinhar="right"))
        c.add_widget(topo)

        n_aguard = sum(1 for x in v["lancamentos"] if x.get("pendente") and not x.get("erro"))
        nomes = ["Todos", f"Aguardando PC · {n_aguard}", f"Recusados · {v['n_erros']}"]
        filtros = GrupoChips(nomes, t, ao_mudar=self._filtrar)
        filtros.escolher(nomes[self.FILTROS.index(self.filtro)])
        c.add_widget(filtros)

        grade = GridLayout(cols=2, spacing=dp(10), size_hint_y=None, height=dp(62))
        for nome, valor, cor in (("Entradas do mês", formatar(v["entradas_mes"], com_sinal=True), t["verde_txt"]),
                                 ("Saídas do mês", formatar(-v["saidas_mes"]), t["despesa"])):
            cx = Caixa(t["card"], 14, borda=t["borda"], padding=(dp(12), dp(8)), altura=62)
            cx.add_widget(rotulo_linha(nome, 12, t["fraco"]))
            cx.add_widget(rotulo_linha(valor, 16, cor, negrito=True))
            grade.add_widget(cx)
        c.add_widget(grade)

        if v["n_erros"] and self.filtro != "aguardando":
            av = Caixa(t["erro_claro"], 12, padding=dp(12))
            av.add_widget(rotulo(f"{v['n_erros']} lançamento(s) recusado(s) pelo PC. Eles não entram no saldo. "
                                 "Abra o programa no PC para ver o motivo; toque no item para tirar o aviso.",
                                 12, t["erro"]))
            c.add_widget(av)

        itens = v["lancamentos"]
        if self.filtro == "aguardando":
            itens = [x for x in itens if x.get("pendente") and not x.get("erro")]
        elif self.filtro == "recusados":
            itens = [x for x in itens if x.get("erro")]
        if not itens:
            c.add_widget(rotulo("Nada por aqui.", 14, t["fraco"], altura=60, alinhar="center"))
            return
        com_correcao = {x.get("alvo_id") for x in v["lancamentos"]
                        if x.get("tipo") == "correcao" and not x.get("erro")}
        dia_atual = None
        bloco = None
        for item in itens[:200]:
            dia = (item.get("data") or "")[:10]
            if dia != dia_atual or bloco is None:
                dia_atual = dia
                c.add_widget(rotulo_secao(titulo_dia(dia), t))
                bloco = Caixa(t["card"], 16, borda=t["borda"], padding=(dp(14), 0))
                c.add_widget(bloco)
            else:
                bloco.add_widget(separador(t))
            if item.get("erro"):
                acao = (lambda it=item: self.remover_erro(it))
            elif item.get("id") in com_correcao:
                acao = (lambda: app.avisar("Correção já enviada", "Este lançamento já tem uma correção "
                                           "esperando o PC. Espere o PC sincronizar para corrigir de novo."))
            elif item.get("tipo") != "correcao":
                acao = (lambda it=item: app.abrir_correcao(it))
            else:
                acao = None
            bloco.add_widget(linha_lancamento(item, t, ao_tocar=acao))

    def remover_erro(self, item):
        app = self.app
        app.perguntar("Recusado pelo PC",
                      "O PC não conseguiu aplicar este lançamento (veja o motivo no programa do PC). Ele não "
                      "entrou no saldo. Quer tirar o aviso daqui?",
                      [("Tirar o aviso", lambda: (app.fila.enviados.esquecer(item["id"]), app.atualizar_telas()),
                        "principal"),
                       ("Manter", None, "normal")])


# ---------------------------------------------------------------------------
# Corrigir (tela inteira, com a previsão até o PC sincronizar)
# ---------------------------------------------------------------------------
class TelaCorrigir(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="corrigir", **kw)
        self.app = app
        t = app.tema
        self.item = None
        self.excluir = False
        self._confirmar = False
        raiz = BoxLayout(orientation="vertical", padding=(0, 0, 0, dp(12)), spacing=dp(8))
        raiz.add_widget(topo_com_voltar(app, "Corrigir lançamento", "historico"))
        corpo = BoxLayout(orientation="vertical", padding=(dp(16), 0), spacing=dp(10))
        self.seg = Segmentado([("corrigir", "Corrigir valor"), ("excluir", "Excluir")], t, self._modo)
        corpo.add_widget(self.seg)
        rol = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.c = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10), padding=(0, dp(2)))
        self.c.bind(minimum_height=self.c.setter("height"))
        rol.add_widget(self.c)
        corpo.add_widget(rol)
        self.teclado = Teclado(t, self._valor_mudou, altura_tecla=42)
        self.area_teclado = BoxLayout(orientation="vertical", size_hint_y=None, height=self.teclado.height)
        self.area_teclado.add_widget(self.teclado)
        corpo.add_widget(self.area_teclado)
        self.bt_salvar = Botao("Salvar correção", ao_tocar=self.salvar, cor_fundo=t["verde"],
                               cor_texto=(1, 1, 1, 1), altura=52, raio=14, tam_texto=16)
        corpo.add_widget(self.bt_salvar)
        corpo.add_widget(Botao("Cancelar", ao_tocar=lambda: app.ir("historico"), cor_texto=t["fraco"],
                               altura=40, negrito=False))
        raiz.add_widget(corpo)
        self.add_widget(raiz)

    def abrir(self, item):
        self.item = item
        self._confirmar = False
        self.seg.escolher("corrigir")
        self.teclado.definir(item.get("valor_centavos", 0))
        self._modo("corrigir")

    def _modo(self, modo):
        t = self.app.tema
        self.excluir = modo == "excluir"
        self._confirmar = False
        self.area_teclado.opacity = 0 if self.excluir else 1
        self.area_teclado.height = 0 if self.excluir else self.teclado.height
        self.area_teclado.disabled = self.excluir
        self.bt_salvar.rotulo.text = "Excluir lançamento" if self.excluir else "Salvar correção"
        cor = t["erro"] if self.excluir else t["verde"]
        self.bt_salvar._rgba = list(cor)
        self.bt_salvar._cor.rgba = cor
        self.montar()

    def _valor_mudou(self, _centavos):
        if self.item is not None:
            self.montar()

    def montar(self):
        app, t, item = self.app, self.app.tema, self.item
        if item is None:
            return
        c = self.c
        c.clear_widgets()
        cart = Caixa(t["card"], 14, borda=t["borda"], padding=(dp(14), 0))
        cart.add_widget(linha_lancamento(item, t, com_data=True))
        c.add_widget(cart)

        if not self.excluir:
            box = Caixa(t["card"], 14, borda=t["verde_txt"], padding=(dp(14), dp(6)), spacing=dp(0))
            box.add_widget(rotulo("Valor certo", 12, t["fraco"], alinhar="center"))
            box.add_widget(rotulo(formatar(self.teclado.centavos), 28, t["texto"], negrito=True, alinhar="center"))
            c.add_widget(box)

        # previsão até o PC sincronizar
        prev = saldo.previsao_correcao(app.visao, item, self.excluir, self.teclado.centavos)
        pv = Caixa(t["card"], 16, borda=t["borda"], padding=dp(14), spacing=dp(8))
        cab = BoxLayout(size_hint_y=None, height=dp(22), spacing=dp(8))
        cab.add_widget(Icone("relogio", t["pendente"], 18, pos_hint={"center_y": 0.5}))
        cab.add_widget(rotulo_linha("Previsão até o PC sincronizar", 14, t["texto"], negrito=True))
        pv.add_widget(cab)
        grade = GridLayout(cols=3, size_hint_y=None, row_default_height=dp(24), row_force_default=True,
                           spacing=(dp(8), dp(2)))
        for txt in ("", "Agora", "Previsto"):
            grade.add_widget(rotulo_linha(txt, 11, t["fraco"], alinhar="right" if txt else "left"))
        for nome, agora, previsto in prev["linhas"]:
            grade.add_widget(rotulo_linha(esc(nome), 13, t["texto"]))
            grade.add_widget(rotulo_linha(formatar(agora), 13, t["fraco"], alinhar="right"))
            grade.add_widget(rotulo_linha(formatar(previsto), 13, t["pendente"], negrito=True, alinhar="right"))
        grade.height = dp(26) * (len(prev["linhas"]) + 1)
        pv.add_widget(grade)
        dif = prev["diferenca_total"] or prev["diferenca_fatura"]
        onde = "no saldo" if prev["diferenca_total"] else "na fatura"
        pv.add_widget(rotulo(f"Diferença {onde}: [b]{formatar(dif, com_sinal=True)}[/b]. Os valores previstos "
                             "aparecem em âmbar até o PC confirmar.", 12, t["fraco"]))
        c.add_widget(pv)

        if item.get("origem_item") == "fila":
            nota = "Este lançamento ainda não saiu do celular: a correção troca o próprio lançamento antes do envio."
        elif item.get("origem_item") == "enviado":
            nota = "Este lançamento já foi enviado, mas o PC ainda não importou. A correção vai logo atrás dele."
        else:
            nota = "O PC aplica a correção na próxima vez que abrir com a sincronização ligada."
        c.add_widget(rotulo(nota, 12, t["fraco"]))

    def salvar(self):
        app = self.app
        if self.excluir and not self._confirmar:
            self._confirmar = True
            self.bt_salvar.rotulo.text = "Toque de novo para excluir"
            return
        try:
            app.corrigir(self.item, excluir=self.excluir, valor_certo=self.teclado.centavos)
        except ValueError as e:
            app.avisar("Não deu para corrigir", str(e))
            return
        app.ir("historico")


# ---------------------------------------------------------------------------
# Ajustes
# ---------------------------------------------------------------------------
class TelaConfig(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="config", **kw)
        self.app = app
        self._cancelar_login = False
        raiz = BoxLayout(orientation="vertical")
        rol = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.c = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10),
                           padding=(dp(16), dp(16), dp(16), dp(24)))
        self.c.bind(minimum_height=self.c.setter("height"))
        rol.add_widget(self.c)
        raiz.add_widget(rol)
        raiz.add_widget(navegacao(app, "config"))
        self.add_widget(raiz)
        self.instrucao = ""

    def on_leave(self, *_):
        self._cancelar_login = True

    def atualizar(self, instrucao=None):
        app, t = self.app, self.app.tema
        if instrucao is not None:
            self.instrucao = instrucao
        c = self.c
        c.clear_widgets()
        c.add_widget(rotulo("Ajustes", 22, t["texto"], negrito=True, altura=34))

        # Sincronização
        c.add_widget(rotulo_secao("Sincronização", t))
        sec = Caixa(t["card"], 16, borda=t["borda"], padding=dp(14), spacing=dp(10))
        servicos = GrupoChips([NOMES_SERVICO[s] for s in SERVICOS], t,
                              ao_mudar=lambda nome: self.escolher(
                                  {v: k for k, v in NOMES_SERVICO.items()}[nome]))
        servicos.escolher(NOMES_SERVICO[app.config_app.servico])
        sec.add_widget(servicos)
        s = app.config_app.servico
        if s == "nenhum":
            sec.add_widget(rotulo("Sincronização desligada. O app não deixa lançar.", 13, t["fraco"]))
        else:
            con = app.nuvem.conectado()
            sec.add_widget(rotulo(f"{NOMES_SERVICO[s]}: [b]{'conectado' if con else 'não conectado'}[/b]",
                                  14, t["verde_txt"] if con else t["pendente"]))
            sec.add_widget(Botao("Conectar de novo" if con else "Conectar", ao_tocar=self.conectar,
                                 cor_fundo=t["verde"], cor_texto=(1, 1, 1, 1), altura=46))
            if self.instrucao:
                sec.add_widget(rotulo(self.instrucao, 13, t["texto"]))
            if s == "dropbox" and not con:
                self.codigo = Campo(t, hint_text="Cole aqui o código do Dropbox")
                sec.add_widget(self.codigo)
                sec.add_widget(Botao("Confirmar código", ao_tocar=self.confirmar_dropbox,
                                     cor_fundo=t["card2"], cor_texto=t["texto"], altura=44))
            if con:
                sec.add_widget(Botao("Sair da conta", ao_tocar=self.sair_conta, cor_fundo=t["card2"],
                                     cor_texto=t["texto"], altura=44))
        sec.add_widget(rotulo(f"Pasta na nuvem: /{PASTA_REMOTA}", 12, t["fraco"]))
        c.add_widget(sec)

        # Envio
        c.add_widget(rotulo_secao("Envio", t))
        env = Caixa(t["card"], 16, borda=t["borda"], padding=dp(14), spacing=dp(8))
        for nome, valor, cor in (("Na fila do celular", str(app.fila.quantidade()), t["texto"]),
                                 ("Enviados, aguardando o PC", str(app.fila.enviados.quantidade()), t["pendente"]),
                                 ("Último resumo do PC", quando_texto(app.visao.get("gerado_em")), t["texto"]),
                                 ("Última sincronização", quando_texto(app.ultima_sinc), t["texto"])):
            ln = BoxLayout(size_hint_y=None, height=dp(24))
            ln.add_widget(rotulo_linha(nome, 14, t["texto"]))
            ln.add_widget(rotulo_linha(valor, 14, cor, negrito=True, alinhar="right", size_hint_x=None,
                                       width=dp(110)))
            env.add_widget(ln)
        env.add_widget(Botao("Enviar e atualizar agora", ao_tocar=lambda: app.sincronizar(manual=True),
                             cor_fundo=t["verde"], cor_texto=(1, 1, 1, 1), altura=46))
        c.add_widget(env)

        # Versão do app
        c.add_widget(rotulo_secao("Versão do app", t))
        sec_v = Caixa(t["card"], 16, borda=t["borda"], padding=dp(14), spacing=dp(8))
        sec_v.add_widget(rotulo(f"Você está na versão {__version__}. Ao abrir, o app procura versão nova "
                                "sozinho.", 13, t["texto"]))
        sec_v.add_widget(Botao("Procurar atualização", ao_tocar=lambda: app.procurar_atualizacao(manual=True),
                               cor_fundo=t["card2"], cor_texto=t["texto"], altura=44))
        c.add_widget(sec_v)

        # Aparência
        c.add_widget(rotulo_secao("Aparência", t))
        sec2 = Caixa(t["card"], 16, borda=t["borda"], padding=dp(14), spacing=dp(8))
        temas = GrupoChips([NOMES_TEMA[x] for x in TEMAS], t,
                           ao_mudar=lambda nome: app.mudar_tema({v: k for k, v in NOMES_TEMA.items()}[nome]))
        temas.escolher(NOMES_TEMA[app.config_app.tema])
        sec2.add_widget(temas)
        sec2.add_widget(rotulo("Automático segue o tema do celular.", 12, t["fraco"]))
        c.add_widget(sec2)

        # Novidades
        nov = NOVIDADES.get(__version__)
        if nov:
            c.add_widget(rotulo_secao(f"Novidades da versão {__version__}", t))
            sec3 = Caixa(t["card"], 16, borda=t["borda"], padding=dp(14), spacing=dp(4))
            for n in nov:
                sec3.add_widget(rotulo(f"•  {n}", 13, t["texto"]))
            c.add_widget(sec3)

        # rodapé com o ícone e a versão
        rod = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(10), padding=(dp(2), 0))
        rod.add_widget(Image(source=caminho("logo.png"), size_hint=(None, None), size=(dp(28), dp(28)),
                             pos_hint={"center_y": 0.5}, fit_mode="contain"))
        rod.add_widget(rotulo_linha(f"{'Controle Financeiro Teste' if TESTE else 'Controle Financeiro'} · "
                                    f"versão {__version__}", 12, t["fraco"]))
        c.add_widget(rod)

    # -- troca de serviço ----------------------------------------------------
    def escolher(self, novo):
        app = self.app
        atual = app.config_app.servico
        if novo == atual:
            return
        n = app.fila.quantidade()
        if novo == "nenhum" and n:
            app.perguntar(
                "Desligar sincronização",
                f"Você tem {n} lançamento(s) que ainda não saíram do celular.",
                [("Enviar agora", lambda: app.sincronizar(depois=lambda: self._trocar("nenhum")
                                                           if not app.fila.quantidade() else
                                                           app.avisar("Não consegui enviar",
                                                                      "Tente de novo com internet.")),
                  "principal"),
                 ("Descartar", lambda: (app.fila.descartar_todos(), self._trocar("nenhum")), "perigo"),
                 ("Cancelar", self.atualizar, "normal")])
            return
        self._trocar(novo)

    def _trocar(self, novo):
        app = self.app
        self._cancelar_login = True
        app.nuvem.sair()
        app.config_app.servico = novo
        app.criar_nuvem()
        app.resumo.apagar()                 # o resumo era do outro serviço
        app.ultimo_erro = ""
        self.instrucao = ""
        app.atualizar_telas()
        self.atualizar()

    # -- login ---------------------------------------------------------------
    def conectar(self):
        nuvem = self.app.nuvem
        self._cancelar_login = False
        self.atualizar("Abrindo…")
        threading.Thread(target=self._login, args=(nuvem,), daemon=True).start()

    def _login(self, nuvem):
        try:
            info = nuvem.iniciar_login()
            if isinstance(nuvem, arm.OneDrive):
                self._mostrar_codigo(info)
                nuvem.aguardar_login(info, cancelado=lambda: self._cancelar_login)
                self._fim_login("Conectado ao OneDrive!")
            else:
                self._abrir(info["site"], "Autorize no site do Dropbox, copie o código que aparecer e "
                                          "cole abaixo.")
        except arm.ErroArmazenamento as e:
            self._fim_login(str(e))
        except Exception as e:
            self._fim_login(f"Erro: {e}")

    @mainthread
    def _mostrar_codigo(self, info):
        Clipboard.copy(info["codigo"])
        self.atualizar(f"Código: [b]{info['codigo']}[/b] (já copiado)\nNo site da Microsoft, cole o código e "
                       "entre na sua conta. Depois volte para cá.")
        webbrowser.open(info["site"])

    @mainthread
    def _abrir(self, url, msg):
        self.atualizar(msg)
        webbrowser.open(url)

    @mainthread
    def _fim_login(self, msg):
        self.atualizar(msg)
        self.app.atualizar_telas()
        self.app.sincronizar()

    def confirmar_dropbox(self):
        codigo = self.codigo.text
        nuvem = self.app.nuvem

        def tarefa():
            try:
                nuvem.concluir_login(codigo)
                self._fim_login("Conectado ao Dropbox!")
            except Exception as e:
                self._fim_login(str(e))

        threading.Thread(target=tarefa, daemon=True).start()

    def sair_conta(self):
        self.app.nuvem.sair()
        self.atualizar("Saiu da conta.")
        self.app.atualizar_telas()
