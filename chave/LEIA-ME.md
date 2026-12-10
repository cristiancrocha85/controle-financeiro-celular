# Chave de assinatura dos APKs

`debug.keystore` assina todos os APKs gerados pelo GitHub (o workflow copia para
`~/.android/debug.keystore` antes do build). Com a chave sempre igual, uma versão nova
instala **por cima** da anterior e os dados do app ficam.

Não apague nem troque esta chave: com outra chave, o Android recusa a atualização e é
preciso desinstalar o app (perdendo o que estiver só no celular).

Senha da chave e do alias: `android` (padrão de chave de depuração).
