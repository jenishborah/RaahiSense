
"""
RaahiSense - BoT-SORT full IDD Multimodal experiment.

Uses the existing trained YOLOv8s checkpoint.
Does not train or modify the model.

Each sequence/split is processed independently with a fresh model
and tracker state.
"""

from pathlib import Path
import argparse
import json
import time
import traceback

import cv2
import pandas as pd
import torch
from ultralytics import YOLO


# ============================================================
# PROJECT PATHS
# ============================================================

# File: RaahiSense/tracking/scripts/11_run_botsort.py
REPO_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_MODEL = Path(
    r"C:\RaahiSense_Test_Evaluation\models\best.pt"
)

DEFAULT_DATASET = Path(
    r"C:\RaahiSense_Test_Evaluation\dataset\idd_multimodal"
)

DEFAULT_MANIFEST_DIR = (
    REPO_ROOT / "reports" / "phase2_tracking" / "dataset_audit"
)

DEFAULT_OUTPUT_DIR = (
    REPO_ROOT / "results" / "phase2_tracking" / "botsort"
)

DEFAULT_TRACKER_CONFIG = (
    REPO_ROOT / "tracking" / "configs" / "botsort.yaml"
)


# ============================================================
# EXPERIMENT SETTINGS
# ============================================================

IMAGE_SIZE = 640
CONFIDENCE = 0.25
IOU = 0.45

DEVICE = 0

SAVE_ANNOTATED_FRAMES = True
PROGRESS_INTERVAL = 100

SEQUENCES = ["d0", "d1", "d2"]
SPLITS = ["train", "val", "test"]


# ============================================================
# ARGUMENTS
# ============================================================

def parse_args():
    parser = argparse.ArgumentParser(
        description="Run BoT-SORT on the full IDD Multimodal dataset."
    )

    parser.add_argument(
        "--model",
        type=Path,
        default=DEFAULT_MODEL,
        help="Path to the trained YOLOv8s best.pt checkpoint."
    )

    parser.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_DATASET,
        help="Path to the IDD Multimodal dataset root."
    )

    parser.add_argument(
        "--manifests",
        type=Path,
        default=DEFAULT_MANIFEST_DIR,
        help="Directory containing the nine dataset manifests."
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Output directory for BoT-SORT results."
    )

    parser.add_argument(
        "--tracker-config",
        type=Path,
        default=DEFAULT_TRACKER_CONFIG,
        help="Path to the BoT-SORT YAML configuration."
    )

    parser.add_argument(
        "--no-annotated-frames",
        action="store_true",
        help="Do not save annotated images."
    )

    return parser.parse_args()


# ============================================================
# VALIDATION
# ============================================================

def validate_environment(
    model_path,
    dataset_root,
    manifest_dir,
    tracker_config
):
    required_paths = {
        "Model checkpoint": model_path,
        "Dataset directory": dataset_root,
        "Manifest directory": manifest_dir,
        "Tracker configuration": tracker_config
    }

    for label, path in required_paths.items():
        if not path.exists():
            raise FileNotFoundError(
                f"{label} not found: {path}"
            )

    if not model_path.is_file():
        raise FileNotFoundError(
            f"Model checkpoint is not a file: {model_path}"
        )

    if not tracker_config.is_file():
        raise FileNotFoundError(
            f"Tracker configuration is not a file: {tracker_config}"
        )

    if not torch.cuda.is_available():
        raise RuntimeError(
            "CUDA GPU is not available. "
            "This experiment is configured for GPU execution."
        )

    if torch.cuda.device_count() <= DEVICE:
        raise RuntimeError(
            f"CUDA device {DEVICE} is not available."
        )

    print("GPU:", torch.cuda.get_device_name(DEVICE))
    print("Model:", model_path)
    print("Dataset:", dataset_root)
    print("Manifests:", manifest_dir)
    print("Tracker config:", tracker_config)


# ============================================================
# MANIFEST HANDLING
# ============================================================

def find_column(df, candidates, description):
    for column in candidates:
        if column in df.columns:
            return column

    raise ValueError(
        f"Could not find {description}. "
        f"Available columns: {list(df.columns)}"
    )


