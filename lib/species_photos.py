#!/usr/bin/env python3
"""species_photos.py: the one writer for species pictures (docs/DATA-PLAN.md, "Species pictures"; #934).

A species picture is several things that must agree: the stored picture, its row in `photos/species_pictures.json` (credit and source), and the 400 px copy `photos/species-lg/<f>` with their rows in `photos/species_medium.json` and `photos/species_large.json`, and the
species' absence from `photos/species_missing.json` and from the retry ledger `photos/species_tried.json`. Everything is keyed by the species `sid` (the Latin-name slug), never by a
Wikipedia title (151 titles are shared by 618 species rows; owner, 15 Nov: "Per sid"); each row carries the title it came from as `wiki`. SINCE #1188 the stored picture is the 192 px file `photos/species-md/<f>` (its row in `photos/species_medium.json` is written with it) and no 96 px file is written; a picture an older run left has its 96 px file `photos/species/<f>` and keeps validating and building until
migrate_192() (jobs/drop96px.py) moves it. The file name `<f>` is the first 12 hex digits of the sha256 of the stored picture (a legacy name is the hash of the old 96 px file and stays: the hash is only a unique name), so two species that show the same picture
(a title shared by several species rows, such as Rain) share one file in each folder instead of each carrying a copy (the larger-copy budget has no room for 460 more); a file is deleted only when no
species row still points at it.

Jobs call put / put_medium / put_large / remove / miss / note_tried and then commit(); none of them writes those files itself. commit() writes every file through a temporary name and
os.replace, files first and lists last, deletions after that, so a killed job leaves at worst a file no list mentions (check() finds it, repair() removes it), never a list row without its file
and never a larger copy of a picture that is gone. The same methods as lib/place_photos.py, with one more copy size."""
import hashlib, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_registry as pr
import species_pics as sp
import author_clean as ac
from place_photos import CreditRepair, author_missing, shrink, _read, _write_bytes, _write_json   # one author rule and one atomic write for both writers

PICS = ('photos', 'species_pictures.json'); MISSING = ('photos', 'species_missing.json'); TRIED = ('photos', 'species_tried.json')
COPIES = {'small': (('photos', 'species'), ('photos', 'species_pictures.json')),
          'medium': (('photos', 'species-md'), ('photos', 'species_medium.json')),
          'large': (('photos', 'species-lg'), ('photos', 'species_large.json'))}
SMALL_DIR = COPIES['small'][0]; MEDIUM = COPIES['medium'][1]; LARGE = COPIES['large'][1]; MEDIUM_DIR = COPIES['medium'][0]; LARGE_DIR = COPIES['large'][0]


