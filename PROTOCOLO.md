# Troca de arquivos entre o celular e o PC

O celular **nunca abre o banco SQLite**. Ele conversa com o programa do PC só por
arquivos JSON numa pasta da nuvem, no mesmo esquema do Ganhos App.

| Versão  | Serviço padrão | Pasta na nuvem                         |
|---------|----------------|----------------------------------------|
| Teste   | Dropbox        | `Controle Financeiro/celular_teste/`   |
| Oficial | OneDrive       | `Controle Financeiro/celular/`         |

O programa de **Teste** do PC lê só a pasta `celular_teste`, e o **Oficial** só a pasta
`celular`. Assim um nunca mexe nos dados do outro.

```
Controle Financeiro/celular/
├── pendentes/                 ← o celular grava aqui (um arquivo por lançamento)
│   ├── 20261205_143012_a1b2c3d4.json
│   └── erros/                 ← o PC move para cá o que não conseguiu importar
└── resumo.json                ← o PC grava aqui (o celular só lê)
```

Valores sempre em **centavos** (inteiro): R$ 85,00 = `8500`. Datas em `aaaa-mm-dd`.
Arquivos em UTF-8 (com ou sem BOM).

---

## 1. Celular → PC: `pendentes/*.json`

O PC importa **em ordem de nome** (o nome começa com data e hora), então um lançamento
sempre chega antes da correção dele.

### Lançamento novo (`"acao": "novo"`)

```json
{
  "versao": 1,
  "acao": "novo",
  "id": "9f1c2e7a5b0d4c3e8a6f1b2c3d4e5f60",
  "criado_em": "2026-12-05T14:30:12",
  "dispositivo": "celular",
  "tipo": "despesa",
  "valor_centavos": 8500,
  "data": "2026-12-05",
  "descricao": "Mercado",
  "conta": "Inter · Conta",
  "forma": "Pix",
  "categoria": "Mercado"
}
```

Campos que mudam com o `tipo`:

| tipo            | campos extras                                  | efeito no PC                                  |
|-----------------|------------------------------------------------|-----------------------------------------------|
| `despesa`       | `conta`, `forma`, `categoria`                  | sai da conta                                  |
| `receita`       | `conta`, `forma`, `categoria`                  | entra na conta                                |
| `transferencia` | `de`, `para`                                   | sai de `de`, entra em `para`                  |
| `cartao`        | `cartao`, `parcelas` (1 = à vista), `categoria` | compra no cartão, dividida nas faturas        |

`forma`: Pix, Débito, Dinheiro, Boleto ou Transferência (ou a lista que o PC mandar).

**Importante:** guarde o `id` do celular junto com o lançamento no banco (ex.: coluna
`app_id`). As correções usam esse id.

### Correção ou exclusão (`"acao": "corrigir"` ou `"excluir"`)

```json
{
  "versao": 1,
  "acao": "corrigir",
  "id": "c0ffee00c0ffee00c0ffee00c0ffee00",
  "criado_em": "2026-12-05T15:02:40",
  "dispositivo": "celular",
  "alvo_id": "9f1c2e7a5b0d4c3e8a6f1b2c3d4e5f60",
  "tipo": "despesa",
  "data": "2026-12-05",
  "valor_errado": 8500,
  "valor_certo": 5800,
  "alvo": { "...": "cópia do lançamento, só para o celular calcular a previsão" }
}
```

Como o PC acha o lançamento:
1. pelo `alvo_id` (o `id` que o PC mandou no resumo, ou o `app_id` de um lançamento que
   veio do celular);
2. se não achar, pela `data` + `tipo` + `valor_errado` (mesmo jeito do Ganhos App).

`excluir` apaga o lançamento; `corrigir` troca o valor por `valor_certo`.

### O que o PC faz com cada arquivo

- Importou: **apaga** o arquivo de `pendentes/` e põe o `id` em `app_confirmados` no
  próximo resumo.
- Não conseguiu (conta que não existe, lançamento da correção não encontrado...): **move**
  para `pendentes/erros/`, grava o motivo (ex.: `erros/<nome>.txt`) e põe o `id` em
  `app_erros`. No celular ele aparece em vermelho e não entra no saldo.
- Se o mesmo `id` aparecer de novo, ignore (já foi importado).

---

## 2. PC → celular: `resumo.json`

O PC grava este arquivo sempre que abre/sincroniza e depois de importar os pendentes.
Grave num `.tmp` e renomeie, para o celular nunca ler um arquivo pela metade.

```json
{
  "versao": 1,
  "gerado_em": "2026-12-05T08:12:00",
  "contas": [
    { "nome": "Nubank · Conta",     "saldo_centavos": 214010 },
    { "nome": "Nubank · Caixinhas", "saldo_centavos": 630000 },
    { "nome": "Inter · Conta",      "saldo_centavos": 162525 },
    { "nome": "Inter · Poupança",   "saldo_centavos": 250000 }
  ],
  "cartoes": [
    { "nome": "Nubank", "fatura_centavos": 117210, "limite_centavos": 300000,
      "fechamento": "2026-12-03", "vencimento": "2026-12-10" }
  ],
  "avisos": [
    { "descricao": "Conta de luz", "valor_centavos": 18430, "vencimento": "2026-12-06" }
  ],
  "lancamentos": [
    { "id": "pc-1532", "tipo": "receita", "data": "2026-12-03", "valor_centavos": 420000,
      "descricao": "Salário", "conta": "Inter · Conta", "forma": "Transferência",
      "categoria": "Salário" }
  ],
  "categorias_despesa": ["Alimentação", "Mercado", "Moradia", "Transporte", "Saúde", "Lazer", "Outros"],
  "categorias_receita": ["Salário", "Rendimentos", "Outros"],
  "formas_pagamento": ["Pix", "Débito", "Dinheiro", "Boleto", "Transferência"],
  "app_confirmados": ["9f1c2e7a5b0d4c3e8a6f1b2c3d4e5f60"],
  "app_erros": []
}
```

- `contas`: na ordem em que devem aparecer no celular. Os nomes viram as opções de conta
  na tela de lançar. O saldo total do celular é a soma delas.
- `cartoes`: fatura **atual** (aberta). Os nomes viram as opções de cartão.
- `avisos`: contas a vencer (as mesmas do aviso ao abrir o PC). O celular destaca o que
  vence hoje ou amanhã.
- `lancamentos`: os últimos 60 dias (o suficiente para o histórico). Para um lançamento
  que veio do celular, mande o `id` do celular (`app_id`); para os outros, um id do PC
  (ex.: `"pc-1532"`).
- `app_confirmados` / `app_erros`: ids dos arquivos do celular já processados. Pode
  mandar só os dos últimos 30 dias.
- As listas de categorias e formas são opcionais; sem elas o celular usa as padrão.

### Previsão no celular

Enquanto o PC não confirma, o celular soma por conta própria o efeito dos lançamentos que
ele mandou (compra no cartão entra na fatura atual só com a 1ª parcela). Esses valores
aparecem em âmbar como **saldo previsto**. Quando o resumo novo chega com os ids em
`app_confirmados`, o âmbar some e vale o número do PC.
