from __future__ import annotations

import os

# Work around Arrow's bundled mimalloc/thread initialization SIGSEGV on Streamlit Cloud.
# This must be set before importing Streamlit or any dependency that can load PyArrow.
os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")

import base64
import datetime as dt
import html
import hmac
import json
import secrets
import uuid

import streamlit as st

from drive_storage import build_drive_service, diagnose_rom_folder, download_cover_image, download_rom, list_image_files, list_rom_files, load_catalog, save_catalog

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


def make_player_html(title: str, description: str, rom_data: bytes, cover_data_uri: str = "") -> str:
    encoded_rom = base64.b64encode(rom_data).decode("ascii")
    safe_title = html.escape(title)
    safe_description = html.escape(description or "Prepare-se para jogar. Sua aventura começa aqui.")
    safe_cover_uri = html.escape(cover_data_uri, quote=True)
    rom_js = json.dumps(encoded_rom)
    data_js = json.dumps(EMULATOR_DATA)

    if safe_cover_uri:
        cover_markup = (
            '<div class="cover-shell">'
            '<img class="game-cover" src="' + safe_cover_uri
            + '" alt="Capa de ' + html.escape(title, quote=True) + '">'
            '</div>'
        )
    else:
        cover_markup = (
            '<div class="cover-shell cover-placeholder">'
            '<span class="placeholder-icon">🎮</span>'
            '<span class="placeholder-label">CAPA DO JOGO</span>'
            '</div>'
        )

    template = """<div id="chaveiro-player-root">
<style>
#chaveiro-player-root{position:relative;width:100%;min-height:760px;background:#080c16;color:#fff;font-family:Arial,sans-serif}
#chaveiro-player-root *{box-sizing:border-box}
#intro{
  min-height:700px;width:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;
  padding:30px 20px;background:radial-gradient(ellipse at 50% 8%,#263a60 0%,#17243d 42%,#080c16 88%);
  border:1px solid #293751;border-radius:18px;overflow:hidden;text-align:center
}
.cover-shell{
  width:clamp(190px,28vw,270px);height:clamp(260px,46vh,370px);
  display:flex;align-items:center;justify-content:center;margin:0 auto 22px;padding:9px;
  border:1px solid rgba(255,255,255,.23);border-radius:14px;
  background:linear-gradient(145deg,rgba(255,255,255,.16),rgba(255,255,255,.035));
  box-shadow:0 22px 55px rgba(0,0,0,.48),0 0 30px rgba(108,123,255,.12)
}
.game-cover{
  display:block;width:100%;height:100%;object-fit:contain;
  border-radius:7px;background:rgba(5,8,16,.55)
}
.cover-placeholder{flex-direction:column;gap:14px;color:#aab7cd}
.placeholder-icon{font-size:48px}
.placeholder-label{font-size:10px;letter-spacing:.18em}
.intro-content{width:100%;max-width:760px;text-align:center}
.eyebrow{
  display:inline-block;padding:7px 13px;border:1px solid rgba(255,255,255,.27);border-radius:30px;
  background:rgba(8,12,22,.42);font-size:10px;letter-spacing:.16em;text-transform:uppercase;color:#e3e8f3
}
#chaveiro-player-root h1{
  font-size:clamp(27px,5.5vw,48px);line-height:1.04;margin:14px 0 9px;
  font-weight:900;letter-spacing:-.04em
}
.desc{font-size:clamp(13px,2vw,16px);color:#cbd5e5;margin:0 auto 21px;max-width:620px;line-height:1.5}
#play{
  border:0;border-radius:999px;padding:16px 34px;background:linear-gradient(135deg,#8274ff,#5d55e8);
  color:#fff;font-weight:900;font-size:14px;letter-spacing:.12em;
  box-shadow:0 12px 32px rgba(0,0,0,.38);cursor:pointer;min-width:260px
}
#play:active{transform:scale(.98)}
.small{margin-top:14px;color:#aab7cd;font-size:10px;letter-spacing:.04em}
#console{
  display:none;width:100%;min-height:560px;padding:10px;
  background:linear-gradient(145deg,#111a2d,#090d18);border:1px solid #26334c;border-radius:16px
}
.top{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:0 auto 10px;max-width:1000px}
.name{font-size:15px;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hint{color:#9eabc2;font-size:11px}
#game{width:100%;height:min(68vh,620px);min-height:360px;margin:auto;overflow:hidden}
#game canvas{max-width:100%!important}
.foot{color:#8492aa;font-size:11px;text-align:center;padding-top:8px}
.exit-fullscreen{
  flex:0 0 auto;border:1px solid rgba(255,255,255,.24);border-radius:999px;
  padding:8px 11px;background:rgba(255,255,255,.08);color:#fff;
  font-size:10px;font-weight:700;letter-spacing:.04em;cursor:pointer
}
#chaveiro-player-root.is-playing{
  position:fixed;inset:0;z-index:2147483000;width:100vw;height:100vh;height:100dvh;
  min-height:0;overflow:hidden;background:#05070c
}
#chaveiro-player-root.is-playing #console{
  display:block;position:absolute;inset:0;width:100%;height:100%;min-height:0;
  padding:0;background:#05070c;border:0;border-radius:0;overflow:hidden
}
#chaveiro-player-root.is-playing .top{
  position:absolute;z-index:10002;top:7px;left:7px;right:7px;
  display:flex;align-items:center;justify-content:flex-end;gap:8px;
  width:auto;max-width:none;height:46px;margin:0;padding:0;pointer-events:none
}
#chaveiro-player-root.is-playing .top .name,
#chaveiro-player-root.is-playing .top .hint{display:none}
#chaveiro-player-root.is-playing .exit-fullscreen{
  pointer-events:auto;min-height:42px;padding:10px 14px;
  border:1px solid rgba(255,255,255,.4);border-radius:999px;
  background:rgba(13,22,39,.88);color:#fff;font-size:11px;
  box-shadow:0 3px 14px rgba(0,0,0,.45);touch-action:manipulation
}
#chaveiro-player-root.is-playing #game{
  position:absolute;inset:0;width:100%!important;height:100%!important;
  min-height:0!important;max-height:none!important;margin:0;overflow:hidden
}
#chaveiro-player-root.is-playing #game .ejs_parent,
#chaveiro-player-root.is-playing #game .ejs_game,
#chaveiro-player-root.is-playing #game .ejs_canvas_parent{
  width:100%!important;height:100%!important;min-height:0!important
}
#chaveiro-player-root.is-playing #game canvas,
#chaveiro-player-root.is-playing #game canvas.ejs_canvas{
  display:block;width:100%!important;height:100%!important;max-width:none!important;
  max-height:none!important;object-fit:contain!important;object-position:center!important
}
#chaveiro-player-root.is-playing .foot{display:none!important}
#chaveiro-player-root.is-playing .ejs_menu_bar{z-index:10001}
#chaveiro-player-root.is-playing .ejs_menu_bar .ejs_menu_button{
  min-width:48px!important;min-height:48px!important;padding:10px!important;
  touch-action:manipulation
}
#chaveiro-player-root.is-playing .ejs_menu_bar .ejs_menu_button svg{
  width:28px!important;height:28px!important
}
#chaveiro-player-root.is-playing .ejs_menu_bar .ejs_menu_text{
  font-size:13px!important;line-height:1.2!important
}
#rotate-hint{
  display:none;position:fixed;inset:0;z-index:2147483001;align-items:center;justify-content:center;
  padding:28px;background:rgba(3,7,15,.96);color:#fff;text-align:center
}
#chaveiro-player-root.show-rotate-hint #rotate-hint{display:flex}
.rotate-card{max-width:330px}
.rotate-symbol{font-size:62px;line-height:1;margin-bottom:22px}
.rotate-card strong{display:block;font-size:21px;margin-bottom:10px}
.rotate-card span{color:#c3cede;font-size:14px;line-height:1.5}
@media(max-width:600px){
 #intro{min-height:680px;padding:24px 14px;border-radius:12px}
 .cover-shell{width:min(66vw,245px);height:min(38vh,325px);min-height:235px;margin-bottom:20px;padding:7px}
 #chaveiro-player-root h1{font-size:clamp(25px,8vw,36px)}
 .desc{margin-bottom:19px}
 #console{padding:7px;border-radius:10px}
 #game{min-height:300px;height:58vh}
 .hint{display:none}
 #chaveiro-player-root.is-playing{padding:0}
 #chaveiro-player-root.is-playing #console{padding:0}
 #chaveiro-player-root.is-playing .exit-fullscreen{min-height:40px;padding:9px 12px;font-size:10px}
 #chaveiro-player-root.is-playing .ejs_menu_bar .ejs_menu_button{min-width:50px!important;min-height:50px!important}
 #chaveiro-player-root.is-playing .ejs_menu_bar .ejs_menu_button svg{width:30px!important;height:30px!important}
 #chaveiro-player-root #play{width:min(100%,340px);min-width:0}
}
</style>
<section id="intro">
  __COVER_MARKUP__
  <div class="intro-content">
    <span class="eyebrow">CHAVEIROJOGOS • JOGO DESBLOQUEADO</span>
    <h1>__TITLE_HTML__</h1>
    <p class="desc">__DESCRIPTION_HTML__</p>
    <button id="play" type="button">▶ &nbsp; JOGAR AGORA</button>
    <div class="small">Toque para iniciar • Áudio ativado após interação</div>
  </div>
</section>
<section id="console">
  <div class="top">
    <div class="name">🎮 __TITLE_HTML__</div>
    <div class="hint">Modo de jogo</div>
    <button id="exit-fullscreen" class="exit-fullscreen" type="button">SAIR DA TELA CHEIA</button>
  </div>
  <div id="game"></div>
  <div class="foot">Controles virtuais disponíveis no celular</div>
</section>
<div id="rotate-hint" role="status" aria-live="polite">
  <div class="rotate-card"><div class="rotate-symbol">↻</div><strong>Gire o celular</strong><span>Para aproveitar melhor o jogo, mantenha o aparelho na horizontal.</span></div>
</div>
<script>
(function() {
  const encoded = __ROM_JSON__;
  const dataPath = __DATA_JSON__;
  const root = document.getElementById("chaveiro-player-root");
  const intro = document.getElementById("intro");
  const consolePanel = document.getElementById("console");
  const playButton = document.getElementById("play");
  const exitButton = document.getElementById("exit-fullscreen");
  let gameStarted = false;

  function updateRotateHint() {
    const isTouchDevice = (navigator.maxTouchPoints || 0) > 0;
    const isPortrait = window.matchMedia
      ? window.matchMedia("(orientation: portrait)").matches
      : window.innerHeight > window.innerWidth;
    root.classList.toggle("show-rotate-hint", gameStarted && isTouchDevice && isPortrait);
  }

  async function enterGameView() {
    root.classList.add("is-playing");

    // This is invoked from the player's tap, preserving browser user activation.
    try {
      if (root.requestFullscreen) {
        await root.requestFullscreen({navigationUI: "hide"});
      } else if (root.webkitRequestFullscreen) {
        root.webkitRequestFullscreen();
      }
    } catch (error) {
      // Keep the fixed full-window fallback when native fullscreen is unavailable.
    }

    // Orientation locking is mainly supported on Android/Chromium and requires fullscreen.
    try {
      if (screen.orientation && typeof screen.orientation.lock === "function") {
        await screen.orientation.lock("landscape");
      }
    } catch (error) {
      // Unsupported browsers receive a rotate-phone prompt instead.
    }

    updateRotateHint();
  }

  playButton.addEventListener("click", function() {
    gameStarted = true;
    intro.style.display = "none";
    consolePanel.style.display = "block";
    consolePanel.classList.add("active");

    // Start the fullscreen request immediately from the user gesture.
    const displayRequest = enterGameView();

    const binary = atob(encoded);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    const romBlob = new Blob([bytes], {type: "application/octet-stream"});

    window.EJS_player = "#game";
    window.EJS_core = "snes";
    window.EJS_gameUrl = URL.createObjectURL(romBlob);
    window.EJS_pathtodata = dataPath;
    window.EJS_language = "pt-BR";
    window.EJS_startOnLoaded = true;
    window.EJS_color = "#6d5dfc";
    window.EJS_Buttons = {
      enterFullscreen: {
        visible: true,
        displayName: "ENTRAR EM TELA CHEIA",
        icon: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/></svg>'
      },
      exitFullscreen: {
        visible: true,
        displayName: "SAIR DA TELA CHEIA",
        icon: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M9 4v5H4M20 9h-5V4M15 20v-5h5M4 15h5v5" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/></svg>'
      }
    };

    const loader = document.createElement("script");
    loader.src = dataPath + "loader.js";
    document.body.appendChild(loader);

    displayRequest.catch(function() {});
  });

  function isNativeFullscreen() {
    return !!(document.fullscreenElement || document.webkitFullscreenElement);
  }

  async function leaveGameFullscreen() {
    try {
      if (document.fullscreenElement && document.exitFullscreen) {
        await document.exitFullscreen();
      } else if (document.webkitFullscreenElement && document.webkitExitFullscreen) {
        document.webkitExitFullscreen();
      }
    } catch (error) {
      // The game remains usable in its embedded layout.
    }
    root.classList.remove("is-playing", "show-rotate-hint");
    exitButton.textContent = "TELA CHEIA";
    try {
      if (screen.orientation && typeof screen.orientation.unlock === "function") {
        screen.orientation.unlock();
      }
    } catch (error) {}
  }

  exitButton.addEventListener("click", async function() {
    if (isNativeFullscreen()) {
      await leaveGameFullscreen();
    } else {
      exitButton.textContent = "SAIR DA TELA CHEIA";
      await enterGameView();
    }
  });

  function handleFullscreenChange() {
    if (isNativeFullscreen()) {
      root.classList.add("is-playing");
      exitButton.textContent = "SAIR DA TELA CHEIA";
    } else if (gameStarted) {
      root.classList.remove("is-playing");
      exitButton.textContent = "TELA CHEIA";
    }
    updateRotateHint();
  }

  document.addEventListener("fullscreenchange", handleFullscreenChange);
  document.addEventListener("webkitfullscreenchange", handleFullscreenChange);
  window.addEventListener("orientationchange", updateRotateHint);
  if (screen.orientation && screen.orientation.addEventListener) {
    screen.orientation.addEventListener("change", updateRotateHint);
  }
  window.addEventListener("resize", updateRotateHint);
})();
</script>
</div>"""

    return (
        template
        .replace("__COVER_MARKUP__", cover_markup)
        .replace("__TITLE_HTML__", safe_title)
        .replace("__DESCRIPTION_HTML__", safe_description)
        .replace("__ROM_JSON__", rom_js)
        .replace("__DATA_JSON__", data_js)
    )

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
                try:
                    cover_files = list_image_files(service, folder_id)
                except Exception:
                    cover_files = []
                cover_choices = {"": "Sem imagem de fundo (usar fundo padrão)"}
                cover_choices.update({item["id"]: item["name"] for item in cover_files})
                selected_cover_id = st.selectbox(
                    "Imagem de apresentação (opcional)",
                    options=list(cover_choices),
                    format_func=lambda value: cover_choices[value],
                    help="Envie uma imagem JPG, PNG ou WEBP para a mesma pasta ROMs no Google Drive.",
                )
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
                            "cover_file_id": selected_cover_id or None,
                            "cover_filename": cover_choices.get(selected_cover_id, "") if selected_cover_id else "",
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
        try:
            cover_files = list_image_files(service, folder_id)
        except Exception as exc:
            cover_files = []
            st.warning(f"Não foi possível listar as imagens de apresentação: {exc}")
        cover_choices = {"": "Sem imagem de fundo (usar fundo padrão)"}
        cover_choices.update({item["id"]: item["name"] for item in cover_files})
        if not catalog["games"]:
            st.caption("Nenhum jogo cadastrado.")
        for game in catalog["games"]:
            with st.container(border=True):
                st.markdown(f"**{game.get('title', 'Jogo sem título')}**")
                st.caption(f"ID: {game.get('id')} · ROM: {game.get('drive_filename', 'ROM no Drive')}")
                st.caption("Ativo" if game.get("active", True) else "Desativado")
                if cover_files:
                    current_cover = game.get("cover_file_id") or ""
                    cover_options = list(cover_choices)
                    selected_index = cover_options.index(current_cover) if current_cover in cover_options else 0
                    with st.form(f"cover_form_{game['id']}"):
                        chosen_cover = st.selectbox(
                            "Imagem de fundo desta apresentação",
                            options=cover_options,
                            index=selected_index,
                            format_func=lambda value: cover_choices[value],
                            key=f"cover_select_{game['id']}",
                        )
                        save_cover = st.form_submit_button("Salvar imagem de fundo")
                    if save_cover:
                        game["cover_file_id"] = chosen_cover or None
                        game["cover_filename"] = cover_choices.get(chosen_cover, "") if chosen_cover else ""
                        try:
                            save_catalog(service, catalog_id, catalog)
                            st.success("Imagem de apresentação atualizada. Todas as tags deste jogo usarão esse fundo.")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Não foi possível atualizar a imagem: {exc}")
                else:
                    st.caption("Para adicionar um fundo, envie uma imagem JPG, PNG ou WEBP para a pasta ROMs no Google Drive.")
                left, right = st.columns([4, 1])
                with left:
                    st.caption(f"Imagem atual: {game.get('cover_filename') or 'Fundo padrão'}")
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
                    for item in report["recognized"]:
                        st.write(f"• {item['name']} — {item['extension']} — {item['size']} bytes")
                if report["unrecognized"]:
                    st.write("Outros arquivos encontrados (não são tratados como ROM):")
                    for item in report["unrecognized"]:
                        st.write(f"• {item['name']} — {item['extension']} — {item['size']} bytes")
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
        with st.spinner("Preparando sua apresentação..."):
            rom_bytes, _filename = download_rom(service, game["drive_file_id"], folder_id)
            cover_data_uri = ""
            cover_id = game.get("cover_file_id")
            if cover_id:
                try:
                    cover_bytes, cover_mime = download_cover_image(service, cover_id, folder_id)
                    cover_base64 = base64.b64encode(cover_bytes).decode("ascii")
                    cover_data_uri = f"data:{cover_mime};base64,{cover_base64}"
                except Exception:
                    # The game remains playable if its optional artwork is missing.
                    cover_data_uri = ""
        st.html(
            make_player_html(game["title"], game.get("description", ""), rom_bytes, cover_data_uri),
            width="stretch",
            unsafe_allow_javascript=True,
        )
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
