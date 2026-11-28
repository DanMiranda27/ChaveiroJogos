# SNES NFC — Biblioteca de jogos para navegador

Aplicativo Streamlit com EmulatorJS. Esta versão já inclui **Ultimate Mortal Kombat 3** (ROM SFC extraída do ZIP enviado para este projeto). O jogo tem ID fixo `umk3`, utilizado no endereço da etiqueta NFC.

## 1. Executar no Windows

1. Instale Python 3.10 ou superior.
2. Extraia esta pasta para um local permanente.
3. Dê dois cliques em `iniciar.bat`.
4. Na primeira execução, o arquivo cria o ambiente virtual e instala as dependências. Depois, inicia o Streamlit e abre o navegador.

O `iniciar.bat` é apenas para execução local no Windows. Ele não é usado pelo Streamlit Community Cloud.

## 2. Publicar no GitHub + Streamlit Community Cloud

**Atenção à privacidade:** o pacote inclui uma ROM comercial enviada pelo usuário. Não coloque a ROM em um repositório público nem torne o app público sem ter autorização para disponibilizar o arquivo. Um arquivo incluído em `static/` pode ser acessado por URL direta.

1. Crie um repositório **privado** no GitHub.
2. Envie para ele o conteúdo desta pasta, incluindo `app.py`, `requirements.txt`, `.streamlit/config.toml` e `static/roms/`.
3. Acesse `https://share.streamlit.io/`, conecte o GitHub e clique em **Create app**.
4. Selecione o repositório, branch `main` e arquivo principal `app.py`.
5. No campo **App URL**, tente reservar o subdomínio `snes-nfc-umk3-library`. Se estiver disponível, a URL será `https://snes-nfc-umk3-library.streamlit.app`.
6. Em **Advanced settings / Secrets** durante a criação, ou depois em **App settings → Secrets**, configure:

```toml
PUBLIC_APP_URL = "https://snes-nfc-umk3-library.streamlit.app"
ADMIN_PASSWORD = "SUA_SENHA_FORTE"
```

Se escolher outro subdomínio, substitua o valor de `PUBLIC_APP_URL` pelo endereço real do seu app.

### Privacidade no Streamlit Cloud

O Community Cloud permite tornar o app privado. Nesse modo, o celular que ler a tag precisará entrar no Streamlit com uma conta autorizada como visualizadora. Apps privados podem ser compartilhados com visualizadores convidados. A disponibilidade e o limite de apps privados dependem das regras atuais da conta do Community Cloud. Para que qualquer pessoa abra o jogo sem autenticação, seria necessário tornar o app público, o que também deixaria a ROM acessível; não faça isso sem os direitos necessários.

## 3. Tag NFC para Ultimate Mortal Kombat 3

O identificador do jogo é fixo: `umk3`.

Se o subdomínio `snes-nfc-umk3-library` for aceito no Streamlit Cloud, grave exatamente esta URL na tag:

```text
https://snes-nfc-umk3-library.streamlit.app/?game=umk3
```

O arquivo `NFC_TAG_UMK3.txt` também contém esse endereço. No aplicativo de gravação NFC, escolha gravar um registro do tipo **URL/URI**. O app apenas fornece o endereço; a escrita física da etiqueta é feita pelo celular.

**Importante:** só grave a URL definitiva depois que o Streamlit Cloud confirmar o subdomínio. Se escolher outro endereço, atualize o domínio no texto antes de gravar. A tag não deve conter `localhost`, pois esse endereço só funciona no próprio computador.

## 4. Adicionar mais jogos

- Localmente: use **Gerenciar jogos** e envie um arquivo `.sfc`, `.smc` ou `.zip` contendo exatamente uma ROM reconhecida.
- No Streamlit Cloud: para que o jogo permaneça disponível após reinicializações, inclua o arquivo autorizado em `static/roms/` no repositório e faça commit/push.

Extensões SNES reconhecidas: `.sfc`, `.smc`, `.fig`, `.gd3`, `.gd7`, `.dx2`, `.bsx` e `.swc`.

## 5. Persistência e limites

O Streamlit Community Cloud serve arquivos que já estão no repositório. Arquivos gerados durante a execução, como ROMs enviados pelo uploader, não têm persistência garantida entre sessões, reinicializações ou novos deploys. Portanto, para a biblioteca do Cloud, adicione novas ROMs ao repositório em vez de depender do uploader. O app registra automaticamente novos arquivos encontrados em `static/roms/`.

## 6. Tecnologia

- Streamlit para biblioteca e administração.
- EmulatorJS via CDN, com núcleo SNES (`snes`).
- A emulação acontece no dispositivo do usuário.
- O áudio pode exigir interação inicial por restrições do navegador.

Use somente jogos/ROMs que você tenha autorização legal para armazenar e executar.
