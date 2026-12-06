"""Configurações do app do celular do Controle Financeiro."""

import json
import os
from pathlib import Path

# ---------------------------------------------------------------------------
# VERSÃO: True = app de teste ("Controle Financeiro Teste"), False = oficial.
# O GitHub gera os dois APKs: para o oficial ele troca esta linha sozinho.
# ---------------------------------------------------------------------------
TESTE = True

NOME_APP = "Controle Financeiro Teste" if TESTE else "Controle Financeiro"

# Pasta na nuvem onde o celular deixa os lançamentos e lê o resumo do PC.
# Teste e oficial usam pastas separadas, para um nunca mexer no outro.
PASTA_REMOTA = "Controle Financeiro/celular_teste" if TESTE else "Controle Financeiro/celular"

# Serviço usado na primeira vez que o app abre (dá para trocar nos Ajustes)
SERVICO_PADRAO = "dropbox" if TESTE else "onedrive"

# ---------------------------------------------------------------------------
# Chaves dos serviços. São públicas, não são senha.
# Dropbox: cadastro próprio do Controle Financeiro.
# OneDrive: ainda é o cadastro do Ganhos App (trocar quando criar o da Microsoft).
# ---------------------------------------------------------------------------
ONEDRIVE_CLIENT_ID = "a93b8217-1a1d-476c-8055-9f0624b89dd1"
DROPBOX_APP_KEY = "5o8yjva7dum14zy"   # app "Controle Financeiro" no Dropbox

SERVICOS = ("onedrive", "dropbox", "nenhum")
NOMES_SERVICO = {"onedrive": "OneDrive", "dropbox": "Dropbox", "nenhum": "Nenhum"}

# ---------------------------------------------------------------------------
# Listas usadas enquanto o PC ainda não mandou as dele no resumo.json.
# Quando o resumo chega, valem as listas do PC (contas, cartões, categorias...).
# ---------------------------------------------------------------------------
CONTAS_PADRAO = ["Nubank · Conta", "Nubank · Caixinhas", "Inter · Conta", "Inter · Poupança"]
CARTOES_PADRAO = ["Nubank", "Inter"]
CATEGORIAS_DESPESA_PADRAO = ["Alimentação", "Mercado", "Moradia", "Transporte", "Saúde", "Lazer",
                             "Educação", "Contas da casa", "Outros"]
CATEGORIAS_RECEITA_PADRAO = ["Salário", "Rendimentos", "Venda", "Reembolso", "Outros"]
FORMAS_PADRAO = ["Pix", "Débito", "Dinheiro", "Boleto", "Transferência"]
PARCELAS = ["À vista", "2x", "3x", "4x", "5x", "6x", "10x", "12x"]

TEMAS = ("automatico", "claro", "escuro")
NOMES_TEMA = {"automatico": "Automático", "claro": "Claro", "escuro": "Escuro"}


class Config:
    """Guarda serviço escolhido, tema e tokens num JSON dentro do app."""

    def __init__(self, pasta_dados):
        self.pasta = Path(pasta_dados)
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.arquivo = self.pasta / "config.json"
        self.dados = {"servico": SERVICO_PADRAO, "tema": "automatico", "tokens": {}}
        try:
            self.dados.update(json.loads(self.arquivo.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass

    def salvar(self):
        temp = self.arquivo.with_suffix(".tmp")
        temp.write_text(json.dumps(self.dados, ensure_ascii=False), encoding="utf-8")
        os.replace(temp, self.arquivo)

    @property
    def servico(self):
        s = self.dados.get("servico", SERVICO_PADRAO)
        return s if s in SERVICOS else "nenhum"

    @servico.setter
    def servico(self, valor):
        self.dados["servico"] = valor if valor in SERVICOS else "nenhum"
        self.salvar()

    @property
    def tema(self):
        t = self.dados.get("tema", "automatico")
        return t if t in TEMAS else "automatico"

    @tema.setter
    def tema(self, valor):
        self.dados["tema"] = valor if valor in TEMAS else "automatico"
        self.salvar()

    def tokens(self, servico):
        return dict(self.dados.setdefault("tokens", {}).get(servico, {}))

    def guardar_tokens(self, servico, tokens):
        self.dados.setdefault("tokens", {})[servico] = dict(tokens)
        self.salvar()

    def apagar_tokens(self, servico):
        self.dados.setdefault("tokens", {}).pop(servico, None)
        self.salvar()
