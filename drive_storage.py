"""Private Google Drive library access for ChaveiroJogos."""
from __future__ import annotations
import io, json
from typing import Any
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload
DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive"]
SYSTEMS = {
 "SNES": {"folder":"SNES","core":"snes","extensions":{".sfc",".smc",".fig",".gd3",".gd7",".dx2",".bsx",".swc"}},
 "GB": {"folder":"Game Boy","core":"gambatte","extensions":{".gb"}},
 "GBC": {"folder":"Game Boy Color","core":"gambatte","extensions":{".gbc"}},
 "GBA": {"folder":"Game Boy Advance","core":"mgba","extensions":{".gba"}},
 "PS1": {"folder":"PlayStation","core":"psx","extensions":{".chd"}},
}
IMAGE_EXTENSIONS={".jpg",".jpeg",".png",".webp"}
IMAGE_MIME_TYPES={".jpg":"image/jpeg",".jpeg":"image/jpeg",".png":"image/png",".webp":"image/webp"}
MAX_ROM_BYTES=128*1024*1024
MAX_COVER_BYTES=8*1024*1024

def build_drive_service(service_account_info: dict[str, Any]):
    credentials=Credentials.from_service_account_info(service_account_info,scopes=DRIVE_SCOPES)
    return build("drive","v3",credentials=credentials,cache_discovery=False)

def validate_catalog(value: Any) -> dict[str, Any]:
    if not isinstance(value,dict): raise ValueError("O catálogo precisa ser um objeto JSON.")
    games,tags=value.get("games",[]),value.get("tags",[])
    if not isinstance(games,list) or not isinstance(tags,list): raise ValueError("O catálogo precisa conter listas games e tags.")
    for game in games:
        if not isinstance(game,dict) or not game.get("id") or not game.get("drive_file_id"): raise ValueError("Há um cadastro de jogo incompleto no catálogo.")
    for tag in tags:
        if not isinstance(tag,dict) or not tag.get("token") or not tag.get("game_id"): raise ValueError("Há uma etiqueta com dados incompletos no catálogo.")
    return {"schema_version":max(1,int(value.get("schema_version",1))),"games":games,"tags":tags}

def load_catalog(service,catalog_file_id: str) -> dict[str,Any]:
    raw=service.files().get_media(fileId=catalog_file_id,supportsAllDrives=True).execute()
    if isinstance(raw,str): raw=raw.encode("utf-8")
    try: return validate_catalog(json.loads(raw.decode("utf-8-sig")))
    except (UnicodeDecodeError,json.JSONDecodeError) as exc: raise ValueError("O arquivo catalog.json no Drive não contém JSON válido.") from exc

def save_catalog(service,catalog_file_id: str,catalog: dict[str,Any]) -> None:
    normalized=validate_catalog(catalog)
    meta=service.files().get(fileId=catalog_file_id,fields="id,name,capabilities(canEdit)",supportsAllDrives=True).execute()
    if not meta.get("capabilities",{}).get("canEdit",False): raise PermissionError("A conta de serviço precisa ser Editor do catalog.json.")
    payload=json.dumps(normalized,ensure_ascii=False,indent=2).encode("utf-8")
    media=MediaIoBaseUpload(io.BytesIO(payload),mimetype="application/json",resumable=False)
    service.files().update(fileId=catalog_file_id,media_body=media,fields="id,name,modifiedTime",supportsAllDrives=True).execute()

def list_folder_children(service,folder_id: str) -> list[dict[str,Any]]:
    query=chr(39)+folder_id+chr(39)+" in parents and trashed = false"
    result=[]; token=None
    while True:
        params={"q":query,"pageSize":1000,"orderBy":"name","fields":"nextPageToken,files(id,name,mimeType,size,modifiedTime,parents,capabilities(canDownload))","supportsAllDrives":True,"includeItemsFromAllDrives":True,"corpora":"user","spaces":"drive"}
        if token: params["pageToken"]=token
        response=service.files().list(**params).execute()
        result.extend(response.get("files",[])); token=response.get("nextPageToken")
        if not token: break
    return result

def _ext(name: str) -> str:
    return "."+name.rsplit(".",1)[-1].lower() if "." in name else ""

def _stem(name: str) -> str:
    return " ".join((name.rsplit(".",1)[0] if "." in name else name).casefold().strip().split())

