#!/usr/bin/env python3
"""place_photos.py: the one writer for place pictures (docs/DATA-PLAN.md, steps 3 and 4; #887).

A place picture is several things that must agree: the file `photos/places/<id>.jpg`, its row in `photos/places/places.json`, its larger copy
`photos/places-lg/<id>.webp` with its row in `photos/places_large.json`, and the place's absence from `photos/places/missing.json` and from the retry ledger
`photos/places_tried.json`. Everything here is keyed by the PLACE ID, never by a Wikipedia title (two places can share a title).

Jobs call put / put_large / remove / miss and then commit(); none of them writes those files itself. commit() writes every file through a temporary name
and os.replace, files first and lists last, deletions after that, so a job that is killed leaves at worst a file no list mentions (check() finds it, repair() removes
it), never a list row without its file, and never a larger copy of a picture that is gone.

The place pictures are keyed by place id (migration #906, 15 Nov); each row carries the Wikipedia title it was keyed by as `wiki`."""
import datetime, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_registry as pr
import place_pics as pp
import contracts

import author_clean as ac

def author_missing(entry):
    """A picture with no usable author, whatever its licence (CC BY and CC BY-SA need one; owner, 25 Nov: a public domain label with no author is not trusted either, so every picture needs a named
    author; an email address counts as none, lib/author_clean.py). A local test with no network: the lookup that can fill a name in lives in the job, this only refuses (#887)."""
    return ac.clean_author(entry.get('a')) == ''

class CreditRepair:
    """The two writes lib/author_repair.py needs, shared by the writers that keep `pics` and the retry ledger `tried` (place, species, journey). Neither touches a file."""
    def set_credit(self, rid, credit):
        """Replace the credit (a, l, lu) of a stored picture; the picture and its other fields stay. Refused with no named author or no licence."""
        if rid not in self.pics: raise ValueError('no stored picture for %r' % rid)
        e = dict(self.pics[rid]); e['a'] = ac.clean_author(credit.get('a')); e['l'] = credit.get('l') or ''; e['lu'] = credit.get('lu') or ''
        if not e['a'] or not e['l']: raise ValueError('credit for %r has no named author or no licence: refused' % rid)
        self.pics[rid] = e
        t = self.tried.get(rid)
        if t is not None:
            t.pop('author-repair', None)
            if not t: del self.tried[rid]

    def note_repair_tried(self, rid, now=None):
        """Record in the ledger that the author lookup found nothing usable for this stored picture (retry after contracts.SOURCE_RETRY_DAYS)."""
        if rid not in self.pics: raise ValueError('no stored picture for %r' % rid)
        self.tried.setdefault(rid, {})['author-repair'] = (now or pr._utcnow()).isoformat()[:10]

    COPY = 'copy'   # the ledger source of a larger copy that could not be made (#1183): the same {id: {source: date}} entry and the same 30-day hold as a picture source

    def note_copy_tried(self, rid, now=None):
        """Record in the ledger that no larger copy could be made for this stored picture (held for contracts.SOURCE_RETRY_DAYS, so a copy that always fails is not offered first in every run)."""
        if rid not in self.pics: raise ValueError('no stored picture for %r' % rid)
        self.tried.setdefault(rid, {})[self.COPY] = (now or pr._utcnow()).isoformat()[:10]

    def copy_held(self, rid, today=None):
        """True while a failed larger copy of this picture must not be tried again."""
        today = today or datetime.date.today()
        return self.tried.get(rid, {}).get(self.COPY, '') > (today - datetime.timedelta(days=contracts.SOURCE_RETRY_DAYS)).isoformat()

    def orphans(self, known):
        """[(list name, id)] for ids in this writer's lists that name nothing in `known` (a set of ids). Read only: nothing is deleted. A writer names its lists in lists()."""
        return [(name, i) for name, d in self.lists() for i in sorted(set(d) - set(known))]

    def ledger_errors(self, label='tried'):
        """Shape of the ledger {id: {source: 'YYYY-MM-DD'}}, the same for every kind: no empty entry, every source has a date."""
        errs = []
        for i, t in sorted(self.tried.items()):
            if not isinstance(t, dict) or not t: errs.append('%s: %r is not a non-empty {source: date} entry' % (label, i)); continue
            for src, d in sorted(t.items()):
                try: datetime.date.fromisoformat(str(d)[:10])
                except ValueError: errs.append('%s: %s/%s has no date (%r)' % (label, i, src, d))
        return errs


PLACES = ('photos', 'places', 'places.json'); MISSING = ('photos', 'places', 'missing.json')
LARGE = ('photos', 'places_large.json'); TRIED = ('photos', 'places_tried.json')
SMALL_DIR = ('photos', 'places'); LARGE_DIR = ('photos', 'places-lg')


