from __future__ import annotations

import argparse
from pathlib import Path

from bridge_cnot.excel_compare import fill_excel_medium_scale, fill_excel_rows, fill_excel_small_scale


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fill rows in the baseline comparison workbook using PyQPanda, Qiskit, and the local rewrite method."
    )
    parser.add_argument(
        "--workbook",
        type=str,
        default="量子比特路由_baseline对比_简版_三种拓扑.xlsx",
        help="Target Excel workbook path.",
    )
    parser.add_argument(
        "--out",
        type=str,
        default="results_excel_small",
        help="Directory for CSV exports.",
    )
    parser.add_argument(
        "--section",
        type=str,
        choices=["small", "medium", "all"],
        default="small",
        help="Which worksheet row block to fill.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=7,
        help="Qiskit transpiler seed.",
    )
    args = parser.parse_args()

    if args.section == "small":
        df = fill_excel_small_scale(
            workbook_path=Path(args.workbook),
            out_dir=Path(args.out),
            seed=args.seed,
        )
    elif args.section == "medium":
        df = fill_excel_medium_scale(
            workbook_path=Path(args.workbook),
            out_dir=Path(args.out),
            seed=args.seed,
        )
    else:
        df = fill_excel_rows(
            workbook_path=Path(args.workbook),
            row_start=2,
            row_end=41,
            out_dir=Path(args.out),
            seed=args.seed,
        )

    print(df.to_string(index=False))
    print(f"\nWorkbook updated: {Path(args.workbook).resolve()}")
    if args.section == "small":
        csv_name = "excel_rows_2_21.csv"
    elif args.section == "medium":
        csv_name = "excel_rows_22_41.csv"
    else:
        csv_name = "excel_rows_2_41.csv"
    print(f"CSV summary saved to: {(Path(args.out) / csv_name).resolve()}")


if __name__ == "__main__":
    main()
