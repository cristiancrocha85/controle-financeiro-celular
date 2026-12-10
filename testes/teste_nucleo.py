"""
Teste do núcleo do app (sem Kivy e sem internet):
celular -> pasta 'nuvem' local -> um "PC de mentira" que segue o PROTOCOLO.md -> resumo -> celular.

    python testes/teste_nucleo.py
"""

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "celular"))

from nucleo import armazenamento as arm                                  # noqa: E402
from nucleo import atualizacao, lembretes, saldo                         # noqa: E402
from nucleo.config import Config                                         # noqa: E402
from nucleo.fila import Fila, Resumo, criar_correcao, criar_lancamento   # noqa: E402
from nucleo.valores import formatar                                      # noqa: E402

HOJE = date(2026, 12, 5)


class NuvemLocal(arm.Armazenamento):
    chave = "local"

    def __init__(self, raiz):
        super().__init__(Config(tempfile.mkdtemp()), "Controle Financeiro/celular_teste", http=object())
        self.raiz = Path(raiz)

    def conectado(self):
        return True

    def enviar(self, caminho, conteudo):
        p = self.raiz / self._completo(caminho)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(conteudo)

    def baixar(self, caminho):
        p = self.raiz / self._completo(caminho)
        return p.read_bytes() if p.exists() else None


class PcDeMentira:
    """Faz o papel do programa do PC, só para testar o formato dos arquivos."""

    def __init__(self, pasta):
        self.pasta = Path(pasta)
        self.contas = {"Nubank · Conta": 214010, "Inter · Conta": 162525}
        self.fatura = {"Nubank": 117210}
        self.lancs = [{"id": "pc-1", "tipo": "receita", "data": "2026-12-03", "valor_centavos": 420000,
                       "descricao": "Salário", "conta": "Inter · Conta"}]
        self.confirmados, self.erros = [], []

    def _aplicar(self, l, sinal=1):
        for nome, d in saldo.efeito(l)["contas"].items():
            self.contas[nome] += sinal * d
        for nome, d in saldo.efeito(l)["cartoes"].items():
            self.fatura[nome] += sinal * d

    def importar(self):
        pend = self.pasta / "pendentes"
        pend.mkdir(parents=True, exist_ok=True)
        for arq in sorted(pend.glob("*.json")):
            x = json.loads(arq.read_text(encoding="utf-8"))
            if x["acao"] == "novo":
                if x.get("conta") and x["conta"] not in self.contas:
                    (pend / "erros").mkdir(exist_ok=True)
                    arq.rename(pend / "erros" / arq.name)
                    self.erros.append(x["id"])
                    continue
                self.lancs.append(x)
                self._aplicar(x)
            else:
                alvo = next(l for l in self.lancs if l["id"] == x["alvo_id"])
                self._aplicar(alvo, -1)
                if x["acao"] == "excluir":
                    self.lancs.remove(alvo)
                else:
                    alvo["valor_centavos"] = x["valor_certo"]
                    self._aplicar(alvo)
            self.confirmados.append(x["id"])
            arq.unlink()
        resumo = {"versao": 1, "gerado_em": "2026-12-05T20:00:00",
                  "contas": [{"nome": n, "saldo_centavos": v} for n, v in self.contas.items()],
                  "cartoes": [{"nome": n, "fatura_centavos": v, "limite_centavos": 300000}
                              for n, v in self.fatura.items()],
                  "lancamentos": self.lancs, "app_confirmados": self.confirmados, "app_erros": self.erros}
        (self.pasta / "resumo.json").write_text(json.dumps(resumo, ensure_ascii=False), encoding="utf-8-sig")


