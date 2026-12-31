"""The zip with the game files of a mod in mods/: what an install takes from it, for the mod's author and its reviewer.

    python tools/mod_zip.py <id>        # downloads the zip that mods/<id>/info.ini names and checks it against that
    python tools/mod_zip.py a.zip       # checks a zip on this PC, and prints its sha256= and size= lines

Nothing of the zip is written to disk or run: the files are only read through once. The rules are those of the game
(runtime/mod_zip.c in xcx-recomp, mod_zip_unpack_game_files) and of XCX Setup (installer/mod_layout.py, game_files_plan), but for
one: with romfs folders in several places those take the files of all of them, and this refuses the zip.
"""
import argparse
import hashlib
import http.client
import re
import struct
import sys
import tempfile
import urllib.request
import zipfile
import zlib
from pathlib import Path

import build_index as b
import mod_page as page

BESIDE = ('minimap/', 'mapscreen/', 'collectopedia/', 'variants/', 'art/')   # taken beside romfs/; never changes for "install": 3
TITLE_ID = '0100453019aa8000'
UNPACKED_LIMIT = 16 << 30
ENTRIES_LIMIT = 65534
DEVICE = re.compile('(?:con|prn|aux|nul|(?:com|lpt)[0-9\u00b9\u00b2\u00b3]) *(?:[.]|\\Z)', re.I)   # names Windows keeps for itself
SHOWN = 40
AGENT = 'xcx-recomp-mods check'


def safe(name):
    """Whether every system can hold the path (installer/archive.py, safe_name)."""
    if not name or name.startswith('/') or re.search(r'[\x00-\x1f:<>"|?*]', name):
        return False
    return all(p and p[-1] not in '. ' and not DEVICE.match(p) for p in name.split('/'))


def plan(names):
    """({name in the zip: path in the mod's folder}, [names left out]) of the files of a zip. Raises ValueError."""
    roots = {}
    for n in names:
        low = n.lower().split('/')
        if low[-1] == 'romfs':   # XCX Setup would take it for the folder
            raise ValueError(f'the zip has a file named romfs: {n!a}')
        if 'romfs' in low[:-1]:
            at = len(low) - 2 - low[:-1][::-1].index('romfs')
            for p in low[:at]:
                if re.fullmatch('[0-9a-f]{16}', p) and p != TITLE_ID:
                    raise ValueError(f'the zip is a mod for another game ({p})')
            roots.setdefault('/'.join(low[:at]), n)
    if not roots:
        raise ValueError('the zip has no romfs folder with a file in it, so it holds no game files')
    if len(roots) > 1:
        if any('__macosx' in r.split('/') for r in roots):
            raise ValueError('the zip has the __MACOSX folder that a Mac adds; make it without')
        raise ValueError('the zip has romfs folders in several places: ' + ', '.join(ascii(n) for n in list(roots.values())[:4]))
    root = next(iter(roots))
    depth = len(root.split('/')) if root else 0
    taken, left = {}, []
    for n in names:
        parts = n.split('/')
        rest = parts[depth:]
        if '/'.join(parts[:depth]).lower() != root or len(rest) < 2:
            left.append(n)
        elif rest[0].lower() == 'romfs':
            rest = rest[1:]
            if rest[0].lower() == 'mod' and len(rest) > 1:   # the layout of the XCXDE mod loader
                rest = rest[1:]
            taken[n] = 'romfs/' + '/'.join(rest)
        elif rest[0].lower() + '/' in BESIDE:
            taken[n] = '/'.join([rest[0].lower(), *rest[1:]])
        else:
            left.append(n)
    seen = {}
    for n, to in taken.items():
        if seen.setdefault(to.casefold(), n) != n:
            raise ValueError(f'the zip has the same file twice: {seen[to.casefold()]!a} and {n!a}')
    return taken, left


