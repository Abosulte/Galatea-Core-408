"""Exercise the released resources, rules and card identity against a live Core."""
import ctypes
import struct
from pathlib import Path
import shutil
import sqlite3
from contextlib import closing
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from card_reader import CardReader
from card_vocab import find_card_vocabulary_cdb_gaps, get_default_card_vocabulary
from deck_utils import load_deck
from feature_encoder import GalateaEncoder
from format408.runtime import DUEL_OPTIONS, check_deck, verify_resources
from galatea_env import GalateaEnv, LOCATION_MZONE
from gamestate import MessageParser


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def verify_rulings(env):
    """Run the turn, zone and pre-errata timing checks on a fixed field."""
    dmoc, mst, tribute = 40737112, 5318639, 97590747
    env.pduel = duel = env.lib.create_duel(408)
    for player in (0, 1):
        env.lib.set_player_info(duel, player, 8000, 0, 1)
        for _ in range(6):
            env.lib.new_card(duel, tribute, player, player, 1, 0, 0)
    for code, zone, sequence, position in (
        (dmoc, 2, 0, 0), (mst, 16, 0, 1),
        (tribute, 4, 0, 1), (tribute, 4, 1, 1),
    ):
        env.lib.new_card(duel, code, 0, 0, zone, sequence, position)
    env.lib.start_duel(duel, DUEL_OPTIONS)

    probe = b"""
    assert(Duel.GetLocationCountFromEx(0, 0, nil, TYPE_FUSION) == 3)
    assert(Duel.GetLocationCountFromEx(0, 0, nil, TYPE_FUSION, 0x60) == 0)
    """
    env.lib.preload_script.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    env.lib.preload_script.restype = ctypes.c_int32
    env.script_buffers['verify_408_fixture.lua'] = (ctypes.create_string_buffer(probe), len(probe))
    try:
        check(env.lib.preload_script(duel, b'verify_408_fixture.lua') == 1, str(env.lua_errors))
        print("PASS MR5 融合怪兽可从额外卡组进入剩余主区，额外区掩码返回 0")

        summoned = recovery_prompt = False
        normal_summons = 0
        for _ in range(60):
            data = env.step()
            check(bool(data), "裁定用例提前结束")
            for message in MessageParser.parse(data):
                kind = message[0]
                check(kind != 1, "裁定用例出现 RETRY")
                if kind == 11:
                    if normal_summons == 0:
                        check(env.query_zone_count(0, 2) == 1 and env.query_zone_count(0, 1) == 6,
                              "MR5 先手首回合发生抽牌")
                        print("PASS MR5 先攻首回合不抽牌")
                        env.send_action(0)
                        normal_summons += 1
                elif kind == 20:
                    env.send_action(bytes([2, 0, 1]))
                elif kind == 18:
                    env.send_action(bytes([0, LOCATION_MZONE, 0]))
                elif kind == 61:
                    summoned = True
                elif kind == 12:
                    code = struct.unpack_from('<I', message, 2)[0]
                    check(code == dmoc and summoned, "未在通常召唤成功后立即询问旧效果")
                    recovery_prompt = True
                    env.send_action(1)
                elif kind == 15:
                    env.send_action(bytes([1, 0]))
                elif kind == 16:
                    env.send_action(-1)
                elif kind == 50 and recovery_prompt:
                    code, old, new = struct.unpack_from('<III', message, 1)
                    if code == mst and old >> 8 & 0xff == 16 and new >> 8 & 0xff == 2:
                        print("PASS 混沌之黑魔术师通常召唤后立即把墓地旋风加入手牌")
                        return
        raise AssertionError("未观察到旧效果回收魔法")
    finally:
        env._close_duel()
        del env.script_buffers['verify_408_fixture.lua']


def verify():
    vocabulary = get_default_card_vocabulary()
    check(not find_card_vocabulary_cdb_gaps(vocabulary), "词表存在缺项")
    env = GalateaEnv()
    print(f"PASS 卡库及脚本清单，{len(env.card_rows)} 条数据，{vocabulary.card_count} 个卡片词元")
    decks = [load_deck(path.parent, path.stem) for path in sorted(Path('decks/408').glob('*.ydk'))]
    check(bool(decks), 'decks/408 中没有卡组')
    for deck in decks:
        check_deck(deck)
    print(f"PASS 2006.3 禁限表及卡组结构，{len(decks)} 个卡组")

    env.reset(decks[0], decks[-1], seed=408)
    for player in (0, 1):
        for seq in range(7):
            env.lib.new_card(env.pduel, 97590747, player, player, LOCATION_MZONE, seq, 1)
            card = env.query_card_state(player, LOCATION_MZONE, seq)
            check(bool(card) == (seq < 5), f"P{player} 区域 {seq} 结果异常")
    print("PASS MR5，双方主怪兽区 0–4 可放卡，额外怪兽区 5–6 拒绝放卡")
    env._close_duel()

    # Register every card so the actual interpreter validates all initial effects.
    env.pduel = env.lib.create_duel(408)
    for code in env.card_rows:
        env.lib.new_card(env.pduel, code, 0, 0, 1, 0, 0)
    check(not env.lua_errors, '\n'.join(env.lua_errors))
    env._close_duel()
    print("PASS 全卡池初始效果注册，Lua 公共库和卡片脚本成功加载")
    verify_rulings(env)

    with TemporaryDirectory() as directory:
        db_path = Path(directory) / 'alias.cdb'
        shutil.copyfile('cards.cdb', db_path)
        original = next(code for deck in decks for code in deck.main if not env.card_rows[code][2])
        source_deck = next(deck for deck in decks if original in deck.main)
        alternate = max(env.card_rows) + 1
        with closing(sqlite3.connect(db_path)) as connection, connection:
            data = list(connection.execute('SELECT * FROM datas WHERE id = ?', (original,)).fetchone())
            data[0], data[2] = alternate, original
            connection.execute('INSERT INTO datas VALUES (?,?,?,?,?,?,?,?,?,?,?)', data)
        reader = CardReader(db_path)
        try:
            check(reader.get_base_code(alternate) == original, "新增异画卡别名解析失败")
            check(vocabulary.encode(alternate) == vocabulary.unknown_id, "回归对照不是未知词元")
            encoder = GalateaEncoder.__new__(GalateaEncoder)
            encoder.card_vocabulary = vocabulary
            from unittest.mock import patch
            with patch('feature_encoder.card_db', reader):
                check(encoder._encode_card_code(alternate) == encoder._encode_card_code(original),
                      "异画卡观测词元不一致")
                a, b = (SimpleNamespace(action_type=1, code=code, macro_target_codes=[code])
                        for code in (alternate, original))
                check(encoder._action_signature(a) == encoder._action_signature(b), "异画卡动作签名不一致")
            alias_env = GalateaEnv(cdb_path=db_path)
            deck = SimpleNamespace(main=[alternate if code == original else code
                                         for code in source_deck.main], extra=source_deck.extra,
                                   side=source_deck.side)
            alias_env.reset(deck, decks[-1], seed=408)
            check(alternate in alias_env.last_reset_metadata['players']['0']['main'],
                  "真实对局没有注入原始异画卡密")
            alias_env._close_duel()
        finally:
            reader.conn.close()
        try:
            verify_resources('cards.cdb', directory)
        except ValueError:
            print("PASS 缺少脚本时启动校验立即报错")
        else:
            raise AssertionError("缺少脚本时未拦截启动")
    print("PASS 新增异画与原版词元及动作签名相同，真实对局保留异画卡密")


if __name__ == '__main__':
    verify()
