import threading
import xbmc
from . import utils

Cache = {}
Pending = set()
Lock = threading.Lock()

def Key(ServerId, EmbyId, EmbyType):
    return f"{ServerId};{EmbyId};{EmbyType}"

def Get(ServerId, EmbyId, EmbyType):
    with Lock:
        return Cache.get(Key(ServerId, EmbyId, EmbyType))

def Prefetch(ServerId, EmbyId, EmbyType):
    CacheKey = Key(ServerId, EmbyId, EmbyType)

    with Lock:
        if CacheKey in Cache or CacheKey in Pending:
            return
        Pending.add(CacheKey)

    utils.start_thread(Fetch, (CacheKey, ServerId, EmbyId, EmbyType))

def Fetch(CacheKey, ServerId, EmbyId, EmbyType):
    try:
        Server = utils.EmbyServers.get(ServerId)
        if not Server:
            return

        Raw = Server.API.get_Item(EmbyId, (EmbyType,), False, False, True) or {}
        Streams = []

        if EmbyType in ("Series", "Season"):
            Episode = next(Server.API.get_Items(EmbyId, ("Episode",), True, {"Limit": 1, "Fields": "MediaSources"}, None, None, True), None)
            MediaSources = (Episode or {}).get("MediaSources") or []

            if MediaSources:
                for Stream in MediaSources[0].get("MediaStreams", []):
                    if Stream.get("Type") in ("Video", "Audio"):
                        Streams.append(Stream)

        with Lock:
            Cache[CacheKey] = {"Item": Raw, "Streams": Streams}
    except Exception as Error:
        xbmc.log(f"EMBY.helper.mergedcache: prefetch failed: {Error}", 2) # LOGWARNING
    finally:
        with Lock:
            Pending.discard(CacheKey)

def PrewarmLibrary(ServerId, LibraryId):
    utils.start_thread(PrewarmLibraryWorker, (ServerId, LibraryId))

def PrewarmLibraryWorker(ServerId, LibraryId):
    try:
        Server = utils.EmbyServers.get(ServerId)
        if not Server:
            return

        for Item in Server.API.get_Items(LibraryId, ("Series",), True, {"Fields": "Path"}, None, None, True):
            Prefetch(ServerId, Item["Id"], "Series")
    except Exception as Error:
        xbmc.log(f"EMBY.helper.mergedcache: prewarm failed: {Error}", 2) # LOGWARNING
