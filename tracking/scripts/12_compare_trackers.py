from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont


# ============================================================
# DEFAULT PATHS
# ============================================================

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EXPERIMENT_ROOT = Path(r"C:\RaahiSense_Test_Evaluation")

SEQUENCES = ("d0", "d1", "d2")
SPLITS = ("train", "val", "test")
SELECTED_FRAME_COUNT = 5
PANEL_WIDTH = 960

REQUIRED_TRACK_COLUMNS = {"frame_order", "track_id", "class_name"}


def parse_args():
    parser = argparse.ArgumentParser(
        description=(
            "Compare saved ByteTrack and BoT-SORT results. "
            "This script does not run detection or tracking."
        )
    )
    parser.add_argument(
        "--experiment-root",
        type=Path,
        default=DEFAULT_EXPERIMENT_ROOT,
        help="Original experiment root containing dataset/ and results/.",
    )
    parser.add_argument(
        "--reports-output",
        type=Path,
        default=REPO_ROOT / "reports" / "phase2_tracking" / "tracker_comparison",
        help="Directory for comparison CSV and JSON reports.",
    )
    parser.add_argument(
        "--visuals-output",
        type=Path,
        default=REPO_ROOT / "results" / "phase2_tracking" / "visualizations",
        help="Directory for comparison charts and selected visualizations.",
    )
    parser.add_argument(
        "--skip-image-panels",
        action="store_true",
        help="Generate reports and charts without four-panel images/contact sheets.",
    )
    return parser.parse_args()


def load_json(path: Path):
    if not path.is_file():
        raise FileNotFoundError(f"Missing JSON summary: {path}")
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def load_font(size=24):
    candidates = (
        "C:/Windows/Fonts/arial.ttf",
        "arial.ttf",
    )
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def build_paths(experiment_root: Path):
    results_root = experiment_root / "results"
    return {
        "detection_root": results_root / "full_detection",
        "bytetrack_root": results_root / "tracking" / "bytetrack",
        "botsort_root": results_root / "tracking" / "botsort",
        "dataset_root": experiment_root / "dataset" / "idd_multimodal" / "primary",
    }


TRACKER_NAMES = ("ByteTrack", "BoT-SORT")


def tracker_root(paths, tracker_name):
    return paths["bytetrack_root"] if tracker_name == "ByteTrack" else paths["botsort_root"]


def tracker_summary_path(paths, tracker_name):
    root = tracker_root(paths, tracker_name)
    filename = "bytetrack_summary.json" if tracker_name == "ByteTrack" else "botsort_summary.json"
    return root / filename


def get_split_summary(summary, sequence, split):
    for item in summary.get("split_summaries", []):
        if item.get("sequence") == sequence and item.get("split") == split:
            return item
    raise ValueError(f"Missing {sequence}/{split} entry in tracker summary.")


def load_tracking_csv(paths, tracker_name, sequence, split):
    path = tracker_root(paths, tracker_name) / sequence / split / "tracking_results.csv"
    if not path.is_file():
        raise FileNotFoundError(f"Missing tracking CSV: {path}")

    df = pd.read_csv(path)
    missing = REQUIRED_TRACK_COLUMNS - set(df.columns)
    if missing:
        raise ValueError(f"{path} is missing required columns: {sorted(missing)}")
    if df.empty:
        raise ValueError(f"Tracking CSV is empty: {path}")

    df["frame_order"] = pd.to_numeric(df["frame_order"], errors="coerce")
    df["track_id"] = pd.to_numeric(df["track_id"], errors="coerce")
    df = df.dropna(subset=["frame_order", "track_id"]).copy()
    df["frame_order"] = df["frame_order"].astype(int)
    df["track_id"] = df["track_id"].astype(int)
    df["class_name"] = df["class_name"].astype(str)
    return df


# ============================================================
# TRACK-LEVEL AND SPLIT-LEVEL METRICS
# ============================================================