def plain_zip(f, size):
    """The names in the zip f of size bytes, which every reader sees the same way: its directory ends at the end record, which ends the
    zip, and holds as many entries as that says; no Zip64; names beyond ASCII marked as UTF-8; no path that is a file and a folder,
    none that only some readers take for another in other case, and no name of more than 255 bytes.
    Raises ValueError. The same as xcx-recomp's installer/mods.py; the game refuses all of these but the last three."""
    f.seek(max(0, size - 22 - 65535 - 20))
    tail = f.read()
    end = len(tail) - 22 if tail[-22:-18] == b'PK\5\6' else tail.rfind(b'PK\5\6')
    if end < 0 or len(tail) - end < 22:
        raise ValueError('the download is not a zip')
    count, length, at, comment = struct.unpack('<HIIH', tail[end + 10:end + 22])
    if count == 0xffff or at == 0xffffffff or end >= 20 and tail[end - 20:end - 16] == b'PK\6\7':
        raise ValueError('the zip is a Zip64 archive, which the game can\'t unpack')
    if at + length != size - len(tail) + end or end + 22 + comment != len(tail):
        raise ValueError('the zip is damaged, or has data that belongs to no file')
    f.seek(at)
    head, p, names, files, folders, spelled = f.read(length), 0, [], set(), set(), {}
    f.seek(0)
    if f.read(4) != b'PK\3\4':
        raise ValueError('the zip is damaged, or has data that belongs to no file')
    while p < length:
        if head[p:p + 4] != b'PK\1\2' or p + 46 > length:
            raise ValueError('the zip is damaged')
        flags, method, packed, whole, n, more, note, start = struct.unpack('<8xHH8xIIHHH8xI', head[p:p + 46])
        raw = head[p + 46:p + 46 + n]
        p += 46 + n + more + note
        if 0xffffffff in (packed, whole, start):
            raise ValueError('the zip is a Zip64 archive, which the game can\'t unpack')
        if not method and packed != whole:
            raise ValueError('the zip is damaged: a file that isn\'t compressed has two sizes')
        if n > 1023:   # before its folders are listed below
            raise ValueError(f'the zip has a path that is too long: {raw[:60]!r}...')
        if not raw.isascii() and not flags & 0x800:
            raise ValueError(f'the zip has a name that isn\'t marked as UTF-8: {raw[:60]!r}; 7-Zip marks it with the parameter cu=on')
        try:
            name = raw.decode('utf-8').replace('\\', '/')
        except UnicodeDecodeError:
            raise ValueError(f'the zip has a name that isn\'t UTF-8: {raw[:60]!r}') from None
        parts = name.rstrip('/').casefold().split('/')
        for part in name.rstrip('/').split('/'):   # the game knows the case of ASCII letters only
            low = ''.join(c.lower() if c.isascii() else c for c in part)
            if spelled.setdefault(part.casefold(), low) != low:
                raise ValueError(f'the zip has two spellings of one name: {part[:60]!a}')
        if len(parts) > 128 or any(len(part.encode()) > 255 for part in name.split('/')):   # what a folder can hold on Linux
            raise ValueError(f'the zip has a path that is too long: {name[:60]!a}...')
        folders.update('/'.join(parts[:i]) for i in range(1, len(parts) + name.endswith('/')))
        if not name.endswith('/'):
            files.add('/'.join(parts))
        names.append(name)
    if p != length or len(names) != count:
        raise ValueError('the zip is damaged')
    if files & folders:
        raise ValueError(f'the zip has a file and a folder of one name: {min(files & folders)!a}')
    if len(set(names)) != len(names):
        raise ValueError('the zip has the same file twice')
    return names


def true_sizes(f, infos):
    """Raises ValueError when one of these files of the zip f unpacks to another size than the zip says: Python's reader stops there or
    says nothing, and the game refuses the zip."""
    for i in infos:
        if i.compress_type != zipfile.ZIP_DEFLATED:
            continue
        f.seek(i.header_offset + 26)
        name, more = struct.unpack('<HH', f.read(4))
        f.seek(name + more, 1)
        d, left, got = zlib.decompressobj(-15), i.compress_size, 0
        while left and not d.eof and got <= i.file_size:
            block = f.read(min(left, 1 << 20))
            left = left - len(block) if block else 0
            while block and not d.eof and got <= i.file_size:
                got += len(d.decompress(block, 1 << 20))
                block = d.unconsumed_tail
        if got <= i.file_size:
            got += len(d.flush())
        if got != i.file_size or not d.eof:
            raise ValueError(f'the zip is damaged: {i.filename!a} has another size than it says')