def load_manifest(
    sequence,
    split,
    manifest_dir,
    dataset_root
):
    manifest_path = (
        manifest_dir / f"{sequence}_{split}_manifest.csv"
    )

    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"Manifest not found: {manifest_path}"
        )

    df = pd.read_csv(manifest_path)

    image_col = find_column(
        df,
        [
            "image_path",
            "image",
            "filepath",
            "file_path",
            "path",
            "img_path"
        ],
        "image path column"
    )

    frame_col = find_column(
        df,
        [
            "frame_order",
            "frame_index",
            "image_idx",
            "frame_id"
        ],
        "frame index column"
    )

    timestamp_col = (
        "timestamp"
        if "timestamp" in df.columns
        else None
    )

    # Preserve the original frame identifier where available.
    frame_id_col = (
        "frame_id"
        if "frame_id" in df.columns
        else (
            "frame_index"
            if "frame_index" in df.columns
            else frame_col
        )
    )

    df["__sort_order"] = pd.to_numeric(
        df[frame_col],
        errors="coerce"
    )

    if df["__sort_order"].isna().any():
        raise ValueError(
            f"Invalid frame index values in {manifest_path}"
        )

    df = df.sort_values(
        "__sort_order",
        kind="stable"
    ).reset_index(drop=True)

    df["__frame_order"] = range(len(df))

    df["__frame_id"] = df[frame_id_col].astype(str)

    if timestamp_col:
        df["__timestamp"] = df[timestamp_col].astype(str)
    else:
        df["__timestamp"] = ""

    def resolve_image_path(value):
        path = Path(str(value))

        if path.is_absolute():
            return path

        return dataset_root / path

    df["__image_path"] = df[image_col].map(
        resolve_image_path
    )

    missing = [
        str(path)
        for path in df["__image_path"]
        if not path.is_file()
    ]

    if missing:
        raise FileNotFoundError(
            f"{len(missing)} image paths are missing in "
            f"{sequence}/{split}. First missing path: {missing[0]}"
        )

    return df


# ============================================================
# PROCESS ONE SPLIT
# ============================================================

