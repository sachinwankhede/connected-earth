#!/usr/bin/env python3
"""Compatibility helpers and validation for the approved photo manifests."""
import datetime
import hashlib
import json
import os
import re
import struct
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import place_pics   # the one reader of the place pictures (#2020)
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import contracts

PERMANENT = set(contracts.PERMANENT_STATUSES)   # lib/contracts.json. notfree: the picture exists but its licence is outside the rule (#421); wrongpage: the Wikipedia page is a disambiguation page or names another state (#767)
ALLOWED_IMAGE_HOSTS = {"upload.wikimedia.org", "thumb.wikimedia.org"}
CREDIT_PAGE_HOSTS = {"commons.wikimedia.org", "www.gbif.org", "openverse.org", "www.inaturalist.org"}   # where a species picture's credit page may be (GBIF from #511); place pictures stay on Commons
PLACE_CREDIT_HOSTS = {"commons.wikimedia.org", "openverse.org", "www.inaturalist.org"}   # where a place picture's credit page may be (Openverse from #768, iNaturalist from #675)
ALLOWED_LICENSE_HOSTS = {"creativecommons.org", "www.gnu.org", "artlibre.org", "www.flickr.com", "web.archive.org", "www.kogl.or.kr"}


def _utcnow():
    return datetime.datetime.now(datetime.timezone.utc)


def place_inputs(u):
    """What a place's miss (no picture, no outline) was tried with: its point, name and Wikipedia title. `u` is a place or a unit of jobs/placepictures.py (title or imgwiki)."""
    lat, lon = u.get("lat"), u.get("lon", u.get("lng"))
    return {"lat": round(float(lat), 4) if isinstance(lat, (int, float)) else None, "lon": round(float(lon), 4) if isinstance(lon, (int, float)) else None,
            "name": u.get("name"), "title": u.get("title") or u.get("imgwiki")}


def _km(a, b):
    import math
    k = math.cos(math.radians((a["lat"] + b["lat"]) / 2))
    return math.hypot((a["lon"] - b["lon"]) * k, a["lat"] - b["lat"]) * 111.2


def same_inputs(old, new):
    """True when a miss recorded with `old` still stands for a place that now has `new`: same name and title, and the point moved less than contracts.INPUT_MOVE_KM."""
    if not isinstance(old, dict) or not isinstance(new, dict): return False
    if old.get("name") != new.get("name") or old.get("title") != new.get("title"): return False
    if None in (old.get("lat"), old.get("lon"), new.get("lat"), new.get("lon")): return old.get("lat") == new.get("lat") and old.get("lon") == new.get("lon")
    return _km(old, new) < contracts.INPUT_MOVE_KM


def negative_entry(status, attempts=1, now=None, inputs=None):
    """Return a timestamped failure cache entry with capped retry delays. `inputs` (place_inputs) says what the miss was tried with, so cache_active can see that the place has changed since."""
    now = now or _utcnow()
    attempts = max(1, int(attempts))
    if status in PERMANENT:
        delay = datetime.timedelta(days=contracts.PERMANENT_RETRY_DAYS)
    else:
        delay = datetime.timedelta(hours=min(contracts.TRANSIENT_RETRY_MAX_HOURS, 2 ** min(attempts, 8)))
    entry = {
        "status": status,
        "checkedAt": now.isoformat(),
        "expiresAt": (now + delay).isoformat(),
        "attempts": attempts,
    }
    if inputs: entry["inputs"] = inputs
    return entry


def cache_active(value, now=None, inputs=None):
    """Legacy string entries have no expiry and are retried once during migration. When `inputs` (the place as it is now) is given, a miss that did not record its inputs, or recorded
    others (the place moved, was renamed or got another title), is not active: it is tried again (#887 step 5)."""
    if not isinstance(value, dict) or not value.get("expiresAt"):
        return False
    if inputs is not None and not same_inputs(value.get("inputs"), inputs):
        return False
    try:
        expiry = datetime.datetime.fromisoformat(value["expiresAt"].replace("Z", "+00:00"))
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=datetime.timezone.utc)
        return expiry > (now or _utcnow())
    except (TypeError, ValueError):
        return False


