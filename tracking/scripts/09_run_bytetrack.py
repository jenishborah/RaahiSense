
"""
RaahiSense - ByteTrack full IDD Multimodal experiment

Uses the existing trained YOLOv8s checkpoint.
Does not train or modify the model.

Each sequence/split is processed independently with a fresh tracker.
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


# ---------------------------------------------------------
# PROJECT PATHS
# ---------------------------------------------------------

# Script location:
# RaahiSense/tracking/scripts/09_run_bytetrack.py
# parents[2] resolves to the RaahiSense repository root.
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

DEFAULT_OUTPUT_ROOT = (
    REPO_ROOT / "results" / "phase2_tracking" / "bytetrack"
)

DEFAULT_TRACKER_CONFIG = (
    REPO_ROOT / "tracking" / "configs" / "bytetrack.yaml"
)


# ---------------------------------------------------------
# EXPERIMENT SETTINGS
# ---------------------------------------------------------

IMG_SIZE = 640
CONF = 0.25
IOU = 0.45

DEVICE = 0 if torch.cuda.is_available() else "cpu"

SEQUENCES = ["d0", "d1", "d2"]
SPLITS = ["train", "val", "test"]


# ---------------------------------------------------------
# ARGUMENTS
# ---------------------------------------------------------

def parse_args():
    parser = argparse.ArgumentParser(
        description="Run ByteTrack on the full IDD Multimodal dataset."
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
        default=DEFAULT_OUTPUT_ROOT,
        help="Output directory for ByteTrack results."
    )

    parser.add_argument(
        "--tracker-config",
        type=Path,
        default=DEFAULT_TRACKER_CONFIG,
        help="Path to the ByteTrack YAML configuration."
    )

    return parser.parse_args()


# ---------------------------------------------------------
# MANIFEST HANDLING
# ---------------------------------------------------------

def find_manifest(manifest_dir, sequence, split):
    candidates = [
        manifest_dir / f"{sequence}_{split}_manifest.csv",
        manifest_dir / f"{sequence}_{split}.csv",
    ]

    for path in candidates:
        if path.exists():
            return path

    raise FileNotFoundError(
        f"Manifest not found for {sequence}/{split}. "
        f"Checked: {', '.join(str(p) for p in candidates)}"
    )


def first_existing_column(df, choices, required=True):
    for name in choices:
        if name in df.columns:
            return name

    if required:
        raise ValueError(
            f"Required column missing. Expected one of: {choices}"
        )

    return None


def load_manifest(sequence, split, manifest_dir, dataset_root):
    manifest_path = find_manifest(
        manifest_dir,
        sequence,
        split
    )

    df = pd.read_csv(manifest_path)

    image_col = first_existing_column(
        df,
        ["image_path", "image", "filepath", "file_path", "path", "img_path"]
    )

    order_col = first_existing_column(
        df,
        ["frame_order", "frame_index", "image_idx", "frame_id"],
        required=False
    )

    timestamp_col = first_existing_column(
        df,
        ["timestamp"],
        required=False
    )

    frame_id_col = first_existing_column(
        df,
        ["frame_id", "frame_index", "image_idx", "frame_order"],
        required=False
    )

    if order_col is None:
        raise ValueError(
            f"{manifest_path} has no frame ordering column."
        )

    # Manifest image paths are relative to the IDD dataset root.
    def resolve_image_path(value):
        path = Path(str(value))

        if path.is_absolute():
            return path

        return dataset_root / path

    df["_image_path"] = df[image_col].map(resolve_image_path)

    df["_sort_order"] = pd.to_numeric(
        df[order_col],
        errors="coerce"
    )

    if df["_sort_order"].isna().any():
        raise ValueError(
            f"Invalid frame ordering values in {manifest_path}"
        )

    df = df.sort_values(
        "_sort_order",
        kind="stable"
    ).reset_index(drop=True)

    missing = [
        str(path)
        for path in df["_image_path"]
        if not path.is_file()
    ]

    if missing:
        raise FileNotFoundError(
            f"{len(missing)} images missing in {sequence}/{split}. "
            f"First missing image: {missing[0]}"
        )

    df["_timestamp"] = (
        df[timestamp_col].astype(str)
        if timestamp_col
        else ""
    )

    df["_frame_id"] = (
        df[frame_id_col].astype(str)
        if frame_id_col
        else df["_sort_order"].astype(int).astype(str)
    )

    return df


# ---------------------------------------------------------
# TRACKING
# ---------------------------------------------------------

def process_split(
    sequence,
    split,
    model_path,
    dataset_root,
    manifest_dir,
    output_root,
    tracker_config
):
    print("\n" + "=" * 72)
    print(f"BYTETrack | {sequence} | {split}")
    print("=" * 72)

    manifest = load_manifest(
        sequence,
        split,
        manifest_dir,
        dataset_root
    )

    split_output = output_root / sequence / split

    annotated_dir = split_output / "annotated_frames"
    annotated_dir.mkdir(parents=True, exist_ok=True)

    detections_csv = split_output / "tracking_results.csv"
    frame_csv = split_output / "frame_tracking_summary.csv"
    summary_json = split_output / "summary.json"

    # New model instance for every split.
    # This prevents tracker state from carrying across splits.
    model = YOLO(str(model_path))
    class_names = model.names

    detection_rows = []
    frame_rows = []

    total_track_ids = set()
    total_frames = len(manifest)
    frames_with_tracks = 0
    total_track_boxes = 0

    processing_times = []

    split_start = time.perf_counter()

    for idx, row in manifest.iterrows():

        image_path = Path(row["_image_path"])

        frame_start = time.perf_counter()

        results = model.track(
            source=str(image_path),
            persist=True,
            tracker=str(tracker_config),
            imgsz=IMG_SIZE,
            conf=CONF,
            iou=IOU,
            device=DEVICE,
            verbose=False,
            save=False
        )

        elapsed_ms = (
            time.perf_counter() - frame_start
        ) * 1000.0

        processing_times.append(elapsed_ms)

        result = results[0]
        boxes = result.boxes

        frame_tracks = 0

        # Save annotated frame.
        annotated = result.plot()

        output_image = annotated_dir / f"{idx:07d}.jpg"

        if not cv2.imwrite(str(output_image), annotated):
            raise IOError(
                f"Could not save annotated image: {output_image}"
            )

        # Extract tracked detections.
        if (
            boxes is not None
            and len(boxes) > 0
            and boxes.id is not None
        ):

            xyxy = boxes.xyxy.cpu().numpy()
            confidences = boxes.conf.cpu().numpy()
            classes = boxes.cls.cpu().numpy().astype(int)
            track_ids = boxes.id.cpu().numpy().astype(int)

            for box, confidence, class_id, track_id in zip(
                xyxy,
                confidences,
                classes,
                track_ids
            ):

                x1, y1, x2, y2 = [
                    float(value) for value in box
                ]

                if isinstance(class_names, dict):
                    class_name = class_names[class_id]
                else:
                    class_name = class_names[class_id]

                detection_rows.append({
                    "sequence": sequence,
                    "split": split,
                    "frame_order": idx,
                    "frame_id": row["_frame_id"],
                    "timestamp": row["_timestamp"],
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

                total_track_ids.add(int(track_id))
                frame_tracks += 1

        if frame_tracks > 0:
            frames_with_tracks += 1

        total_track_boxes += frame_tracks

        frame_rows.append({
            "sequence": sequence,
            "split": split,
            "frame_order": idx,
            "frame_id": row["_frame_id"],
            "timestamp": row["_timestamp"],
            "tracks_in_frame": frame_tracks,
            "elapsed_ms": elapsed_ms,
            "image_path": str(
                image_path.relative_to(dataset_root)
            )
        })

        if (idx + 1) % 100 == 0 or idx + 1 == total_frames:
            print(
                f"{idx + 1:,}/{total_frames:,} frames | "
                f"Track boxes: {total_track_boxes:,}",
                flush=True
            )

    split_seconds = time.perf_counter() - split_start

    # Save split outputs.
    pd.DataFrame(detection_rows).to_csv(
        detections_csv,
        index=False
    )

    pd.DataFrame(frame_rows).to_csv(
        frame_csv,
        index=False
    )

    summary = {
        "experiment": "RaahiSense ByteTrack",
        "sequence": sequence,
        "split": split,
        "status": "completed",
        "model": model_path.name,
        "tracker_config": tracker_config.name,
        "frames_expected": total_frames,
        "frames_processed": len(frame_rows),
        "frames_with_tracks": frames_with_tracks,
        "frames_without_tracks": total_frames - frames_with_tracks,
        "total_track_boxes": total_track_boxes,
        "unique_track_ids_in_split": len(total_track_ids),
        "mean_tracks_per_frame": (
            total_track_boxes / total_frames
            if total_frames else 0
        ),
        "mean_frame_processing_ms": (
            sum(processing_times) / len(processing_times)
            if processing_times else 0
        ),
        "wall_clock_seconds": split_seconds,
        "wall_clock_fps": (
            total_frames / split_seconds
            if split_seconds else 0
        ),
        "settings": {
            "image_size": IMG_SIZE,
            "confidence": CONF,
            "iou": IOU,
            "device": str(DEVICE),
            "tracker": "ByteTrack",
            "track_high_thresh": 0.25,
            "track_low_thresh": 0.10,
            "new_track_thresh": 0.25,
            "track_buffer": 30,
            "match_thresh": 0.80,
            "fuse_score": True
        },
        "notes": [
            "Track IDs are local to each independently processed split.",
            "No tracker state is carried across sequence or split boundaries.",
            "Track counts are operational outputs, not ground-truth tracking accuracy.",
            "MOTA, IDF1 and HOTA require verified object-level tracking annotations."
        ]
    }

    summary_json.write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8"
    )

    print(
        f"Completed {sequence}/{split}: "
        f"{total_frames:,} frames, "
        f"{total_track_boxes:,} track boxes, "
        f"{len(total_track_ids):,} unique IDs, "
        f"{split_seconds:.1f}s"
    )

    del model

    return summary


# ---------------------------------------------------------
# MAIN
# ---------------------------------------------------------

def main():

    args = parse_args()

    model_path = args.model.resolve()
    dataset_root = args.dataset.resolve()
    manifest_dir = args.manifests.resolve()
    output_root = args.output.resolve()
    tracker_config = args.tracker_config.resolve()

    # Validate all required paths before starting.
    required_paths = {
        "Model checkpoint": model_path,
        "Dataset root": dataset_root,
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

    print("=" * 72)
    print("RAAHISENSE - FULL DATASET BYTETRACK")
    print("=" * 72)

    print(f"Repository: {REPO_ROOT}")
    print(f"Model: {model_path}")
    print(f"Dataset: {dataset_root}")
    print(f"Manifests: {manifest_dir}")
    print(f"Tracker config: {tracker_config}")
    print(f"Output: {output_root}")
    print(f"Device: {DEVICE}")

    # Validate all nine manifests and image paths before inference.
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

    print("-" * 72)
    print(f"Validated total frames: {expected_total:,}")
    print("All manifests and image paths are valid.")
    print("Starting ByteTrack experiment...")

    output_root.mkdir(
        parents=True,
        exist_ok=True
    )

    all_summaries = []
    global_start = time.perf_counter()

    for sequence in SEQUENCES:
        for split in SPLITS:

            summary = process_split(
                sequence=sequence,
                split=split,
                model_path=model_path,
                dataset_root=dataset_root,
                manifest_dir=manifest_dir,
                output_root=output_root,
                tracker_config=tracker_config
            )

            all_summaries.append(summary)

    total_seconds = time.perf_counter() - global_start

    aggregate = {
        "experiment": "RaahiSense full IDD Multimodal ByteTrack",
        "status": "completed",
        "model": model_path.name,
        "tracker": "ByteTrack",
        "total_frames_expected": expected_total,
        "total_frames_processed": sum(
            item["frames_processed"]
            for item in all_summaries
        ),
        "total_track_boxes": sum(
            item["total_track_boxes"]
            for item in all_summaries
        ),
        "total_wall_clock_seconds": total_seconds,
        "total_wall_clock_minutes": total_seconds / 60.0,
        "overall_wall_clock_fps": (
            expected_total / total_seconds
            if total_seconds else 0
        ),
        "split_summaries": all_summaries,
        "note": (
            "Unique track IDs are counted independently per split "
            "and must not be summed as globally unique identities."
        )
    }

    summary_path = output_root / "bytetrack_summary.json"

    summary_path.write_text(
        json.dumps(aggregate, indent=2),
        encoding="utf-8"
    )

    print("\n" + "=" * 72)
    print("FULL BYTETrack EXPERIMENT COMPLETED")
    print("=" * 72)

    print(
        f"Frames: {aggregate['total_frames_processed']:,}/"
        f"{aggregate['total_frames_expected']:,}"
    )

    print(f"Track boxes: {aggregate['total_track_boxes']:,}")
    print(f"Time: {total_seconds / 60:.2f} minutes")
    print(f"Results: {output_root}")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("\nBYTETrack experiment failed:")
        traceback.print_exc()
        raise