def run_split(
    sequence,
    split,
    model_path,
    dataset_root,
    manifest_dir,
    output_dir,
    tracker_config,
    save_annotated_frames
):

    print("\n" + "=" * 65)
    print(
        f"RUNNING BOTSORT: "
        f"{sequence.upper()} / {split.upper()}"
    )
    print("=" * 65)

    manifest = load_manifest(
        sequence,
        split,
        manifest_dir,
        dataset_root
    )

    split_output = output_dir / sequence / split

    csv_output = split_output / "tracking_results.csv"

    frame_summary_output = (
        split_output / "frame_tracking_summary.csv"
    )

    annotated_dir = split_output / "annotated_frames"

    split_output.mkdir(
        parents=True,
        exist_ok=True
    )

    if save_annotated_frames:
        annotated_dir.mkdir(
            parents=True,
            exist_ok=True
        )

    # Fresh model instance resets tracker state for each split.
    model = YOLO(str(model_path))

    tracking_rows = []
    frame_rows = []

    total_frames = len(manifest)
    total_track_boxes = 0
    frames_with_tracks = 0

    start_time = time.perf_counter()
    inference_times = []

    for index, row in manifest.iterrows():

        image_path = Path(row["__image_path"])
        frame_order = int(row["__frame_order"])
        frame_id = row["__frame_id"]
        timestamp = row["__timestamp"]

        frame_start = time.perf_counter()

        results = model.track(
            source=str(image_path),
            persist=True,
            tracker=str(tracker_config),
            imgsz=IMAGE_SIZE,
            conf=CONFIDENCE,
            iou=IOU,
            device=DEVICE,
            verbose=False,
            save=False
        )

        inference_ms = (
            time.perf_counter() - frame_start
        ) * 1000.0

        inference_times.append(inference_ms)

        result = results[0]
        boxes = result.boxes

        frame_tracks = 0

        if (
            boxes is not None
            and len(boxes) > 0
            and boxes.id is not None
        ):

            xyxy = boxes.xyxy.cpu().numpy()
            track_ids = boxes.id.int().cpu().tolist()
            class_ids = boxes.cls.int().cpu().tolist()
            confidences = boxes.conf.cpu().tolist()

            names = result.names

            for bbox, track_id, class_id, confidence in zip(
                xyxy,
                track_ids,
                class_ids,
                confidences
            ):

                x1, y1, x2, y2 = map(float, bbox)

                if isinstance(names, dict):
                    class_name = names.get(
                        class_id,
                        str(class_id)
                    )
                else:
                    class_name = names[class_id]

                tracking_rows.append({
                    "sequence": sequence,
                    "split": split,
                    "frame_order": frame_order,
                    "frame_id": frame_id,
                    "timestamp": timestamp,
                    "image_path": str(
                        image_path.relative_to(dataset_root)
                    ),
                    "track_id": int(track_id),
                    "class_id": int(class_id),
                    "class_name": str(class_name),
                    "confidence": float(confidence),
                    "x1": x1,
                    "y1": y1,
                    "x2": x2,
                    "y2": y2,
                    "bbox_width": x2 - x1,
                    "bbox_height": y2 - y1,
                    "center_x": (x1 + x2) / 2.0,
                    "center_y": (y1 + y2) / 2.0
                })

                frame_tracks += 1

        total_track_boxes += frame_tracks

        if frame_tracks > 0:
            frames_with_tracks += 1

        frame_rows.append({
            "sequence": sequence,
            "split": split,
            "frame_order": frame_order,
            "frame_id": frame_id,
            "timestamp": timestamp,
            "track_count": frame_tracks,
            "inference_time_ms": inference_ms,
            "image_path": str(
                image_path.relative_to(dataset_root)
            )
        })

        if save_annotated_frames:
            annotated = result.plot()

            output_image = (
                annotated_dir / f"{frame_order:07d}.jpg"
            )

            if not cv2.imwrite(
                str(output_image),
                annotated
            ):
                raise RuntimeError(
                    f"Could not save annotated frame: {output_image}"
                )

        if (
            (index + 1) % PROGRESS_INTERVAL == 0
            or index + 1 == total_frames
        ):
            elapsed = time.perf_counter() - start_time

            print(
                f"{sequence}/{split}: "
                f"{index + 1:,}/{total_frames:,} frames | "
                f"Track boxes: {total_track_boxes:,} | "
                f"Elapsed: {elapsed / 60:.2f} min",
                flush=True
            )

    wall_clock_seconds = (
        time.perf_counter() - start_time
    )

    tracking_df = pd.DataFrame(tracking_rows)
    frame_df = pd.DataFrame(frame_rows)

    tracking_df.to_csv(
        csv_output,
        index=False
    )

    frame_df.to_csv(
        frame_summary_output,
        index=False
    )

    unique_ids = (
        int(tracking_df["track_id"].nunique())
        if not tracking_df.empty
        else 0
    )

    mean_tracks = (
        float(frame_df["track_count"].mean())
        if not frame_df.empty
        else 0.0
    )

    summary = {
        "experiment": "RaahiSense BoT-SORT",
        "sequence": sequence,
        "split": split,
        "status": "completed",
        "model": model_path.name,
        "tracker_config": tracker_config.name,
        "frames_expected": total_frames,
        "frames_processed": len(frame_df),
        "frames_with_tracks": frames_with_tracks,
        "frames_without_tracks": (
            total_frames - frames_with_tracks
        ),
        "total_track_boxes": total_track_boxes,
        "unique_track_ids_in_split": unique_ids,
        "mean_tracks_per_frame": mean_tracks,
        "mean_frame_processing_ms": (
            float(sum(inference_times) / len(inference_times))
            if inference_times
            else 0.0
        ),
        "wall_clock_seconds": wall_clock_seconds,
        "wall_clock_fps": (
            total_frames / wall_clock_seconds
            if wall_clock_seconds > 0
            else 0.0
        ),
        "settings": {
            "image_size": IMAGE_SIZE,
            "confidence": CONFIDENCE,
            "iou": IOU,
            "device": str(DEVICE),
            "tracker": "BoT-SORT",
            "track_high_thresh": 0.25,
            "track_low_thresh": 0.1,
            "new_track_thresh": 0.25,
            "track_buffer": 30,
            "match_thresh": 0.8,
            "fuse_score": True,
            "gmc_method": "sparseOptFlow",
            "proximity_thresh": 0.5,
            "appearance_thresh": 0.8,
            "with_reid": False
        },
        "notes": [
            "Track IDs are local to each independently processed split.",
            "Tracker state is reset between splits.",
            "Track counts are operational outputs, not ground-truth accuracy.",
            "MOTA, IDF1 and HOTA require verified object-level tracking annotations."
        ]
    }

    summary_path = split_output / "summary.json"

    summary_path.write_text(
        json.dumps(summary, indent=4),
        encoding="utf-8"
    )

    print(f"\nCompleted {sequence}/{split}")
    print("Frames:", total_frames)
    print("Track boxes:", total_track_boxes)
    print("Unique track IDs:", unique_ids)
    print("FPS:", round(summary["wall_clock_fps"], 2))

    del model

    return summary


