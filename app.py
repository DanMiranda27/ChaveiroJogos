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

from drive_storage import SYSTEMS, build_drive_service, diagnose_rom_folder, download_cover_image, download_rom, list_library_files, load_catalog, save_catalog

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


def make_player_html(title: str, description: str, rom_data: bytes, cover_data_uri: str = "", core: str = "snes") -> str:
    encoded_rom = base64.b64encode(rom_data).decode("ascii")
    safe_title = html.escape(title)
    safe_description = html.escape(description or "Prepare-se para jogar. Sua aventura começa aqui.")
    safe_cover_uri = html.escape(cover_data_uri, quote=True)
    rom_js = json.dumps(encoded_rom)
    data_js = json.dumps(EMULATOR_DATA)
    core_js = json.dumps(core)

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
  flex-direction:column;align-items:stretch;
  background:linear-gradient(145deg,#111a2d,#090d18);border:1px solid #26334c;border-radius:16px
}
.top{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:0 auto 10px;max-width:1000px}
.name{font-size:15px;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hint{color:#9eabc2;font-size:11px}
#game{display:block;position:relative;flex:0 0 auto;width:100%;min-width:0;height:min(74vh,660px);min-height:400px;margin:0 auto 24px;overflow:visible!important}
/* Em tela cheia, o player precisa ocupar o viewport inteiro; manter o limite de altura do modo normal deixa a barra inferior fora da área tocável. */
#game:fullscreen,#game:-webkit-full-screen{width:100vw!important;height:100vh!important;height:100dvh!important;min-height:100vh!important;min-height:100dvh!important;max-height:none!important;margin:0!important;padding:0!important;overflow:visible!important;background:#000!important}
#game:fullscreen canvas,#game:-webkit-full-screen canvas{max-width:100%!important;max-height:100vh!important;max-height:100dvh!important}
#game canvas{max-width:100%!important}
.foot{color:#8492aa;font-size:11px;text-align:center;padding-top:8px}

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
  </div>
  <div id="game"></div>
  <div class="foot">Controles virtuais disponíveis no celular</div>
</section>
<script>
(function() {
  const encoded = __ROM_JSON__;
  const dataPath = __DATA_JSON__;
  const core = __CORE_JSON__;
  const root = document.getElementById("chaveiro-player-root");
  const intro = document.getElementById("intro");
  const consolePanel = document.getElementById("console");
  const playButton = document.getElementById("play");
  let gameStarted = false;

  playButton.addEventListener("click", function() {
    gameStarted = true;
    intro.style.display = "none";
    consolePanel.style.display = "flex";
    consolePanel.classList.add("active");

    const binary = atob(encoded);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    const romBlob = new Blob([bytes], {type: "application/octet-stream"});

    window.EJS_player = "#game";
    window.EJS_core = core;
    window.EJS_gameUrl = URL.createObjectURL(romBlob);
    window.EJS_pathtodata = dataPath;
    window.EJS_language = "pt-BR";
    window.EJS_startOnLoaded = true;
    window.EJS_color = "#6d5dfc";

    const loader = document.createElement("script");
    loader.src = dataPath + "loader.js";
    document.body.appendChild(loader);

  });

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
        .replace("__CORE_JSON__", core_js)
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


def sync_library(service, root_id: str, catalog: dict):
    scan = list_library_files(service, root_id)
    existing = {g.get('drive_file_id'): g for g in catalog['games']}
    added = 0
    covers_linked = 0
    duplicate_covers = 0
    for item in scan['games']:
        game = existing.get(item['id'])
        if game is None:
            game_id = uuid.uuid5(uuid.NAMESPACE_URL, 'chaveirojogos:' + item['id']).hex[:16]
            if any(g.get('id') == game_id for g in catalog['games']):
                game_id = uuid.uuid4().hex[:16]
            game = {'id': game_id, 'title': item['name'].rsplit('.', 1)[0], 'description': '',
                    'drive_file_id': item['id'], 'drive_filename': item['name'],
                    'created_at': timestamp(), 'active': True, 'system': item['system'],
                    'drive_folder_id': item['game_folder_id']}
            catalog['games'].append(game)
            existing[item['id']] = game
            added += 1
        else:
            game['drive_filename'] = item['name']
            game['system'] = game.get('system') or item['system']
            game['drive_folder_id'] = item['game_folder_id']
        game.setdefault('system', item['system'])
        game.setdefault('drive_folder_id', item['game_folder_id'])
        if item.get('cover_match_count', 0) > 1:
            duplicate_covers += 1
        cover = item.get('matched_cover')
        if cover and game.get('cover_file_id') != cover['id']:
            game['cover_file_id'] = cover['id']
            game['cover_filename'] = cover['name']
            game['cover_folder_id'] = cover['cover_folder_id']
            covers_linked += 1
    return scan, added, covers_linked, duplicate_covers


def render_admin(service, folder_id: str, catalog_id: str):
    st.title('ChaveiroJogos · Administração')
    st.caption('Biblioteca, sincronização e etiquetas NFC.')
    if st.button('Sair do painel'):
        st.session_state.admin_authenticated = False
        st.rerun()
    catalog = load_admin_catalog(service, catalog_id)
    if catalog is None:
        return
    # First visit in this admin session imports newly uploaded files automatically.
    if not st.session_state.get("library_initial_sync_done", False):
        try:
            with st.spinner("Sincronizando a biblioteca do Google Drive..."):
                sync_library(service, folder_id, catalog)
                save_catalog(service, catalog_id, catalog)
            st.session_state.library_initial_sync_done = True
            st.rerun()
        except Exception as exc:
            st.warning("A sincronização automática não foi concluída. Você pode tentar novamente na aba Arquivos e sincronização.")
            st.caption(str(exc))
            st.session_state.library_initial_sync_done = True
    games = catalog['games']
    tags = catalog['tags']
    games_by_id = {g['id']: g for g in games}
    active_tags = [t for t in tags if t.get('active', False)]
    tagged_ids = {t.get('game_id') for t in active_tags}
    overview, library, nfc, sync, settings = st.tabs(['Visão geral', 'Biblioteca', 'Etiquetas NFC', 'Arquivos e sincronização', 'Configuração'])

    with overview:
        st.subheader('Resumo da biblioteca')
        cols = st.columns(4)
        cols[0].metric('Jogos', len(games))
        cols[1].metric('Jogos ativos', sum(1 for g in games if g.get('active', True)))
        cols[2].metric('Etiquetas ativas', len(active_tags))
        cols[3].metric('Jogos com capa', sum(1 for g in games if g.get('cover_file_id')))
        counts = {}
        for g in games:
            system = g.get('system', 'SNES')
            counts[system] = counts.get(system, 0) + 1
        if counts:
            st.dataframe([{'Console': SYSTEMS.get(k, {}).get('folder', k), 'Jogos': v} for k, v in sorted(counts.items())], hide_index=True, use_container_width=True)
        st.info('A sincronização preserva os IDs dos jogos e todos os vínculos NFC existentes.')

    with library:
        st.subheader('Biblioteca de jogos')
        query = st.text_input('Pesquisar pelo nome', placeholder='Digite o nome completo ou parte dele').strip().casefold()
        col1, col2, col3 = st.columns(3)
        systems = ['Todos'] + [k for k in SYSTEMS if any(g.get('system', 'SNES') == k for g in games)]
        system_filter = col1.selectbox('Console', systems, format_func=lambda x: 'Todos' if x == 'Todos' else SYSTEMS[x]['folder'])
        tag_filter = col2.selectbox('NFC', ['Todas', 'Com NFC ativa', 'Sem NFC ativa'])
        cover_filter = col3.selectbox('Capa', ['Todas', 'Com capa', 'Sem capa'])
        status_filter = st.selectbox('Status', ['Todos', 'Ativos', 'Desativados'])
        result = []
        for g in games:
            system = g.get('system', 'SNES')
            if query and query not in g.get('title', '').casefold(): continue
            if system_filter != 'Todos' and system != system_filter: continue
            if tag_filter == 'Com NFC ativa' and g['id'] not in tagged_ids: continue
            if tag_filter == 'Sem NFC ativa' and g['id'] in tagged_ids: continue
            if cover_filter == 'Com capa' and not g.get('cover_file_id'): continue
            if cover_filter == 'Sem capa' and g.get('cover_file_id'): continue
            if status_filter == 'Ativos' and not g.get('active', True): continue
            if status_filter == 'Desativados' and g.get('active', True): continue
            result.append(g)
        sort = st.selectbox('Ordenar', ['Nome (A–Z)', 'Nome (Z–A)', 'Console', 'Mais recentes'])
        if sort == 'Nome (A–Z)': result.sort(key=lambda x: x.get('title', '').casefold())
        elif sort == 'Nome (Z–A)': result.sort(key=lambda x: x.get('title', '').casefold(), reverse=True)
        elif sort == 'Console': result.sort(key=lambda x: (x.get('system', 'SNES'), x.get('title', '').casefold()))
        else: result.sort(key=lambda x: x.get('created_at', ''), reverse=True)
        page_size = st.selectbox('Itens por página', [25, 50, 100], index=1)
        pages = max(1, (len(result) + page_size - 1) // page_size)
        page = st.selectbox('Página', list(range(1, pages + 1)), format_func=lambda x: f'{x} de {pages}', key='library_page_select')
        start = (int(page) - 1) * page_size
        current = result[start:start + page_size]
        st.caption(f'{len(result)} resultado(s) · página {int(page)} de {pages}')
        if current:
            rows = []
            for g in current:
                rows.append({'Jogo': g.get('title', ''), 'Console': SYSTEMS.get(g.get('system', 'SNES'), {}).get('folder', g.get('system', 'SNES')),
                             'Capa': 'Sim' if g.get('cover_file_id') else 'Não', 'NFC ativa': 'Sim' if g['id'] in tagged_ids else 'Não',
                             'Status': 'Ativo' if g.get('active', True) else 'Desativado'})
            st.dataframe(rows, hide_index=True, use_container_width=True)
            selected_id = st.selectbox('Administrar jogo', [g['id'] for g in current],
                format_func=lambda x: games_by_id[x].get('title', 'Jogo'), key='admin_game_selected')
            selected = games_by_id[selected_id]
            with st.container(border=True):
                st.markdown('**' + selected.get('title', 'Jogo') + '**')
                st.caption('Arquivo: ' + selected.get('drive_filename', 'não informado') + ' · Console: ' + SYSTEMS.get(selected.get('system', 'SNES'), {}).get('folder', 'SNES'))
                with st.form('game_edit_form'):
                    new_title = st.text_input('Nome de exibição', value=selected.get('title', ''))
                    new_desc = st.text_area('Descrição', value=selected.get('description', ''), height=80)
                    save = st.form_submit_button('Salvar alterações')
                if save:
                    if not new_title.strip(): st.error('Informe um nome para o jogo.')
                    else:
                        selected['title'] = new_title.strip()
                        selected['description'] = new_desc.strip()
                        save_catalog(service, catalog_id, catalog)
                        st.success('Jogo atualizado.')
                        st.rerun()
                if selected.get('active', True):
                    if st.button('Desativar jogo', key='deactivate_' + selected_id):
                        selected['active'] = False
                        save_catalog(service, catalog_id, catalog)
                        st.rerun()
                else:
                    if st.button('Reativar jogo', key='activate_' + selected_id):
                        selected['active'] = True
                        save_catalog(service, catalog_id, catalog)
                        st.rerun()
        else:
            st.info('Nenhum jogo corresponde aos filtros.')

    with nfc:
        st.subheader('Etiquetas NFC')
        active_games = sorted([g for g in games if g.get('active', True)], key=lambda x: x.get('title', '').casefold())
        if active_games:
            with st.form('create_tag'):
                chosen = st.selectbox('Jogo associado', [g['id'] for g in active_games], format_func=lambda x: games_by_id[x].get('title', 'Jogo'))
                label = st.text_input('Identificação interna', placeholder='Ex.: Mario World · lote 01')
                create = st.form_submit_button('Gerar link NFC', type='primary', use_container_width=True)
            if create:
                token = secrets.token_urlsafe(32)
                catalog['tags'].append({'id': uuid.uuid4().hex, 'token': token, 'game_id': chosen, 'label': label.strip(),
                    'active': True, 'created_at': timestamp(), 'revoked_at': None})
                save_catalog(service, catalog_id, catalog)
                st.success('Etiqueta criada. Grave o endereço abaixo como URL/URI na NFC.')
                st.code(f'{public_url()}/?tag={token}')
        else:
            st.info('Sincronize a biblioteca para disponibilizar jogos para associação.')
        search_tag = st.text_input('Buscar etiqueta ou jogo', key='nfc_search').strip().casefold()
        tag_state = st.selectbox('Filtrar etiquetas', ['Todas', 'Ativas', 'Revogadas'], key='nfc_state')
        filtered_tags = []
        for tag in reversed(tags):
            linked = games_by_id.get(tag.get('game_id'), {})
            if tag_state == 'Ativas' and not tag.get('active'): continue
            if tag_state == 'Revogadas' and tag.get('active'): continue
            if search_tag and search_tag not in (tag.get('label', '') + ' ' + linked.get('title', '')).casefold(): continue
            filtered_tags.append(tag)
        tag_pages = max(1, (len(filtered_tags) + 49) // 50)
        tag_page = st.selectbox('Página de etiquetas', list(range(1, tag_pages + 1)), format_func=lambda x: f'{x} de {tag_pages}', key='nfc_page')
        for tag in filtered_tags[(tag_page - 1) * 50:tag_page * 50]:
            linked = games_by_id.get(tag.get('game_id'), {})
            with st.container(border=True):
                left, right = st.columns([4, 1])
                left.markdown('**' + (tag.get('label') or 'Etiqueta sem nome') + '**')
                left.caption(linked.get('title', 'Jogo removido') + ' · ' + ('Ativa' if tag.get('active') else 'Revogada'))
                if tag.get('active') and right.button('Revogar', key='revoke_' + tag['id']):
                    tag['active'] = False
                    tag['revoked_at'] = timestamp()
                    save_catalog(service, catalog_id, catalog)
                    st.rerun()

    with sync:
        st.subheader('Arquivos e sincronização')
        st.write('Envie cada jogo e sua capa para as pastas correspondentes. O nome-base deve ser idêntico; a extensão pode ser diferente.')
        st.code('ROMs/\n├── SNES/\n│   ├── Jogos/\n│   └── Capas/\n├── Game Boy/\n│   ├── Jogos/\n│   └── Capas/\n├── Game Boy Color/\n│   ├── Jogos/\n│   └── Capas/\n├── Game Boy Advance/\n│   ├── Jogos/\n│   └── Capas/\n├── PlayStation/\n│   ├── Jogos/\n│   └── Capas/\n└── BIOS/', language='text')
        st.caption('Formatos: SNES .sfc/.smc e variantes; GB .gb; GBC .gbc; GBA .gba. PS1 .chd está em etapa inicial, limitado a 128 MiB e dependente da configuração de BIOS.')
        if st.button('Sincronizar biblioteca agora', type='primary', use_container_width=True):
            try:
                with st.spinner('Lendo as pastas e associando capas...'):
                    scan, added, linked, duplicates = sync_library(service, folder_id, catalog)
                    save_catalog(service, catalog_id, catalog)
                st.success(f'Sincronização concluída: {added} jogo(s) novo(s), {linked} capa(s) associada(s).')
                st.info(f"{len(scan['games'])} arquivo(s) de jogos e {len(scan['covers'])} capa(s) encontrados.")
                if duplicates: st.warning(f'{duplicates} jogo(s) possuem mais de uma capa com o mesmo nome-base. Revise as duplicidades.')
                for warning in scan['warnings']: st.warning(warning)
                st.rerun()
            except Exception as exc:
                st.error('Falha na sincronização: ' + str(exc))
        st.divider()
        if st.button('Diagnosticar pasta ROMs'):
            try:
                report = diagnose_rom_folder(service, folder_id)
                st.success('Acesso confirmado à pasta ' + report['folder_name'])
                st.write('Itens na raiz: ' + str(report['total_children']))
                for item in report['unrecognized'][:50]: st.write(item['name'] + ' · ' + item['extension'])
            except Exception as exc: st.error(str(exc))

    with settings:
        st.subheader('Configuração e segurança')
        st.markdown('A conta de serviço deve ter acesso **Leitor** à pasta ROMs e **Editor** somente ao catalog.json. Mantenha todos os arquivos privados e nunca publique a credencial JSON no GitHub.')
        st.info('Os jogos SNES que já estavam diretamente na raiz da pasta ROMs continuam sendo reconhecidos. Você poderá migrá-los gradualmente para SNES/Jogos e SNES/Capas.')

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
            game_system = game.get("system", "SNES")
            rom_folder_id = game.get("drive_folder_id") or folder_id
            rom_bytes, _filename = download_rom(service, game["drive_file_id"], rom_folder_id, game_system)
            cover_data_uri = ""
            cover_id = game.get("cover_file_id")
            if cover_id:
                try:
                    cover_folder_id = game.get("cover_folder_id") or folder_id
                    cover_bytes, cover_mime = download_cover_image(service, cover_id, cover_folder_id)
                    cover_base64 = base64.b64encode(cover_bytes).decode("ascii")
                    cover_data_uri = f"data:{cover_mime};base64,{cover_base64}"
                except Exception:
                    # The game remains playable if its optional artwork is missing.
                    cover_data_uri = ""
        st.html(
            make_player_html(game["title"], game.get("description", ""), rom_bytes, cover_data_uri, SYSTEMS.get(game_system, SYSTEMS["SNES"])["core"]),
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
