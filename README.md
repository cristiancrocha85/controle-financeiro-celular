# Controle Financeiro — app do celular

App Android para lançar despesas, receitas, transferências e compras no cartão pelo
celular. Os lançamentos vão para uma pasta na nuvem (OneDrive ou Dropbox) e o programa
do PC importa. O celular mostra os saldos que o PC manda e, enquanto o PC não confirma,
o **saldo previsto** em âmbar.

Mesma base do Ganhos App (Python + Kivy, APK gerado pelo GitHub).

## Duas versões

| | Teste | Oficial |
|---|---|---|
| Nome no celular | Controle Financeiro Teste | Controle Financeiro |
| Pacote | `com.controlefinanceiro.controlefinanceiroteste` | `com.controlefinanceiro.controlefinanceiro` |
| Ícone | carteira com faixa **TESTE** | carteira |
| Nuvem (padrão) | Dropbox | OneDrive |
| Pasta | `Controle Financeiro/celular_teste` | `Controle Financeiro/celular` |

As duas podem ficar instaladas juntas. Use a de Teste primeiro; quando estiver tudo certo,
passe para a Oficial.

## Gerar os APKs (GitHub)

1. Crie um repositório no GitHub (ex.: `controle-financeiro-celular`) e envie esta pasta.
2. A cada envio que mexe em `celular/` o GitHub gera os dois APKs sozinho. Para gerar sem
   mudar nada: aba **Actions** → **Gerar APK do celular** → **Run workflow**.
3. No fim (uns 20–30 min na primeira vez), abra a execução e baixe os artefatos
   **app-controle-financeiro-teste** e **app-controle-financeiro-oficial**. Cada um é um .zip com o APK de mesmo nome (`app-controle-financeiro-teste.apk` / `app-controle-financeiro-oficial.apk`).
4. Passe o APK para o celular e instale (o Android pede para permitir "fontes desconhecidas").

Para subir uma versão nova: troque o número em `celular/nucleo/versao.py` (e as novidades) e
envie para a branch `main`. O GitHub gera os APKs e publica a Release `vX.Y.Z` com os dois anexados.

## Atualização automática

Ao abrir (e em Ajustes › Procurar atualização), o app consulta a última Release do GitHub. Se a
versão for mais nova, pergunta se quer atualizar e abre o download do APK da sua versão (Teste ou
Oficial); depois é só tocar no arquivo baixado para instalar **por cima** — os dados continuam.

Isso só funciona porque todos os APKs são assinados com a mesma chave (`chave/debug.keystore`).
Não apague essa chave.

## Pastas

```
celular/
  main.py            abre o app (no Teste grava Download/controle_financeiro_log.txt)
  tela.py            o app: navegação, sincronização, correções
  nucleo/            regras sem tela (dá para testar no PC)
    config.py        TESTE = True/False, pastas, listas padrão
    fila.py          lançamentos na fila / enviados / resumo do PC
    saldo.py         saldo previsto, faturas, previsão da correção
    armazenamento.py OneDrive e Dropbox
  ui/                telas (Início, Lançar, Histórico, Corrigir, Ajustes) e cores
  assets/            ícones, abertura, fontes
ferramentas/gerar_imagens.py   refaz os ícones (pode usar o ícone do PC: assets/logo_origem.png)
testes/teste_nucleo.py         testa o caminho celular → nuvem → PC → celular
PROTOCOLO.md                   formato dos arquivos que o programa do PC precisa ler e gravar
```

## Lembretes de vencimento

Na véspera e no dia do vencimento (às 9h), o celular mostra uma notificação para cada conta a
pagar e cada fatura de cartão que o PC mandou no `resumo.json`, mesmo com o app fechado.

- `nucleo/lembretes.py` monta a lista (testável no PC).
- `notificacoes.py` grava `lembretes.json` e chama o Android.
- `java/com/controlefinanceiro/avisos/AvisoReceiver.java` mostra a notificação e agenda a próxima
  (AlarmManager); volta a agendar quando o celular reinicia.
- `p4a_hook.py` registra o receiver no AndroidManifest.xml durante o build.

No Android 13 ou mais novo, o app pede permissão para notificar na primeira vez que abre.

## Testar no PC

```
python testes/teste_nucleo.py
```

## O que falta no PC

O programa WPF precisa importar `pendentes/*.json` e gravar `resumo.json`, como está em
[PROTOCOLO.md](PROTOCOLO.md). Até lá o app já funciona para lançar (os lançamentos ficam
esperando na pasta), mas os saldos mostrados partem de zero.
