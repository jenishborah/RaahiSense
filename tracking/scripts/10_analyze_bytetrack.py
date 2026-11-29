
"""
RaahiSense - ByteTrack analysis across all IDD Multimodal splits.

Reads existing ByteTrack tracking_results.csv files.
Does not run detection or tracking again.
"""

from pathlib import Path
import pandas as pd


# ---------------------------------------------------------
# PATHS
# ---------------------------------------------------------

# tracking/scripts/10_analyze_bytetrack.py
REPO_ROOT = Path(__file__).resolve().parents[2]

RESULTS_ROOT = Path(
    "C:\\RaahiSense_Test_Evaluation\\results\\tracking\\bytetrack"
)

OUTPUT_DIR = (
    REPO_ROOT
    / "reports"
    / "phase2_tracking"
    / "tracker_comparison"
)

OUTPUT_FILE = OUTPUT_DIR / "bytetrack_all_splits_analysis.csv"


# ---------------------------------------------------------
# ANALYSIS
# ---------------------------------------------------------

def analyze_split(csv_path):

    df = pd.read_csv(csv_path)

    if df.empty:
        print(f"Skipping empty file: {csv_path}")
        return None

    required_columns = {
        "track_id",
        "frame_order",
        "class_name"
    }

    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(
            f"Missing columns in {csv_path}: {sorted(missing_columns)}"
        )

    sequence = csv_path.parent.parent.name
    split = csv_path.parent.name

    track_lengths = (
        df.groupby("track_id")["frame_order"]
        .nunique()
    )

    tracks_per_frame = (
        df.groupby("frame_order")["track_id"]
        .nunique()
    )

    return {
        "sequence": sequence,
        "split": split,
        "frames": int(df["frame_order"].nunique()),
        "track_observations": int(len(df)),
        "unique_track_ids": int(df["track_id"].nunique()),
        "mean_tracks_per_frame": round(
            tracks_per_frame.mean(), 2
        ),
        "longest_track_frames": int(track_lengths.max()),
        "mean_track_length": round(
            track_lengths.mean(), 2
        ),
        "classes": int(df["class_name"].nunique())
    }


# ---------------------------------------------------------
# MAIN
# ---------------------------------------------------------

def main():

    if not RESULTS_ROOT.exists():
        raise FileNotFoundError(
            f"ByteTrack results directory not found: {RESULTS_ROOT}"
        )

    csv_files = sorted(
        RESULTS_ROOT.glob("*/**/tracking_results.csv")
    )

    if not csv_files:
        raise FileNotFoundError(
            f"No tracking_results.csv files found under: {RESULTS_ROOT}"
        )

    records = []

    print("=" * 72)
    print("RAAHISENSE - BYTETRACK SPLIT ANALYSIS")
    print("=" * 72)

    print(f"Input: {RESULTS_ROOT}")
    print(f"CSV files found: {len(csv_files)}")

    for csv_path in csv_files:

        print(f"Analyzing: {csv_path.parent.parent.name}/{csv_path.parent.name}")

        record = analyze_split(csv_path)

        if record is not None:
            records.append(record)

    if not records:
        raise ValueError(
            "No valid ByteTrack results were available for analysis."
        )

    summary = pd.DataFrame(records)

    # Stable sequence/split ordering.
    sequence_order = {"d0": 0, "d1": 1, "d2": 2}
    split_order = {"train": 0, "val": 1, "test": 2}

    summary["_sequence_order"] = (
        summary["sequence"].map(sequence_order).fillna(99)
    )

    summary["_split_order"] = (
        summary["split"].map(split_order).fillna(99)
    )

    summary = (
        summary.sort_values(
            ["_sequence_order", "_split_order"]
        )
        .drop(columns=["_sequence_order", "_split_order"])
        .reset_index(drop=True)
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    summary.to_csv(
        OUTPUT_FILE,
        index=False
    )

    print("\n" + "=" * 72)
    print("BYTETRACK ANALYSIS")
    print("=" * 72)

    print(summary.to_string(index=False))

    print("\nSaved:", OUTPUT_FILE)

    print("\nAnalysis totals:")
    print("Splits analyzed:", len(summary))
    print(
        "Total track observations:",
        f"{summary['track_observations'].sum():,}"
    )
    print(
        "Total frames across splits:",
        f"{summary['frames'].sum():,}"
    )

    print(
        "\nNote: Unique track IDs are split-local. "
        "Do not sum them as globally unique identities."
    )


if __name__ == "__main__":
    main()
