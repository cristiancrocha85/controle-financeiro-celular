"""
Lembretes de vencimento (notificações do Android), montados a partir do resumo.json do PC.

Para cada conta a pagar em aberto e cada fatura de cartão com valor, agenda dois avisos:
  - na véspera, às 9h:  "Conta de luz vence amanhã"
  - no dia, às 9h:      "Conta de luz vence hoje"
Quem mostra é o Android (AlarmManager + AvisoReceiver.java), mesmo com o app fechado.
Este módulo só calcula a lista; não depende do Android (dá para testar no PC).
"""

from datetime import date, datetime, time, timedelta

from .valores import formatar

HORA_AVISO = time(9, 0)


def _data(texto):
    try:
        return date.fromisoformat(str(texto)[:10])
    except (TypeError, ValueError):
        return None


def _dinheiro(centavos):
    try:
        c = int(centavos or 0)
    except (TypeError, ValueError):
        c = 0
    return formatar(c) if c > 0 else "valor a definir"


def montar(resumo, agora=None):
    """Lista de lembretes: [{"id", "quando" (ms desde 1970), "titulo", "texto"}], do mais cedo ao mais tarde.
    Inclui os de hoje que já passaram da hora (o Android mostra na hora, se ainda não mostrou)."""
    if not resumo:
        return []
    agora = agora or datetime.now()
    hoje = agora.date()
    itens = []

    for av in resumo.get("avisos", []) or []:
        itens.append((av.get("descricao") or "Conta", _data(av.get("vencimento")), av.get("valor_centavos"), "conta"))
    for c in resumo.get("cartoes", []) or []:
        if int(c.get("fatura_centavos") or 0) > 0:
            itens.append((f"Fatura {c.get('nome') or 'do cartão'}", _data(c.get("vencimento")),
                          c.get("fatura_centavos"), "cartao"))

    lembretes = []
    for nome, venc, centavos, tipo in itens:
        if venc is None or venc < hoje:
            continue
        for dias_antes, quando_txt in ((1, "vence amanhã"), (0, "vence hoje")):
            dia = venc - timedelta(days=dias_antes)
            if dia < hoje:
                continue
            quando = datetime.combine(dia, HORA_AVISO)
            lembretes.append({
                "id": f"{tipo}|{nome}|{venc.isoformat()}|{dias_antes}",
                "quando": int(quando.timestamp() * 1000),
                "titulo": f"{nome} {quando_txt}",
                "texto": f"{_dinheiro(centavos)} · vencimento {venc:%d/%m}",
            })
    lembretes.sort(key=lambda x: x["quando"])
    return lembretes
