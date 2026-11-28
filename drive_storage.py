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


def list_rom_files(service, folder_id: str) -> list[dict[str, Any]]:
    query = f"'{folder_id}' in parents and trashed = false"
    response = service.files().list(
        q=query,
        pageSize=1000,
        orderBy="name",
        fields="files(id,name,mimeType,size,modifiedTime,parents,capabilities(canDownload))",
        supportsAllDrives=True,
        includeItemsFromAllDrives=True,
    ).execute()
    files = []
    for item in response.get("files", []):
        name = str(item.get("name", ""))
        extension = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if extension in ALLOWED_EXTENSIONS:
            files.append(item)
    return files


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