def calculate_track_metrics(df, tracker_name, sequence, split):
    records = []

    # Track IDs are local to each independently processed split.
    for track_id, group in df.groupby("track_id", sort=False):
        frames = np.sort(group["frame_order"].dropna().unique())
        if len(frames) == 0:
            continue

        differences = np.diff(frames)
        observed_frames = int(len(frames))
        lifespan = int(frames[-1] - frames[0] + 1)
        segments = 1 + int(np.sum(differences > 1))
        gap_frames = max(0, lifespan - observed_frames)

        class_values = group["class_name"].dropna()
        class_name = class_values.mode().iloc[0] if not class_values.empty else "unknown"

        records.append({
            "tracker": tracker_name,
            "sequence": sequence,
            "split": split,
            "track_id": int(track_id),
            "class_name": class_name,
            "observed_frames": observed_frames,
            "lifespan_frames": lifespan,
            "segment_count": segments,
            "fragmentation_proxy": segments - 1,
            "gap_frames": gap_frames,
            "first_frame": int(frames[0]),
            "last_frame": int(frames[-1]),
            "track_observations": int(len(group)),
        })

    return pd.DataFrame(records)


def calculate_split_metrics(df, track_metrics, tracker_name, sequence, split, summary_item):
    tracks_per_observed_frame = df.groupby("frame_order")["track_id"].nunique()
    total_frames = int(summary_item["frames_processed"])
    total_observations = int(len(df))
    unique_ids = int(df["track_id"].nunique())

    return {
        "tracker": tracker_name,
        "sequence": sequence,
        "split": split,
        "frames_processed": total_frames,
        "frames_with_tracks": int(summary_item["frames_with_tracks"]),
        "track_observations": total_observations,
        "unique_track_ids": unique_ids,
        "mean_tracks_per_frame": (
            float(tracks_per_observed_frame.mean())
            if not tracks_per_observed_frame.empty else 0.0
        ),
        "mean_track_lifespan_frames": (
            float(track_metrics["lifespan_frames"].mean())
            if not track_metrics.empty else 0.0
        ),
        "median_track_lifespan_frames": (
            float(track_metrics["lifespan_frames"].median())
            if not track_metrics.empty else 0.0
        ),
        "longest_track_lifespan_frames": (
            int(track_metrics["lifespan_frames"].max())
            if not track_metrics.empty else 0
        ),
        "mean_fragmentation_proxy_per_track": (
            float(track_metrics["fragmentation_proxy"].mean())
            if not track_metrics.empty else 0.0
        ),
        "total_gap_frames_across_tracks": (
            int(track_metrics["gap_frames"].sum())
            if not track_metrics.empty else 0
        ),
        "wall_clock_seconds": float(summary_item["wall_clock_seconds"]),
        "wall_clock_fps": float(summary_item["wall_clock_fps"]),
        "mean_frame_processing_ms": float(summary_item["mean_frame_processing_ms"]),
    }


# ============================================================
# FOUR-PANEL VISUALIZATIONS
# ============================================================

def resize_to_width(image, width):
    height = int(image.height * width / image.width)
    return image.resize((width, height), Image.Resampling.LANCZOS)


def create_four_panel(paths, visual_root, sequence, split, filename, frame_order):
    original_path = (
        paths["dataset_root"] / sequence / "leftCamImgs" / filename
    )
    detection_path = (
        paths["detection_root"] / sequence / split / "annotated" / filename
    )
    tracker_filename = f"{frame_order:07d}.jpg"

    bytetrack_path = (
        paths["bytetrack_root"] / sequence / split
        / "annotated_frames" / tracker_filename
    )
    botsort_path = (
        paths["botsort_root"] / sequence / split
        / "annotated_frames" / tracker_filename
    )

    image_paths = (
        ("Original image", original_path),
        ("YOLOv8s detection", detection_path),
        ("ByteTrack", bytetrack_path),
        ("BoT-SORT", botsort_path),
    )

    missing = [str(path) for _, path in image_paths if not path.is_file()]
    if missing:
        raise FileNotFoundError(
            "Required image(s) for four-panel visualization are missing:\n"
            + "\n".join(missing)
            + "\nUse --skip-image-panels to generate reports and charts only."
        )

    images = []
    for label, path in image_paths:
        with Image.open(path) as source:
            image = resize_to_width(source.convert("RGB"), PANEL_WIDTH)
        images.append((label, image))

    panel_height = images[0][1].height
    header_height = 55
    gap = 18
    canvas_width = PANEL_WIDTH * 2 + gap
    canvas_height = (panel_height + header_height) * 2 + gap

    canvas = Image.new("RGB", (canvas_width, canvas_height), "white")
    draw = ImageDraw.Draw(canvas)
    font = load_font(25)
    small_font = load_font(18)

    positions = (
        (0, 0),
        (PANEL_WIDTH + gap, 0),
        (0, panel_height + header_height + gap),
        (PANEL_WIDTH + gap, panel_height + header_height + gap),
    )

    for (label, image), (x, y) in zip(images, positions):
        draw.text((x + 10, y + 12), label, fill="black", font=font)
        canvas.paste(image, (x, y + header_height))

    title = (
        f"RaahiSense | {sequence}/{split} | "
        f"Frame order: {frame_order} | Dataset frame: {filename}"
    )
    draw.text((10, canvas_height - 1), title, fill="black", font=small_font)

    output_dir = visual_root / "four_panel" / sequence / split
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"frame_{frame_order:06d}_comparison.jpg"
    canvas.save(output_path, quality=92)
    return output_path