class SpeciesPhotos(CreditRepair):
    def __init__(self, root='.'):
        self.root = root; p = lambda parts: os.path.join(root, *parts)
        self.miss_ = _read(p(MISSING)); self.tried = _read(p(TRIED))
        if sp.has_records(root): self._saved = sp.read_records(root); self.pics, self.medium, self.large = sp.split_records(self._saved)   # #2017: one file per species
        else: self._saved = {}; self.pics = _read(p(PICS)); self.medium = _read(p(MEDIUM)); self.large = _read(p(LARGE))   # the old combined lists: every species is written to its own file by the next commit, then the lists are removed
        self._write = {}; self._delete = []   # path -> bytes to write; paths to delete after the lists are written

    def _path(self, parts, name): return os.path.join(self.root, *parts, name)
    def _record_path(self, sid): return os.path.join(self.root, *sp.RECORDS, sid[:2], sid + '.json')
    def _records(self):
        """{sid: record} from the three in-memory lists: the picture row, and the medium and large file names where the species has them."""
        out = {}
        for sid in set(self.pics) | set(self.medium) | set(self.large):
            r = {}
            if sid in self.pics: r['pic'] = self.pics[sid]
            if sid in self.medium: r['medium'] = self.medium[sid]
            if sid in self.large: r['large'] = self.large[sid]
            out[sid] = r
        return out

    # --- reading
    def has(self, sid): return sid in self.pics
    def is_missing(self, sid): return sid in self.miss_
    def has_medium(self, sid): return sid in self.medium
    def has_large(self, sid): return sid in self.large

    # --- writing (nothing touches the disk until commit)
    def put(self, sid, entry, webp):
        """Store the 192 px picture of this species (photos/species-md/<f>, medium list row included; no 96 px file). `f` is the hash of these bytes. The species leaves missing.json and the ledger; the 400 px copy of a
        different picture is dropped (the job makes a new one)."""
        entry = dict(entry); entry['a'] = ac.clean_author(entry.get('a')) or 'Unknown author'   # one stored form for the author (lib/author_clean.py)
        if author_missing(entry): raise ValueError('picture for %r is %s with no named author: refused' % (sid, entry.get('l')))
        entry['f'] = hashlib.sha256(webp).hexdigest()[:12] + '.webp'
        if sid in self.pics and self.pics[sid].get('f') != entry['f']: self._drop_copies(sid); self._delete.append(self._path(SMALL_DIR, self.pics[sid]['f']))
        self.pics[sid] = entry; self._write[self._path(MEDIUM_DIR, entry['f'])] = webp; self.medium[sid] = entry['f']
        self.miss_.pop(sid, None); self.tried.pop(sid, None)

    def put_medium(self, sid, webp): self._put_copy(sid, 'medium', webp)
    def put_large(self, sid, webp): self._put_copy(sid, 'large', webp)

    def _put_copy(self, sid, which, webp):
        if sid not in self.pics: raise ValueError('no stored species picture for %r: a %s copy needs one' % (sid, which))
        name = self.pics[sid]['f']; (self.medium if which == 'medium' else self.large)[sid] = name
        self._write[self._path(COPIES[which][0], name)] = webp

    def remove(self, sid, status, source='', now=None):
        """Remove a species' picture with everything that depends on it, and record why (status is one of photo_registry.PERMANENT or a transient word)."""
        if sid in self.pics: self._delete.append(self._path(SMALL_DIR, self.pics.pop(sid)['f']))
        self._drop_copies(sid)
        self.miss(sid, status, source, now=now)

    def forget(self, sid):
        """Drop everything held for this id (picture, larger copies, missing entry, ledger) and record nothing: the id is no longer a species (#976: it became a node, whose picture is filed by node id)."""
        if sid in self.pics: self._delete.append(self._path(SMALL_DIR, self.pics.pop(sid)['f']))
        self._drop_copies(sid); self.miss_.pop(sid, None); self.tried.pop(sid, None)

    def rekey(self, old, new):
        """The row `old` became the row `new` (#1142, a species row became its genus row): every list entry moves to the new id; the files are named by hash and stay."""
        for d in (self.pics, self.miss_, self.tried, self.medium, self.large):
            if old in d: d[new] = d.pop(old)

    def miss(self, sid, status, source='', attempts=None, now=None):
        """Record that no usable picture was found for this species. One retry policy (photo_registry.negative_entry) for every source; the ledger notes who tried."""
        if sid in self.pics: raise ValueError('%r has a stored picture: use remove() to drop it first' % sid)
        prev = self.miss_.get(sid, {}); n = attempts if attempts is not None else int(prev.get('attempts', 0)) + 1
        e = pr.negative_entry(status, n, now); self.miss_[sid] = e
        if source: self.tried.setdefault(sid, {})[source] = e['checkedAt'][:10]

    def note_tried(self, sid, source, now=None):
        """Record in the ledger only that `source` looked for this species and found none: missing.json is not touched (a later source may still try)."""
        if sid in self.pics: raise ValueError('%r has a stored picture: nothing to note' % sid)
        self.tried.setdefault(sid, {})[source] = (now or pr._utcnow()).isoformat()[:10]

    def _drop_copies(self, sid):
        for which in ('medium', 'large'):
            d = self.medium if which == 'medium' else self.large; name = d.pop(sid, None)
            if name: self._delete.append(self._path(COPIES[which][0], name))

    def commit(self):
        """Files first, then the lists, then deletions. Idempotent."""
        for path, data in self._write.items(): _write_bytes(path, data)
        cur = self._records(); os.makedirs(os.path.join(self.root, *sp.RECORDS), exist_ok=True)
        for sid, rec in cur.items():   # only the species whose record changed are written (#2017)
            if self._saved.get(sid) != rec: _write_json(self._record_path(sid), rec, indent=1)
        for parts, obj in ((MISSING, self.miss_), (TRIED, self.tried)):
            _write_json(os.path.join(self.root, *parts), obj, indent=0 if parts != TRIED else None)
        for sid in set(self._saved) - set(cur):
            try: os.remove(self._record_path(sid))
            except OSError: pass
        self._saved = cur
        for parts in (PICS, MEDIUM, LARGE):   # the old combined lists go once every record is written
            try: os.remove(os.path.join(self.root, *parts))
            except OSError: pass
        keep = {self._path(SMALL_DIR, e['f']) for e in self.pics.values()} | {self._path(MEDIUM_DIR, n) for n in self.medium.values()} | {self._path(LARGE_DIR, n) for n in self.large.values()}
        for path in self._delete:
            if path not in keep and path not in self._write:   # a file another species still shows stays
                try: os.remove(path)
                except OSError: pass
        self._write = {}; self._delete = []

    # --- consistency
    def _files(self, parts):
        d = os.path.join(self.root, *parts); return set(os.listdir(d)) if os.path.isdir(d) else set()

    def lists(self): return [('species-records (picture)', self.pics), ('species_missing.json', self.miss_), ('species-records (medium)', self.medium), ('species-records (large)', self.large), ('species_tried.json', self.tried)]

    def check(self):
        """Problems between the files and the lists. Empty means consistent."""
        errs = self.ledger_errors('species_tried.json'); sf = {f for f in self._files(SMALL_DIR) if f.endswith('.webp')}; mf = self._files(MEDIUM_DIR)
        for sid, e in sorted(self.pics.items()):
            if not e.get('f'): errs.append('%s: no file name' % sid)
            elif e['f'] not in sf and e['f'] not in mf: errs.append('%s: its species record names the picture %s but the file is missing' % (sid, e['f']))
            elif e['f'] not in sf and self.medium.get(sid) != e['f']: errs.append('%s: %s is only in species-md but its species record has no medium copy' % (sid, e['f']))   # no 96 px file: the 192 px copy is the picture
            if sid in self.miss_: errs.append('%s: has a picture and is also in species_missing.json' % sid)
            if author_missing(e): errs.append('%s: %s picture with no named author' % (sid, e.get('l')))
        for f in sorted(sf - {e.get('f') for e in self.pics.values()}): errs.append('photos/species/%s is not named by any species record' % f)
        for which, d in (('medium', self.medium), ('large', self.large)):
            files = self._files(COPIES[which][0]); label = 'a species record'
            for sid, name in sorted(d.items()):
                if sid not in self.pics: errs.append('%s: %s copy but no stored picture' % (sid, which))
                elif name != self.pics[sid].get('f'): errs.append('%s: %s copy %r is not the file of its picture %r' % (sid, which, name, self.pics[sid].get('f')))
                elif name not in files: errs.append('%s: its species record names the %s copy %s but the file is missing' % (sid, which, name))
            for f in sorted(files - set(d.values())): errs.append('photos/%s/%s is not named by any species record' % (os.path.join(*COPIES[which][0])[len('photos/'):], f))
        return errs

    def migrate_192(self, dry=False):
        """The migration of #1188 (run by jobs/drop96px.py, never by a picture job): make the 192 px copy the stored picture and delete the 96 px files. Files and lists change per picture file `f` (species that show the same picture share it):
        a species whose 192 px copy is missing gets one shrunk from its 400 px copy (offline, no download); the 96 px file `photos/species/<f>` is deleted only when EVERY species with that `f` has its 192 px copy, otherwise it stays
        (the repository keeps validating). The credit rows, the `f` names and species_medium.json (apart from the rows added for copies made from the 400 px file) do not change: `f` is only a unique name, so a legacy name stays.
        Returns {'delete': [96 px files removed], 'made': [sids that got a 192 px copy from the 400 px one], 'kept': {file: why the 96 px file stays}}; with `dry` nothing is written."""
        by_f = {}
        for sid, e in sorted(self.pics.items()): by_f.setdefault(e.get('f'), []).append(sid)
        out = {'delete': [], 'made': [], 'kept': {}}; staged = {}
        for f, sids in sorted(by_f.items(), key=lambda kv: str(kv[0])):
            old = self._path(SMALL_DIR, f or '-')
            if not f or not os.path.isfile(old): continue   # no 96 px file: already the new shape
            why = ''
            for sid in sids:
                md = self._path(MEDIUM_DIR, f); lg = self._path(LARGE_DIR, f)
                if self.medium.get(sid) == f and (os.path.isfile(md) or md in staged): continue
                if os.path.isfile(md) or md in staged: out['made'].append(sid); staged[md] = staged.get(md); continue   # the file exists (another species' row): only the list row is added
                big = None
                if self.large.get(sid) == f and os.path.isfile(lg):
                    with open(lg, 'rb') as h: big = shrink(h.read(), 192, 70)
                if big is None: why = 'no 192 px copy and no 400 px copy to make it from (%s)' % sid; break
                out['made'].append(sid); staged[md] = big
            if why: out['kept'][f] = why
            else: out['delete'].append(os.path.join(*SMALL_DIR, f))
        if dry: return out
        for md, data in staged.items():
            if data is not None: self._write[md] = data
        for sid in out['made']: self.medium[sid] = self.pics[sid]['f']
        self.commit()   # 192 px files and the medium rows first
        for rel in out['delete']:
            try: os.remove(os.path.join(self.root, rel))
            except OSError: pass
        return out

    def dirty_authors(self):
        """Species ids whose stored author clean_author would change (an email, a talk stamp, a web address, an uploader sentence)."""
        return sorted(sid for sid, e in self.pics.items() if ac.is_dirty(e.get('a')))

    def repair(self):
        """Remove files no list mentions and list rows whose file is gone (what a killed job can leave). Returns what it removed."""
        removed = []
        for which, parts, d in (('small', SMALL_DIR, {e.get('f') for e in self.pics.values()}), ('medium', MEDIUM_DIR, set(self.medium.values())), ('large', LARGE_DIR, set(self.large.values()))):
            base = os.path.join(self.root, *parts)
            for f in sorted(os.listdir(base)) if os.path.isdir(base) else []:
                if f.endswith('.webp') and f not in d: os.remove(os.path.join(base, f)); removed.append(os.path.join(*parts, f))
        for which, parts, d in (('medium', MEDIUM_DIR, self.medium), ('large', LARGE_DIR, self.large)):
            for sid in [s for s, n in d.items() if s not in self.pics or not os.path.exists(os.path.join(self.root, *parts, n))]: del d[sid]; removed.append('%s:%s' % (which, sid))
        for sid in [s for s, e in self.pics.items() if not any(os.path.exists(os.path.join(self.root, *d, e.get('f') or '-')) for d in (SMALL_DIR, MEDIUM_DIR))]: del self.pics[sid]; removed.append('species_pictures.json:' + sid)
        if removed: self.commit()
        return removed
