import argparse
import collections
import json
import statistics

import run


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True)
    args = ap.parse_args()
    with open(args.cases, encoding="utf-8") as f:
        cases = [json.loads(line) for line in f if line.strip()]

    n = len(cases)
    over = under = covered = emi_wrong = 0
    thin, full = [], []
    by_kind = collections.defaultdict(lambda: [0, 0, 0, 0])  # cases, over, under, not covered
    problems = []

    for c in cases:
        stable, lower, emi, max_emi = run.estimate(c)
        truth = c["truth"]
        t = truth["true_monthly_income"]
        kind = c["case_id"].split("-")[1]

        is_over = max_emi > 0.4 * t
        is_under = max_emi < 0.2 * t
        is_cov = t >= lower
        over += is_over
        under += is_under
        covered += is_cov
        if abs(emi - truth["existing_emi"]) > 1:
            emi_wrong += 1

        row = by_kind[kind]
        row[0] += 1
        row[1] += is_over
        row[2] += is_under
        row[3] += (not is_cov)

        err = abs(stable - t) / t
        if c["months_available"] <= 2:
            thin.append(err)
        elif c["months_available"] >= 5:
            full.append(err)
        if is_over or not is_cov:
            problems.append((c["case_id"], c["months_available"], round(stable / t, 2)))

    coverage = covered / n
    degradation = 0
    if thin and full:
        degradation = max(0, statistics.mean(thin) - statistics.mean(full) - 0.10)
    score = max(0, 100 - 300 * over / n - 100 * under / n
                - 100 * max(0, 0.90 - coverage) - 100 * degradation)

    print(f"cases: {n}")
    print(f"SCORE: {score:.1f} / 100")
    print(f"over-lend {over / n:.3f} | under-lend {under / n:.3f} | "
          f"coverage {coverage:.3f} | degradation {degradation:.3f}")
    print(f"existing EMI wrong in {emi_wrong} of {n} cases")
    print("\nby type (cases, over-lent, under-lent, lower bound too high):")
    for kind, r in sorted(by_kind.items()):
        print(f"  {kind:11s} {r[0]:4d} {r[1]:5d} {r[2]:5d} {r[3]:5d}")
    print("\nfirst problem cases (id, months, estimate / truth):")
    for p in problems[:10]:
        print("  ", p)


if __name__ == "__main__":
    main()