def create_contact_sheet(visual_root, sequence, split, image_paths):
    if not image_paths:
        return None

    thumbnails = []
    for path in image_paths:
        with Image.open(path) as image:
            thumb = image.convert("RGB")
        thumb.thumbnail((640, 400), Image.Resampling.LANCZOS)
        thumbnails.append(thumb)

    columns = 2
    rows = math.ceil(len(thumbnails) / columns)
    cell_width = 660
    cell_height = 430
    sheet = Image.new("RGB", (columns * cell_width, rows * cell_height), "white")
    draw = ImageDraw.Draw(sheet)
    font = load_font(20)

    for index, (thumb, path) in enumerate(zip(thumbnails, image_paths)):
        x = (index % columns) * cell_width
        y = (index // columns) * cell_height
        draw.text((x + 10, y + 5), path.name, fill="black", font=font)
        sheet.paste(thumb, (x + 10, y + 35))

    output_dir = visual_root / "contact_sheets" / sequence
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{sequence}_{split}_contact_sheet.jpg"
    sheet.save(output_path, quality=90)
    return output_path


# ============================================================
# CHARTS
# ============================================================

def save_bar_chart(data, x_column, y_column, title, ylabel, output_path):
    pivot = data.pivot(index=x_column, columns="tracker", values=y_column)
    ax = pivot.plot(kind="bar", figsize=(12, 6), width=0.8)
    ax.set_title(title)
    ax.set_xlabel(x_column)
    ax.set_ylabel(ylabel)
    ax.tick_params(axis="x", rotation=0)
    ax.legend(title="Tracker")
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    plt.savefig(output_path, dpi=200)
    plt.close()


def create_charts(split_df, track_df, class_df, chart_root):
    chart_root.mkdir(parents=True, exist_ok=True)

    charts = [
        ("track_observations", "Track Observations by Split",
         "Track-box observations", "01_track_observations_by_split.png"),
        ("unique_track_ids", "Unique Track IDs by Split",
         "Unique IDs within each split", "02_unique_track_ids_by_split.png"),
        ("wall_clock_fps", "Processing Throughput by Split",
         "Frames per second", "03_fps_by_split.png"),
        ("mean_track_lifespan_frames", "Mean Track Lifespan by Split",
         "Frames", "04_mean_track_lifespan.png"),
        ("mean_fragmentation_proxy_per_track", "Mean Fragmentation Proxy by Split",
         "Segments minus one per track ID", "05_fragmentation_proxy.png"),
    ]

    for metric, title, ylabel, filename in charts:
        save_bar_chart(
            split_df, "split_label", metric, title, ylabel, chart_root / filename
        )

    class_pivot = class_df.pivot_table(
        index="class_name",
        columns="tracker",
        values="track_observations",
        aggfunc="sum",
        fill_value=0,
    )
    ax = class_pivot.plot(kind="bar", figsize=(13, 7), width=0.8)
    ax.set_title("Class-wise Track Observations")
    ax.set_xlabel("Road-user class")
    ax.set_ylabel("Track-box observations")
    ax.tick_params(axis="x", rotation=45)
    ax.legend(title="Tracker")
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    plt.savefig(chart_root / "06_classwise_observations.png", dpi=200)
    plt.close()

    plt.figure(figsize=(10, 6))
    lifespan_data = [
        track_df.loc[track_df["tracker"] == name, "lifespan_frames"].values
        for name in TRACKER_NAMES
    ]
    plt.boxplot(
        lifespan_data,
        tick_labels=list(TRACKER_NAMES),
        showfliers=False,
    )
    plt.title("Track Lifespan Distribution")
    plt.ylabel("Track lifespan (frames)")
    plt.xlabel("Tracker")
    plt.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    plt.savefig(chart_root / "07_track_lifespan_distribution.png", dpi=200)
    plt.close()


# ============================================================
# MAIN
# ============================================================

def main():
    args = parse_args()
    experiment_root = args.experiment_root.resolve()
    reports_root = args.reports_output.resolve()
    visuals_root = args.visuals_output.resolve()
    charts_root = visuals_root / "charts"

    paths = build_paths(experiment_root)
    reports_root.mkdir(parents=True, exist_ok=True)
    charts_root.mkdir(parents=True, exist_ok=True)

    print("=" * 68)
    print("RAAHISENSE - BYTETRACK VS BOt-SORT COMPARISON")
    print("=" * 68)
    print(f"Experiment inputs : {experiment_root}")
    print(f"Reports output    : {reports_root}")
    print(f"Visuals output    : {visuals_root}")
    print("Mode              : Analyse saved outputs only; no inference")

    summaries = {
        name: load_json(tracker_summary_path(paths, name))
        for name in TRACKER_NAMES
    }

    # Validate all required CSVs before starting analysis.
    for sequence in SEQUENCES:
        for split in SPLITS:
            for tracker_name in TRACKER_NAMES:
                csv_path = (
                    tracker_root(paths, tracker_name)
                    / sequence / split / "tracking_results.csv"
                )
                if not csv_path.is_file():
                    raise FileNotFoundError(f"Missing tracking CSV: {csv_path}")
                get_split_summary(summaries[tracker_name], sequence, split)

    split_records = []
    track_records = []
    class_records = []
    visual_count = 0

    for sequence in SEQUENCES:
        for split in SPLITS:
            print(f"\nProcessing {sequence}/{split}")
            split_visuals = []

            for tracker_name in TRACKER_NAMES:
                df = load_tracking_csv(paths, tracker_name, sequence, split)
                summary_item = get_split_summary(
                    summaries[tracker_name], sequence, split
                )
                track_metrics = calculate_track_metrics(
                    df, tracker_name, sequence, split
                )
                split_records.append(
                    calculate_split_metrics(
                        df, track_metrics, tracker_name,
                        sequence, split, summary_item
                    )
                )
                if not track_metrics.empty:
                    track_records.extend(track_metrics.to_dict("records"))

                class_counts = (
                    df.groupby("class_name")
                    .size()
                    .reset_index(name="track_observations")
                )
                for _, row in class_counts.iterrows():
                    class_records.append({
                        "tracker": tracker_name,
                        "sequence": sequence,
                        "split": split,
                        "class_name": row["class_name"],
                        "track_observations": int(row["track_observations"]),
                    })

                print(
                    f"  {tracker_name}: {len(df):,} observations | "
                    f"{df['track_id'].nunique():,} split-local IDs | "
                    f"{summary_item['wall_clock_fps']:.2f} FPS"
                )

            if args.skip_image_panels:
                continue

            detection_csv = (
                paths["detection_root"] / sequence / split / "detection_results.csv"
            )
            if not detection_csv.is_file():
                raise FileNotFoundError(f"Missing detection CSV: {detection_csv}")

            detection_df = pd.read_csv(detection_csv)
            required_detection_columns = {"frame_order", "image_path"}
            missing = required_detection_columns - set(detection_df.columns)
            if missing:
                raise ValueError(
                    f"{detection_csv} is missing columns: {sorted(missing)}"
                )

            frame_table = (
                detection_df[["frame_order", "image_path"]]
                .drop_duplicates("frame_order")
                .sort_values("frame_order")
                .reset_index(drop=True)
            )
            if frame_table.empty:
                raise ValueError(f"No frames found in {detection_csv}")

            selected_positions = np.linspace(
                0,
                len(frame_table) - 1,
                num=min(SELECTED_FRAME_COUNT, len(frame_table)),
                dtype=int,
            )

            for position in selected_positions:
                row = frame_table.iloc[int(position)]
                frame_order = int(row["frame_order"])
                filename = Path(str(row["image_path"])).name
                output_path = create_four_panel(
                    paths, visuals_root, sequence, split, filename, frame_order
                )
                split_visuals.append(output_path)
                visual_count += 1

            contact_path = create_contact_sheet(
                visuals_root, sequence, split, split_visuals
            )
            print(f"  Four-panel images: {len(split_visuals)}")
            if contact_path:
                print(f"  Contact sheet: {contact_path}")

    split_df = pd.DataFrame(split_records)
    track_df = pd.DataFrame(track_records)
    class_df = pd.DataFrame(class_records)

    if split_df.empty or track_df.empty or class_df.empty:
        raise RuntimeError("No comparison metrics were generated; check input CSVs.")

    split_df["split_label"] = split_df["sequence"] + "/" + split_df["split"]

    split_df.to_csv(reports_root / "tracker_split_comparison.csv", index=False)
    track_df.to_csv(reports_root / "track_lifespan_analysis.csv", index=False)
    class_df.to_csv(reports_root / "classwise_tracking_observations.csv", index=False)

    overall_records = []
    for tracker_name in TRACKER_NAMES:
        tracker_splits = split_df[split_df["tracker"] == tracker_name]
        tracker_tracks = track_df[track_df["tracker"] == tracker_name]

        total_frames = int(tracker_splits["frames_processed"].sum())
        total_observations = int(tracker_splits["track_observations"].sum())
        total_time = float(tracker_splits["wall_clock_seconds"].sum())

        overall_records.append({
            "tracker": tracker_name,
            "total_frames_processed": total_frames,
            "total_track_observations": total_observations,
            "sum_of_split_local_track_ids": int(
                tracker_splits["unique_track_ids"].sum()
            ),
            "total_wall_clock_seconds": total_time,
            "total_wall_clock_minutes": total_time / 60,
            "overall_wall_clock_fps": (
                total_frames / total_time if total_time > 0 else 0.0
            ),
            "mean_track_lifespan_frames": float(
                tracker_tracks["lifespan_frames"].mean()
            ),
            "median_track_lifespan_frames": float(
                tracker_tracks["lifespan_frames"].median()
            ),
            "mean_fragmentation_proxy_per_track": float(
                tracker_tracks["fragmentation_proxy"].mean()
            ),
        })

    overall_df = pd.DataFrame(overall_records)
    overall_df.to_csv(reports_root / "overall_tracker_comparison.csv", index=False)

    create_charts(split_df, track_df, class_df, charts_root)

    report = {
        "experiment": (
            "RaahiSense ByteTrack vs BoT-SORT full IDD Multimodal comparison"
        ),
        "status": "completed",
        "input_experiment_root": str(experiment_root),
        "total_splits": len(SEQUENCES) * len(SPLITS),
        "selected_visualizations_per_split": (
            0 if args.skip_image_panels else SELECTED_FRAME_COUNT
        ),
        "total_four_panel_visualizations": visual_count,
        "overall_comparison": overall_df.to_dict("records"),
        "methodological_notes": [
            "Track IDs are local to each independently processed split.",
            "The sum of split-local IDs is not a globally unique object count.",
            "Track observations are track-box records, not unique objects.",
            "Fragmentation proxy counts observed segments separated by frame gaps.",
            "The fragmentation proxy is not a validated ID-switch metric.",
            "Track lifespan is measured in frame indices, not seconds.",
            "MOTA, IDF1 and HOTA require verified object-level tracking ground truth.",
            "This script analyses saved outputs and does not rerun detection or tracking.",
            "Runtime comparisons are specific to the recorded hardware and execution conditions.",
        ],
    }

    with (reports_root / "tracker_comparison_summary.json").open(
        "w", encoding="utf-8"
    ) as file:
        json.dump(report, file, indent=4)

    print("\n" + "=" * 68)
    print("COMPARISON REPORT GENERATION COMPLETED")
    print("=" * 68)
    print(overall_df.to_string(index=False))
    print(f"\nReports : {reports_root}")
    print(f"Charts  : {charts_root}")
    if not args.skip_image_panels:
        print(f"Panels  : {visuals_root / 'four_panel'}")
        print(f"Contacts: {visuals_root / 'contact_sheets'}")
        print(f"Four-panel images generated: {visual_count}")
    print("\nNo detector or tracker inference was executed.")


if __name__ == "__main__":
    main()
