from __future__ import annotations

import base64
import datetime as dt
import html
import hmac
import json
import os
import secrets
import uuid

import streamlit as st
import streamlit.components.v1 as components

from drive_storage import build_drive_service, diagnose_rom_folder, download_rom, list_rom_files, load_catalog, save_catalog

APP_URL_DEFAULT = "https://chaveirojogos.streamlit.app"
DEFAULT_ROM_FOLDER_ID = "168WNO7VUjxABSk_dsI9BobaYWDGicYBy"
DEFAULT_CATALOG_FILE_ID = "14d-QCDHfBnvdu4f8fHayfuxNTOomUKXU"
EMULATOR_DATA = "https://cdn.emulatorjs.org/stable/data/"

st.set_page_config(
    page_title="ChaveiroJogos",
    page_icon="🎮",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def get_secret(name: str, default: str = "") -> str:
    try:
        value = st.secrets.get(name, default)
        if value not in (None, ""):
            return str(value).strip()
    except Exception:
        pass
    return os.getenv(name, default).strip()


def get_drive_config():
    service_json = get_secret("GCP_SERVICE_ACCOUNT_JSON")
    if not service_json:
        raise RuntimeError(
            "Falta configurar GCP_SERVICE_ACCOUNT_JSON nos Secrets do Streamlit Cloud."
        )
    try:
        service_info = json.loads(service_json)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            "GCP_SERVICE_ACCOUNT_JSON não contém um JSON válido."
        ) from exc
    service = build_drive_service(service_info)
    folder_id = get_secret("DRIVE_ROM_FOLDER_ID", DEFAULT_ROM_FOLDER_ID)
    catalog_id = get_secret("DRIVE_CATALOG_FILE_ID", DEFAULT_CATALOG_FILE_ID)
    if not folder_id or not catalog_id:
        raise RuntimeError("Configure os IDs da pasta ROMs e do catalog.json.")
    return service, folder_id, catalog_id


def public_url() -> str:
    return get_secret("PUBLIC_APP_URL", APP_URL_DEFAULT).rstrip("/")


def timestamp() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def game_identifier(title: str) -> str:
    if title.strip().casefold() == "ultimate mortal kombat 3":
        return "umk3"
    return uuid.uuid4().hex[:12]


@st.cache_resource(show_spinner=False)
def drive_service_from_json(service_json: str):
    info = json.loads(service_json)
    return build_drive_service(info)


def drive_service_and_ids():
    service_json = get_secret("GCP_SERVICE_ACCOUNT_JSON")
    if not service_json:
        raise RuntimeError(
            "A integração com o Google Drive ainda não foi configurada nos Secrets."
        )
    try:
        json.loads(service_json)
    except json.JSONDecodeError as exc:
        raise RuntimeError("A credencial JSON da conta de serviço está inválida.") from exc
    service = drive_service_from_json(service_json)
    folder_id = get_secret("DRIVE_ROM_FOLDER_ID", DEFAULT_ROM_FOLDER_ID)
    catalog_id = get_secret("DRIVE_CATALOG_FILE_ID", DEFAULT_CATALOG_FILE_ID)
    return service, folder_id, catalog_id


