"""One-command rebuild tool for teammates: regenerate all 4 figures and the Final Report (.docx)
from either updated WEKA .txt logs OR a custom edited JSON results file.

Usage examples:
  1) Rebuild from updated WEKA .txt logs in results/full_20k/:
       python scripts/rebuild_all.py

  2) Rebuild figures + Word report from your own edited JSON numbers (no WEKA logs required):
       copy results\\full_20k\\all_results_compiled.json my_results.json
       # edit numbers in my_results.json
       python scripts/rebuild_all.py --from-json my_results.json --out Final_Report_Custom.docx

  3) Use your own custom PNG figures (fig1..fig4.png) + custom JSON without redrawing plots:
       python scripts/rebuild_all.py --from-json my_results.json --figures path/to/figs --skip-plots --out Final_Report_Custom.docx
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import analyze_and_plot
import build_final_report_20k


def rebuild(
    from_json: Path | None,
    figures_dir: Path,
    out_docx: Path,
    infogain_txt: Path,
    skip_plots: bool,
) -> None:
    figures_dir.mkdir(parents=True, exist_ok=True)
    analyze_and_plot.FIG_DIR = figures_dir

    if from_json is None:
        # Mode 1: Parse WEKA .txt logs -> compile JSON -> plot -> build docx
        compiled = analyze_and_plot.compile_all_results()
        compiled["error_analysis_2023"] = analyze_and_plot.run_error_analysis()
        json_path = Path("results/full_20k/all_results_compiled.json")
        json_path.write_text(json.dumps(compiled, indent=2), encoding="utf-8")
        print(f"[1/3] Compiled WEKA logs -> {json_path}")
    else:
        # Mode 2: Load custom teammate JSON directly
        json_path = from_json
        compiled = json.loads(json_path.read_text(encoding="utf-8"))
        print(f"[1/3] Loaded custom results JSON -> {json_path}")

    if not skip_plots:
        rf500 = next(
            (r for r in compiled["main"] if "RandomForest" in r["classifier"] and "Top-500" in r["feature_set"]),
            max(compiled["main"], key=lambda r: r["accuracy_pct"]),
        )
        n_total = compiled["dataset_stats"]["sample_total"]
        analyze_and_plot.plot_fig1(compiled["dataset_stats"])
        analyze_and_plot.plot_fig2(compiled["main"])
        analyze_and_plot.plot_fig3(rf500, f"{rf500['classifier']} + {rf500['feature_set']} (N = {n_total:,}, 10-Fold CV)")
        analyze_and_plot.plot_fig4(compiled)
        print(f"[2/3] Generated 4 figures in {figures_dir}")
    else:
        print(f"[2/3] Skipped plotting (using existing figures in {figures_dir})")

    build_final_report_20k.build_report(
        compiled_json=json_path,
        fig_dir=figures_dir,
        output_docx=out_docx,
        infogain_txt=infogain_txt,
    )
    print(f"[3/3] Done -> {out_docx.resolve()}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Regenerate charts and COM4569 Final Report (.docx) from WEKA logs or custom JSON."
    )
    parser.add_argument(
        "--from-json",
        type=Path,
        default=None,
        help="Optional path to a custom edited results JSON (same schema as results/full_20k/all_results_compiled.json).",
    )
    parser.add_argument(
        "--figures",
        type=Path,
        default=Path("results/figures"),
        help="Directory where fig1..fig4.png are saved/read (default: results/figures).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("COM4569-CMP4569-Final_Report.docx"),
        help="Output Word report path (default: COM4569-CMP4569-Final_Report.docx).",
    )
    parser.add_argument(
        "--infogain",
        type=Path,
        default=Path("results/full_20k/infogain_top25_20k.txt"),
        help="Optional WEKA InfoGain .txt file for Table 4.",
    )
    parser.add_argument(
        "--skip-plots",
        action="store_true",
        help="Do not redraw figures; embed existing PNGs from --figures directly.",
    )
    args = parser.parse_args()
    rebuild(
        from_json=args.from_json,
        figures_dir=args.figures,
        out_docx=args.out,
        infogain_txt=args.infogain,
        skip_plots=args.skip_plots,
    )


if __name__ == "__main__":
    main()
