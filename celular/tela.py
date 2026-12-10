"""
Controle Financeiro - app do celular.

Lança despesas, receitas, transferências e compras no cartão; manda para a
pasta da nuvem (OneDrive ou Dropbox) e mostra os saldos que o PC grava no
resumo.json, somando na hora (em âmbar) o que o PC ainda não confirmou.
"""

import os
import threading
import webbrowser
from datetime import datetime

from kivy.app import App
from kivy.clock import Clock, mainthread
from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.screenmanager import NoTransition, ScreenManager

from nucleo import armazenamento as arm
from nucleo import atualizacao, lembretes, saldo
from nucleo.http import Sessao
from nucleo.config import (DROPBOX_APP_KEY, NOME_APP, NOMES_SERVICO, ONEDRIVE_CLIENT_ID, PASTA_REMOTA,
                           Config)
from nucleo.fila import Fila, Resumo, criar_correcao
from ui.componentes import Botao, TelaCarregando, caminho, rotulo
from ui.tema import Tema, pintar_barras_do_android
from ui.telas import Pergunta, TelaConfig, TelaCorrigir, TelaHistorico, TelaInicio, TelaNovo
import notificacoes

LabelBase.register(name="Inter",
                   fn_regular=caminho("fontes", "Inter-Regular.ttf"),
                   fn_bold=caminho("fontes", "Inter-SemiBold.ttf"))


def log(msg):
    try:
        import __main__
        __main__.log(msg)
    except Exception:
        pass


