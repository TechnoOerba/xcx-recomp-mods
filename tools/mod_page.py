"""What a mod's catalog page is made of, checked by the limits of the game (docs/mod-settings.md,
docs/mod-logic.md and docs/mod-state.md in xcx-recomp) and by this library's own, smaller ones for pictures: mod.json, the
pictures, the READMEs and changelogs, and collections/. tools/build_index.py uses it for both kinds of entry.
"""
import json
import re
import struct

ID = re.compile(r'[a-z](?:[a-z0-9._-]{0,62}[a-z0-9_-])?\Z')   # no dot at the end: Windows drops it from names
LANGS = ('ja', 'fr', 'de', 'it', 'es', 'ko', 'zh-Hans', 'zh-Hant', 'ru')   # besides English
CATEGORIES = ('battle', 'exploration', 'story', 'characters', 'gear', 'visuals', 'audio', 'interface', 'quality-of-life',
              'cheats', 'online', 'classic', 'other')
CREDITS = ('testers', 'inspiration', 'thanks', 'translation', 'art', 'code')
VERSION = re.compile(r'[0-9]+\.[0-9]+\.[0-9]+\Z')
RANGE = re.compile(r'[0-9xX*., <>=^]{1,31}\Z')
HTTPS = re.compile(r'https://[!#-;=?-~]+\Z')   # plain characters only: a review shows it in a terminal

# Capabilities of the game a mod can need (mod.json "requires"; docs/mod-state.md in xcx-recomp). A name the game
# doesn't have would keep the mod from everyone, so a name must be here: add it once xcx-recomp's
# master has it.
CAPABILITIES = ('chest-events', 'flag-answers', 'game-events', 'mod-rules',
                'mod-screens', 'mod-tutorials', 'patch-names', 'row-keys', 'row-like', 'row-remove', 'setting-flags',
                'setting-variants', 'settings-pages', 'wasm-draw', 'wasm-mods')

MOD_JSON_LIMIT = 65536      # what the game reads of a mod.json that names a script; plenty for the others
TEXT_LIMIT = 65536          # a README or changelog, a collection
COVER_LIMIT = 300 * 1024    # this library's own: the repository keeps every version of a picture forever
PICTURE_LIMIT = 500 * 1024
PICTURES_LIMIT = 4 << 20    # all pictures of an entry together
FILES_LIMIT = 48
PATH_LIMIT = 96             # bytes of a file's path below the mod's folder
COVER_SIZE, PICTURE_SIZE = (1280, 720), (1920, 1080)
GALLERY_LIMIT = 8
PAGE_LIMIT = 32768          # bytes of an entry's "about" in the list

# what only describes the mod: older versions of the game run the mod the same without a mod.json of these
SHOWN_KEYS = {'id', 'name', 'version', 'scope', 'coop', 'applies', 'credits', 'card'}
# what the list repeats, so the catalog shows it before the mod is installed
PAGE_KEYS = ('scope', 'coop', 'applies', 'depends', 'conflicts', 'credits', 'saves_need')
# data for the game's tables, rules and flags; "script" makes the mod a Lua mod
DATA_KEYS = {'features', 'options', 'flags', 'logic', 'regions', 'rewards', 'rows', 'sites'}
OTHER_KEYS = {'script', 'draw', 'menu', 'tutorial', 'api', 'requires', 'settings', 'saves_need', 'depends', 'conflicts',
              'all_or_nothing', 'game_versions'}
CARD_KEYS = {'author', 'tagline', 'points', 'category', 'tags', 'cover', 'gallery', 'video', 'hue', 'links', 'text',
             'library', 'perf', 'perf_deck'}
PICTURE_PATH = re.compile(r'(?:pictures|card)/(?:[a-z0-9_-][a-z0-9_.-]*/)*[a-z0-9_-][a-z0-9_.-]*\.(?:png|jpg)\Z')
WASM_NAME = re.compile(r'[a-z0-9_-]{1,58}\.wasm\Z')   # the game's rule for a script's name (mod_package.c)
MODULE_NEEDS = {'script': 'wasm-mods', 'draw': 'wasm-draw', 'menu': 'mod-screens'}   # what names a module, and what the game asks for it
TEXT_LANGS = ('en', *(lang for lang in LANGS if lang != 'ru'))   # the languages of the game's own screens (folder_text.c)
TEXTS_PATH = re.compile(r'text/(?:words|%s)\.json\Z' % '|'.join(TEXT_LANGS))
TIP_PATH = re.compile(r'tutorial/[a-z0-9_-]+\.jpg\Z')
TEXT_NAME = re.compile(r'[a-z0-9._-]{1,63}\Z')
WORD_NAME = re.compile(r'[A-Z0-9_]{1,31}\Z')
BUTTONS = ('BTN_A', 'BTN_Y', 'BTN_PLUS', 'BTN_MINUS')   # words every text may have (folder_text.c)
TEXTS_LIMIT = 256 * 1024    # bytes of one file of text/, as the game's
SHOWN_LIMIT = 2046   # bytes of a text with its words (folder_text.c, fill)
BUTTON_SIZE = 17   # bytes of the tag the game puts for one, the longest
TIP_TEXT, TIP_LINES, TIP_NAME = 511, 3, 79   # bytes and lines of a page of a tutorial, bytes of its picture's path (tutorials_mod.c)
COLLECTION_PATH = re.compile(r'collections/[a-z0-9_-][a-z0-9_.-]*\.json\Z')
DOC_PATH = re.compile(r'(?:README|CHANGELOG)(?:\.([A-Za-z-]+))?\.md\Z')
# names Windows keeps for devices, with any ending: git can't check out a repository that has one
RESERVED = re.compile(r'(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\.|\Z)', re.I)
# what a text of one line can't have: control characters, line separators, and marks that reorder what is shown
CONTROL = re.compile('[\0-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069\ud800-\udfff]')