def make_player_html(title: str, rom_data: bytes) -> str:
    encoded_rom = base64.b64encode(rom_data).decode("ascii")
    safe_title = html.escape(title)
    rom_js = json.dumps(encoded_rom)
    data_js = json.dumps(EMULATOR_DATA)
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<style>
*{{box-sizing:border-box}}
html,body{{margin:0;padding:0;background:#090d18;color:#fff;font-family:Arial,sans-serif}}
.shell{{width:100%;min-height:560px;padding:10px;background:linear-gradient(145deg,#111a2d,#090d18);border:1px solid #26334c;border-radius:16px}}
.top{{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:0 auto 10px;max-width:1000px}}
.name{{font-size:15px;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.hint{{color:#9eabc2;font-size:11px}}
#game{{width:100%;height:min(68vh,620px);min-height:360px;margin:auto;overflow:hidden}}
#game canvas{{max-width:100%!important}}
.foot{{color:#8492aa;font-size:11px;text-align:center;padding-top:8px}}
@media(max-width:600px){{.shell{{padding:7px;border-radius:10px}}#game{{min-height:300px;height:58vh}}.hint{{display:none}}}}
</style>
</head>
<body>
<div class="shell">
  <div class="top">
    <div class="name">🎮 {safe_title}</div>
    <div class="hint">Toque na tela para ativar o áudio, se necessário</div>
  </div>
  <div id="game"></div>
  <div class="foot">Controles virtuais disponíveis no celular • Use o menu do emulador para tela cheia</div>
</div>
<script>
(function() {{
  const encoded = {rom_js};
  const binary = atob(encoded);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  const romBlob = new Blob([bytes], {{type: "application/octet-stream"}});
  window.EJS_player = "#game";
  window.EJS_core = "snes";
  window.EJS_gameUrl = URL.createObjectURL(romBlob);
  window.EJS_pathtodata = {data_js};
  window.EJS_language = "pt-BR";
  window.EJS_startOnLoaded = true;
  window.EJS_color = "#6d5dfc";
  const loader = document.createElement("script");
  loader.src = {data_js} + "loader.js";
  document.body.appendChild(loader);
}})();
</script>
</body>
</html>"""


def show_customer_landing():
    st.markdown(
        """
        <style>
        .block-container{max-width:760px;padding-top:14vh}
        .hero{padding:38px 24px;border:1px solid #293751;border-radius:22px;
              background:linear-gradient(145deg,#17233a,#0b1020);text-align:center}
        .hero-icon{font-size:56px;margin-bottom:10px}
        .hero h1{font-size:32px;margin:0 0 8px}
        .hero p{color:#aab7cd;margin:0}
        </style>
        <div class="hero">
          <div class="hero-icon">🎮</div>
          <h1>ChaveiroJogos</h1>
          <p>Aproxime a tag NFC do seu chaveiro para abrir o jogo.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def admin_login() -> bool:
    password = get_secret("ADMIN_PASSWORD")
    st.title("Painel administrativo")
    if not password:
        st.error("Painel bloqueado: configure ADMIN_PASSWORD nos Secrets do Streamlit Cloud.")
        return False
    if st.session_state.get("admin_authenticated", False):
        return True
    with st.form("admin_login"):
        entered = st.text_input("Senha administrativa", type="password")
        submitted = st.form_submit_button("Entrar", type="primary", use_container_width=True)
    if submitted:
        if hmac.compare_digest(entered, password):
            st.session_state.admin_authenticated = True
            st.rerun()
        st.error("Senha incorreta.")
    return False


def load_admin_catalog(service, catalog_id: str):
    try:
        return load_catalog(service, catalog_id)
    except Exception as exc:
        st.error("Não foi possível acessar o catálogo privado no Drive.")
        st.caption(str(exc))
        return None


def render_admin(service, folder_id: str, catalog_id: str):
    st.title("Gerenciamento ChaveiroJogos")
    st.caption("Área administrativa. Os visitantes que chegam por NFC não veem esta biblioteca.")
    if st.button("Sair do painel"):
        st.session_state.admin_authenticated = False
        st.rerun()

    catalog = load_admin_catalog(service, catalog_id)
    if catalog is None:
        return

    games_tab, tags_tab, setup_tab = st.tabs(["Jogos", "Etiquetas NFC", "Configuração"])

    with games_tab:
        st.subheader("Cadastrar jogo a partir da pasta privada")
        try:
            drive_files = list_rom_files(service, folder_id)
        except Exception as exc:
            drive_files = []
            st.error("Não foi possível listar a pasta ROMs.")
            st.caption(str(exc))

        registered_file_ids = {game.get("drive_file_id") for game in catalog["games"]}
        available_files = [item for item in drive_files if item["id"] not in registered_file_ids]

        if not drive_files:
            st.info("Nenhuma ROM compatível encontrada. Envie arquivos .sfc ou .smc para a pasta ROMs no Google Drive.")
        elif not available_files:
            st.success("Todas as ROMs encontradas já estão cadastradas.")
        else:
            display = {
                item["id"]: f'{item["name"]}  •  {int(item.get("size", 0)) / (1024 * 1024):.2f} MiB'
                for item in available_files
            }
            with st.form("register_drive_rom"):
                selected_id = st.selectbox(
                    "Arquivo ROM",
                    options=list(display),
                    format_func=lambda value: display[value],
                )
                title = st.text_input("Nome que aparecerá para o jogador")
                description = st.text_input("Descrição opcional")
                submitted = st.form_submit_button("Cadastrar jogo", type="primary", use_container_width=True)
            if submitted:
                if not title.strip():
                    st.error("Informe o nome do jogo.")
                else:
                    try:
                        from drive_storage import inspect_rom_file
                        metadata = inspect_rom_file(service, selected_id, folder_id)
                        identifier = game_identifier(title)
                        if any(game.get("id") == identifier for game in catalog["games"]):
                            raise ValueError("Já existe um jogo com esse identificador. Verifique os cadastros existentes.")
                        catalog["games"].append({
                            "id": identifier,
                            "title": title.strip(),
                            "description": description.strip(),
                            "drive_file_id": selected_id,
                            "drive_filename": metadata["name"],
                            "created_at": timestamp(),
                            "active": True,
                        })
                        save_catalog(service, catalog_id, catalog)
                        st.success(f"Jogo cadastrado. Identificador interno: {identifier}")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Não foi possível cadastrar o jogo: {exc}")

        st.divider()
        st.subheader("Jogos cadastrados")
        if not catalog["games"]:
            st.caption("Nenhum jogo cadastrado.")
        for game in catalog["games"]:
            with st.container(border=True):
                left, right = st.columns([4, 1])
                with left:
                    st.markdown(f"**{game.get('title', 'Jogo sem título')}**")
                    st.caption(f"ID: {game.get('id')} · Arquivo: {game.get('drive_filename', 'ROM no Drive')}")
                    st.caption("Ativo" if game.get("active", True) else "Desativado")
                with right:
                    if game.get("active", True):
                        if st.button("Desativar", key=f"disable_game_{game['id']}"):
                            game["active"] = False
                            save_catalog(service, catalog_id, catalog)
                            st.rerun()
                    else:
                        if st.button("Ativar", key=f"enable_game_{game['id']}"):
                            game["active"] = True
                            save_catalog(service, catalog_id, catalog)
                            st.rerun()

    with tags_tab:
        st.subheader("Gerar etiqueta individual")
        active_games = [game for game in catalog["games"] if game.get("active", True)]
        if not active_games:
            st.info("Cadastre pelo menos um jogo ativo.")
        else:
            game_labels = {game["id"]: game["title"] for game in active_games}
            with st.form("create_tag"):
                selected_game = st.selectbox(
                    "Jogo associado",
                    options=list(game_labels),
                    format_func=lambda value: game_labels[value],
                )
                label = st.text_input("Identificação interna", placeholder="Ex.: UMK3 - chaveiro lote 01")
                create = st.form_submit_button("Gerar link NFC", type="primary", use_container_width=True)
            if create:
                token = secrets.token_urlsafe(32)
                catalog["tags"].append({
                    "id": uuid.uuid4().hex,
                    "token": token,
                    "game_id": selected_game,
                    "label": label.strip(),
                    "active": True,
                    "created_at": timestamp(),
                    "revoked_at": None,
                })
                try:
                    save_catalog(service, catalog_id, catalog)
                    link = f"{public_url()}/?tag={token}"
                    st.success("Etiqueta criada. Grave esta URL como registro NFC do tipo URL/URI.")
                    st.code(link, language=None)
                    st.caption("Copie e guarde este endereço agora. O token completo não será exibido novamente.")
                except Exception as exc:
                    st.error(f"Não foi possível gravar a etiqueta no catálogo privado: {exc}")

        st.divider()
        st.subheader("Etiquetas cadastradas")
        games_by_id = {game["id"]: game for game in catalog["games"]}
        for tag in reversed(catalog["tags"]):
            linked_game = games_by_id.get(tag.get("game_id"), {})
            status = "Ativa" if tag.get("active") else "Revogada"
            with st.container(border=True):
                c1, c2 = st.columns([4, 1])
                with c1:
                    st.markdown(f"**{tag.get('label') or 'Etiqueta sem nome'}**")
                    st.caption(f"{linked_game.get('title', 'Jogo removido')} · {status} · {tag.get('created_at', '')}")
                with c2:
                    if tag.get("active"):
                        if st.button("Revogar", key=f"revoke_{tag['id']}"):
                            tag["active"] = False
                            tag["revoked_at"] = timestamp()
                            try:
                                save_catalog(service, catalog_id, catalog)
                                st.success("Etiqueta revogada.")
                                st.rerun()
                            except Exception as exc:
                                st.error(f"Não foi possível revogar: {exc}")

    with setup_tab:
        st.subheader("Configuração da integração")
        st.markdown(
            """
            **Conta proprietária do Drive:** nossogpt.2025@gmail.com

            **Conta de serviço:** chaveirojogos-app@chaveirojogos.iam.gserviceaccount.com

            - Compartilhe a pasta ROMs com a conta de serviço como **Leitor**.
            - Compartilhe apenas o arquivo catalog.json com a conta de serviço como **Editor**.
            - Mantenha ambos os recursos com acesso geral **Restrito**.
            - Nunca coloque a chave JSON no GitHub.
            """
        )
        st.code(
            'PUBLIC_APP_URL = "https://chaveirojogos.streamlit.app"\\n'
            'ADMIN_PASSWORD = "SENHA_FORTE"\\n'
            'DRIVE_ROM_FOLDER_ID = "' + folder_id + '"\\n'
            'DRIVE_CATALOG_FILE_ID = "' + catalog_id + '"\\n\\n'
            "GCP_SERVICE_ACCOUNT_JSON = '''COLE_AQUI_O_CONTEUDO_COMPLETO_DO_JSON_DA_CONTA_DE_SERVICO'''",
            language="toml",
        )
        st.warning("Configure esses valores em Streamlit Cloud → App settings → Secrets. O conteúdo da credencial deve ficar somente nos Secrets.")

        st.divider()
        st.subheader("Diagnóstico da pasta ROMs")
        st.caption("Use este teste se algum arquivo enviado ao Drive não aparecer na lista de jogos.")
        if st.button("Verificar acesso e arquivos da pasta ROMs", key="diagnose_rom_folder"):
            try:
                report = diagnose_rom_folder(service, folder_id)
                st.success(f"A conta de serviço conseguiu acessar a pasta “{report['folder_name']}”.")
                st.write(f"Arquivos e subpastas diretamente dentro dela: **{report['total_children']}**.")
                st.write(f"Arquivos com extensão reconhecida: **{len(report['recognized'])}**.")
                if report["recognized"]:
                    st.write("ROMs reconhecidas:")
                    st.dataframe(report["recognized"], use_container_width=True, hide_index=True)
                if report["unrecognized"]:
                    st.write("Outros arquivos encontrados (não são tratados como ROM):")
                    st.dataframe(report["unrecognized"], use_container_width=True, hide_index=True)
                if not report["total_children"]:
                    st.warning("A pasta está vazia para a conta de serviço. Confira se o arquivo foi enviado diretamente para esta pasta e se ela foi compartilhada com a conta de serviço.")
                elif not report["recognized"]:
                    st.warning("Há arquivos na pasta, mas nenhum usa uma extensão aceita: .sfc, .smc, .fig, .gd3, .gd7, .dx2, .bsx ou .swc.")
            except Exception as exc:
                st.error("Não foi possível listar o conteúdo da pasta ROMs.")
                st.code(str(exc))


def render_customer_game(token: str):
    if not token or len(token) > 200:
        show_customer_landing()
        return

    try:
        service, folder_id, catalog_id = drive_service_and_ids()
        catalog = load_catalog(service, catalog_id)
    except Exception:
        st.title("ChaveiroJogos")
        st.error("O serviço de jogos está temporariamente indisponível. Tente novamente mais tarde.")
        return

    tag = next(
        (item for item in catalog["tags"] if hmac.compare_digest(str(item.get("token", "")), token)),
        None,
    )
    if not tag or not tag.get("active", False):
        st.title("ChaveiroJogos")
        st.error("Esta etiqueta não está ativa ou não foi reconhecida.")
        return

    game = next((item for item in catalog["games"] if item.get("id") == tag.get("game_id")), None)
    if not game or not game.get("active", True):
        st.title("ChaveiroJogos")
        st.error("Este jogo não está disponível no momento.")
        return

    try:
        with st.spinner("Preparando seu jogo..."):
            rom_bytes, _filename = download_rom(service, game["drive_file_id"], folder_id)
        st.markdown(
            "<style>.block-container{max-width:1100px;padding-top:1rem}</style>",
            unsafe_allow_html=True,
        )
        st.title(f"🎮 {game['title']}")
        if game.get("description"):
            st.caption(game["description"])
        components.html(make_player_html(game["title"], rom_bytes), height=710, scrolling=False)
    except Exception:
        st.title("ChaveiroJogos")
        st.error("Não foi possível carregar este jogo. Verifique se a ROM continua na pasta privada do Drive.")


def main():
    st.markdown(
        """
        <style>
        .stApp{background:radial-gradient(ellipse at top,#18233b 0%,#0b1020 48%,#080c16 100%)}
        h1,h2,h3{letter-spacing:-.03em}
        </style>
        """,
        unsafe_allow_html=True,
    )

    admin_requested = st.query_params.get("admin", "") == "1"
    tag_token = st.query_params.get("tag", "")

    if admin_requested:
        if admin_login():
            try:
                service, folder_id, catalog_id = drive_service_and_ids()
                render_admin(service, folder_id, catalog_id)
            except Exception as exc:
                st.title("Painel administrativo")
                st.error(f"Não foi possível conectar ao Google Drive: {exc}")
        return

    if tag_token:
        render_customer_game(str(tag_token))
    else:
        show_customer_landing()


if __name__ == "__main__":
    main()