class ControleFinanceiroApp(App):
    title = NOME_APP

    def build(self):
        try:
            self.config_app = Config(self.user_data_dir)
            self.tema = Tema(self.config_app.tema)
            Window.clearcolor = self.tema["fundo"]
            self.raiz = FloatLayout()
            self.carregando = TelaCarregando(self.tema)
            self.raiz.add_widget(self.carregando)
            # monta as telas depois que o ícone já apareceu
            Clock.schedule_once(self._montar_depois, 0.15)
            return self.raiz
        except Exception:
            import traceback
            return tela_de_erro(traceback.format_exc(), self.user_data_dir)

    def _montar_depois(self, _dt):
        try:
            self._montar()
        except Exception:
            import traceback
            self.raiz.clear_widgets()
            self.raiz.add_widget(tela_de_erro(traceback.format_exc(), self.user_data_dir))

    def _montar(self):
        log("montando telas")
        self.fila = Fila(self.user_data_dir)
        self.resumo = Resumo(self.user_data_dir)
        self.criar_nuvem()
        self._sincronizando = False
        self.ultimo_erro = ""
        self.ultima_sinc = self.config_app.dados.get("ultima_sinc")
        self.visao = self._calcular_visao()
        Window.softinput_mode = "below_target"
        Window.bind(on_keyboard=self._tecla)
        self._montar_telas("inicio")
        # não sincroniza sozinho: só quando puxar a tela do Início para baixo
        # lembretes de vencimento: pede a permissão (Android 13+) e agenda com o resumo guardado
        Clock.schedule_once(lambda dt: notificacoes.pedir_permissao(), 1.5)
        Clock.schedule_once(lambda dt: self.agendar_lembretes(), 2.0)
        # versão nova do app no GitHub?
        Clock.schedule_once(lambda dt: self.procurar_atualizacao(), 4.0)

    def _montar_telas(self, abrir):
        self.tema = Tema(self.config_app.tema)
        Window.clearcolor = self.tema["fundo"]
        pintar_barras_do_android(self.tema)
        if getattr(self, "carregando", None) is not None:
            self.carregando.parar()
            self.carregando = None
        self.raiz.clear_widgets()
        self.telas = ScreenManager(transition=NoTransition())
        self.t_inicio = TelaInicio(self)
        self.t_novo = TelaNovo(self)
        self.t_hist = TelaHistorico(self)
        self.t_corrigir = TelaCorrigir(self)
        self.t_config = TelaConfig(self)
        for t in (self.t_inicio, self.t_novo, self.t_hist, self.t_corrigir, self.t_config):
            self.telas.add_widget(t)
        self.raiz.add_widget(self.telas)
        self.atualizar_telas()
        self.telas.current = abrir

    # -- navegação -------------------------------------------------------------
    def ir(self, nome):
        if nome == "novo":
            self.t_novo.preparar()
        if nome == "config":
            self.t_config.atualizar()
        self.telas.current = nome

    def abrir_correcao(self, item):
        self.t_corrigir.abrir(item)
        self.telas.current = "corrigir"

    def _tecla(self, _janela, tecla, *_):
        if tecla == 27:                       # botão voltar do Android
            atual = self.telas.current
            if atual == "corrigir":
                self.ir("historico")
                return True
            if atual != "inicio":
                self.ir("inicio")
                return True
        return False

    def mudar_tema(self, tema):
        if tema == self.config_app.tema:
            return
        self.config_app.tema = tema
        Clock.schedule_once(lambda dt: self._montar_telas("config"), 0)
        Clock.schedule_once(lambda dt: self.t_config.atualizar(), 0.05)

    # -- avisos ------------------------------------------------------------------
    def avisar(self, titulo, texto):
        Pergunta(self.tema, titulo, texto, [("OK", None, "normal")]).open()

    def perguntar(self, titulo, texto, botoes):
        Pergunta(self.tema, titulo, texto, botoes).open()

    def mensagem(self, texto, segundos=2.5):
        t = self.tema
        b = Botao(texto, cor_fundo=t["texto"], cor_texto=t["fundo"], tam_texto=13, altura=44, raio=22,
                  size_hint=(None, None), width=min(Window.width - dp(40), dp(340)),
                  pos_hint={"center_x": 0.5, "y": 0.11})
        self.raiz.add_widget(b)
        Clock.schedule_once(lambda dt: self.raiz.remove_widget(b), segundos)

    def aviso_conexao(self):
        s = self.config_app.servico
        if s == "nenhum":
            return "Sincronização desligada. Escolha OneDrive ou Dropbox nos Ajustes para usar o app."
        if not self.nuvem.conectado():
            return (f"Conecte o {NOMES_SERVICO[s]} nos Ajustes para enviar os lançamentos e ver os "
                    "saldos do PC.")
        return ""

    # -- dados ---------------------------------------------------------------------
    def criar_nuvem(self):
        self.nuvem = arm.criar(self.config_app.servico, self.config_app, PASTA_REMOTA,
                               ONEDRIVE_CLIENT_ID, DROPBOX_APP_KEY)

    def _calcular_visao(self):
        resumo = self.resumo.ler()
        self.fila.enviados.limpar_confirmados(resumo)
        return saldo.montar(resumo, self.fila.itens(), self.fila.enviados.itens())

    def atualizar_telas(self):
        self.visao = self._calcular_visao()
        for tela in (self.t_inicio, self.t_hist):
            try:
                tela.atualizar()
            except Exception:
                import traceback
                log("ERRO AO ATUALIZAR TELA:\n" + traceback.format_exc())
                raise
        if self.telas.current == "config":
            self.t_config.atualizar()

    def corrigir(self, item, excluir, valor_certo=0):
        if item.get("origem_item") == "fila" and item.get("id"):
            # ainda nem saiu do celular: muda direto
            if excluir:
                self.fila.remover(item["id"])
            else:
                if valor_certo <= 0:
                    raise ValueError("Digite o valor certo")
                if valor_certo == item.get("valor_centavos"):
                    raise ValueError("O valor é o mesmo")
                self.fila.alterar_valor(item["id"], valor_certo)
            self.mensagem("Lançamento excluído" if excluir else "Valor corrigido")
        else:
            self.fila.adicionar(criar_correcao(item, excluir, valor_certo))
            self.mensagem("Correção na fila: puxe o Início para enviar ao PC")
        self.atualizar_telas()

    def agendar_lembretes(self):
        """Notificações de vencimento (véspera e dia, às 9h) a partir do último resumo do PC."""
        try:
            notificacoes.atualizar(lembretes.montar(self.resumo.ler()))
        except Exception as e:
            log(f"lembretes: {e!r}")

    # -- atualização do app (Releases do GitHub) --------------------------------------
    def procurar_atualizacao(self, manual=False):
        if getattr(self, "_procurando_versao", False):
            return
        self._procurando_versao = True
        if manual:
            self.mensagem("Procurando versão nova…")

        def trabalho():
            nova = atualizacao.verificar(Sessao())
            self._resposta_atualizacao(nova, manual)

        threading.Thread(target=trabalho, daemon=True).start()

    @mainthread
    def _resposta_atualizacao(self, nova, manual):
        self._procurando_versao = False
        if not nova:
            if manual:
                self.avisar("Atualização", "Você já está na versão mais nova do app.")
            return
        hoje = datetime.now().date().isoformat()
        adiada = self.config_app.dados.get("atualizacao_adiada") or {}
        if not manual and adiada.get("versao") == nova["versao"] and adiada.get("data") == hoje:
            return                                   # já disse "Depois" hoje para esta versão

        def depois():
            self.config_app.dados["atualizacao_adiada"] = {"versao": nova["versao"], "data": hoje}
            try:
                self.config_app.salvar()
            except OSError:
                pass

        notas = nova["notas"].replace("[", "(").replace("]", ")")   # colchete é marcação no Kivy
        if len(notas) > 500:
            notas = notas[:500] + "…"
        texto = (f"Saiu a versão {nova['versao']} do app.\n\n" + (notas + "\n\n" if notas else "") +
                 "Toque em Atualizar: o celular baixa o arquivo; depois toque nele para instalar "
                 "por cima. Seus lançamentos e a conexão com a nuvem continuam.")
        self.perguntar("Atualização disponível", texto,
                       [("Atualizar", lambda: webbrowser.open(nova["url"]), "principal"),
                        ("Depois", depois, "normal")])

    # -- sincronização -------------------------------------------------------------
    def _paineis(self):
        return (self.t_inicio.painel,)

    def sincronizar(self, manual=False, depois=None):
        if self._sincronizando:
            return
        if not self.nuvem.conectado():
            for p in self._paineis():
                p.terminar()
            self.atualizar_telas()
            if manual:
                aviso = self.aviso_conexao()
                if aviso:
                    self.mensagem(aviso, 4)
            if depois:
                depois()
            return
        self._sincronizando = True
        for p in self._paineis():
            p.comecar()
        threading.Thread(target=self._sync, args=(self.nuvem, depois), daemon=True).start()

    def _sync(self, nuvem, depois):
        erro = ""
        try:
            self.fila.enviar_todos(nuvem)
            self.resumo.atualizar(nuvem)
        except arm.ErroArmazenamento as e:
            erro = str(e)
        except Exception as e:
            log(f"erro na sincronização: {e!r}")
            erro = "Sem internet? Os lançamentos ficam guardados no celular e vão depois."
        self._fim_sync(erro, depois)

    @mainthread
    def _fim_sync(self, erro, depois):
        self._sincronizando = False
        self.ultimo_erro = erro
        if not erro:
            self.ultima_sinc = datetime.now().isoformat(timespec="seconds")
            self.config_app.dados["ultima_sinc"] = self.ultima_sinc
            try:
                self.config_app.salvar()
            except OSError:
                pass
        for p in self._paineis():
            p.terminar()
        self.atualizar_telas()
        if not erro:
            self.agendar_lembretes()
        if depois:
            depois()

    # -- ciclo de vida do Android ----------------------------------------------------
    def on_pause(self):
        return True

    def on_resume(self):
        pass                      # não sincroniza sozinho ao voltar para o app


def tela_de_erro(texto_erro, pasta=None):
    """Mostra o erro na tela (em vez de o app fechar) e grava em erro.txt."""
    log("ERRO AO MONTAR A TELA:\n" + texto_erro)
    if pasta:
        try:
            with open(os.path.join(pasta, "erro.txt"), "w", encoding="utf-8") as f:
                f.write(texto_erro)
        except OSError:
            pass
    from kivy.uix.scrollview import ScrollView
    rolagem = ScrollView()
    lb = rotulo("O app encontrou um erro. Tire um print e mande:\n\n" + texto_erro, 12, (1, 1, 1, 1))
    rolagem.add_widget(lb)
    return rolagem
