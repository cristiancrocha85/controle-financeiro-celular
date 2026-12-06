name: Gerar APK do celular

# Gera os dois apps de uma vez:
#   app-controle-financeiro-teste.apk   -> "Controle Financeiro Teste" (Dropbox, pasta Controle Financeiro/celular_teste)
#   app-controle-financeiro-oficial.apk -> "Controle Financeiro"       (OneDrive, pasta Controle Financeiro/celular)
# Os dois podem ficar instalados juntos no celular (pacotes diferentes).

on:
  workflow_dispatch:        # botão "Run workflow" na aba Actions
  push:
    paths:
      - "celular/**"
      - ".github/workflows/**"

jobs:
  apk:
    runs-on: ubuntu-22.04
    strategy:
      fail-fast: false
      matrix:
        variante: [teste, oficial]
    steps:
      - uses: actions/checkout@v6

      - uses: actions/setup-python@v6
        with:
          python-version: "3.11"

      - uses: actions/setup-java@v5
        with:
          distribution: temurin
          java-version: "17"

      - name: Dependências
        run: |
          sudo apt-get update
          sudo apt-get install -y git zip unzip autoconf automake libtool pkg-config \
            zlib1g-dev libncurses5-dev libncursesw5-dev libtinfo5 cmake libffi-dev libssl-dev
          pip install --upgrade buildozer "Cython==0.29.33" virtualenv

      - name: Preparar a versão oficial
        if: matrix.variante == 'oficial'
        working-directory: celular
        run: |
          sed -i 's/^TESTE = True/TESTE = False/' nucleo/config.py
          sed -i 's/^title = .*/title = Controle Financeiro/' buildozer.spec
          sed -i 's/^package.name = .*/package.name = controlefinanceiro/' buildozer.spec
          sed -i 's/icone_teste.png/icone_oficial.png/; s/abertura_teste.png/abertura_oficial.png/' buildozer.spec
          grep -n "^TESTE" nucleo/config.py
          grep -n "^title\|^package.name\|filename" buildozer.spec

      - name: Cache do buildozer
        uses: actions/cache@v5
        with:
          path: |
            ~/.buildozer
            celular/.buildozer
          key: buildozer-${{ matrix.variante }}-${{ hashFiles('celular/buildozer.spec') }}
          restore-keys: buildozer-${{ matrix.variante }}-

      - name: Gerar APK
        working-directory: celular
        run: |
          SDK="$HOME/.buildozer/android/platform/android-sdk"
          if yes | buildozer android debug > build.log 2>&1; then
            echo "APK gerado na primeira tentativa"
          elif grep -q "Aidl not found" build.log; then
            # O buildozer tenta instalar as build-tools mais novas da lista; quando a mais
            # nova é uma "rc" (prévia do Google), ela não instala e falta o aidl.
            # Instala a 34.0.0 (estável) e roda de novo.
            echo "Instalando build-tools 34.0.0 e tentando de novo..."
            yes | "$SDK/tools/bin/sdkmanager" --sdk_root="$SDK" "build-tools;34.0.0" > sdk.log 2>&1 || { tail -n 40 sdk.log; exit 1; }
            yes | buildozer android debug > build.log 2>&1 || { echo "===== ULTIMAS LINHAS ====="; tail -n 150 build.log; exit 1; }
          else
            echo "===== ULTIMAS LINHAS ====="; tail -n 150 build.log; exit 1
          fi
          tail -n 20 build.log

      - uses: actions/upload-artifact@v6
        if: failure()
        with:
          name: log-do-erro-${{ matrix.variante }}
          path: celular/build.log

      - name: Nome curto do APK
        working-directory: celular/bin
        run: |
          mv *.apk app-controle-financeiro-${{ matrix.variante }}.apk
          ls -l

      - uses: actions/upload-artifact@v6
        with:
          name: app-controle-financeiro-${{ matrix.variante }}
          path: celular/bin/app-controle-financeiro-${{ matrix.variante }}.apk
