"""Checks shared by the 408 duel and training entry points."""
from collections import Counter
from contextlib import closing
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parent.parent
DUEL_OPTIONS = (5 << 16) | 0x200

# The CDB also uses alias to implement shared names and copy limits.
# These cards have their own scripts and gameplay identities.
SHARED_NAMES = frozenset({295517, 27927359, 54415063, 80316585, 91932350})


def resolve_aliases(aliases):
    resolved = {}
    for code, alias in aliases.items():
        if not alias:
            continue
        path = {code}
        while alias:
            if alias not in aliases or alias in path:
                raise ValueError(f"无效的异画别名链: {code} → {alias}")
            path.add(alias)
            base = alias
            alias = aliases[alias]
        resolved[code] = base
    return resolved


def _stamp(path):
    info = path.stat()
    return info.st_ino, info.st_size, info.st_mtime_ns


def card_catalog(cdb):
    path = Path(cdb).resolve()
    return _catalog(path, _stamp(path))


@lru_cache(maxsize=4)
def _catalog(path, stamp):
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as database:
        rows = database.execute('SELECT * FROM datas ORDER BY id').fetchall()
    aliases = resolve_aliases({row[0]: row[2] for row in rows})
    return rows, aliases, {row[0]: row[4] for row in rows}


def base_rows_hash(rows):
    return sha256(json.dumps([row for row in rows if not row[2] or row[0] in SHARED_NAMES]).encode()).hexdigest()


@lru_cache(maxsize=1)
def manifest():
    return json.loads((ROOT / 'format408/manifest.json').read_text())


@lru_cache(maxsize=4096)
def _digest(path, stamp):
    return sha256(path.read_bytes()).hexdigest()


def verify_resources(cdb, scripts):
    from card_vocab import get_default_card_vocabulary

    metadata = manifest()
    rows, aliases, types = card_catalog(cdb)
    if base_rows_hash(rows) != metadata['base_rows']:
        raise ValueError("408 卡库的原版卡数据与发布清单不一致")
    gameplay = {row[0]: row[3:10] for row in rows}
    if any(
        gameplay[code] != gameplay[base]
        for code, base in aliases.items() if code not in SHARED_NAMES
    ):
        raise ValueError("408 异画卡数据与原版不一致")
    vocabulary = get_default_card_vocabulary(ROOT / 'card_vocab.json')
    if set(vocabulary.cards) != types.keys() - (aliases.keys() - SHARED_NAMES):
        raise ValueError("408 词表必须覆盖且仅包含卡池中的原版卡")
    directory = Path(scripts).resolve()
    files = {path.name: path for path in directory.glob('*.lua')}
    if files.keys() != metadata['scripts'].keys() or any((directory / 'official').glob('*.lua')):
        raise ValueError("408 Lua 脚本集合与发布清单不一致")
    for name, path in files.items():
        if _digest(path, _stamp(path)) != metadata['scripts'][name]:
            raise ValueError(f"408 Lua 脚本与发布清单不一致: {name}")
    limits()


def limits():
    path = ROOT / 'format408/lflist.conf'
    return _limits(path, _stamp(path))


@lru_cache(maxsize=4)
def _limits(path, stamp):
    if _digest(path, stamp) != manifest()['lflist']:
        raise ValueError("2006.3 禁限表与发布清单不一致")
    result = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if line and line[0].isdigit():
            code, limit, *_ = line.split()
            result[int(code)] = int(limit)
    return result


def check_deck(deck, cdb=ROOT / 'cards.cdb'):
    _, aliases, types = card_catalog(cdb)
    name = getattr(deck, 'name', '卡组')
    side = getattr(deck, 'side', ())
    if not (40 <= len(deck.main) <= 60 and len(deck.extra) <= 15 and len(side) <= 15):
        raise ValueError(f"{name}: 主卡组须有 40–60 张，额外和副卡组各最多 15 张")
    counts = Counter()
    for code in (*deck.main, *deck.extra, *side):
        if code not in types or types[code] & 0x4000:
            raise ValueError(f"{name}: 无法加入 408 卡组的卡密 {code}")
        counts[aliases.get(code, code)] += 1
    for code, count in counts.items():
        limit = limits().get(code, 3)
        if count > limit:
            raise ValueError(f"{name}: 卡密 {code} 有 {count} 张，2006.3 上限为 {limit}")
    if any(types[code] & 0x40 for code in deck.main) or any(
        not types[code] & 0x40 for code in deck.extra
    ):
        raise ValueError(f"{name}: 主卡组和额外卡组的融合怪兽分区不符")
