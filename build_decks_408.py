"""Evolve legal 408 decks using paired games against frozen policies."""
import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import random

from arena_benchmark import hash_file, make_paired_deal
from card_vocab import get_default_card_vocabulary
from deck_utils import (ArenaDeckPair, ArenaDeckPick, Deck, is_deck_compatible,
                        load_deck, missing_card_scripts)
from format408.runtime import ROOT, card_catalog, check_deck, limits


def signature(deck):
    return tuple(tuple(sorted(getattr(deck, section))) for section in ("main", "extra"))


def legal_cards():
    _, aliases, types = card_catalog(ROOT / "cards.cdb")
    vocabulary = get_default_card_vocabulary(ROOT / "card_vocab.json")
    missing = missing_card_scripts()
    available = {"main": [], "extra": []}
    for code, card_type in sorted(types.items()):
        if (aliases.get(code, code) != code or not limits().get(code, 3)
                or card_type & 0x4000 or code in missing or not vocabulary.contains(code)):
            continue
        section = "extra" if card_type & 0x40 else "main"
        available[section].append(code)
    return available, aliases


def mutate(parent, available, aliases, rng):
    child = deepcopy(parent)
    child.side.clear()
    if not child.main:
        child.main = rng.sample(available["main"], 40)
        return child

    section = rng.choices(["main", "extra"], weights=[9, 1])[0]
    cards = getattr(child, section)
    lower, upper = (40, 60) if section == "main" else (0, 15)
    actions = []
    if cards:
        actions.append("replace")
    if len(cards) > lower:
        actions.append("remove")
    if len(cards) < upper:
        actions.append("add")
    action = rng.choice(actions)
    if action in ("remove", "replace"):
        removed = cards.pop(rng.randrange(len(cards)))
    else:
        removed = None
    if action in ("add", "replace"):
        counts = Counter(aliases.get(code, code) for code in child.main + child.extra)
        options = [code for code in available[section]
                   if code != removed and counts[code] < limits().get(code, 3)]
        cards.append(rng.choice(options))
    return child


def read_deck(path):
    deck = load_deck(path.parent, path.stem)
    if not is_deck_compatible(deck, include_side=True):
        raise ValueError(f"无法使用 {path}: {getattr(deck, 'legality_error', None) or '卡片或脚本不兼容'}")
    return deck


def write_deck(path, deck):
    with path.open("x", encoding="utf-8") as f:
        for header, section in (("#main", "main"), ("#extra", "extra"), ("!side", "side")):
            f.write(header + "\n")
            for code in getattr(deck, section):
                f.write(f"{code}\n")


def pick(deck):
    return ArenaDeckPick("deck", "408", "408", deck.name, deck, "")


def score(arena, deck, rivals, seeds):
    games = []
    for rival in rivals:
        pair = ArenaDeckPair(pick(deck), pick(rival))
        for seed in seeds:
            cards = [{part: sorted(getattr(d, part)) for part in ("main", "extra")}
                     for d in (deck, rival)]
            deal = make_paired_deal(*cards, seed)
            block = []
            for swapped in (False, True):
                winner, reason, fallbacks = arena.run_duel(
                    deck_pair=pair, duel_seed=seed, swap_model_seats=swapped, deal=deal)
                block.append(dict(rival=rival.name, seed=seed, swapped=swapped, winner=winner,
                                  reason=reason, fallbacks=fallbacks))
            valid = all(g["winner"] in (0, 1, 2) and g["reason"] >= 0
                        and not g["fallbacks"] for g in block)
            for game in block:
                game["paired_valid"] = valid
            games.extend(block)
    # Count incomplete pairs as zero points for selection, so they cannot improve the score.
    points = sum({0: 1, 1: 0, 2: .5}[g["winner"]] for g in games if g["paired_valid"])
    return points / len(games), games


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", type=Path, required=True, help="candidate deck pilot .pth")
    parser.add_argument("--opponent", type=Path, required=True, help="frozen opponent .pth")
    parser.add_argument("--rival-deck", type=Path, action="append", required=True)
    parser.add_argument("--seed-deck", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, required=True, help="new directory outside active deck pool")
    parser.add_argument("--device", choices=("cpu", "auto", "cuda"), default="auto")
    parser.add_argument("--seed", type=int, default=408)
    parser.add_argument("--population", type=int, default=8)
    parser.add_argument("--generations", type=int, default=3)
    parser.add_argument("--pairs", type=int, default=2, help="two-seat deals per rival and generation")
    parser.add_argument("--evaluate-only", action="store_true", help="score the supplied seed decks without mutations")
    args = parser.parse_args()
    if min(args.population, args.generations, args.pairs) < 1:
        parser.error("population, generations and pairs must be positive")
    if args.evaluate_only and not args.seed_deck:
        parser.error("--evaluate-only requires --seed-deck")
    if not args.evaluate_only and len(args.seed_deck) > args.population:
        parser.error("seed decks exceed population")
    rivals = [read_deck(p) for p in args.rival_deck]
    population = [read_deck(p) for p in args.seed_deck]
    if args.evaluate_only:
        args.generations = 1
    else:
        available, aliases = legal_cards()
        for deck in population:
            deck.side.clear()

    from model_versus import ModelArena
    import torch

    hashes = {key: hash_file(getattr(args, key)) for key in ("pilot", "opponent")}
    args.output.mkdir(parents=True, exist_ok=False)
    metadata = vars(args).copy()
    metadata["checkpoint_sha256"] = hashes
    metadata["rival_sha256"] = [hash_file(path) for path in args.rival_deck]
    metadata["seed_deck_sha256"] = [hash_file(path) for path in args.seed_deck]
    (args.output / "config.json").write_text(json.dumps(metadata, default=str, indent=2), encoding="utf-8")
    arena = ModelArena(str(args.pilot), str(args.opponent), device=args.device)
    rng = random.Random(args.seed)
    deal_rng = random.Random(f"408-builder-deals/{args.seed}")
    for generation in range(1, args.generations + 1):
        if not args.evaluate_only:
            parents = population or [Deck()]
            seen = {signature(deck) for deck in population}
            while len(population) < args.population:
                deck = mutate(rng.choice(parents), available, aliases, rng)
                key = signature(deck)
                if key not in seen:
                    check_deck(deck)
                    seen.add(key)
                    population.append(deck)
        seeds = deal_rng.sample(range(1, 2**31), args.pairs)
        ranked = []
        folder = args.output / f"generation-{generation:03d}"
        folder.mkdir()
        with torch.inference_mode(), (folder / "results.jsonl").open("x", encoding="utf-8") as report:
            for index, deck in enumerate(population, 1):
                deck.name = f"g{generation:03d}-{index:04d}"
                write_deck(folder / f"{deck.name}.ydk", deck)
                points, games = score(arena, deck, rivals, seeds)
                valid = sum(g["paired_valid"] for g in games)
                report.write(json.dumps(dict(deck=deck.name, score=points, valid=valid, games=games)) + "\n")
                report.flush()
                print(f"{deck.name} score={points:.3f}, valid={valid}/{len(games)}", flush=True)
                if valid:
                    ranked.append((points, valid, deck))
        ranked.sort(key=lambda row: row[:2], reverse=True)
        if not ranked:
            raise RuntimeError(f"generation {generation}: no valid paired games, see {folder}")
        population = [row[2] for row in ranked[:max(1, len(ranked) // 4)]]
        write_deck(folder / "best.ydk", population[0])


if __name__ == "__main__":
    main()
