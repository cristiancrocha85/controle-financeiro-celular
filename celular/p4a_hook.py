"""
Gancho do python-for-android (buildozer.spec: p4a.hook = p4a_hook.py).

Registra no AndroidManifest.xml o AvisoReceiver (java/com/controlefinanceiro/avisos/),
que mostra os lembretes de vencimento e volta a agendá-los quando o celular liga.
Roda depois que o manifesto é gerado e antes do gradle montar o APK.
"""

import os

RECEIVER = """
        <receiver android:name="com.controlefinanceiro.avisos.AvisoReceiver" android:exported="false">
            <intent-filter>
                <action android:name="com.controlefinanceiro.avisos.VERIFICAR" />
            </intent-filter>
        </receiver>
        <receiver android:name="com.controlefinanceiro.avisos.AvisoReceiver$Ligou" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.BOOT_COMPLETED" />
                <action android:name="android.intent.action.MY_PACKAGE_REPLACED" />
            </intent-filter>
        </receiver>
"""


def before_apk_assemble(toolchain):
    pastas = [os.getcwd()]
    dist = getattr(getattr(toolchain, "_dist", None), "dist_dir", None)
    if dist:
        pastas.insert(0, dist)
    candidatos = [os.path.join(p, "src", "main", "AndroidManifest.xml") for p in pastas]
    manifesto = next((c for c in candidatos if os.path.exists(c)), None)
    if manifesto is None:
        # falha de propósito: sem o receiver os lembretes não funcionariam e ninguém perceberia
        raise RuntimeError("p4a_hook: AndroidManifest.xml não encontrado em " + ", ".join(candidatos))
    with open(manifesto, encoding="utf-8") as f:
        texto = f.read()
    if "AvisoReceiver" in texto:
        return
    texto = texto.replace("</application>", RECEIVER + "    </application>", 1)
    with open(manifesto, "w", encoding="utf-8") as f:
        f.write(texto)
    print("p4a_hook: AvisoReceiver registrado no AndroidManifest.xml")