def list_library_files(service,root_folder_id: str) -> dict[str,Any]:
    root=list_folder_children(service,root_folder_id)
    folders={str(x.get("name","")).casefold():x for x in root if x.get("mimeType")=="application/vnd.google-apps.folder"}
    games=[]; covers=[]; warnings=[]
    for item in root:
        ext=_ext(str(item.get("name","")))
        if ext in SYSTEMS["SNES"]["extensions"]: games.append({**item,"system":"SNES","game_folder_id":root_folder_id,"cover_folder_id":root_folder_id})
        elif ext in IMAGE_EXTENSIONS: covers.append({**item,"system":"SNES","cover_folder_id":root_folder_id})
    for system,config in SYSTEMS.items():
        console=folders.get(config["folder"].casefold())
        if not console: continue
        children=list_folder_children(service,console["id"])
        subs={str(x.get("name","")).casefold():x for x in children if x.get("mimeType")=="application/vnd.google-apps.folder"}
        game_dir,cover_dir=subs.get("jogos"),subs.get("capas")
        if not game_dir:
            warnings.append(config["folder"]+": subpasta Jogos não encontrada.")
            continue
        for item in list_folder_children(service,game_dir["id"]):
            if _ext(str(item.get("name",""))) in config["extensions"]: games.append({**item,"system":system,"game_folder_id":game_dir["id"],"cover_folder_id":cover_dir["id"] if cover_dir else None})
        if cover_dir:
            for item in list_folder_children(service,cover_dir["id"]):
                if _ext(str(item.get("name",""))) in IMAGE_EXTENSIONS: covers.append({**item,"system":system,"cover_folder_id":cover_dir["id"]})
    by_key={}
    for cover in covers:
        key=(cover["system"],_stem(str(cover.get("name","")))); by_key.setdefault(key,[]).append(cover)
    for game in games:
        key=(game["system"],_stem(str(game.get("name","")))); matches=by_key.get(key,[])
        game["matched_cover"]=matches[0] if len(matches)==1 else None
        game["cover_match_count"]=len(matches)
    return {"games":games,"covers":covers,"warnings":warnings,"root_items":root}

def diagnose_rom_folder(service,folder_id: str) -> dict[str,Any]:
    folder=service.files().get(fileId=folder_id,fields="id,name,mimeType,capabilities(canListChildren)",supportsAllDrives=True).execute()
    if folder.get("mimeType")!="application/vnd.google-apps.folder": raise ValueError("O ID configurado não aponta para uma pasta do Google Drive.")
    children=list_folder_children(service,folder_id); accepted=set().union(*(v["extensions"] for v in SYSTEMS.values()))
    recognized=[]; images=[]; other=[]
    for item in children:
        name=str(item.get("name","")); ext=_ext(name) or "(sem extensão)"
        row={"name":name,"extension":ext,"mime_type":item.get("mimeType",""),"size":item.get("size","—")}
        if ext in accepted: recognized.append(row)
        elif ext in IMAGE_EXTENSIONS: images.append(row)
        else: other.append(row)
    return {"folder_name":folder.get("name",""),"can_list_children":folder.get("capabilities",{}).get("canListChildren"),"total_children":len(children),"recognized":recognized,"images":images,"unrecognized":other}

def download_cover_image(service,file_id: str,folder_id: str) -> tuple[bytes,str]:
    meta=service.files().get(fileId=file_id,fields="id,name,mimeType,size,parents",supportsAllDrives=True).execute()
    if folder_id not in meta.get("parents",[]): raise ValueError("A imagem não está na pasta de capas associada ao jogo.")
    ext=_ext(str(meta.get("name","")))
    if ext not in IMAGE_EXTENSIONS: raise ValueError("Formato de capa não aceito. Use JPG, PNG ou WEBP.")
    size=int(meta.get("size",0) or 0)
    if size<=0 or size>MAX_COVER_BYTES: raise ValueError("A capa deve ter até 8 MiB.")
    data=service.files().get_media(fileId=file_id,supportsAllDrives=True).execute()
    if not isinstance(data,bytes): data=bytes(data)
    if len(data)>MAX_COVER_BYTES: raise ValueError("A capa ultrapassou 8 MiB.")
    return data,IMAGE_MIME_TYPES[ext]

def inspect_rom_file(service,file_id: str,folder_id: str,system: str="SNES") -> dict[str,Any]:
    meta=service.files().get(fileId=file_id,fields="id,name,mimeType,size,parents,capabilities(canDownload)",supportsAllDrives=True).execute()
    if folder_id not in meta.get("parents",[]): raise ValueError("O jogo não está na pasta Jogos associada ao console.")
    ext=_ext(str(meta.get("name",""))); config=SYSTEMS.get(system)
    if not config or ext not in config["extensions"]: raise ValueError("Formato não aceito para "+system+".")
    if str(meta.get("mimeType","")).startswith("application/vnd.google-apps."): raise ValueError("Selecione um arquivo de jogo, não um documento Google.")
    size=int(meta.get("size",0) or 0)
    if size<=0: raise ValueError("O arquivo está vazio ou não informa seu tamanho.")
    if size>MAX_ROM_BYTES: raise ValueError("O arquivo ultrapassa o limite de 128 MiB nesta versão.")
    if not meta.get("capabilities",{}).get("canDownload",True): raise PermissionError("A conta de serviço não pode baixar este arquivo.")
    return meta

def download_rom(service,file_id: str,folder_id: str,system: str="SNES") -> tuple[bytes,str]:
    meta=inspect_rom_file(service,file_id,folder_id,system)
    request=service.files().get_media(fileId=file_id,supportsAllDrives=True)
    output=io.BytesIO(); downloader=MediaIoBaseDownload(output,request,chunksize=2*1024*1024); done=False
    while not done:
        _,done=downloader.next_chunk()
        if output.tell()>MAX_ROM_BYTES: raise ValueError("O arquivo ultrapassou o limite de 128 MiB durante o download.")
    data=output.getvalue()
    if not data: raise ValueError("O arquivo do jogo está vazio.")
    return data,str(meta["name"])