def fail(text):
    raise ValueError(text)


def check_name(name):
    """A path or an id that every system can hold."""
    for part in name.split('/'):
        if RESERVED.match(part) or part.endswith('.'):
            fail(f'{name}: Windows can\'t have a file or folder named {part}')


def no_twice(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            fail(f'"{k}" appears twice in one object')
        out[k] = v
    return out


def read_json(data, name, limit):
    if len(data) > limit:
        fail(f'{name} is larger than {limit} bytes')
    if b'\0' in data or data.startswith(b'\xef\xbb\xbf'):
        fail(f'{name} has a NUL or a byte-order mark')
    def number(word):
        fail(f'{name}: {word[:40]} is no number the game can read')
    def real(word):
        v = float(word)
        return v if abs(v) != float('inf') else number(word)
    try:
        out = json.loads(data.decode('utf-8'), object_pairs_hook=no_twice, parse_constant=number, parse_float=real)
    except UnicodeDecodeError:
        fail(f'{name} is not UTF-8')
    except RecursionError:
        fail(f'{name} is nested too deep')
    except json.JSONDecodeError as e:
        fail(f'{name} is not JSON: {e}')
    if not isinstance(out, dict):
        fail(f'{name} must be an object')
    if deeper(out, 30):
        fail(f'{name} is nested too deep')
    return out


def without_notes(v):
    """v without its "x-" keys, the author's own notes."""
    if isinstance(v, dict):
        return {k: without_notes(x) for k, x in v.items() if not k.startswith('x-')}
    return [without_notes(x) for x in v] if isinstance(v, list) else v


def deeper(v, levels):
    """Whether lists and objects nest more than so many levels."""
    inner = v.values() if isinstance(v, dict) else v if isinstance(v, list) else ()
    return isinstance(v, (dict, list)) and (not levels or any(deeper(x, levels - 1) for x in inner))


def text(v, where, limit, empty=False):
    if not isinstance(v, str) or not (empty or v.strip()):
        fail(f'{where} must be a text')
    if len(v.encode('utf-8', 'surrogatepass')) > limit:
        fail(f'{where} is longer than {limit} bytes')
    if CONTROL.search(v):
        fail(f'{where} has a control character')
    return v


def one_of(v, where, words):
    if not isinstance(v, str) or v not in words:
        fail(f'{where} must be one of: {", ".join(words)}')


def listed(v, where, most, least=0):
    if not isinstance(v, list) or not least <= len(v) <= most:
        fail(f'{where} must be a list of {least} to {most}')
    return v


def keys(v, where, known):
    if not isinstance(v, dict):
        fail(f'{where} must be an object')
    extra = [k for k in v if k not in known]
    if extra:
        fail(f'{where} has a key this library does not know: {", ".join(sorted(extra))}')
    return v


def link(v, where):
    if not HTTPS.match(text(v, where, 256)):
        fail(f'{where} must be an https:// link, in plain characters (others as %-escapes)')


def translations(v, where, known, check):
    for lang, t in keys(v, where, LANGS).items():
        check(keys(t, f'{where}.{lang}', known), f'{where}.{lang}')


def words(t, where):
    """The texts of a card that have translations."""
    if 'name' in t:
        text(t['name'], f'{where}.name', 95)
    if 'tagline' in t:
        text(t['tagline'], f'{where}.tagline', 160)
    for k in ('perf', 'perf_deck'):
        if k in t:
            text(t[k], f'{where}.{k}', 160)
    if 'points' in t:
        for p in listed(t['points'], f'{where}.points', 6):
            text(p, f'{where}.points', 160)
    if 'saves_need' in t:
        text(t['saves_need'], f'{where}.saves_need', 399)


def picture_path(v, where):
    if not isinstance(v, str) or not PICTURE_PATH.match(v) or '..' in v or len(v) > PATH_LIMIT:
        fail(f'{where} must be a .png or .jpg in pictures/ or card/, in lower case, at most {PATH_LIMIT} characters')
    return v


def gallery(v, where):
    """The paths of a card's gallery."""
    out = []
    for i, g in enumerate(listed(v, where, GALLERY_LIMIT)):
        at = f'{where}[{i}]'
        if isinstance(g, str):
            g = {'file': g}
        keys(g, at, {'file', 'caption', 'text'})
        out.append(picture_path(g.get('file'), f'{at}.file'))
        if 'caption' in g:
            text(g['caption'], f'{at}.caption', 160)
        if 'text' in g:
            for lang, t in keys(g['text'], f'{at}.text', LANGS).items():
                text(t, f'{at}.text.{lang}', 160)
    return out


def categories(v, where='category'):
    got = [v] if isinstance(v, str) else listed(v, where, len(CATEGORIES), 1)
    for c in got:
        one_of(c, where, CATEGORIES)
    if len(set(got)) != len(got):
        fail(f'{where} names one twice')


def check_card(card):
    keys(card, 'card', CARD_KEYS)
    words({k: card[k] for k in ('tagline', 'points', 'perf', 'perf_deck') if k in card}, 'card')
    if 'author' in card:
        text(card['author'], 'card.author', 63)
    if 'category' in card:
        categories(card['category'], 'card.category')
    for t in listed(card.get('tags', []), 'card.tags', 8):
        if not isinstance(t, str) or not re.fullmatch(r'[a-z0-9-]{1,32}', t):
            fail('card.tags must be words of a-z 0-9 -, at most 32 each')
    if 'cover' in card:
        picture_path(card['cover'], 'card.cover')
    gallery(card.get('gallery', []), 'card.gallery')
    if 'video' in card:
        link(card['video'], 'card.video')
    if 'hue' in card and (type(card['hue']) is not int or not 0 <= card['hue'] < 360):
        fail('card.hue must be a whole number from 0 to 359')
    if type(card.get('library', False)) is not bool:
        fail('card.library must be true or false')
    for k, v in keys(card.get('links', {}), 'card.links', ('docs', 'source', 'support')).items():
        link(v, f'card.links.{k}')
    translations(card.get('text', {}), 'card.text', ('name', 'tagline', 'points', 'saves_need', 'perf', 'perf_deck'),
                 words)


def check_related(v, where):
    for i, d in enumerate(listed(v, where, 8)):
        at = f'{where}[{i}]'
        d = {'id': d} if isinstance(d, str) else keys(d, at, ('id', 'version'))
        if not isinstance(d.get('id'), str) or not ID.match(d['id']):
            fail(f'{at} needs the id of a mod')
        if 'version' in d and not (isinstance(d['version'], str) and RANGE.match(d['version'])):
            fail(f'{at}.version must be a version or a range such as ">=1.2, <2"')


def check_credits(v):
    for i, g in enumerate(listed(v, 'credits', 8)):
        at = f'credits[{i}]'
        keys(g, at, ('group', 'names', 'line', 'text'))
        text(g.get('group'), f'{at}.group', 95)
        for n in listed(g.get('names', []), f'{at}.names', 16):
            text(n, f'{at}.names', 63)
        if 'line' in g:
            text(g['line'], f'{at}.line', 160)
        for lang, t in keys(g.get('text', {}), f'{at}.text', LANGS).items():
            text(t, f'{at}.text.{lang}', 160)


def check_saves_need(v):
    keys(v, 'saves_need', ('which', 'flag', 'text'))
    one_of(v.get('which'), 'saves_need.which', ('every', 'new', 'marked', 'none'))
    if (v['which'] == 'marked') != ('flag' in v):
        fail('saves_need.flag belongs to "which": "marked", which needs it')
    if 'flag' in v:
        text(v['flag'], 'saves_need.flag', 63)
    if 'text' in v:
        text(v['text'], 'saves_need.text', 399)


def check_settings(page):
    """The outline of a settings page: what is in it, how many, and each field's type and values. The game checks the rest
    when it reads the page, and leaves a wrong page out without stopping the mod."""
    keys(page, 'settings', ('version', 'id', 'title', 'description', 'fields', 'sections', 'actions', 'text'))
    if type(page.get('version')) is not int or page['version'] not in (1, 2):
        fail('settings.version must be 1 or 2')
    v2 = page['version'] == 2

    def own_id(v, where, seen):
        if not isinstance(v, str) or not ID.match(v) or seen and v in seen:
            fail(f'{where}: {v!r} is not an id of its own')
        if v2 and '.' in v:
            fail(f'{where}: a version 2 page has no "." in ids')
        if v2 and seen is not None and v in ('title', 'desc'):
            fail(f'{where}: the page keeps the id {v} for its own texts')
        if seen is not None:
            seen.add(v)
    own_id(page.get('id'), 'settings.id', None)
    text(page.get('title'), 'settings.title', 96)
    if 'description' in page:
        text(page['description'], 'settings.description', 400)
    if 'actions' in page:
        fail('settings.actions work only on a page a script registers')
    if ('fields' in page) == ('sections' in page):
        fail('settings needs "fields" or "sections", not both')
    lists = [page['fields']] if 'fields' in page else [
        keys(s, 'settings.sections', ('id', 'title', 'description', 'fields')).get('fields')
        for s in listed(page['sections'], 'settings.sections', 4, 1)]
    seen = set()
    for s in page.get('sections', []):
        own_id(s.get('id'), 'settings.sections', seen)
        text(s.get('title'), f'settings section {s["id"]}: title', 96)
        if 'description' in s:
            text(s['description'], f'settings section {s["id"]}: description', 400)
    count = 0
    for fields in lists:
        for f in listed(fields, 'settings.fields', 8, 1):
            keys(f, 'settings.fields', ('id', 'label', 'type', 'default', 'min', 'max', 'options', 'description',
                                        'applies', 'shown_when'))
            fid = f.get('id')
            own_id(fid, 'settings.fields', seen)
            count += 1
            at = f'settings field {fid}'
            text(f.get('label'), f'{at}: label', 96)
            if 'description' in f:
                text(f['description'], f'{at}: description', 400)
            one_of(f.get('type'), f'{at}: type', ('bool', 'integer', 'enum'))
            one_of(f.get('applies', 'live'), f'{at}: applies', ('live', 'next-start'))
            if f['type'] == 'bool' and type(f.get('default')) is not bool:
                fail(f'{at}: default must be true or false')
            if f['type'] == 'integer':
                got = [f.get(k) for k in ('min', 'default', 'max')]
                if any(type(n) is not int or abs(n) > 1000000 for n in got) or got != sorted(got):
                    fail(f'{at}: min, default and max must be whole numbers in that order')
            if f['type'] == 'enum':
                opts = set()
                for o in listed(f.get('options'), f'{at}: options', 8, 2):
                    own_id(keys(o, f'{at}: options', ('id', 'label', 'description')).get('id'), f'{at}: options', opts)
                    text(o.get('label'), f'{at}: option {o["id"]}: label', 96)
                    if 'description' in o:
                        text(o['description'], f'{at}: option {o["id"]}: description', 400)
                if not isinstance(f.get('default'), str) or f['default'] not in opts:
                    fail(f'{at}: default must be the id of an option')
    if count > 8:
        fail('settings may have at most 8 fields')
    keys(page.get('text', {}), 'settings.text', LANGS)
    if len(page.get('text', {})) > 8:
        fail('settings.text may have at most 8 languages')
    if page['version'] == 1 and ('text' in page or 'sections' in page):
        fail('settings with "text" or "sections" needs "version": 2')


# As with CAPABILITIES, a part is here once xcx-recomp's master has it: a game that doesn't know one leaves out all rules.
LOGIC = {'rules': 64, 'values': 32, 'texts': 16}
RULE_LINES = 8   # conditions or actions in one list


def check_logic(logic):
    """The parts of the rules and how many of each; the game reads the conditions and actions themselves."""
    keys(logic, 'logic', LOGIC)
    for part, most in LOGIC.items():
        kind = list if part == 'rules' else dict
        v = logic.get(part, kind())
        if not isinstance(v, kind) or len(v) > most:
            fail(f'logic.{part} must be {"a list" if kind is list else "an object"} of at most {most} entries')
    texts = lambda v: isinstance(v, list) and all(isinstance(w, str) and w for w in v)
    for i, rule in enumerate(logic.get('rules', [])):
        at = f'logic.rules[{i}]'
        if not isinstance(rule, dict) or set(rule) - {'on', 'if', 'do', 'else'}:
            fail(f'{at} may have "on", "if", "do" and "else"')
        on = rule.get('on')
        if not on or not (isinstance(on, str) or texts(on)):
            fail(f'{at} needs "on": an event or a list of them')
        for part in ('if', 'do', 'else'):
            if not texts(rule.get(part, [])) or len(rule.get(part, [])) > RULE_LINES:
                fail(f'{at}: "{part}" must be a list of at most {RULE_LINES} texts')
        if not rule.get('do') and not rule.get('else'):
            fail(f'{at} needs "do" or "else"')


def check_mod_json(data, mid, script, modules=(), game_files=False):
    """A hosted mod's mod.json, checked. script: whether it is the manifest of a mod with a main.lua (there is no mod.ini).
    modules: the names of the mod's .wasm files, each of which "script", "draw" or "menu" must name. game_files: whether it has
    game files, in a zip on its author's page, which may hold "variants"."""
    whole = read_json(data, 'mod.json', MOD_JSON_LIMIT)
    m = without_notes(whole)
    extra = sorted(k for k in m if k not in SHOWN_KEYS | DATA_KEYS | OTHER_KEYS | ({'variants'} if game_files else set()))
    if extra:
        fail(f'mod.json has a key a mod of this library can\'t have: {", ".join(extra)}')
    if m.get('id', mid) != mid:
        fail('mod.json: "id" differs from the folder name')
    if 'menu' in m:
        menu = keys(m['menu'], 'mod.json: "menu"', ('list', 'label', 'screen'))
        one_of(menu.get('list'), 'mod.json: "menu.list"', ('intel',))
        text(menu.get('label'), 'mod.json: "menu.label"', 95)
    used = modules_of(m)
    for k, name in used.items():
        if isinstance(name, str) and name.endswith('.wasm') and name not in modules:
            fail(f'mod.json: "{k}" names {name}, which is not in the mod\'s folder')
        if k != 'script' and name not in modules:
            fail(f'mod.json: "{k}" must name a .wasm file of the mod')
    unused = sorted(set(modules) - {v for v in used.values() if isinstance(v, str)})
    if unused:
        fail(f'mod.json names {", ".join(unused)} neither as "script" nor as "draw" or the "screen" of "menu"')
    asked = listed(m.get('requires', []), 'mod.json: "requires"', 32)
    for k, name in used.items():
        if name in modules and MODULE_NEEDS[k] not in asked:
            fail(f'mod.json: "{k}" needs "requires": ["{MODULE_NEEDS[k]}"], so that a game that can\'t run it leaves the mod out')
    if modules:   # the game compares these as they are written, without reading escapes such as \\u0061
        k = escaped(data.decode('utf-8'), ('script', 'draw', 'requires', 'id', 'menu', 'coop', 'version', 'api'))
        if k:
            fail(f'mod.json: "{k}" must be written without escapes (\\)')
    if m.get('script') in modules:
        if script:
            fail('a mod has one script: main.lua or a .wasm')
        if m.get('api', 2) != 2:
            fail('mod.json: a .wasm script is "api": 2')
        script = True
    elif script != ('script' in m) or script and m['script'] != 'main.lua':
        fail('mod.json: "script": "main.lua" belongs to a mod with a main.lua and no mod.ini' if not script else
             'mod.json needs "script": "main.lua" (or add a mod.ini)')
    if 'api' in m and (not script or type(m['api']) is not int or m['api'] not in (1, 2)):
        fail('mod.json: "api" is 1 or 2, in a mod with a script')
    if 'name' in m:
        text(m['name'], 'mod.json: "name"', 95)
    if 'version' in m and not (isinstance(m['version'], str) and VERSION.match(m['version']) and len(m['version']) < 24):
        fail('mod.json: "version" must be three numbers in quotes, like "1.0.0"')
    for k, w in (('scope', ('all', 'save')), ('applies', ('live', 'area', 'load', 'restart'))):
        if k in m:
            one_of(m[k], f'mod.json: "{k}"', w)
    if 'coop' in m:
        one_of(m['coop'], 'mod.json: "coop"', ('shared', 'local', 'never') if script else ('both', 'shared', 'local', 'never'))
    if 'card' in m:
        check_card(m['card'])
    for k in ('depends', 'conflicts'):
        if k in m:
            check_related(m[k], k)
    if 'credits' in m:
        check_credits(m['credits'])
    if 'saves_need' in m:
        check_saves_need(m['saves_need'])
    if 'settings' in m:
        check_settings(m['settings'])
    if 'logic' in m:
        check_logic(whole['logic'])   # the game takes no notes in there
    if 'variants' in m:
        check_variants(m['variants'], m.get('settings', {}))
    if type(m.get('all_or_nothing', False)) is not bool:
        fail('mod.json: "all_or_nothing" must be true or false')
    for v in listed(m.get('game_versions', []), 'mod.json: "game_versions"', 8):
        if not isinstance(v, str) or not re.fullmatch(r'[0-9.]{5,11}', v):
            fail('mod.json: "game_versions" are versions such as "2.0.0"')
    needs(m, script)
    return m


def check_variants(v, settings):
    """One mistake here makes the game leave out the whole mod (docs/mod-settings.md in xcx-recomp, "Variants")."""
    fields = [f for s in [settings, *settings.get('sections', [])] for f in s.get('fields', []) if f.get('applies') == 'next-start']
    picks = {f'{f["id"]}={o}' for f in fields for o in (('true', 'false') if f['type'] == 'bool' else [o['id'] for o in f.get('options', [])])}
    for got in listed(v, 'mod.json: "variants"', 8):
        if not isinstance(got, dict) or {k for k in got if not k.startswith('x-')} != {'when', 'romfs'}:
            fail('mod.json: each of "variants" has "when" and "romfs"')
        if not isinstance(got['when'], str) or got['when'] not in picks:
            fail('mod.json: the "when" of a variant is "<field>=<option>", of a field in "settings" with "applies": "next-start"')
        folder = got['romfs']
        if not isinstance(folder, str) or len(folder) > 99 or not re.fullmatch(r'variants(?:/[a-z0-9](?:[a-z0-9._-]*[a-z0-9_-])?){1,3}', folder):
            fail('mod.json: the "romfs" of a variant is a folder variants/<name>, in lower case')
        check_name(folder)


def escaped(raw, wanted):
    """The first key of the JSON object raw, itself or what it holds written with an escape: any such key, and what one of wanted
    holds. None: there is none."""
    depth, key = 0, None
    for t in re.finditer(r'"(?:[^"\\]|\\.)*"|[{}\[\]]', raw):
        s = t.group()
        if s in '{[':
            depth += 1
        elif s in '}]':
            depth -= 1
        elif depth == 1 and re.match(r'\s*:', raw[t.end():]):
            key = json.loads(s)
            if '\\' in s:
                return key
        elif '\\' in s and key in wanted:
            return key
    return None


def modules_of(m):
    """{key: the file it names} of the three places a mod.json can name a module in."""
    menu = m.get('menu')
    out = {k: m[k] for k in ('script', 'draw') if k in m}
    return dict(out, menu=menu.get('screen')) if isinstance(menu, dict) else out


def shown_size(v, words_of):
    """The bytes of a text as the game shows it: with its words filled in, and the tag of a button."""
    return len(re.sub(r'\{([A-Z0-9_]{1,31})\}', lambda w: 'x' * words_of.get(w[1], BUTTON_SIZE), v).encode())


def check_texts(files, m):
    """text/ and tutorial/ (docs/mod-folders.md in xcx-recomp), and what the mod.json m says of them: a page's label and the
    tutorial."""
    texts, words_of = {}, {}
    for n, data in files.items():
        if not TEXTS_PATH.match(n):
            continue
        words = n == 'text/words.json'
        t = keys(read_json(data, n, TEXTS_LIMIT), n, ('format', 'words' if words else 'texts'))
        if type(t.get('format')) is not int or t['format'] != 1:
            fail(f'{n}: "format" must be 1')
        held = t.get('words' if words else 'texts')
        if not isinstance(held, dict) or len(held) > (256 if words else 1024):   # 1024: what a mod's page can use
            fail(f'{n}: "{"words" if words else "texts"}" must be an object of at most {256 if words else 1024}')
        for name, v in held.items():
            at = f'{n}: "{name}"'
            if not (WORD_NAME if words else TEXT_NAME).match(name):
                fail(f'{at} is no name for a {"word" if words else "text"}')
            if words:
                keys(v, at, ('table', 'row', 'en'))
                if not isinstance(v.get('table'), str) or not re.fullmatch('[0-9A-F]{8}', v['table']) or type(v.get('row')) is not int or not 0 <= v['row'] < 1 << 31:
                    fail(f'{at} needs a "table" of 8 digits (0-9 A-F) and a "row"')
                text(v.get('en'), f'{at}: "en"', 127)
            else:
                if not isinstance(v, str):
                    fail(f'{at} must be a text')
                text(v.replace('\n', ' '), at, SHOWN_LIMIT)
        if words:
            words_of = {w: len(v['en'].encode()) for w, v in held.items()}
        else:
            texts[n[5:-5]] = held
    if texts and 'en' not in texts:
        fail('text/en.json is missing: a text without a translation is shown in English')
    english = texts.get('en', {})
    for lang, held in texts.items():
        extra = sorted(set(held) - set(english))
        if extra:
            fail(f'text/{lang}.json has a text that text/en.json doesn\'t: {extra[0]}')
    if 'en' in texts:
        for lang, held in texts.items():
            for name, v in held.items():
                for w in re.findall(r'\{([A-Z0-9_]{1,31})\}', v):
                    if w not in words_of and w not in BUTTONS:
                        fail(f'text/{lang}.json: "{name}" has {{{w}}}, which text/words.json does not say')
                if shown_size(v, words_of) > SHOWN_LIMIT:
                    fail(f'text/{lang}.json: "{name}" has more than {SHOWN_LIMIT} bytes with its words filled in')
    label = m.get('menu', {}).get('label', '')
    if re.search('[{}]', label) and (label[:1] + label[-1:] != '{}' or label[1:-1] not in english):
        fail('mod.json: "menu.label" must be a text as it is, or {name} alone, with the name of a text in text/en.json')
    shown, tip = set(), m.get('tutorial')
    if 'tutorial' in m:
        keys(tip, 'mod.json: "tutorial"', ('id', 'tab', 'title', 'pages', 'opens'))
        one_of(tip.get('tab'), 'mod.json: "tutorial.tab"', ('combat', 'field', 'menu', 'system'))
        if 'opens' in tip:
            one_of(tip['opens'], 'mod.json: "tutorial.opens"', ('start',))
        names = [('title', tip.get('title'))]
        for i, p in enumerate(listed(tip.get('pages'), 'mod.json: "tutorial.pages"', 8, 1)):
            names.append((f'pages[{i}].text', keys(p, f'mod.json: "tutorial.pages[{i}]"', ('picture', 'text')).get('text')))
            if 'picture' in p:
                if not isinstance(p['picture'], str) or not TIP_PATH.match(p['picture']) or len(p['picture']) > TIP_NAME or p['picture'] not in files:
                    fail(f'mod.json: "tutorial.pages[{i}].picture" must name a file of the mod such as tutorial/1.jpg')
                shown.add(p['picture'])
        for at, name in names:
            if not isinstance(name, str) or name not in english:
                fail(f'mod.json: "tutorial.{at}" must be the name of a text in text/en.json')
            for lang, held in texts.items():
                v, lines, what = held.get(name, ''), TIP_LINES, 'a page'
                if at == 'title':
                    lines, what = 1, 'the title'
                size = shown_size(v, words_of)
                if size > TIP_TEXT or v.count('\n') >= lines:
                    fail(f'text/{lang}.json: "{name}" is {what} of the tutorial, with at most {lines} line{"s"[:lines - 1]} and {TIP_TEXT} bytes, '
                         f'its words filled in and {BUTTON_SIZE} bytes for each button')
    for n, data in files.items():
        if TIP_PATH.match(n):
            if n not in shown:
                fail(f'{n} is on no page of the mod\'s tutorial')
            if len(data) > PICTURE_LIMIT or not baseline(data) or picture_size(data) != (704, 400):
                fail(f'{n} must be a baseline JPEG of 704 x 400 and at most {PICTURE_LIMIT // 1024} KB')


def baseline(data):
    """Whether a JPEG is of the one kind the game's tip window reads: its first frame is a baseline one, and it has an end."""
    i = 2
    while data[:2] == b'\xff\xd8' and i + 4 <= len(data) and data[i] == 0xFF:
        if data[i + 1] in (0xC0, 0xC1, 0xC2, 0xC3):
            return data[i + 1] == 0xC0 and b'\xff\xd9' in data[i:]
        i += 2 + struct.unpack('>H', data[i + 2:i + 4])[0]
    return False


def check_needs(names, where):
    for n in names:
        if n not in CAPABILITIES:
            fail(f'{where} names {n!r}; the game knows: {", ".join(CAPABILITIES)}')
    return sorted(set(names))


def needs(m, lua):
    """The capabilities a mod.json needs: its "requires", and those its own keys use. lua: the mod has a script, whose
    settings page works wherever its api does."""
    out = listed(m.get('requires', []), 'mod.json: "requires"', 32)
    if any(not isinstance(n, str) for n in out):
        fail('mod.json: "requires" must be a list of names')
    out = list(out)
    if 'logic' in m:
        out.append('mod-rules')
    if 'variants' in m:
        out.append('setting-variants')
    if 'settings' in m and not lua:
        out.append('settings-pages')
    flags = m.get('flags', [])
    if not isinstance(flags, list):
        fail('mod.json: "flags" must be a list')
    answers = [f['answer'] for f in flags if isinstance(f, dict) and 'answer' in f]
    if 'options' in m or answers:
        out.append('flag-answers')
    if any(isinstance(a, str) and a.startswith('@setting:') for a in answers):
        out.append('setting-flags')
    return check_needs(out, 'mod.json: "requires"')


# ---- pictures

def picture_size(data):
    """(width, height) of a PNG or JPEG, else None."""
    if data[:8] == b'\x89PNG\r\n\x1a\n' and data[12:16] == b'IHDR' and len(data) >= 24:
        return struct.unpack('>II', data[16:24])
    if data[:2] != b'\xff\xd8':
        return None
    i = 2
    while i + 9 <= len(data) and data[i] == 0xFF:
        marker = data[i + 1]
        if marker == 0xFF:
            i += 1
            continue
        if marker in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack('>HH', data[i + 5:i + 9])
            return w, h
        if marker in (0xD9, 0xDA):
            return None
        i += 2 + struct.unpack('>H', data[i + 2:i + 4])[0]
    return None


def check_picture(name, data, cover=False, wide=True):
    """wide: a cover or gallery picture, which the catalog cuts to 16:9."""
    limit = COVER_LIMIT if cover else PICTURE_LIMIT
    if len(data) > limit:
        fail(f'{name} is {len(data) // 1024} KB; {"a cover" if cover else "a picture"} may have {limit // 1024} KB')
    size = picture_size(data)
    if not size or not all(size) or (data[:2] == b'\xff\xd8') != name.endswith('.jpg'):
        fail(f'{name} is not a {"JPEG" if name.endswith(".jpg") else "PNG"} the game can read')
    most = COVER_SIZE if cover else PICTURE_SIZE
    if size[0] > most[0] or size[1] > most[1]:
        fail(f'{name} is {size[0]} x {size[1]}; at most {most[0]} x {most[1]}')
    if wide and abs(size[0] * 9 - size[1] * 16) * 100 > size[1] * 16:
        fail(f'{name} is {size[0]} x {size[1]}; a cover or gallery picture is 16:9')


def doc_lang(name):
    """Whether name is a README or changelog, as the game spells their languages."""
    m = DOC_PATH.match(name)
    return bool(m) and (m.group(1) is None or m.group(1) in LANGS)


def doc_pictures(data, name):
    """The pictures a README or changelog shows. As in the game, one is a line of its own: ![caption](path)."""
    if len(data) > TEXT_LIMIT:
        fail(f'{name} is larger than {TEXT_LIMIT} bytes')
    try:
        body = data.decode('utf-8')
    except UnicodeDecodeError:
        fail(f'{name} is not UTF-8')
    if '\0' in body or body.startswith('\ufeff'):
        fail(f'{name} has a NUL or a byte-order mark')
    out, fence, comment = [], False, False
    lines = [line.strip(' \t\r') for line in body.split('\n')]
    last_end = max((i for i, line in enumerate(lines) if '-->' in line), default=-1)
    for i, line in enumerate(lines):
        if comment:   # up to the line it ends on
            comment = '-->' not in line
        elif line.startswith(('```', '~~~')):
            fence = not fence
        elif fence:
            continue
        elif line.startswith('<!--'):
            comment = '-->' not in line and i < last_end   # one that never ends is only its line
        elif line.startswith('![') and line.endswith(')'):
            path = line[2:-1].partition(']')[2]
            if path.startswith('('):
                out += path[1:].split()[:1]   # a title may follow the path
    if len(out) > 8:
        fail(f'{name} has {len(out)} pictures; the game shows 8')
    return [picture_path(p, f'{name}: a picture') for p in out]


def check_collection(data, name):
    """collections/<id>.json; the cover's path or None."""
    c = without_notes(read_json(data, name, TEXT_LIMIT))
    keys(c, name, ('format', 'id', 'name', 'author', 'pitch', 'mods', 'text', 'cover', 'hue'))
    if type(c.get('format')) is not int or c['format'] != 1:
        fail(f'{name}: "format" must be 1')
    if not isinstance(c.get('id'), str) or not ID.match(c['id']):
        fail(f'{name}: "id" must be an id')
    text(c.get('name'), f'{name}: "name"', 95)
    if 'author' in c:
        text(c['author'], f'{name}: "author"', 63)
    if 'pitch' in c:
        text(c['pitch'], f'{name}: "pitch"', 160)
    for i, m in enumerate(listed(c.get('mods'), f'{name}: "mods"', 64, 1)):
        check_related([m], f'{name}: "mods"')
    translations(c.get('text', {}), f'{name}: "text"', ('name', 'pitch'),
                 lambda t, at: [text(v, at, 160) for v in t.values()])
    if 'hue' in c and (type(c['hue']) is not int or not 0 <= c['hue'] < 360):
        fail(f'{name}: "hue" must be a whole number from 0 to 359')
    return picture_path(c['cover'], f'{name}: "cover"') if 'cover' in c else None


def page_of(m, described):
    """What the list repeats of a mod.json, shaped like one, so the game reads it as it reads an installed mod's. The
    pictures are named apart ("pictures"); a gallery's captions stay, in the order of its pictures. described:
    {language: description} for the languages the card has no tagline in."""
    page = {k: m[k] for k in PAGE_KEYS if k in m}
    if page.get('coop') == 'shared':   # one word for the game's page
        page['coop'] = 'both'
    card = {k: v for k, v in m.get('card', {}).items() if k != 'cover'}
    texts = {lang: dict(t) for lang, t in card.get('text', {}).items()}
    for lang, d in described.items():
        texts.setdefault(lang, {}).setdefault('tagline', d)
    if texts:
        card['text'] = texts
    if card:
        page['card'] = card
    if len(json.dumps(page, ensure_ascii=False).encode('utf-8')) > PAGE_LIMIT:
        fail(f'the texts of the mod\'s page are longer than {PAGE_LIMIT} bytes')
    return page
