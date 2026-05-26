from __future__ import annotations

import argparse
from pathlib import Path

from bridge_cnot.experiment import RunConfig, run_all, save_outputs, summarize_vs_baseline


def parse_layout_arg(raw: str | None) -> tuple[int, ...] | None:
    if raw is None:
        return None
    items = [part.strip() for part in raw.split(",")]
    if not items or any(part == "" for part in items):
        raise ValueError("Layout must be a comma-separated list such as 2,0,1,3.")
    return tuple(int(part) for part in items)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare bridge-aware hardware CNOT rewrite against Qiskit SABRE on small benchmarks."
    )
    parser.add_argument("--max-window", type=int, default=6, help="Max local window size for GF(2) resynthesis.")
    parser.add_argument("--max-bridge-depth", type=int, default=10, help="Max BFS depth for synthesizing a non-neighbor CX on a path.")
    parser.add_argument("--seed", type=int, default=7, help="Qiskit transpiler seed for SABRE.")
    parser.add_argument("--no-auto-sabre", action="store_true", help="Disable SABRE layout+routing baseline and keep only fixed-layout SABRE.")
    parser.add_argument(
        "--placement-candidates",
        type=int,
        default=0,
        help="Number of static placement candidates to evaluate when our method searches layout internally; 0 means auto.",
    )
    parser.add_argument(
        "--layout-refine-rounds",
        type=int,
        default=3,
        help="Number of alternating layout-rewrite refinement rounds for our method.",
    )
    parser.add_argument(
        "--layout-neighbor-limit",
        type=int,
        default=12,
        help="How many neighboring layouts to consider per refinement round.",
    )
    parser.add_argument(
        "--layout-seed-limit",
        type=int,
        default=6,
        help="How many initial layout seeds to carry into alternating refinement.",
    )
    parser.add_argument(
        "--fixed-layout",
        type=str,
        default=None,
        help="Comma-separated logical->physical layout for fixed-layout runs, e.g. 2,0,1,3.",
    )
    parser.add_argument("--out", type=str, default="results", help="Output directory for CSV results.")
    args = parser.parse_args()

    try:
        fixed_layout = parse_layout_arg(args.fixed_layout)
    except ValueError as exc:
        parser.error(str(exc))

    config = RunConfig(
        max_window=args.max_window,
        max_bridge_depth=args.max_bridge_depth,
        seed=args.seed,
        include_auto_sabre=not args.no_auto_sabre,
        fixed_layout=fixed_layout,
        placement_candidates=args.placement_candidates,
        layout_refine_rounds=args.layout_refine_rounds,
        layout_neighbor_limit=args.layout_neighbor_limit,
        layout_seed_limit=args.layout_seed_limit,
    )

    df = run_all(config)
    out_dir = Path(args.out)
    save_outputs(df, out_dir)

    print("\n=== Raw results ===")
    print(df.to_string(index=False))

    print("\n=== Summary: ours vs SABRE fixed-layout ===")
    summary = summarize_vs_baseline(df)
    print(summary.to_string(index=False))

    print(f"\nSaved CSV files to: {out_dir.resolve()}")
    print("- raw_results.csv")
    print("- summary_vs_sabre_fixed.csv")


if __name__ == "__main__":
    main()