def read(path):
    """(plan, {name: size}) of the zip at path, every file of it read through. Raises ValueError."""
    size = path.stat().st_size
    if not 0 < size <= b.ZIP_LIMIT:
        raise ValueError('the zip is empty or larger than 1 GB')
    with open(path, 'rb') as f:
        names = plain_zip(f, size)
        try:
            with zipfile.ZipFile(f) as z:
                infos = z.infolist()
                if any(names != [n.replace('\\', '/') for n in read] for read in ([i.orig_filename for i in infos], [i.filename for i in infos])):
                    raise ValueError('the zip is damaged')
                if len(infos) > ENTRIES_LIMIT:
                    raise ValueError('the zip has too many files')
                sizes, total = {}, 0
                for i in infos:
                    name = i.orig_filename.replace('\\', '/')
                    folder = name.endswith('/')
                    if '\0' in name or not safe(name.rstrip('/')) or (i.external_attr >> 16) & 0o170000 == 0o120000:
                        raise ValueError(f'the zip has an entry no manager unpacks: {name!a}')
                    if folder:
                        continue
                    if i.flag_bits & 1:
                        raise ValueError(f'the zip is encrypted: {name!a}')
                    if i.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                        raise ValueError(f'the game can\'t unpack how {name!a} is compressed; make the zip with "deflate"')
                    if name in sizes:
                        raise ValueError(f'the zip has the same file twice: {name!a}')
                    sizes[name] = i.file_size
                    total += i.file_size
                if total > UNPACKED_LIMIT:
                    raise ValueError('the zip unpacks to more than 16 GB')
                got = plan(sizes)
                true_sizes(f, [i for i in infos if i.orig_filename.replace('\\', '/') in got[0]])
                bad = z.testzip()
                if bad:
                    raise ValueError(f'the zip is damaged at {bad!a}')
        except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError, UnicodeError, OSError, struct.error) as e:
            raise ValueError(f'the zip can\'t be read: {e}') from None
    return got, sizes


def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def download(url, size, path):
    """url to path, at most size bytes and only over https. Raises ValueError or OSError."""
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': AGENT}), timeout=60) as r, open(path, 'wb') as f:
        if not r.geturl().startswith('https://'):
            raise ValueError('the link leads to an address without https')
        got = 0
        while block := r.read(1 << 20):
            got += len(block)
            if got > size:
                raise ValueError(f'the download is larger than size={size}')
            f.write(block)
    if got != size:
        raise ValueError(f'the download has {got} bytes, and info.ini says size={size}')


def show(title, names):
    print(f'{title}: {len(names)}')
    for n in names[:SHOWN]:
        print('  ' + ascii(n)[1:-1])   # a name can hold what a terminal acts on
    if len(names) > SHOWN:
        print(f'  and {len(names) - SHOWN} more')


def missing_variants(folder, taken):
    """The folders that "variants" of the mod's mod.json names and the zip lacks."""
    m = page.without_notes(page.read_json((folder / 'mod.json').read_bytes(), 'mod.json', page.MOD_JSON_LIMIT))
    return [v['romfs'] for v in m.get('variants', []) if not any(to.startswith(v['romfs'] + '/') for to in taken.values())]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('mod', help='the id of a mod in mods/, or the path of a .zip')
    arg = ap.parse_args(argv).mod
    try:
        with tempfile.TemporaryDirectory() as tmp:
            pin, folder = None, b.MODS / arg
            if arg.lower().endswith('.zip') and not folder.is_dir():   # an id may end so, too
                path = Path(arg)
            else:
                if not b.ID.match(arg) or not folder.is_dir():
                    raise ValueError('there is no such folder in mods/')
                pin = b.check_package(folder).get('zip')
                if not pin:
                    raise ValueError('its info.ini has no url=, sha256= and size= of a zip')
                path = Path(tmp) / 'a.zip'
                print(f'downloading {pin["url"]}')
                download(pin['url'], pin['size'], path)
            sha = digest(path)
            if pin and sha != pin['sha256']:
                raise ValueError(f'the download is another file than info.ini names: its SHA-256 is {sha}')
            (taken, left), sizes = read(path)
            show('Installed from the zip', sorted(taken.values()))
            show('Left out', sorted(left))
            print(f'Unpacked: {sum(sizes[n] for n in taken)} bytes')
            lost = missing_variants(folder, taken) if pin else []
            if lost:
                raise ValueError(f'mod.json has variants the zip has no files for: {", ".join(lost)}')
            if not pin:
                print(f'sha256={sha}\nsize={path.stat().st_size}')
    except (ValueError, OSError, http.client.HTTPException) as e:
        print(f'{arg}: {e}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
