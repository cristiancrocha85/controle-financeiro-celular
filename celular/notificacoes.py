"""
Ponte com o Android para os lembretes de vencimento.

Grava a lista de lembretes (nucleo/lembretes.py) em <files>/lembretes.json e avisa o
AvisoReceiver (java/com/controlefinanceiro/avisos/AvisoReceiver.java), que mostra os que
já chegaram na hora e agenda o próximo no AlarmManager. Funciona com o app fechado e
volta a agendar depois que o celular reinicia.

Fora do Android (testes no PC) não faz nada.
"""

import json
import os

from kivy.utils import platform

ACAO = "com.controlefinanceiro.avisos.VERIFICAR"
RECEIVER = "com.controlefinanceiro.avisos.AvisoReceiver"


def _log(msg):
    try:
        import __main__
        __main__.log(msg)
    except Exception:
        pass


def pedir_permissao():
    """Android 13+ precisa que o usuário autorize as notificações (pergunta só uma vez)."""
    if platform != "android":
        return
    try:
        from android.permissions import Permission, check_permission, request_permissions  # type: ignore
        from jnius import autoclass  # type: ignore
        if autoclass("android.os.Build$VERSION").SDK_INT < 33:
            return
        perm = getattr(Permission, "POST_NOTIFICATIONS", "android.permission.POST_NOTIFICATIONS")
        if not check_permission(perm):
            request_permissions([perm])
    except Exception as e:
        _log(f"permissão de notificação: {e!r}")


def atualizar(lembretes):
    """Troca a lista de lembretes agendados pela nova e manda o Android conferir agora."""
    if platform != "android":
        return
    try:
        from jnius import autoclass  # type: ignore
        atividade = autoclass("org.kivy.android.PythonActivity").mActivity
        pasta = atividade.getFilesDir().getAbsolutePath()
        destino = os.path.join(pasta, "lembretes.json")
        tmp = destino + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"lembretes": lembretes}, f, ensure_ascii=False)
        os.replace(tmp, destino)

        Intent = autoclass("android.content.Intent")
        intent = Intent()
        intent.setClassName(atividade.getPackageName(), RECEIVER)
        intent.setAction(ACAO)
        atividade.sendBroadcast(intent)
    except Exception as e:
        _log(f"lembretes: {e!r}")