# ============================================================
# MAIN EXPERIMENT
# ============================================================

def main():

    args = parse_args()

    model_path = args.model.resolve()
    dataset_root = args.dataset.resolve()
    manifest_dir = args.manifests.resolve()
    output_dir = args.output.resolve()
    tracker_config = args.tracker_config.resolve()

    save_annotated_frames = (
        SAVE_ANNOTATED_FRAMES
        and not args.no_annotated_frames
    )

    print("=" * 65)
    print("RAAHISENSE - FULL BOTSORT EXPERIMENT")
    print("=" * 65)

    print("Repository:", REPO_ROOT)
    print("Output:", output_dir)

    validate_environment(
        model_path,
        dataset_root,
        manifest_dir,
        tracker_config
    )

    # Validate all nine manifests before starting inference.
    expected_total = 0

    for sequence in SEQUENCES:
        for split in SPLITS:

            df = load_manifest(
                sequence,
                split,
                manifest_dir,
                dataset_root
            )

            expected_total += len(df)

            print(
                f"Validated {sequence}/{split}: "
                f"{len(df):,} frames"
            )

    print("-" * 65)
    print(f"Validated total frames: {expected_total:,}")
    print("All manifests and image paths are valid.")
    print("Annotated frames:", save_annotated_frames)

    print(
        "\nWARNING: Running this script will execute "
        "the full BoT-SORT experiment."
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    all_summaries = []
    experiment_start = time.perf_counter()

    for sequence in SEQUENCES:
        for split in SPLITS:

            try:
                summary = run_split(
                    sequence=sequence,
                    split=split,
                    model_path=model_path,
                    dataset_root=dataset_root,
                    manifest_dir=manifest_dir,
                    output_dir=output_dir,
                    tracker_config=tracker_config,
                    save_annotated_frames=save_annotated_frames
                )

                all_summaries.append(summary)

            except Exception as error:

                failure = {
                    "experiment": "RaahiSense BoT-SORT",
                    "sequence": sequence,
                    "split": split,
                    "status": "failed",
                    "error": str(error),
                    "traceback": traceback.format_exc()
                }

                all_summaries.append(failure)

                print(
                    f"\nFAILED: {sequence}/{split}"
                )

                print(error)

                raise

    total_time = (
        time.perf_counter() - experiment_start
    )

    completed = [
        item
        for item in all_summaries
        if item["status"] == "completed"
    ]

    overall = {
        "experiment": "RaahiSense full IDD Multimodal BoT-SORT",
        "status": (
            "completed"
            if len(completed) == 9
            else "incomplete"
        ),
        "model": model_path.name,
        "tracker": "BoT-SORT",
        "total_frames_expected": sum(
            item["frames_expected"]
            for item in completed
        ),
        "total_frames_processed": sum(
            item["frames_processed"]
            for item in completed
        ),
        "total_track_boxes": sum(
            item["total_track_boxes"]
            for item in completed
        ),
        "total_wall_clock_seconds": total_time,
        "total_wall_clock_minutes": total_time / 60.0,
        "overall_wall_clock_fps": (
            sum(item["frames_processed"] for item in completed)
            / total_time
            if total_time > 0
            else 0.0
        ),
        "split_summaries": all_summaries,
        "note": (
            "Unique track IDs are counted independently per split "
            "and must not be summed as globally unique identities."
        )
    }

    summary_path = output_dir / "botsort_summary.json"

    summary_path.write_text(
        json.dumps(overall, indent=4),
        encoding="utf-8"
    )

    print("\n" + "=" * 65)
    print("FULL BOTSORT EXPERIMENT COMPLETED")
    print("=" * 65)

    print(
        f"Frames: {overall['total_frames_processed']:,}/"
        f"{overall['total_frames_expected']:,}"
    )

    print("Track boxes:", overall["total_track_boxes"])
    print(f"Time: {total_time / 60:.2f} minutes")
    print("Results:", output_dir)


if __name__ == "__main__":
    main()
