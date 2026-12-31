# Mini Postman

Cliente HTTP simples, com interface gráfica, para testar APIs. Feito em Python com Tkinter, sem dependências externas.

- Envia GET, POST, PUT, PATCH, DELETE, HEAD e OPTIONS
- Salva requisições em uma coleção
- Captura valores da resposta (como um token) e reutiliza em outras requisições
- Aceita o body em JSON ou em um formato simplificado

## Como rodar

Precisa de Python 3.8 ou mais novo, com Tkinter. No Ubuntu/Debian, se o Tkinter não estiver instalado:

```bash
sudo apt install python3-tk
```

Depois, na pasta do projeto:

```bash
python3 mini_postman.py
```

## Como usar

### Enviar uma requisição

Escolha o método, digite a URL e clique em **Enviar**. Se a URL não tiver `http://` ou `https://`, o programa usa `http://`.

Os headers são escritos um por linha:

```
Authorization: Bearer {{token}}
Accept: application/json
```

### Body

Pode ser JSON normal ou o formato simplificado:

```
nome: Silva, João
idade: 30
itens: [1, 2]
```

que é enviado como:

```json
{"nome": "Silva, João", "idade": 30, "itens": [1, 2]}
```

No formato simplificado:

- Os campos podem ficar um por linha ou separados por vírgula: `nome: Ana, idade: 30`.
- Se o texto tiver uma vírgula e depois dois-pontos, use aspas: `obs: "ligar, às 10:30"`.
- Números com 11 ou 14 dígitos (CPF, celular, CNPJ) são enviados como texto. Para enviar como número, use JSON.

O `Content-Type: application/json` é adicionado automaticamente. Se você mesmo escrever um `Content-Type` nos headers, mesmo que seja esse, o body é enviado exatamente como foi digitado, sem conversão do formato simplificado.

### Variáveis

Para capturar um valor da resposta, adicione no campo Headers uma linha com `@nome = caminho`:

```
@token = data.token
```

Se a resposta for `{"data": {"token": "abc"}}`, a variável `token` passa a valer `abc`. Essa linha não é enviada para a API, e a captura só acontece em respostas de sucesso (2xx). Para listas, use a posição, começando em 0: `@id = itens.0.id`.

Depois, use `{{token}}` na URL, nos headers ou no body. Se a variável não existir, a requisição não é enviada e o programa avisa.

### Coleção

Digite um nome no campo **Coleção** e clique em **Salvar**. Para carregar uma requisição, escolha o nome na lista.

### Atalhos

| Atalho | Ação |
| --- | --- |
| `Ctrl+Enter` | Enviar (nos campos de texto) |
| `Enter` | Enviar (no campo da URL) |
| `Ctrl+S` | Salvar na coleção |
| `Ctrl+A` | Selecionar tudo |
| `Ctrl+Q` | Sair |

## Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `mini_postman.py` | O programa inteiro |
| `colecao.json` | Requisições salvas |
| `variaveis.json` | Variáveis capturadas (criado na primeira captura) |

## Segurança

O `variaveis.json` guarda os tokens sem criptografia. Ele está no `.gitignore` e só o seu usuário pode ler, mas não o compartilhe. Nos headers salvos, use `{{token}}` em vez do token real, porque o `colecao.json` não é ignorado pelo Git.

## Limitações

- Redirects não são seguidos: o destino aparece no status, como `302 Found (1 ms) → /destino`.
- O tempo limite é de 30 segundos, sem botão para cancelar.
- Não há envio de arquivos (multipart).
