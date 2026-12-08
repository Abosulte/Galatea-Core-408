"""Reparse the selected Lua and rebuild only the 408 semantic assets."""
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))

from card_vocab import read_card_codes_from_cdb
from code_embedder import CodeSemanticEmbedder
from lua_parser import YGOProLuaParser
from semantic_lookup import ensure_static_semantic_assets

if __name__ == '__main__':
    codes = set(map(str, read_card_codes_from_cdb(root / 'cards.cdb')))
    target = root / 'knowledge_base.json'
    parser = YGOProLuaParser(script_dir=str(root / 'script'))
    parser.run_batch(output_file=str(target), clear_existing=False, remote_url=None)
    knowledge = json.loads(target.read_text(encoding='utf-8'))
    temporary = target.with_suffix('.json.tmp')
    with temporary.open('w', encoding='utf-8') as stream:
        json.dump({code: data for code, data in knowledge.items() if code in codes},
                  stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    temporary.replace(target)
    CodeSemanticEmbedder().generate_embeddings(
        kb_file=str(target), output_file=str(root / 'code_embeddings.npy')
    )
    ensure_static_semantic_assets(root)