def failure_class(status, http_status=None):
    if status in PERMANENT or http_status in (404, 410):
        return "permanent"
    return "transient"


def image_info(path):
    """Read image MIME type and dimensions from the file signature, not its suffix."""
    with open(path, "rb") as f:
        data = f.read()
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        return "image/png", struct.unpack(">II", data[16:24])
    if data.startswith((b"GIF87a", b"GIF89a")) and len(data) >= 10:
        return "image/gif", struct.unpack("<HH", data[6:10])
    if data.startswith(b"\xff\xd8"):
        i = 2
        while i + 4 <= len(data):
            if data[i] != 0xff:
                i += 1
                continue
            while i < len(data) and data[i] == 0xff:
                i += 1
            if i >= len(data):
                break
            marker = data[i]
            i += 1
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                continue
            if i + 2 > len(data):
                break
            size = struct.unpack(">H", data[i:i + 2])[0]
            if size < 2 or i + size > len(data):
                break
            if marker in {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}:
                height, width = struct.unpack(">HH", data[i + 3:i + 7])
                return "image/jpeg", (width, height)
            i += size
    return None


def safe_https(url, allowed_hosts=None):
    if not isinstance(url, str) or not url:
        return False
    try:
        parsed = urllib.parse.urlsplit(url)
        return (parsed.scheme == "https" and (allowed_hosts is None or parsed.hostname in allowed_hosts)
                and not parsed.username and not parsed.password)
    except ValueError:
        return False


def https_license(url):
    """http -> https for the licence hosts we allow; anything else is returned unchanged."""
    parsed = urllib.parse.urlsplit(url or "")
    if parsed.scheme == "http" and parsed.hostname in ALLOWED_LICENSE_HOSTS:
        return urllib.parse.urlunsplit(("https", parsed.netloc, parsed.path, parsed.query, parsed.fragment))
    return url


def migrate_places(manifest_path, photo_dir):
    with open(manifest_path, encoding="utf-8") as f:
        manifest = json.load(f)
    checked_at = _utcnow().isoformat()
    for title, row in manifest.items():
        license_url = row.get("lu", "")
        parsed = urllib.parse.urlsplit(license_url)
        if parsed.scheme == "http" and parsed.hostname in ALLOWED_LICENSE_HOSTS:
            row["lu"] = urllib.parse.urlunsplit(("https", parsed.netloc, parsed.path, parsed.query, parsed.fragment))
        relative = row.get("f", "")
        if not relative or os.path.isabs(relative) or any(part in (".", "..") for part in relative.split("/")):
            raise ValueError(f"{title}: invalid local mirror path")
        asset = os.path.join(photo_dir, relative)
        info = image_info(asset)
        if not info:
            raise ValueError(f"{title}: unsupported image data in {relative}")
        if info[1][0] <= 0 or info[1][1] <= 0:
            raise ValueError(f"{title}: invalid image dimensions in {relative}")
        row["mt"] = info[0]
        row["width"], row["height"] = info[1]
        with open(asset, "rb") as f:
            row["sha256"] = hashlib.sha256(f.read()).hexdigest()
        row.setdefault("checkedAt", checked_at)
        row.setdefault("fetchedAt", None)
        license_id = row.get("l", "").strip()
        license_url = row.get("lu", "")
        author = row.get("a", "").strip()
        is_public_domain = license_id.lower() in {"public domain", "cc0"}
        row["reviewStatus"] = "approved" if (
            author and author.lower() != "unknown author" and license_id
            and not license_id.lower().startswith("see ")
            and ((license_url and safe_https(license_url)) or is_public_domain)
            and safe_https(row.get("p"), PLACE_CREDIT_HOSTS)
        ) else "legacy"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=0)


