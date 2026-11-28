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
ALLOWED_EXTENSIONS = {
    ".smc", ".sfc", ".fig", ".gd3", ".gd7", ".dx2", ".bsx", ".swc"
}
MAX_ROM_BYTES = 32 * 1024 * 1024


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


def list_rom_files(service, folder_id: str) -> list[dict[str, Any]]:
    files = []
    for item in list_folder_children(service, folder_id):
        name = str(item.get("name", ""))
        extension = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if extension in ALLOWED_EXTENSIONS:
            files.append(item)
    return files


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
        raise ValueError("A imagem precisa estar diretamente na pasta ROMs configurada.")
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



def inspect_rom_file(service, file_id: str, folder_id: str) -> dict[str, Any]:
    metadata = service.files().get(
        fileId=file_id,
        fields="id,name,mimeType,size,parents,capabilities(canDownload)",
        supportsAllDrives=True,
    ).execute()
    if folder_id not in metadata.get("parents", []):
        raise ValueError("O arquivo precisa estar diretamente na pasta ROMs configurada.")
    name = str(metadata.get("name", ""))
    extension = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError("O arquivo não tem uma extensão SNES reconhecida.")
    if str(metadata.get("mimeType", "")).startswith("application/vnd.google-apps."):
        raise ValueError("Selecione um arquivo ROM comum, não um documento Google.")
    try:
        size = int(metadata.get("size", 0))
    except (TypeError, ValueError):
        size = 0
    if size <= 0:
        raise ValueError("O arquivo está vazio ou não informa seu tamanho.")
    if size > MAX_ROM_BYTES:
        raise ValueError("A ROM ultrapassa o limite de 32 MiB.")
    if not metadata.get("capabilities", {}).get("canDownload", True):
        raise PermissionError("A conta de serviço não pode baixar este arquivo.")
    return metadata


def download_rom(service, file_id: str, folder_id: str) -> tuple[bytes, str]:
    metadata = inspect_rom_file(service, file_id, folder_id)
    request = service.files().get_media(
        fileId=file_id,
        supportsAllDrives=True,
    )
    output = io.BytesIO()
    downloader = MediaIoBaseDownload(output, request, chunksize=1024 * 1024)
    done = False
    while not done:
        _, done = downloader.next_chunk()
        if output.tell() > MAX_ROM_BYTES:
            raise ValueError("A ROM ultrapassou o limite de 32 MiB durante o download.")
    data = output.getvalue()
    if not data:
        raise ValueError("O arquivo ROM está vazio.")
    return data, str(metadata["name"])