class TesteNucleo(unittest.TestCase):
    def setUp(self):
        self.dados = tempfile.mkdtemp()
        raiz = tempfile.mkdtemp()
        self.nuvem = NuvemLocal(raiz)
        self.pc = PcDeMentira(Path(raiz) / "Controle Financeiro/celular_teste")
        self.pc.importar()                                   # primeiro resumo
        self.fila = Fila(self.dados)
        self.resumo = Resumo(self.dados)

    def visao(self):
        r = self.resumo.ler()
        self.fila.enviados.limpar_confirmados(r)
        return saldo.montar(r, self.fila.itens(), self.fila.enviados.itens(), hoje=HOJE)

    def sincronizar(self):
        self.fila.enviar_todos(self.nuvem)
        self.resumo.atualizar(self.nuvem)

    def test_fluxo_completo(self):
        self.sincronizar()
        v = self.visao()
        self.assertEqual(v["saldo_total"], 376535)
        self.assertEqual(v["n_pendentes"], 0)

        # sem internet: despesa + compra parcelada ficam na fila e já entram na previsão
        self.fila.adicionar(criar_lancamento("despesa", 8500, "05/12/2026", "Mercado", "Mercado",
                                             conta="Inter · Conta", forma="Pix"))
        self.fila.adicionar(criar_lancamento("cartao", 10000, "05/12/2026", "Farmácia", "Saúde",
                                             cartao="Nubank", parcelas="3x"))
        v = self.visao()
        self.assertEqual(v["saldo_total"], 376535 - 8500)
        self.assertEqual(v["diferenca"], -8500)
        self.assertEqual(v["n_fila"], 2)
        self.assertEqual(v["cartoes"][0]["fatura"], 117210 + 3334)
        inter = next(c for c in v["contas"] if c["nome"] == "Inter · Conta")
        self.assertTrue(inter["pendente"])

        # enviou, mas o PC ainda não importou: continua previsto
        self.sincronizar()
        v = self.visao()
        self.assertEqual(v["saldo_total"], 376535 - 8500)
        self.assertEqual(v["aguardando_pc"], 2)

        # PC importou: some o âmbar e vale o número do PC
        self.pc.importar()
        self.sincronizar()
        v = self.visao()
        self.assertEqual(v["n_pendentes"], 0)
        self.assertEqual(v["saldo_total"], 376535 - 8500)
        self.assertEqual(v["cartoes"][0]["fatura"], 117210 + 3334)

        # corrigir o Mercado (85,00 -> 58,00): previsão antes de salvar
        mercado = next(x for x in v["lancamentos"] if x.get("descricao") == "Mercado")
        prev = saldo.previsao_correcao(v, mercado, False, 5800)
        self.assertEqual(prev["linhas"][0], ("Inter · Conta", 154025, 156725))
        self.assertEqual(prev["diferenca_total"], 2700)
        self.fila.adicionar(criar_correcao(mercado, False, 5800))
        v = self.visao()
        self.assertEqual(v["saldo_total"], 376535 - 5800)
        self.sincronizar()
        self.pc.importar()
        self.sincronizar()
        v = self.visao()
        self.assertEqual(v["n_pendentes"], 0)
        self.assertEqual(v["saldo_total"], 376535 - 5800)

        # excluir o salário (lançamento do PC)
        salario = next(x for x in v["lancamentos"] if x["id"] == "pc-1")
        self.fila.adicionar(criar_correcao(salario, True))
        self.assertEqual(self.visao()["saldo_total"], 376535 - 5800 - 420000)

    def test_recusado_pelo_pc(self):
        self.fila.adicionar(criar_lancamento("receita", 5000, "05/12/2026", "Venda", "Venda",
                                             conta="Conta que não existe", forma="Pix"))
        self.sincronizar()
        self.pc.importar()
        self.sincronizar()
        v = self.visao()
        self.assertEqual(v["n_erros"], 1)
        self.assertEqual(v["n_pendentes"], 0)
        self.assertEqual(v["saldo_total"], 376535)            # recusado não entra no saldo

    def test_transferencia_nao_muda_total(self):
        self.sincronizar()
        self.fila.adicionar(criar_lancamento("transferencia", 50000, "05/12/2026",
                                             de="Nubank · Conta", para="Inter · Conta"))
        v = self.visao()
        self.assertEqual(v["diferenca"], 0)
        self.assertEqual([c["saldo"] for c in v["contas"]], [214010 - 50000, 162525 + 50000])

    def test_validacoes(self):
        with self.assertRaises(ValueError):
            criar_lancamento("despesa", 0, "05/12/2026", conta="Inter · Conta")
        with self.assertRaises(ValueError):
            criar_lancamento("transferencia", 100, "05/12/2026", de="A", para="A")
        with self.assertRaises(ValueError):
            criar_lancamento("despesa", 100, "32/13/2026", conta="A")
        self.assertEqual(saldo.primeira_parcela(10000, 3), 3334)
        self.assertEqual(formatar(-8500), "− R$ 85,00")

    def test_sem_resumo_usa_listas_padrao(self):
        v = saldo.montar(None, [], [], hoje=HOJE)
        self.assertFalse(v["tem_resumo"])
        self.assertIn("Nubank · Conta", v["nomes_contas"])
        self.assertIn("Pix", v["formas"])


class TesteLembretes(unittest.TestCase):
    def test_vespera_e_dia(self):
        from datetime import datetime
        resumo = {
            "avisos": [
                {"descricao": "Luz", "valor_centavos": 18000, "vencimento": "2026-12-07"},
                {"descricao": "Celular", "valor_centavos": 0, "vencimento": "2026-12-05"},
                {"descricao": "Velha", "valor_centavos": 100, "vencimento": "2026-12-01"},
            ],
            "cartoes": [
                {"nome": "Nubank", "fatura_centavos": 50000, "vencimento": "2026-12-06"},
                {"nome": "Inter", "fatura_centavos": 0, "vencimento": "2026-12-06"},
            ],
        }
        ls = lembretes.montar(resumo, agora=datetime(2026, 12, 5, 15, 0))
        titulos = [x["titulo"] for x in ls]
        self.assertEqual(titulos, [
            "Celular vence hoje",
            "Fatura Nubank vence amanhã",
            "Luz vence amanhã",
            "Fatura Nubank vence hoje",
            "Luz vence hoje",
        ])
        self.assertIn("valor a definir", ls[0]["texto"])
        self.assertTrue(ls[2]["texto"].startswith("R$ 180,00"))
        self.assertEqual(len({x["id"] for x in ls}), len(ls))
        self.assertEqual(lembretes.montar(None), [])


class TesteAtualizacao(unittest.TestCase):
    def test_interpretar(self):
        rel = {"tag_name": "v9.1.0", "body": "- novidade",
               "assets": [{"name": "app-controle-financeiro-teste.apk", "browser_download_url": "https://x/t.apk"},
                          {"name": "app-controle-financeiro-oficial.apk", "browser_download_url": "https://x/o.apk"}]}
        nova = atualizacao.interpretar(rel, atual="1.0.2")
        self.assertEqual(nova["versao"], "9.1.0")
        self.assertEqual(nova["url"], "https://x/t.apk")          # os testes rodam com TESTE = True
        self.assertIsNone(atualizacao.interpretar(rel, atual="9.1.0"))
        self.assertIsNone(atualizacao.interpretar(dict(rel, tag_name="v1.0.1"), atual="1.0.2"))
        self.assertIsNone(atualizacao.interpretar(dict(rel, assets=[]), atual="1.0.2"))
        self.assertIsNone(atualizacao.interpretar(None))
        self.assertEqual(atualizacao.versao("v1.2"), (1, 2, 0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
