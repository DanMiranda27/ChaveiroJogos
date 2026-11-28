# ChaveiroJogos — jogos individuais por NFC

Aplicativo Streamlit com EmulatorJS e armazenamento privado no Google Drive. O visitante que lê uma etiqueta NFC recebe somente o jogo associado ao token. A biblioteca não é exibida na página do cliente.

## Como funciona

- As ROMs ficam em uma pasta privada do Google Drive.
- O Streamlit autentica usando uma conta de serviço do Google Cloud.
- O painel administrativo cadastra ROMs que encontra na pasta.
- Cada chaveiro recebe um token aleatório exclusivo.
- A etiqueta abre https://chaveirojogos.streamlit.app/?tag=TOKEN.
- O app valida o token, localiza o jogo e entrega somente aquela ROM ao navegador.
- Uma etiqueta pode ser revogada sem afetar outras etiquetas do mesmo jogo.

Conta proprietária do Drive: nossogpt.2025@gmail.com.

## 1. Estrutura no Google Drive

Crie uma pasta privada chamada ChaveiroJogos e dentro dela:
- uma pasta chamada ROMs, para os arquivos de jogo;
- um arquivo chamado catalog.json, diretamente na pasta principal.

O arquivo catalog.json deve iniciar com:

    {
      "schema_version": 1,
      "games": [],
      "tags": []
    }

Mantenha o acesso geral dos dois recursos como Restrito. Não use "Qualquer pessoa com o link".

## 2. Permissões para a conta de serviço

Conta de serviço:
chaveirojogos-app@chaveirojogos.iam.gserviceaccount.com

Compartilhe somente:
- Pasta ROMs: permissão Leitor.
- Arquivo catalog.json: permissão Editor.

Não é necessário compartilhar a pasta principal ChaveiroJogos. A conta de serviço não precisa de acesso ao restante do Drive.

## 3. Secrets do Streamlit Cloud

Abra o app em https://share.streamlit.io/, entre em App settings → Secrets e configure:

    PUBLIC_APP_URL = "https://chaveirojogos.streamlit.app"
    ADMIN_PASSWORD = "CRIE_UMA_SENHA_FORTE"
    DRIVE_ROM_FOLDER_ID = "168WNO7VUjxABSk_dsI9BobaYWDGicYBy"
    DRIVE_CATALOG_FILE_ID = "14d-QCDHfBnvdu4f8fHayfuxNTOomUKXU"

    GCP_SERVICE_ACCOUNT_JSON = '''
    COLE AQUI O CONTEUDO COMPLETO DO ARQUIVO JSON BAIXADO DO GOOGLE CLOUD
    '''

Importante: substitua o texto de exemplo pelo JSON completo, preservando as aspas e as sequências \n do campo private_key. O delimitador triplo de aspas simples deve ficar antes e depois do JSON, sem indentação dentro do conteúdo. Nunca adicione esse arquivo ao GitHub ou envie sua chave privada em mensagens.

## 4. Cadastrar jogos e criar tags

Abra:
https://chaveirojogos.streamlit.app/?admin=1

1. Entre com ADMIN_PASSWORD.
2. Envie as ROMs permitidas para a pasta ROMs no Drive.
3. Na aba Jogos, selecione uma ROM e cadastre o título.
4. Na aba Etiquetas NFC, selecione o jogo e gere um link individual.
5. Grave o link no chip NFC como registro URL/URI.
6. Para bloquear uma etiqueta, use Revogar no painel.

O título Ultimate Mortal Kombat 3 recebe o ID interno fixo umk3. O arquivo ROM precisa estar no Drive e ser cadastrado no painel antes de gerar a etiqueta.

## 5. Experiência do cliente e limites

Sem token, o visitante vê somente a tela de aproximação. Com token válido, vê somente o jogo correspondente. O painel administrativo exige senha e não aparece para o cliente.

O token é uma credencial de acesso: quem copiar a URL pode usar aquele acesso até a revogação. A ROM precisa ser transmitida ao navegador para emulação, então um usuário tecnicamente habilidoso poderá copiar o arquivo depois de recebê-lo. Esta arquitetura protege a biblioteca privada e permite revogar links, mas não impede cópia local.

Use somente ROMs que você tenha autorização para armazenar e executar.

## 6. Execução local no Windows

O arquivo iniciar.bat continua sendo usado apenas para iniciar o app localmente. Para testar localmente, crie .streamlit/secrets.toml com os mesmos Secrets do Streamlit Cloud. O arquivo de Secrets não deve ser versionado.

## Tela de apresentação personalizada por jogo

Cada jogo pode ter uma imagem de fundo própria, exibida depois da leitura da tag NFC e antes de iniciar o emulador.

1. Coloque a imagem JPG, PNG ou WEBP diretamente na mesma pasta privada `ROMs` do Google Drive.
2. Use uma imagem horizontal, preferencialmente 16:9, com até 8 MiB.
3. No painel administrativo, abra **Jogos**.
4. No cadastro, selecione a imagem de apresentação; para jogos já cadastrados, use o formulário **Imagem de fundo desta apresentação**.
5. Salve. Todas as etiquetas associadas ao jogo passarão a usar essa imagem.

Não é necessário criar outra pasta, conceder novas permissões ou adicionar Secrets. O fundo é lido do Drive pela conta de serviço e enviado ao navegador junto da página do jogo. A tela mostra o título e o botão **JOGAR AGORA**; o emulador só é iniciado depois do toque, o que também ajuda a liberar o áudio no navegador.
