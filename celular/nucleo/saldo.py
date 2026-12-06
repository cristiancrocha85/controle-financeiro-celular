"""
Junta o resumo do PC com o que o celular lançou e o PC ainda não confirmou.
O resultado (a "visão") é o que as telas mostram:

  - saldo previsto de cada conta e o total
  - fatura prevista de cada cartão
  - avisos de contas a vencer (vêm prontos do PC)
  - lista de lançamentos (do PC + os do celular ainda não confirmados)

"Previsto" = o que o PC mandou + o efeito dos lançamentos do celular que
ainda não foram confirmados. Esses aparecem em âmbar até o PC sincronizar.
"""

from datetime import date

from .config import (CARTOES_PADRAO, CATEGORIAS_DESPESA_PADRAO, CATEGORIAS_RECEITA_PADRAO,
                     CONTAS_PADRAO, FORMAS_PADRAO)


# ---------------------------------------------------------------------------
# Efeito de um lançamento nos saldos
# ---------------------------------------------------------------------------
def primeira_parcela(valor: int, parcelas: int) -> int:
    """R$ 100,00 em 3x -> 33,34 na primeira fatura (o resto do arredondamento fica nela)."""
    n = max(int(parcelas or 1), 1)
    return valor - (n - 1) * (valor // n)


def efeito(item: dict) -> dict:
    """
    Quanto um lançamento muda as contas e as faturas, em centavos:
    {"contas": {"Inter · Conta": -8500}, "cartoes": {"Nubank": 3334}}
    """
    v = int(item.get("valor_centavos", 0))
    tipo = item.get("tipo")
    contas, cartoes = {}, {}
    if tipo == "despesa" and item.get("conta"):
        contas[item["conta"]] = -v
    elif tipo == "receita" and item.get("conta"):
        contas[item["conta"]] = v
    elif tipo == "transferencia":
        if item.get("de"):
            contas[item["de"]] = contas.get(item["de"], 0) - v
        if item.get("para"):
            contas[item["para"]] = contas.get(item["para"], 0) + v
    elif tipo == "cartao" and item.get("cartao"):
        cartoes[item["cartao"]] = primeira_parcela(v, item.get("parcelas", 1))
    return {"contas": contas, "cartoes": cartoes}


def _diferenca(antes: dict, depois: dict) -> dict:
    saida = {}
    for grupo in ("contas", "cartoes"):
        a, d = antes.get(grupo, {}), depois.get(grupo, {})
        saida[grupo] = {k: d.get(k, 0) - a.get(k, 0) for k in set(a) | set(d)
                        if d.get(k, 0) - a.get(k, 0)}
    return saida


def efeito_correcao(corr: dict) -> dict:
    """Efeito de corrigir/excluir: tira o lançamento antigo e põe o novo valor."""
    alvo = dict(corr.get("alvo") or {})
    if not alvo:
        return {"contas": {}, "cartoes": {}}
    antes = efeito(alvo)
    if corr.get("acao") == "excluir":
        return _diferenca(antes, {})
    alvo["valor_centavos"] = corr.get("valor_certo", 0)
    return _diferenca(antes, efeito(alvo))


# ---------------------------------------------------------------------------
# Textos
# ---------------------------------------------------------------------------
def descricao_app(item: dict) -> str:
    if item.get("descricao"):
        return item["descricao"]
    tipo = item.get("tipo")
    if tipo == "transferencia":
        return "Transferência"
    if tipo == "cartao":
        return f"Compra no {item.get('cartao') or 'cartão'}"
    return item.get("categoria") or ("Receita" if tipo == "receita" else "Despesa")


def detalhe(item: dict) -> str:
    """Linha de baixo no histórico: 'Inter · Conta · Pix', 'Cartão Nubank · 2x'..."""
    tipo = item.get("tipo")
    if tipo == "transferencia":
        return f"{item.get('de') or '?'} → {item.get('para') or '?'}"
    if tipo == "cartao":
        n = int(item.get("parcelas") or 1)
        return f"Cartão {item.get('cartao') or ''}" + (f" · {n}x" if n > 1 else " · à vista")
    partes = [p for p in (item.get("conta"), item.get("forma")) if p]
    return " · ".join(partes)


# ---------------------------------------------------------------------------
# Montar a visão
# ---------------------------------------------------------------------------
def _lista(resumo, chave, padrao):
    valor = resumo.get(chave)
    return list(valor) if isinstance(valor, list) and valor else list(padrao)


def _lancamentos_do_resumo(resumo: dict) -> list:
    saida = []
    for x in resumo.get("lancamentos", []) or []:
        item = dict(x)
        item.setdefault("descricao", "")
        item["pendente"] = False
        item["erro"] = False
        item["origem_item"] = "pc"
        saida.append(item)
    return saida


def montar(resumo: dict | None, na_fila: list, enviados: list, hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    resumo = resumo or {}

    # contas e cartões como o PC mandou (ou a lista padrão, zerada, sem resumo)
    contas_pc = {}
    ordem_contas = []
    for c in resumo.get("contas", []) or []:
        nome = c.get("nome")
        if nome:
            contas_pc[nome] = int(c.get("saldo_centavos", 0))
            ordem_contas.append(nome)
    if not ordem_contas:
        ordem_contas = list(CONTAS_PADRAO)
        contas_pc = {n: 0 for n in ordem_contas}

    cartoes_pc = {}
    info_cartao = {}
    ordem_cartoes = []
    for c in resumo.get("cartoes", []) or []:
        nome = c.get("nome")
        if nome:
            cartoes_pc[nome] = int(c.get("fatura_centavos", 0))
            info_cartao[nome] = c
            ordem_cartoes.append(nome)
    if not ordem_cartoes:
        ordem_cartoes = list(CARTOES_PADRAO)
        cartoes_pc = {n: 0 for n in ordem_cartoes}

    contas = dict(contas_pc)
    cartoes = dict(cartoes_pc)
    contas_pend, cartoes_pend = set(), set()

    erros = set(resumo.get("app_erros", []) or [])
    lancamentos = _lancamentos_do_resumo(resumo)
    n_pendentes = n_fila = 0
    vistos = set()

    for origem, itens in (("fila", na_fila), ("enviado", enviados)):
        for item in itens:
            if item.get("id") in vistos:
                continue
            vistos.add(item.get("id"))
            com_erro = item.get("id") in erros
            if item.get("acao", "novo") == "novo":
                ef = efeito(item)
                linha = {k: item.get(k) for k in ("id", "tipo", "data", "valor_centavos", "conta", "forma",
                                                  "de", "para", "cartao", "parcelas", "categoria")}
                linha["descricao"] = descricao_app(item)
            else:
                ef = efeito_correcao(item)
                alvo = item.get("alvo") or {}
                nome = alvo.get("descricao") or descricao_app(alvo)
                linha = {"id": item.get("id"), "tipo": "correcao", "acao": item.get("acao"),
                         "data": item.get("data"), "valor_centavos": item.get("valor_certo", 0),
                         "valor_errado": item.get("valor_errado", 0), "alvo_id": item.get("alvo_id"),
                         "descricao": ("Excluir: " if item.get("acao") == "excluir" else "Corrigir: ") + nome}
            linha.update(pendente=True, erro=com_erro, origem_item=origem)
            lancamentos.append(linha)
            if com_erro:
                continue                        # o PC recusou: não entra na previsão
            n_pendentes += 1
            if origem == "fila":
                n_fila += 1
            for nome, delta in ef["contas"].items():
                contas[nome] = contas.get(nome, 0) + delta
                contas_pend.add(nome)
                if nome not in ordem_contas:
                    ordem_contas.append(nome)
            for nome, delta in ef["cartoes"].items():
                cartoes[nome] = cartoes.get(nome, 0) + delta
                cartoes_pend.add(nome)
                if nome not in ordem_cartoes:
                    ordem_cartoes.append(nome)

    # uma correção pendente esconde o lançamento antigo? Não: ele continua na lista
    # (do PC) e a correção aparece logo acima, em âmbar.
    lancamentos.sort(key=lambda x: (x.get("data") or "", 1 if x.get("pendente") else 0), reverse=True)

    mes = hoje.strftime("%Y-%m")
    entradas = saidas = 0
    for x in lancamentos:
        if x.get("erro") or not str(x.get("data") or "").startswith(mes):
            continue
        if x.get("tipo") == "receita":
            entradas += int(x.get("valor_centavos", 0))
        elif x.get("tipo") in ("despesa", "cartao"):
            saidas += int(x.get("valor_centavos", 0))

    total = sum(contas.values())
    total_pc = sum(contas_pc.values())
    lista_cartoes = []
    for nome in ordem_cartoes:
        info = info_cartao.get(nome, {})
        lista_cartoes.append({
            "nome": nome,
            "fatura": cartoes.get(nome, 0),
            "fatura_pc": cartoes_pc.get(nome, 0),
            "limite": int(info.get("limite_centavos", 0) or 0),
            "fechamento": info.get("fechamento"),
            "vencimento": info.get("vencimento"),
            "pendente": nome in cartoes_pend,
        })

    return {
        "tem_resumo": bool(resumo),
        "gerado_em": resumo.get("gerado_em"),
        "saldo_total": total,
        "saldo_pc": total_pc,
        "diferenca": total - total_pc,
        "contas": [{"nome": n, "saldo": contas.get(n, 0), "saldo_pc": contas_pc.get(n, 0),
                    "pendente": n in contas_pend} for n in ordem_contas],
        "cartoes": lista_cartoes,
        "avisos": list(resumo.get("avisos", []) or []),
        "lancamentos": lancamentos,
        "n_pendentes": n_pendentes,
        "n_fila": n_fila,
        "n_erros": sum(1 for x in lancamentos if x.get("erro")),
        "aguardando_pc": n_pendentes - n_fila,
        "entradas_mes": entradas,
        "saidas_mes": saidas,
        # listas para a tela de lançar (as do PC valem mais que as padrão)
        "nomes_contas": [n for n in ordem_contas],
        "nomes_cartoes": [n for n in ordem_cartoes],
        "categorias_despesa": _lista(resumo, "categorias_despesa", CATEGORIAS_DESPESA_PADRAO),
        "categorias_receita": _lista(resumo, "categorias_receita", CATEGORIAS_RECEITA_PADRAO),
        "formas": _lista(resumo, "formas_pagamento", FORMAS_PADRAO),
    }


def previsao_correcao(visao: dict, item: dict, excluir: bool, valor_certo: int) -> dict:
    """
    Para a tela Corrigir: como ficam as contas/faturas afetadas e o saldo total.
    Devolve {"linhas": [(nome, agora, previsto)], "diferenca_total": int}.
    """
    alvo = {k: item.get(k) for k in ("tipo", "valor_centavos", "conta", "de", "para", "cartao", "parcelas")}
    corr = {"acao": "excluir" if excluir else "corrigir", "valor_certo": 0 if excluir else valor_certo,
            "alvo": alvo}
    ef = efeito_correcao(corr)
    contas = {c["nome"]: c["saldo"] for c in visao.get("contas", [])}
    cartoes = {c["nome"]: c["fatura"] for c in visao.get("cartoes", [])}
    linhas = []
    for nome in _nomes_afetados(alvo, "contas"):
        agora = contas.get(nome, 0)
        linhas.append((nome, agora, agora + ef["contas"].get(nome, 0)))
    for nome in _nomes_afetados(alvo, "cartoes"):
        agora = cartoes.get(nome, 0)
        linhas.append((f"Fatura {nome}", agora, agora + ef["cartoes"].get(nome, 0)))
    dif_total = sum(ef["contas"].values())
    total = visao.get("saldo_total", 0)
    linhas.append(("Saldo total", total, total + dif_total))
    return {"linhas": linhas, "diferenca_total": dif_total,
            "diferenca_fatura": sum(ef["cartoes"].values())}


def _nomes_afetados(alvo, grupo):
    tipo = alvo.get("tipo")
    if grupo == "contas":
        if tipo in ("despesa", "receita"):
            return [alvo["conta"]] if alvo.get("conta") else []
        if tipo == "transferencia":
            return [n for n in (alvo.get("de"), alvo.get("para")) if n]
        return []
    return [alvo["cartao"]] if tipo == "cartao" and alvo.get("cartao") else []
