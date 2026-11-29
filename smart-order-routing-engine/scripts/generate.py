"""Write a deterministic, wholly synthetic SOR_SCENARIO 1 tape to stdout."""
import argparse
import random


def generate(seed, case):
    if not 0 <= seed <= 2**32 - 1:
        raise ValueError("seed must fit in an unsigned 32-bit integer")
    rng = random.Random(seed)
    sizes = [550 - 10 * rng.randrange(5), 400 - 10 * rng.randrange(5),
             330 + 10 * rng.randrange(5)]
    names = ("ALPHA", "BRAVO", "CHARLIE")
    sell = case == "stress" and seed % 2 == 1
    lines = ["SOR_SCENARIO 1", f"meta {case} {seed} 1736173800000 synthetic",
             f"parent TEST {'sell' if sell else 'buy'} 1000 {999800 if sell else 1000100} 30"]
    for name, size in zip(names, sizes):
        lines.append(f"quote 0 {name} 999900 500 1000000 {size}")
    if case == "outage":
        lines.extend(["status 1 CHARLIE down", "quote 2 BRAVO 999900 500 1000000 200",
                      "status 10 CHARLIE up", "quote 11 CHARLIE 999900 500 1000000 350"])
    elif case == "stress":
        for t in sorted(rng.randrange(1, 32) for _ in range(18)):
            name = rng.choice(names)
            if rng.randrange(4) == 0:
                lines.append(f"status {t} {name} {rng.choice(('up', 'down'))}")
            else:
                bid = 999900 + rng.choice((-150, -50, 0, 50, 150))
                lines.append(f"quote {t} {name} {bid} {rng.randrange(501)} "
                             f"{bid + 100} {rng.randrange(501)}")
    elif case != "demo":
        raise ValueError(f"unknown scenario {case}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--case", choices=("demo", "outage", "stress"), default="demo")
    args = parser.parse_args()
    print(generate(args.seed, args.case), end="")
