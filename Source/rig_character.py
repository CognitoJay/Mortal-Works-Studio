"""Command-line example for the Mortal Works Studio body and face fitters."""
import argparse
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help="Neutral, self-contained GLB")
    parser.add_argument("output", type=Path, help="A new directory for this fit")
    parser.add_argument("--mode", choices=["body", "face", "both"], default="both")
    parser.add_argument("--profile", choices=["auto", "human", "animal", "robot", "monster"], default="auto")
    args = parser.parse_args()
    model = args.model.resolve()
    output = args.output.resolve()
    if not model.is_file() or model.suffix.lower() != ".glb":
        parser.error("Pass an existing GLB character file.")
    if output.exists():
        parser.error("Choose a new output directory to keep earlier fits intact.")

    sys.path.insert(0, str(Path(__file__).resolve().parent / "Engine"))
    from rig import process

    report = process(model, output, mode=args.mode, clearance=True, profile=args.profile)
    if not report.get("glb"):
        parser.exit(1, f"No model was exported. Review {output / 'fit.json'}\n")
    print("Model", output / report["glb"])
    print("Report", output / "fit.json")


if __name__ == "__main__":
    main()