def validate():
    errors = []
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    place_dir = os.path.join(root, "photos", "places")
    places = place_pics.load(root)["pics"]   # one record file per place (#2020), or the old combined list
    for title, row in places.items():
        relative = row.get("f", "")
        if not isinstance(relative, str) or not relative or os.path.isabs(relative) or any(part in (".", "..") for part in relative.split("/")):
            errors.append(f"{title}: invalid local mirror path")
            continue
        image_path = os.path.join(place_dir, relative)
        if not os.path.isfile(image_path):
            errors.append(f"{title}: missing local image")
            continue
        info = image_info(image_path)
        if not info or info[1][0] <= 0 or info[1][1] <= 0 or row.get("mt") != info[0] or (row.get("width"), row.get("height")) != info[1]:
            errors.append(f"{title}: media type or dimensions do not match image data")
        with open(image_path, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        if row.get("sha256") != digest:
            errors.append(f"{title}: local image hash does not match manifest")
        if not row.get("a") or not row.get("l"):
            errors.append(f"{title}: missing author or license identifier")
        if row.get("lu") and not safe_https(row["lu"]):
            errors.append(f"{title}: license URL must be HTTPS")
        if not safe_https(row.get("p"), PLACE_CREDIT_HOSTS):
            errors.append(f"{title}: invalid source page (Commons, Openverse or iNaturalist)")
        if row.get("reviewStatus") == "approved":
            if not row.get("a") or row["a"].lower() == "unknown author" or not row.get("l") or row["l"].lower().startswith("see "):
                errors.append(f"{title}: approved photo is missing explicit author or license metadata")
            if not (row.get("lu") and safe_https(row["lu"])) and row.get("l", "").lower() not in {"public domain", "cc0"}:
                errors.append(f"{title}: approved photo is missing a secure license URL")
    by_id_path = os.path.join(root, "photos", "species_pictures.json")   # since #934 the species pictures are keyed by species id: one row holds the picture and its credit; no list means no pictures
    species_metadata = {}
    if os.path.exists(by_id_path):
        with open(by_id_path, encoding="utf-8") as f:
            species_metadata = json.load(f)
    species = species_metadata
    for title, credit in species_metadata.items():
        if not isinstance(credit, dict):
            errors.append(f"{title}: species photo metadata must be an object")
            continue
        if not isinstance(credit.get("a"), str) or not credit["a"].strip() or credit["a"].strip().lower() == "unknown author":
            errors.append(f"{title}: species photo metadata is missing an explicit author")
        license_id = credit.get("l", "").strip() if isinstance(credit.get("l"), str) else ""
        if not license_id or license_id.lower().startswith("see "):
            errors.append(f"{title}: species photo metadata is missing an explicit license")
        license_url = credit.get("lu", "")
        license_url = https_license(license_url)   # the hosting job records what Commons gives; an http link on an allowed host is upgraded here and in the build
        if license_url and not safe_https(license_url, ALLOWED_LICENSE_HOSTS):
            errors.append(f"{title}: species photo license URL must use HTTPS on an allowed license host")
        # Copyrighted free use and No restrictions have no licence page on Commons; the credit links the file page instead (#290)
        if license_id and not license_url and license_id.lower() not in {"public domain", "cc0", "attribution", "copyrighted free use", "no restrictions"}:
            errors.append(f"{title}: species photo metadata is missing a license URL")
        if not safe_https(credit.get("p"), CREDIT_PAGE_HOSTS):
            errors.append(f"{title}: species photo metadata has an invalid credit page (Commons, GBIF, Openverse or iNaturalist)")
    if errors:
        raise ValueError("\n".join(errors))
    print(f"validated {len(places)} local place candidates, {len(species)} species candidates, and {len(species_metadata)} species credits")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "migrate":
        migrate_places(sys.argv[2], sys.argv[3])
    else:
        validate()
