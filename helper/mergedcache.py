import threading
import time
import xbmc
from . import utils

Cache = {}
Pending = set()
PrewarmActive = set()
Lock = threading.Lock()

TTL = 300 # seconds before a cached entry is considered stale
CacheLimit = 5000
PrewarmBatchSize = 8
PrewarmItemDelayMs = 50
PrewarmBatchDelayMs = 1000

def Key(ServerId, EmbyId, EmbyType):
    return f"{ServerId};{EmbyId};{EmbyType}"

def IsExpired(Entry):
    return (time.time() - float(Entry.get("Time", 0))) > TTL

def PruneLocked():
    Now = time.time()

    for CacheKey in [CacheKey for CacheKey, Entry in Cache.items() if (Now - float(Entry.get("Time", 0))) > TTL]:
        Cache.pop(CacheKey, None)

    if len(Cache) > CacheLimit:
        Oldest = sorted(Cache, key=lambda CacheKey: Cache[CacheKey].get("Time", 0))[:len(Cache) - CacheLimit]

        for CacheKey in Oldest:
            Cache.pop(CacheKey, None)

def Get(ServerId, EmbyId, EmbyType):
    CacheKey = Key(ServerId, EmbyId, EmbyType)

    with Lock:
        Entry = Cache.get(CacheKey)

    if Entry and IsExpired(Entry):
        # Stale-while-revalidate: keep serving the old metadata while refreshing
        # in the background, so listings never flicker back to Kodi DB values.
        Prefetch(ServerId, EmbyId, EmbyType)

    return Entry

def Prefetch(ServerId, EmbyId, EmbyType):
    CacheKey = Key(ServerId, EmbyId, EmbyType)

    with Lock:
        Entry = Cache.get(CacheKey)

        if CacheKey in Pending or (Entry and not IsExpired(Entry)):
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
            Cache[CacheKey] = {"Item": Raw, "Streams": Streams, "Time": time.time()}
            PruneLocked()
    except Exception as Error:
        xbmc.log(f"EMBY.helper.mergedcache: prefetch failed: {Error}", 2) # LOGWARNING
    finally:
        with Lock:
            Pending.discard(CacheKey)

def PrewarmLibrary(ServerId, LibraryId):
    PrewarmKey = f"{ServerId};{LibraryId}"

    with Lock:
        if PrewarmKey in PrewarmActive:
            return

        PrewarmActive.add(PrewarmKey)

    utils.start_thread(PrewarmLibraryWorker, (ServerId, LibraryId, PrewarmKey))

def PrewarmLibraryWorker(ServerId, LibraryId, PrewarmKey=""):
    try:
        Server = utils.EmbyServers.get(ServerId)
        if not Server:
            return

        Series = list(Server.API.get_Items(LibraryId, ("Series",), True, {"Fields": "Path"}, None, None, True))

        for Start in range(0, len(Series), PrewarmBatchSize):
            if utils.SystemShutdown:
                return

            Batch = Series[Start:Start + PrewarmBatchSize]

            for Item in Batch:
                if utils.SystemShutdown:
                    return

                EmbyId = Item.get("Id")
                if not EmbyId:
                    continue

                CacheKey = Key(ServerId, EmbyId, "Series")

                with Lock:
                    Entry = Cache.get(CacheKey)
                    IsPending = CacheKey in Pending

                if IsPending or (Entry and not IsExpired(Entry)):
                    continue

                # Fetch sequentially inside each batch: at most one API call
                # runs at a time, so large libraries no longer spawn a thread
                # (and two API requests) per series.
                Fetch(CacheKey, ServerId, EmbyId, "Series")
                xbmc.sleep(PrewarmItemDelayMs)

            xbmc.sleep(PrewarmBatchDelayMs)
    except Exception as Error:
        xbmc.log(f"EMBY.helper.mergedcache: prewarm failed: {Error}", 2) # LOGWARNING
    finally:
        if PrewarmKey:
            with Lock:
                PrewarmActive.discard(PrewarmKey)
