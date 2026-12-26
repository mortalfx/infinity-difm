"""DI.FM channels as radio stations in Infinity Core (Infinity Core API v1, service: radio).

    python3 difm_radio.py HOST [PORT]

The DI.FM listen key is typed in Infinity Core > Settings > Extensions > Settings and kept in STATE_DIR (0600).
Never log station addresses: they carry that key.
"""
import asyncio
import json
import logging
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

import infinity_core_api as ica

log = logging.getLogger("difm_radio")
STATE_DIR = os.environ.get("DIFM_RADIO_STATE", os.path.expanduser("~/.config/infinity-difm"))
SETTINGS = os.path.join(STATE_DIR, "settings.json")
CATALOG = os.path.join(STATE_DIR, "channels.json")
MAX_STATIONS = 60  # RadioSearchResult.maxItems in the API schema
REFRESH = 24 * 3600
# listen.di.fm playlist name -> what it carries
QUALITIES = {
    "premium_high": ("320 kbps MP3", "MP3", 320),
    "premium": ("128 kbps AAC", "AAC", 128),
    "premium_medium": ("64 kbps AAC", "AAC", 64),
}
DEFAULTS = {"listen_key": "", "quality": "premium_high"}
KEY_RE = re.compile(r"[A-Za-z0-9]{8,64}")


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).casefold()
    return re.sub(r"[\W_]+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip()


def read_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    os.makedirs(STATE_DIR, mode=0o700, exist_ok=True)
    fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    os.replace(path + ".tmp", path)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "infinity-difm/1.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


# channels -------------------------------------------------------------------------------------------------------
def build_catalog(channels, filters, streams):
    """Channels that have a stream, in DI.FM's own popularity order, with their genres as tags."""
    live = {s["key"] for s in streams}
    genres, order = {}, {}
    for f in filters:
        for i, ch in enumerate(f.get("channels") or []):
            if f.get("genre"):
                genres.setdefault(ch["key"], []).append(f["name"])
            if f.get("key") == "popular":
                order[ch["key"]] = i
    out = []
    for ch in channels:
        if ch["key"] not in live:
            continue
        images = ch.get("images") or {}
        logo = (images.get("square") or images.get("default") or "").split("{")[0]
        if logo.startswith("//"):
            logo = "https:" + logo
        out.append({"key": ch["key"], "name": ch["name"], "tags": genres.get(ch["key"], []),
                    "about": ch.get("description_short") or "", "logo": logo and logo + "?size=300x300"})
    out.sort(key=lambda c: (order.get(c["key"], 10**6), c["name"].casefold()))
    return out


def load_catalog():
    api = "https://api.audioaddict.com/v1/di/"
    catalog = build_catalog(fetch(api + "channels"), fetch(api + "channel_filters"),
                            fetch("https://listen.di.fm/premium_high"))
    if not catalog:
        raise ValueError("DI.FM returned no channels")
    return catalog


def search(catalog, query="", tag=""):
    """Channels matching every word; names first, then genres, then descriptions."""
    words = [x for x in norm(query).split() if x not in ("di", "fm", "difm")]
    tag = norm(tag)
    hits = []
    for i, ch in enumerate(catalog):
        name, tags, about = norm(ch["name"]), [norm(t) for t in ch["tags"]], norm(ch["about"])
        if tag and tag not in tags and tag not in name:
            continue
        squeezed = name.replace(" ", "")
        ranks = [0 if x in name or x in squeezed else 1 if any(x in t for t in tags) else 2 if x in about else 9
                 for x in words]
        if 9 not in ranks:
            exact = norm(query) not in (name, squeezed)
            hits.append((exact, max(ranks, default=0), i, ch))
    return [h[3] for h in sorted(hits, key=lambda h: h[:3])][:MAX_STATIONS]


def station(ch, settings):
    _, codec, bitrate = QUALITIES[settings["quality"]]
    return {"id": "difm:" + ch["key"], "name": "DI.FM " + ch["name"],
            "url": f"https://listen.di.fm/{settings['quality']}/{ch['key']}.pls?listen_key={settings['listen_key']}",
            **({"logo": ch["logo"]} if ch["logo"] else {}),
            "tags": ch["tags"], "codec": codec, "bitrate": bitrate, "homepage": "https://www.di.fm/" + ch["key"]}


# settings -------------------------------------------------------------------------------------------------------
def load_settings():
    s = {**DEFAULTS, **read_json(SETTINGS, {})}
    if s["quality"] not in QUALITIES:
        s["quality"] = DEFAULTS["quality"]
    return s


def check_key(key, quality):
    """'' when DI.FM accepts the key, else what is wrong."""
    url = f"https://listen.di.fm/{quality}/trance.pls?" + urllib.parse.urlencode({"listen_key": key})
    try:
        with urllib.request.urlopen(url, timeout=8) as r:
            return "" if b"File1=" in r.read(4096) else "DI.FM sent an unexpected answer. Try again later."
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return "DI.FM does not accept this listen key."
        return f"DI.FM answered with an error ({e.code}). Try again later."
    except OSError:
        return "Could not reach DI.FM. Try again later."


class App:
    def __init__(self):
        self.settings = load_settings()
        self.catalog = read_json(CATALOG, [])
        self.ext = ext = ica.Extension(
            id="io.github.mortalfx.difm-radio", name="DI.FM channels", version="1.0.0", publisher="mortalfx",
            description="Your DI.FM Premium channels in Live Radio. Needs your own DI.FM listen key.",
            provides=["radio", "status", "settings"], state_dir=STATE_DIR)
        ext.provide("radio.search")(self.radio_search)
        ext.provide("settings.get")(self.settings_get)
        ext.provide("settings.save")(self.settings_save)
        ext.on_ready(self.ready)
        ext.on_state(self.state)

    async def radio_search(self, p):
        if not self.settings["listen_key"]:
            raise ica.Error(-32000, "Enter your DI.FM listen key in this extension's Settings.")
        if not self.catalog:
            raise ica.Error(-32000, "The DI.FM channel list is not loaded yet.")
        # DI.FM is worldwide, so `country` does not narrow the list.
        found = search(self.catalog, p.get("query"), p.get("tag"))
        log.info("radio.search query=%r tag=%r country=%r -> %d", p.get("query"), p.get("tag"), p.get("country"),
                 len(found))
        return {"stations": [station(ch, self.settings) for ch in found]}

    async def settings_get(self, _):
        saved = bool(self.settings["listen_key"])
        return {"layout": [
            {"id": "listen_key", "label": "DI.FM listen key", "type": "secret",
             "help": ("A key is saved. Leave empty to keep it." if saved else
                      "The letters and digits in your personal DI.FM hardware player address, after the question mark. "
                      "See the settings page on di.fm, signed in.")},
            {"id": "quality", "label": "Quality", "type": "choice",
             "options": [{"value": k, "label": v[0]} for k, v in QUALITIES.items()]},
        ], "values": {"listen_key": None, "quality": self.settings["quality"]}}

    async def settings_save(self, p):
        values = p.get("values") or {}
        new = dict(self.settings)
        quality = values.get("quality", new["quality"])
        if quality not in QUALITIES:
            return {"errors": {"quality": "Choose one of the listed qualities."}}
        new["quality"] = quality
        key = str(values.get("listen_key") or "").strip()  # null or empty: unchanged
        if key:
            if not KEY_RE.fullmatch(key):
                return {"errors": {"listen_key": "Paste only the key: letters and digits."}}
            problem = await asyncio.to_thread(check_key, key, quality)
            if problem:
                return {"errors": {"listen_key": problem}}
            new["listen_key"] = key
        elif not new["listen_key"]:
            return {"errors": {"listen_key": "Enter your DI.FM listen key."}}
        await asyncio.to_thread(write_json, SETTINGS, new)
        self.settings = new
        log.info("settings saved (quality %s)", quality)
        await self.show_status()
        return {}

    async def show_status(self):
        if self.ext.state != "enabled":
            return
        if not self.settings["listen_key"]:
            status = {"message": "Enter your DI.FM listen key in Settings", "error": True}
        elif not self.catalog:
            status = {"message": "Could not load the DI.FM channel list yet", "error": True}
        else:
            status = {"message": f"{len(self.catalog)} channels, {QUALITIES[self.settings['quality']][0]}"}
        try:
            await self.ext.notify("status.set", status)
        except OSError:
            pass  # sent again after the reconnect

    async def ready(self, _grant):
        await self.show_status()

    async def state(self, state, _result):
        log.info("Infinity Core: %s", state)

    async def refresh(self):
        delay = 60
        while True:
            try:
                self.catalog = await asyncio.to_thread(load_catalog)
                await asyncio.to_thread(write_json, CATALOG, self.catalog)
                log.info("%d DI.FM channels", len(self.catalog))
                wait, delay = REFRESH, 60
            except Exception as e:  # keep the last list
                log.warning("channel list: %s", e)
                wait, delay = delay, min(delay * 2, 3600)
            await self.show_status()
            await asyncio.sleep(wait)

    async def run(self, host, port):
        task = asyncio.create_task(self.refresh())
        try:
            await self.ext.run(host=host, port=port)
        finally:
            task.cancel()


def main():
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    if len(sys.argv) not in (2, 3):
        sys.exit("usage: difm_radio.py HOST [PORT]")
    try:
        asyncio.run(App().run(sys.argv[1], int(sys.argv[2]) if len(sys.argv) == 3 else ica.DEFAULT_PORT))
    except KeyboardInterrupt:
        pass
    except (ica.PinMismatch, ica.Stopped) as e:
        log.error("%s", e)
        sys.exit(3)  # needs a person: systemd does not restart on this


if __name__ == "__main__":
    main()
