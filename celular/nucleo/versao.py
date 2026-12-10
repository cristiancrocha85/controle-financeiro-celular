# Versão do app do celular. O buildozer.spec lê este número (version.regex),
# então o APK e o que aparece no app são sempre iguais. Suba a cada mudança.
__version__ = "1.0.3"

NOVIDADES = {
    "1.0.3": [
        "Atualizar só no Início: puxe a tela para baixo para enviar os lançamentos e trazer os saldos do PC",
        "O app não sincroniza mais sozinho (nem ao abrir, nem ao lançar)",
        "Nas outras telas, puxar para baixo não faz mais nada",
    ],
    "1.0.2": [
        "Notificação dos vencimentos: na véspera e no dia (às 9h), com o app fechado",
        "Vale para as contas a pagar e as faturas dos cartões que o PC manda",
        "Atualização automática: ao abrir, o app avisa quando sai versão nova e baixa pelo GitHub",
    ],
    "1.0.1": [
        "Login do Dropbox com o nome Controle Financeiro (antes aparecia Ganhos App)",
    ],
    "1.0.0": [
        "Primeira versão: Início, Lançar, Histórico, Corrigir e Ajustes",
        "Despesa, receita, transferência e compra no cartão (com parcelas)",
        "Forma de pagamento: Pix, débito, dinheiro, boleto e transferência",
        "Saldo previsto na hora (em âmbar até o PC confirmar)",
        "Previsão dos saldos ao corrigir ou excluir um lançamento",
        "Funciona sem internet: os lançamentos ficam na fila e vão depois",
        "Tema claro, escuro e automático",
    ],
}
