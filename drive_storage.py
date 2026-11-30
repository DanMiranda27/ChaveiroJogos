"""Google Drive access for private SNES ROM storage."""
from __future__ import annotations

import io
import json
import re
from typing import Any

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload

DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive"]
SYSTEMS = {
    "SNES": {"folder": "SNES", "core": "snes", "extensions": {".sfc", ".smc", ".fig", ".gd3", ".gd7", ".dx2", ".bsx", ".swc"}},
    "GB": {"folder": "Game Boy", "core": "gambatte", "extensions": {".gb"}},
    "GBC": {"folder": "Game Boy Color", "core": "gambatte", "extensions": {".gbc"}},
    "GBA": {"folder": "Game Boy Advance", "core": "mgba", "extensions": {".gba"}},
    "PS1": {"folder": "PlayStation", "core": "psx", "extensions": {".chd"}},
}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
IMAGE_MIME_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
MAX_ROM_BYTES = 800 * 1024 * 1024


def build_drive_service(service_account_info: dict[str, Any]):
    credentials = Credentials.from_service_account_info(
        service_account_info,
        scopes=DRIVE_SCOPES,
    )
    return build("drive", "v3", credentials=credentials, cache_discovery=False)


def validate_catalog(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("O catálogo precisa ser um objeto JSON.")
    games = value.get("games", [])
    tags = value.get("tags", [])
    if not isinstance(games, list) or not isinstance(tags, list):
        raise ValueError("O catálogo precisa conter listas 'games' e 'tags'.")
    for game in games:
        if not isinstance(game, dict) or not game.get("id") or not game.get("drive_file_id"):
            raise ValueError("Há um cadastro de jogo incompleto no catálogo.")
    for tag in tags:
        if not isinstance(tag, dict) or not tag.get("token") or not tag.get("game_id"):
            raise ValueError("Há uma etiqueta com dados incompletos no catálogo.")
    return {"schema_version": 1, "games": games, "tags": tags}


def load_catalog(service, catalog_file_id: str) -> dict[str, Any]:
    raw = service.files().get_media(
        fileId=catalog_file_id,
        supportsAllDrives=True,
    ).execute()
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    try:
        parsed = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("O arquivo catalog.json no Drive não contém JSON válido.") from exc
    return validate_catalog(parsed)


def save_catalog(service, catalog_file_id: str, catalog: dict[str, Any]) -> None:
    normalized = validate_catalog(catalog)
    metadata = service.files().get(
        fileId=catalog_file_id,
        fields="id,name,capabilities(canEdit)",
        supportsAllDrives=True,
    ).execute()
    if not metadata.get("capabilities", {}).get("canEdit", False):
        raise PermissionError("A conta de serviço precisa ser Editor do catalog.json.")
    payload = json.dumps(normalized, ensure_ascii=False, indent=2).encode("utf-8")
    media = MediaIoBaseUpload(
        io.BytesIO(payload),
        mimetype="application/json",
        resumable=False,
    )
    service.files().update(
        fileId=catalog_file_id,
        media_body=media,
        fields="id,name,modifiedTime",
        supportsAllDrives=True,
    ).execute()


def list_folder_children(service, folder_id: str) -> list[dict[str, Any]]:
    """List every direct child of the configured ROM folder, following page tokens."""
    query = f"'{folder_id}' in parents and trashed = false"
    files: list[dict[str, Any]] = []
    page_token = None
    while True:
        kwargs = {
            "q": query,
            "pageSize": 1000,
            "orderBy": "name",
            "fields": "nextPageToken,files(id,name,mimeType,size,modifiedTime,parents,capabilities(canDownload))",
            "supportsAllDrives": True,
            "includeItemsFromAllDrives": True,
            "corpora": "user",
            "spaces": "drive",
        }
        if page_token:
            kwargs["pageToken"] = page_token
        response = service.files().list(**kwargs).execute()
        files.extend(response.get("files", []))
        page_token = response.get("nextPageToken")
        if not page_token:
            break
    return files


def _extension(name: str) -> str:
    return "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""


def _normalized_stem(name: str) -> str:
    stem = name.rsplit(".", 1)[0] if "." in name else name
    return " ".join(stem.casefold().strip().split())


def list_library_files(service, root_folder_id: str) -> dict[str, Any]:
    """Scan console folders and Jogos/Capas subfolders; retain legacy root SNES files."""
    root_items = list_folder_children(service, root_folder_id)
    folder_by_name = {
        str(item.get("name", "")).casefold(): item
        for item in root_items
        if item.get("mimeType") == "application/vnd.google-apps.folder"
    }
    games: list[dict[str, Any]] = []
    covers: list[dict[str, Any]] = []
    warnings: list[str] = []

    # Backward compatibility: existing SNES ROMs directly inside the original ROMs folder.
    for item in root_items:
        if _extension(str(item.get("name", ""))) in SYSTEMS["SNES"]["extensions"]:
            games.append({**item, "system": "SNES", "game_folder_id": root_folder_id, "cover_folder_id": root_folder_id})

    for system_id, config in SYSTEMS.items():
        console_folder = folder_by_name.get(config["folder"].casefold())
        if not console_folder:
            continue
        children = list_folder_children(service, console_folder["id"])
        subfolders = {
            str(item.get("name", "")).casefold(): item
            for item in children
            if item.get("mimeType") == "application/vnd.google-apps.folder"
        }
        games_folder = subfolders.get("jogos")
        covers_folder = subfolders.get("capas")
        if not games_folder:
            warnings.append(f"{config['folder']}: subpasta Jogos não encontrada.")
            continue
        for item in list_folder_children(service, games_folder["id"]):
            if _extension(str(item.get("name", ""))) in config["extensions"]:
                games.append({**item, "system": system_id, "game_folder_id": games_folder["id"], "cover_folder_id": covers_folder["id"] if covers_folder else None})
        if covers_folder:
            for item in list_folder_children(service, covers_folder["id"]):
                if _extension(str(item.get("name", ""))) in IMAGE_EXTENSIONS:
                    covers.append({**item, "system": system_id, "cover_folder_id": covers_folder["id"]})

    # Legacy root-level images remain available to existing SNES registrations.
    for item in root_items:
        if _extension(str(item.get("name", ""))) in IMAGE_EXTENSIONS:
            covers.append({**item, "system": "SNES", "cover_folder_id": root_folder_id})

    covers_by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for cover in covers:
        key = (str(cover.get("system", "")), _normalized_stem(str(cover.get("name", ""))))
        covers_by_key.setdefault(key, []).append(cover)
    for game in games:
        key = (str(game.get("system", "")), _normalized_stem(str(game.get("name", ""))))
        matches = covers_by_key.get(key, [])
        game["matched_cover"] = matches[0] if len(matches) == 1 else None
        game["cover_match_count"] = len(matches)
    return {"games": games, "covers": covers, "warnings": warnings, "root_items": root_items}


def list_rom_files(service, folder_id: str) -> list[dict[str, Any]]:
    """Legacy flat-folder SNES scanner retained for compatibility."""
    return [
        item for item in list_folder_children(service, folder_id)
        if _extension(str(item.get("name", ""))) in SYSTEMS["SNES"]["extensions"]
    ]


def diagnose_rom_folder(service, folder_id: str) -> dict[str, Any]:
    """Return non-sensitive folder metadata and direct children for admin troubleshooting."""
    folder = service.files().get(
        fileId=folder_id,
        fields="id,name,mimeType,parents,capabilities(canListChildren)",
        supportsAllDrives=True,
    ).execute()
    if folder.get("mimeType") != "application/vnd.google-apps.folder":
        raise ValueError("O ID configurado não aponta para uma pasta do Google Drive.")
    children = list_folder_children(service, folder_id)
    recognized = []
    images = []
    unrecognized = []
    image_extensions = {".jpg", ".jpeg", ".png", ".webp"}
    for item in children:
        name = str(item.get("name", ""))
        ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else "(sem extensão)"
        row = {
            "name": name,
            "extension": ext,
            "mime_type": item.get("mimeType", ""),
            "size": item.get("size", "—"),
        }
        if ext in SYSTEMS["SNES"]["extensions"] or any(ext in system["extensions"] for system in SYSTEMS.values()):
            recognized.append(row)
        elif ext in image_extensions:
            images.append(row)
        else:
            unrecognized.append(row)
    return {
        "folder_name": folder.get("name", ""),
        "can_list_children": folder.get("capabilities", {}).get("canListChildren"),
        "total_children": len(children),
        "recognized": recognized,
        "images": images,
        "unrecognized": unrecognized,
    }


""Google Drive access for private SNES ROM storage."""
from __future__ import annotations

import io
import json
import re
from typing import Any

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload

DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive"]
SYSTEMS = {
    "SNES": {"folder": "SNES", "core": "snes", "extensions": {".sfc", ".smc", ".fig", ".gd3", ".gd7", ".dx2", ".bsx", ".swc"}},
    "GB": {"folder": "Game Boy", "core": "gambatte", "extensions": {".gb"}},
    "GBC": {"folder": "Game Boy Color", "core": "gambatte", "extensions": {".gbc"}},
    "GBA": {"folder": "Game Boy Advance", "core": "mgba", "extensions": {".gba"}},
    "PS1": {"folder": "PlayStation", "core": "psx", "extensions": {".chd"}},
}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
IMAGE_MIME_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
MAX_ROM_BYTES = 800 * 1024 * 1024


def build_drive_service(service_account_info: dict[str, Any]):
    credentials = Credentials.from_service_account_info(
        service_account_info,
        scopes=DRIVE_SCOPES,
    )
    return build("drive", "v3", credentials=credentials, cache_discovery=False)


def validate_catalog(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("O catálogo precisa ser um objeto JSON.")
    games = value.get("games", [])
    tags = value.get("tags", [])
    if not isinstance(games, list) or not isinstance(tags, list):
        raise ValueError("O catálogo precisa conter listas 'games' e 'tags'.")
    for game in games:
        if not isinstance(game, dict) or not game.get("id") or not game.get("drive_file_id"):
            raise ValueError("Há um cadastro de jogo incompleto no catálogo.")
    for tag in tags:
        if not isinstance(tag, dict) or not tag.get("token") or not tag.get("game_id"):
            raise ValueError("Há uma etiqueta com dados incompletos no catálogo.")
    return {"schema_version": 1, "games": games, "tags": tags}


def load_catalog(service, catalog_file_id: str) -> dict[str, Any]:
    raw = service.files().get_media(
        fileId=catalog_file_id,
        supportsAllDrives=True,
    ).execute()
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    try:
        parsed = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("O arquivo catalog.json no Drive não contém JSON válido.") from exc
    return validate_catalog(parsed)


def save_catalog(service, catalog_file_id: str, catalog: dict[str, Any]) -> None:
    normalized = validate_catalog(catalog)
    metadata = service.files().get(
        fileId=catalog_file_id,
        fields="id,name,capabilities(canEdit)",
        supportsAllDrives=True,
    ).execute()
    if not metadata.get("capabilities", {}).get("canEdit", False):
        raise PermissionError("A conta de serviço precisa ser Editor do catalog.json.")
    payload = json.dumps(normalized, ensure_ascii=False, indent=2).encode("utf-8")
    media = MediaIoBaseUpload(
        io.BytesIO(payload),
        mimetype="application/json",
        resumable=False,
    )
    service.files().update(
        fileId=catalog_file_id,
        media_body=media,
        fields="id,name,modifiedTime",
        supportsAllDrives=True,
    ).execute()


def list_folder_children(service, folder_id: str) -> list[dict[str, Any]]:
    """List every direct child of the configured ROM folder, following page tokens."""
    query = f"'{folder_id}' in parents and trashed = false"
    files: list[dict[str, Any]] = []
    page_token = None
    while True:
        kwargs = {
            "q": query,
            "pageSize": 1000,
            "orderBy": "name",
            "fields": "nextPageToken,files(id,name,mimeType,size,modifiedTime,parents,capabilities(canDownload))",
            "supportsAllDrives": True,
            "includeItemsFromAllDrives": True,
            "corpora": "user",
            "spaces": "drive",
        }
        if page_token:
            kwargs["pageToken"] = page_token
        response = service.files().list(**kwargs).execute()
        files.extend(response.get("files", []))
        page_token = response.get("nextPageToken")
        if not page_token:
            break
    return files


def _extension(name: str) -> str:
    return "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""


def _normalized_stem(name: str) -> str:
    stem = name.rsplit(".", 1)[0] if "." in name else name
    return " ".join(stem.casefold().strip().split())


def list_library_files(service, root_folder_id: str) -> dict[str, Any]:
    """Scan console folders and Jogos/Capas subfolders; retain legacy root SNES files."""
    root_items = list_folder_children(service, root_folder_id)
    folder_by_name = {
        str(item.get("name", "")).casefold(): item
        for item in root_items
        if item.get("mimeType") == "application/vnd.google-apps.folder"
    }
    games: list[dict[str, Any]] = []
    covers: list[dict[str, Any]] = []
    warnings: list[str] = []

    # Backward compatibility: existing SNES ROMs directly inside the original ROMs folder.
    for item in root_items:
        if _extension(str(item.get("name", ""))) in SYSTEMS["SNES"]["extensions"]:
            games.append({**item, "system": "SNES", "game_folder_id": root_folder_id, "cover_folder_id": root_folder_id})

    for system_id, config in SYSTEMS.items():
        console_folder = folder_by_name.get(config["folder"].casefold())
        if not console_folder:
            continue
        children = list_folder_children(service, console_folder["id"])
        subfolders = {
            str(item.get("name", "")).casefold(): item
            for item in children
            if item.get("mimeType") == "application/vnd.google-apps.folder"
        }
        games_folder = subfolders.get("jogos")
        covers_folder = subfolders.get("capas")
        if not games_folder:
            warnings.append(f"{config['folder']}: subpasta Jogos não encontrada.")
            continue
        for item in list_folder_children(service, games_folder["id"]):
            if _extension(str(item.get("name", ""))) in config["extensions"]:
                games.append({**item, "system": system_id, "game_folder_id": games_folder["id"], "cover_folder_id": covers_folder["id"] if covers_folder else None})
        if covers_folder:
            for item in list_folder_children(service, covers_folder["id"]):
                if _extension(str(item.get("name", ""))) in IMAGE_EXTENSIONS:
                    covers.append({**item, "system": system_id, "cover_folder_id": covers_folder["id"]})

    # Legacy root-level images remain available to existing SNES registrations.
    for item in root_items:
        if _extension(str(item.get("name", ""))) in IMAGE_EXTENSIONS:
            covers.append({**item, "system": "SNES", "cover_folder_id": root_folder_id})

    covers_by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for cover in covers:
        key = (str(cover.get("system", "")), _normalized_stem(str(cover.get("name", "")))
        covers_by_key.setdefault(key, []).append(cover)
    for game in games:
        key = (str(game.get("system", "")), _normalized_stem(str(game.get("name", "")))
        matches = covers_by_key.get(key, [])
        game["matched_cover"] = matches[0] if len(matches) == 1 else None
        game["cover_match_count"] = len(matches)
    return {"games": games, "covers": covers, "warnings": warnings, "root_items": root_items}


def list_rom_files(service, folder_id: str) -> list[dict[str, Any]]:
    """Legacy flat-folder SNES scanner retained for compatibility."""
    return [
        item for item in list_folder_children(service, folder_id)
        if _extension(str(item.get("name", ""))) in SYSTEMS["SNES"]["extensions"]
    ]


def diagnose_rom_folder(service, folder_id: str) -> dict[str, Any]:
    """Return non-sensitive folder metadata and direct children for admin troubleshooting."""
    folder = service.files().get(
        fileId=folder_id,
        fields="id,name,mimeType,parents,capabilities(canListChildren)",
        supportsAllDrives=True,
    ).execute()
    if folder.get("mimeType") != "application/vnd.google-apps.folder":
        raise ValueError("O ID configurado não aponta para uma pasta do Google Drive.")
    children = list_folder_children(service, folder_id)
    recognized = []
    images = []
    unrecognized = []
    image_extensions = {".jpg", ".jpeg", ".png", ".webp"}
    for item in children:
        name = str(item.get("name", ""))
        ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else "(sem extensão)"
        row = {
            "name": name,
            "extension": ext,
            "mime_type": item.get("mimeType", ""),
            "size": item.get("size", "—"),
        }
        if ext in ALLOWED_EXTENSIONS:
            recognized.append(row)
        elif ext in image_extensions:
            images.append(row)
        else:
            unrecognized.append(row)
    return {
        "folder_name": folder.get("name", ""),
        "can_list_children": folder.get("capabilities", {}).get("canListChildren"),
        "total_children": len(children),
        "recognized": recognized,
        "images": images,
        "unrecognized": unrecognized,
    }


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
IMAGE_MIME_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def list_image_files(service, folder_id: str) -> list[dict[str, Any]]:
    """List supported presentation images stored directly in the ROM folder."""
    images = []
    for item in list_folder_children(service, folder_id):
        name = str(item.get("name", ""))
        ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext in IMAGE_EXTENSIONS:
            size = int(item.get("size", 0) or 0)
            if 0 < size <= 8 * 1024 * 1024:
                images.append(item)
    return images


def download_cover_image(service, file_id: str, folder_id: str) -> tuple[bytes, str]:
    """Download an image only when it is a supported file directly inside ROMs."""
    metadata = service.files().get(
        fileId=file_id,
        fields="id,name,mimeType,size,parents",
        supportsAllDrives=True,
    ).execute()
    if folder_id not in metadata.get("parents", []):
        raise ValueError("A imagem não está na pasta de capas associada a este console.")
    name = str(metadata.get("name", ""))
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in IMAGE_EXTENSIONS:
        raise ValueError("Formato de imagem não aceito. Use JPG, PNG ou WEBP.")
    size = int(metadata.get("size", 0) or 0)
    if size <= 0 or size > 8 * 1024 * 1024:
        raise ValueError("A imagem deve ter até 8 MiB.")
    data = service.files().get_media(
        fileId=file_id,
        supportsAllDrives=True,
    ).execute()
    if not isinstance(data, bytes):
        data = bytes(data)
    if len(data) > 8 * 1024 * 1024:
        raise ValueError("A imagem ultrapassou o limite de 8 MiB.")
    mime = IMAGE_MIME_TYPES[ext]
    return data, mime



def inspect_rom_file(service, file_id: str, folder_id: str, system: str = "SNES") -> dict[str, Any]:
    metadata = service.files().get(
        fileId=file_id,
        fields="id,name,mimeType,size,parents,capabilities(canDownload)",
        supportsAllDrives=True,
    ).execute()
    if folder_id not in metadata.get("parents", []):
        raise ValueError("O arquivo precisa estar diretamente na pasta ROMs configurada.")
    name = str(metadata.get("name", ""))
    extension = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    config = SYSTEMS.get(system)
    if not config or extension not in config["extensions"]:
        raise ValueError(f"Formato {extension or 'desconhecido'} não aceito para {system}.")
    if str(metadata.get("mimeType", "")).startswith("application/vnd.google-apps."):
        raise ValueError("Selecione um arquivo ROM comum, não um documento Google.")
    try:
        size = int(metadata.get("size", 0))
    except (TypeError, ValueError):
        size = 0
    if size <= 0:
        raise ValueError("O arquivo está vazio ou não informa seu tamanho.")
    if size > MAX_ROM_BYTES:
        raise ValueError("O arquivo ultrapassa o limite de 800 MiB.")
    if not metadata.get("capabilities", {}).get("canDownload", True):
        raise PermissionError("A conta de serviço não pode baixar este arquivo.")
    return metadata


def download_rom(service, file_id: str, folder_id: str, system: str = "SNES") -> tuple[bytes, str]:
    metadata = inspect_rom_file(service, file_id, folder_id, system)
    request = service.files().get_media(
        fileId=file_id,
        supportsAllDrives=True,
    )
    output = io.BytesIO()
    downloader = MediaIoBaseDownload(output, request, chunksize=4 * 1024 * 1024)
    done = False
    while not done:
        _, done = downloader.next_chunk()
        if output.tell() > MAX_ROM_BYTES:
            raise ValueError("O arquivo ultrapassou o limite de 800 MiB durante o download.")
    data = output.getvalue()
    if not data:
        raise ValueError("O arquivo ROM está vazio.")
    return data, str(metadata["name"])