def _read(path):
    if not os.path.exists(path): return {}
    with open(path) as f: return json.load(f)

def _write_bytes(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True); tmp = path + '.tmp'
    with open(tmp, 'wb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)

def shrink(raw, size=192, quality=70):
    """WebP bytes of the image `raw` at most `size` px on its longer side (the 192 px picture of #1188, made from a larger copy by the migrations), or None when it is not an image."""
    try:
        import io; from PIL import Image
        im = Image.open(io.BytesIO(raw)).convert('RGB'); im.thumbnail((size, size)); buf = io.BytesIO(); im.save(buf, 'WEBP', quality=quality, method=6); return buf.getvalue()
    except Exception: return None

def _write_json(path, obj, indent=0):
    os.makedirs(os.path.dirname(path), exist_ok=True); tmp = path + '.tmp'
    with open(tmp, 'w') as f: json.dump(obj, f, ensure_ascii=False, indent=indent, sort_keys=True); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)


class PlacePhotos(CreditRepair):
    def __init__(self, root='.'):
        self.root = root; p = lambda parts: os.path.join(root, *parts)
        self.miss_ = _read(p(MISSING)); self.tried = _read(p(TRIED))
        if pp.has_records(root): self._saved = pp.read_records(root); self.pics, self.large = pp.split_records(self._saved)   # #2020: one file per place
        else: self._saved = {}; self.pics = _read(p(PLACES)); self.large = _read(p(LARGE))   # the old combined lists: the next commit writes every place's own file, then removes them
        self._write = {}; self._delete = []   # path -> bytes to write; paths to delete after the lists are written

    def _path(self, parts, name): return os.path.join(self.root, *parts, name)
    def _records(self):
        """{place id: record} from the two in-memory lists: the picture row and the larger copy's file name where the place has them."""
        out = {}
        for pid in set(self.pics) | set(self.large):
            r = {}
            if pid in self.pics: r['pic'] = self.pics[pid]
            if pid in self.large: r['large'] = self.large[pid]
            out[pid] = r
        return out

    # --- reading
    def has(self, pid): return pid in self.pics
    def is_missing(self, pid): return pid in self.miss_
    def has_large(self, pid): return pid in self.large

    # --- writing (nothing touches the disk until commit)
    def put(self, pid, entry, jpg):
        """Store a picture for this place. The file name is always <id>.jpg. The place leaves missing.json and the ledger; a larger copy of a
        different picture is dropped (placepictures makes a new one)."""
        entry = dict(entry); entry['a'] = ac.clean_author(entry.get('a')) or 'Unknown author'   # one stored form for the author (lib/author_clean.py)
        if author_missing(entry): raise ValueError('picture for %r is %s with no named author: refused' % (pid, entry.get('l')))
        entry = dict(entry); entry['f'] = pid + '.jpg'
        if pid in self.pics and self.pics[pid].get('sha256') != entry.get('sha256'): self._drop_large(pid)
        self.pics[pid] = entry; self._write[self._path(SMALL_DIR, entry['f'])] = jpg
        self.miss_.pop(pid, None); self.tried.pop(pid, None)

    def put_large(self, pid, webp):
        """The larger copy of a stored picture. Refused when the place has no stored picture."""
        if pid not in self.pics: raise ValueError('no stored place picture for %r: a larger copy needs one' % pid)
        name = pid + '.webp'; self.large[pid] = name; self._write[self._path(LARGE_DIR, name)] = webp

    def remove(self, pid, status, source='', now=None):
        """Remove a place's picture with everything that depends on it, and record why (status is one of photo_registry.PERMANENT or a transient word)."""
        if pid in self.pics: self._delete.append(self._path(SMALL_DIR, self.pics.pop(pid).get('f') or pid + '.jpg'))
        self._write.pop(self._path(SMALL_DIR, pid + '.jpg'), None); self._drop_large(pid)
        self.miss(pid, status, source, now=now)

    def miss(self, pid, status, source='', attempts=None, now=None, inputs=None):
        """Record that no usable picture was found for this place. One retry policy (photo_registry.negative_entry) for every source; the ledger notes who tried."""
        if pid in self.pics: raise ValueError('%r has a stored picture: use remove() to drop it first' % pid)
        prev = self.miss_.get(pid, {}); n = attempts if attempts is not None else int(prev.get('attempts', 0)) + 1
        e = pr.negative_entry(status, n, now, inputs); self.miss_[pid] = e
        if source: self.tried.setdefault(pid, {})[source] = e['checkedAt'][:10]

    def note_tried(self, pid, source, now=None):
        """Record in the ledger only that `source` looked for this place's picture and found none: missing.json is not touched (a later source may still try the place).
        The retry hold of a source is read from this date (jobs/placepictures.py)."""
        if pid in self.pics: raise ValueError('%r has a stored picture: nothing to note' % pid)
        self.tried.setdefault(pid, {})[source] = (now or pr._utcnow()).isoformat()[:10]

    def _drop_large(self, pid):
        name = self.large.pop(pid, None)
        if name: self._delete.append(self._path(LARGE_DIR, name))
        self._write.pop(self._path(LARGE_DIR, pid + '.webp'), None)

    def commit(self):
        """Files first, then the lists, then deletions. Idempotent."""
        for path, data in self._write.items(): _write_bytes(path, data)
        cur = self._records(); os.makedirs(os.path.join(self.root, *pp.RECORDS), exist_ok=True)
        for pid, rec in cur.items():   # only the places whose record changed are written (#2020)
            if self._saved.get(pid) != rec: _write_json(pp.record_path(self.root, pid), rec, indent=1)
        for parts, obj in ((MISSING, self.miss_), (TRIED, self.tried)):
            _write_json(os.path.join(self.root, *parts), obj, indent=0 if parts != TRIED else None)
        for pid in set(self._saved) - set(cur):
            try: os.remove(pp.record_path(self.root, pid))
            except OSError: pass
        self._saved = cur
        for parts in (PLACES, LARGE):   # the old combined lists go once every record is written
            try: os.remove(os.path.join(self.root, *parts))
            except OSError: pass
        for path in self._delete:
            if not any(path == w for w in self._write):
                try: os.remove(path)
                except OSError: pass
        self._write = {}; self._delete = []

    # --- consistency
    def lists(self): return [('place-records (picture)', self.pics), ('missing.json', self.miss_), ('place-records (large)', self.large), ('places_tried.json', self.tried)]

    def check(self):
        """Problems between the files and the lists. Empty means consistent."""
        errs = self.ledger_errors('places_tried.json'); sd = os.path.join(self.root, *SMALL_DIR); ld = os.path.join(self.root, *LARGE_DIR)
        files = {f for f in os.listdir(sd) if f.endswith('.jpg')} if os.path.isdir(sd) else set()
        lfiles = set(os.listdir(ld)) if os.path.isdir(ld) else set()
        for pid, e in sorted(self.pics.items()):
            if e.get('f') != pid + '.jpg': errs.append('%s: file name %r is not %s.jpg' % (pid, e.get('f'), pid))
            elif e['f'] not in files: errs.append('%s: its place record names the picture %s but the file is missing' % (pid, e['f']))
            if pid in self.miss_: errs.append('%s: has a picture and is also in missing.json' % pid)
            if author_missing(e): errs.append('%s: %s picture with no named author' % (pid, e.get('l')))
        for f in sorted(files - {e.get('f') for e in self.pics.values()}): errs.append('photos/places/%s is not named by any place record' % f)
        for pid, name in sorted(self.large.items()):
            if pid not in self.pics: errs.append('%s: larger copy but no stored picture' % pid)
            elif name != pid + '.webp': errs.append('%s: larger copy name %r is not %s.webp' % (pid, name, pid))
            elif name not in lfiles: errs.append('%s: its place record names the larger copy %s but the file is missing' % (pid, name))
        for f in sorted(lfiles - set(self.large.values())): errs.append('photos/places-lg/%s is not named by any place record' % f)
        return errs

    def dirty_authors(self):
        """Place ids whose stored author clean_author would change (an email, a talk stamp, a web address, an uploader sentence). Reported by the validator; jobs/cleanauthors.py fixes them."""
        return sorted(pid for pid, e in self.pics.items() if ac.is_dirty(e.get('a')))

    def repair(self):
        """Remove files no list mentions and list rows whose file is gone (what a killed job can leave). Returns what it removed."""
        removed = []; sd = os.path.join(self.root, *SMALL_DIR); ld = os.path.join(self.root, *LARGE_DIR)
        for f in sorted(os.listdir(sd)) if os.path.isdir(sd) else []:
            if f.endswith('.jpg') and f not in {e.get('f') for e in self.pics.values()}: os.remove(os.path.join(sd, f)); removed.append('photos/places/' + f)
        for f in sorted(os.listdir(ld)) if os.path.isdir(ld) else []:
            if f not in set(self.large.values()): os.remove(os.path.join(ld, f)); removed.append('photos/places-lg/' + f)
        for pid in [p for p, n in self.large.items() if p not in self.pics or not os.path.exists(os.path.join(ld, n))]: del self.large[pid]; removed.append('large:' + pid)
        for pid in [p for p, e in self.pics.items() if not os.path.exists(os.path.join(sd, e.get('f', '')))]: del self.pics[pid]; removed.append('picture:' + pid)
        if removed: self.commit()
        return removed
