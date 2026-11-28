import hashlib
import html
import json
import os
import re
import sqlite3
import uuid
import zipfile
from io import BytesIO
from pathlib import Path
from urllib.parse import quote

import streamlit as st
import streamlit.components.v1 as components

APP_DIR = Path(__file__).parent.resolve()
STATIC_DIR = APP_DIR / "static"
ROMS_DIR = STATIC_DIR / "roms"
DB_PATH = APP_DIR / "library.db"

ALLOWED_EXTENSIONS = {".smc", ".sfc", ".fig", ".gd3", ".gd7", ".dx2", ".bsx", ".swc"}
EMULATOR_DATA = "https://cdn.emulatorjs.org/stable/data/"

st.set_page_config(
    page_title="SNES NFC — Biblioteca Retrô",
    page_icon="🎮",
    layout="wide",
    initial_sidebar_state="collapsed",
)

ROMS_DIR.mkdir(parents=True, exist_ok=True)


def get_secret_or_env(name: str, default: str = "") -> str:
    """Read a Streamlit Cloud secret first, then a local environment variable."""
    try:
        value = st.secrets.get(name, default)
        if value:
            return str(value).strip()
    except Exception:
        pass
    return os.getenv(name, default).strip()


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE IF NOT EXISTS games (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            filename TEXT NOT NULL UNIQUE,
            description TEXT DEFAULT '',
            bundled INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    conn.commit()
    return conn


def sync_repository_roms():
    """Register ROM files shipped with the repository after every fresh deploy."""
    with db() as conn:
        known = {row[0] for row in conn.execute("SELECT filename FROM games")}
        for file_path in sorted(ROMS_DIR.iterdir(), key=lambda p: p.name.casefold()):
            if not file_path.is_file() or file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
                continue
            if file_path.name in known:
                continue

            # A deterministic ID prevents duplicate game entries after a Cloud reboot.
            if file_path.name == "ultimate_mortal_kombat_3.sfc":
                digest = "umk3"  # ID permanente usado na etiqueta NFC deste jogo
                title = "Ultimate Mortal Kombat 3"
                description = "Versão USA • Super Nintendo"
            else:
                digest = hashlib.sha1(file_path.name.encode("utf-8")).hexdigest()[:12]
                title = file_path.stem
                description = ""
            conn.execute(
                "INSERT OR IGNORE INTO games (id, title, filename, description, bundled) VALUES (?, ?, ?, ?, 1)",
                (digest, title, file_path.name, description),
            )
            known.add(file_path.name)


def get_games():
    with db() as conn:
        return conn.execute("SELECT * FROM games ORDER BY title COLLATE NOCASE").fetchall()


def get_game(game_id: str):
    with db() as conn:
        return conn.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()


def safe_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    return cleaned[:150] or "rom.sfc"


def get_base_url() -> str:
    return get_secret_or_env("PUBLIC_APP_URL", "https://chaveirojogos.streamlit.app").rstrip("/")


def game_url(game) -> str:
    # Root-relative path works both locally and on Streamlit Community Cloud.
    # Static serving must be enabled in .streamlit/config.toml.
    return f"/app/static/roms/{quote(game['filename'])}"


def nfc_url(game_id: str) -> str:
    base = get_base_url()
    return f"{base}/?game={game_id}" if base else f"/?game={game_id}"


def extract_rom(uploaded_file):
    """Accept either a raw SNES ROM or a ZIP containing exactly one ROM."""
    original_name = Path(uploaded_file.name).name
    raw = uploaded_file.getvalue()
    ext = Path(original_name).suffix.lower()
    if ext in ALLOWED_EXTENSIONS:
        return original_name, raw
    if ext != ".zip":
        raise ValueError("Envie uma ROM SNES ou um arquivo ZIP com uma ROM dentro.")

    try:
        with zipfile.ZipFile(BytesIO(raw)) as archive:
            candidates = [
                info for info in archive.infolist()
                if not info.is_dir() and Path(info.filename).suffix.lower() in ALLOWED_EXTENSIONS
            ]
            if len(candidates) != 1:
                raise ValueError("O ZIP precisa conter exatamente um arquivo de ROM SNES reconhecido.")
            info = candidates[0]
            if info.file_size > 100 * 1024 * 1024:
                raise ValueError("A ROM extraída ultrapassa o limite de 100 MiB.")
            return Path(info.filename).name, archive.read(info)
    except zipfile.BadZipFile as exc:
        raise ValueError("O arquivo ZIP está inválido ou corrompido.") from exc


def render_player(game):
    rom_url = game_url(game)
    title = html.escape(game["title"])
    js_rom_url = json.dumps(rom_url)
    js_data_url = json.dumps(EMULATOR_DATA)
    player_html = f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
  <style>
    * {{ box-sizing: border-box; }}
    html, body {{ margin:0; padding:0; background:#090d18; color:#fff; font-family:Arial,sans-serif; }}
    .shell {{ width:100%; min-height:560px; padding:12px; background:linear-gradient(145deg,#111a2d,#090d18); border:1px solid #26334c; border-radius:16px; }}
    .top {{ display:flex; align-items:center; justify-content:space-between; gap:10px; margin:0 auto 10px; max-width:1000px; }}
    .name {{ font-size:15px; font-weight:700; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
    .hint {{ color:#9eabc2; font-size:11px; }}
    #game {{ width:100%; height:min(68vh,620px); min-height:360px; margin:auto; overflow:hidden; }}
    #game canvas {{ max-width:100% !important; }}
    .foot {{ color:#8492aa; font-size:11px; text-align:center; padding-top:8px; }}
    @media(max-width:600px) {{ .shell {{ padding:7px; border-radius:10px; }} #game {{ min-height:300px; height:58vh; }} .hint {{ display:none; }} }}
  </style>
</head>
<body>
  <div class="shell">
    <div class="top">
      <div class="name">🎮 {title}</div>
      <div class="hint">Toque na tela para ativar o áudio, se necessário</div>
    </div>
    <div id="game"></div>
    <div class="foot">Controles virtuais disponíveis no modo mobile • Use o menu do emulador para tela cheia e configurações</div>
  </div>
  <script>
    var EJS_player = '#game';
    var EJS_core = 'snes';
    var EJS_gameUrl = {js_rom_url};
    var EJS_pathtodata = {js_data_url};
    var EJS_language = 'pt-BR';
    var EJS_startOnLoaded = true;
    var EJS_color = '#6d5dfc';
  </script>
  <script src="{EMULATOR_DATA}loader.js"></script>
</body>
</html>"""
    components.html(player_html, height=700, scrolling=False)


def render_library():
    games = get_games()
    if not games:
        st.info("Sua biblioteca ainda está vazia. Abra **Gerenciar jogos** para adicionar uma ROM.")
        return

    cols = st.columns(3)
    for index, game in enumerate(games):
        with cols[index % 3]:
            with st.container(border=True):
                st.markdown(f"### 🎮 {game['title']}")
                if game["description"]:
                    st.caption(game["description"])
                st.caption("Incluído no projeto" if game["bundled"] else "Adicionado pelo painel")
                if st.button("▶ Abrir jogo", key=f"open_{game['id']}", use_container_width=True):
                    st.query_params["game"] = game["id"]
                    st.rerun()


def render_admin():
    admin_password = get_secret_or_env("ADMIN_PASSWORD", "")
    if admin_password and not st.session_state.get("admin_authenticated", False):
        st.subheader("Acesso administrativo")
        entered = st.text_input("Senha de administração", type="password", key="admin_password_input")
        if st.button("Entrar", type="primary"):
            if entered == admin_password:
                st.session_state.admin_authenticated = True
                st.rerun()
            else:
                st.error("Senha incorreta.")
        return
    if not admin_password:
        st.warning("ADMIN_PASSWORD não configurada. Em app público, configure uma senha em Streamlit Cloud → Settings → Secrets.")

    st.subheader("Adicionar jogo à biblioteca")
    with st.form("upload_game", clear_on_submit=True):
        title = st.text_input("Nome do jogo", placeholder="Ex.: Super Mario World")
        description = st.text_input("Descrição (opcional)")
        uploaded = st.file_uploader(
            "Arquivo da ROM ou ZIP com uma ROM",
            type=[x.lstrip(".") for x in sorted(ALLOWED_EXTENSIONS)] + ["zip"],
            help="O ZIP deve conter exatamente uma ROM SNES. Limite de 100 MiB após extração.",
        )
        submitted = st.form_submit_button("Adicionar à biblioteca", type="primary", use_container_width=True)

    if submitted:
        if not title.strip():
            st.error("Informe o nome do jogo.")
        elif uploaded is None:
            st.error("Selecione um arquivo.")
        else:
            try:
                original_name, rom_bytes = extract_rom(uploaded)
                # Reserve the stable ID "umk3" for the Mortal Kombat NFC tag.
                is_umk3 = title.strip().casefold() == "ultimate mortal kombat 3"
                game_id = "umk3" if is_umk3 else uuid.uuid4().hex[:12]
                filename = "ultimate_mortal_kombat_3.sfc" if is_umk3 else f"{game_id}_{safe_name(original_name)}"
                target = ROMS_DIR / filename
                target.write_bytes(rom_bytes)
                with db() as conn:
                    conn.execute(
                        """
                        INSERT INTO games (id, title, filename, description, bundled)
                        VALUES (?, ?, ?, ?, 0)
                        ON CONFLICT(id) DO UPDATE SET
                            title=excluded.title,
                            filename=excluded.filename,
                            description=excluded.description,
                            bundled=0
                        """,
                        (game_id, title.strip(), filename, description.strip()),
                    )
                st.success(f"'{title.strip()}' foi adicionado. Tamanho da ROM: {len(rom_bytes):,} bytes.")
                st.rerun()
            except (ValueError, OSError) as exc:
                st.error(str(exc))

    st.divider()
    st.subheader("Jogos cadastrados e endereços NFC")
    base = get_base_url()
    if not base:
        st.info("Configure PUBLIC_APP_URL nos Secrets do Streamlit Cloud para gerar links NFC completos.")
    for game in get_games():
        with st.container(border=True):
            c1, c2, c3 = st.columns([2, 3, 1])
            with c1:
                st.markdown(f"**{game['title']}**")
                st.caption(game["filename"])
            with c2:
                st.code(nfc_url(game["id"]), language=None)
                st.caption("Grave este endereço na etiqueta NFC.")
            with c3:
                if game["bundled"]:
                    st.caption("No repositório")
                elif st.button("Excluir", key=f"del_{game['id']}"):
                    try:
                        (ROMS_DIR / game["filename"]).unlink(missing_ok=True)
                    except OSError:
                        pass
                    with db() as conn:
                        conn.execute("DELETE FROM games WHERE id = ?", (game["id"],))
                    st.rerun()


def render_nfc_setup():
    st.subheader("Configurar os endereços das tags")
    base = get_base_url()
    if base:
        st.success(f"Endereço público configurado: {base}")
    else:
        st.warning("O endereço público ainda não foi configurado.")
        st.markdown("No Streamlit Cloud, abra **Settings → Secrets** e adicione:")
        st.code('PUBLIC_APP_URL = "https://SEU-APP.streamlit.app"', language="toml")
    st.markdown(
        """
        1. Cadastre o jogo e copie o endereço individual exibido no painel.
        2. Grave esse endereço em uma etiqueta NFC usando um aplicativo de escrita NFC.
        3. Ao aproximar o celular, o navegador abre o jogo pelo parâmetro `?game=ID`.

        O app gera a URL, mas a gravação física da etiqueta é feita pelo celular.
        """
    )
    st.info("Para abrir sem login, o app precisa ser público. Para manter a biblioteca privada, use um repositório privado e convide sua conta como visualizadora do app. Nesse modo, o celular precisará autenticar-se no Streamlit.")


sync_repository_roms()

st.markdown(
    """
    <style>
      .stApp { background: radial-gradient(ellipse at top, #18233b 0%, #0b1020 48%, #080c16 100%); }
      h1, h2, h3 { letter-spacing:-.03em; }
      .block-container { padding-top:2rem; max-width:1200px; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("🎮 SNES NFC")
st.caption("Sua coleção de jogos retrô, aberta com uma aproximação.")

selected_id = st.query_params.get("game")
if isinstance(selected_id, list):
    selected_id = selected_id[0] if selected_id else None

if selected_id:
    game = get_game(selected_id)
    if game:
        left, right = st.columns([4, 1])
        with left:
            st.subheader(game["title"])
        with right:
            if st.button("← Biblioteca", use_container_width=True):
                st.query_params.clear()
                st.rerun()
        render_player(game)
    else:
        st.error("Este jogo não existe na biblioteca ou foi removido.")
        if st.button("Ir para a biblioteca"):
            st.query_params.clear()
            st.rerun()
else:
    tab_library, tab_admin, tab_setup = st.tabs(["🎮 Biblioteca", "＋ Gerenciar jogos", "⚙ Configuração NFC"])
    with tab_library:
        render_library()
    with tab_admin:
        render_admin()
    with tab_setup:
        render_nfc_setup()

st.divider()
st.caption("Biblioteca pessoal • Utilize somente ROMs que você tenha direito de armazenar e executar.")
