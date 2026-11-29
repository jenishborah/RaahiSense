
"""
RaahiSense: Full IDD Multimodal Detection Baseline

Run from the repository root:

python tracking/scripts/08_full_dataset_detection.py `
    --model "C:/path/to/best.pt" `
    --dataset "C:/path/to/idd_multimodal"

The script processes all nine sequence/split manifests.

WARNING:
The configured output directory is deleted at startup before inference.
Do not use an output directory containing results you want to preserve.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
import time

from collections import Counter
from pathlib import Path

import cv2
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch

from ultralytics import YOLO


# ============================================================
# CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parents[2]

SEQUENCES = ("d0", "d1", "d2")
SPLITS = ("train", "val", "test")

EXPECTED_FRAMES = 13543

IMGSZ = 640
CONF = 0.25
IOU = 0.45
BATCH = 4

DEVICE = 0 if torch.cuda.is_available() else "cpu"

SAVE_ANNOTATED = True

DEFAULT_MANIFEST_DIR = (
    ROOT / "reports" / "phase2_tracking" / "dataset_audit"
)

DEFAULT_OUTPUT = (
    ROOT / "results" / "phase2_tracking" / "detection_baseline"
)

MODEL = None
DATASET_ROOT = None
MANIFEST_DIR = DEFAULT_MANIFEST_DIR
OUT = DEFAULT_OUTPUT

IMAGE_COLUMNS = (
    "image_path",
    "image",
    "filepath",
    "file_path",
    "path",
    "img_path",
)

FRAME_COLUMNS = (
    "image_idx",
    "frame_idx",
    "frame_id",
    "frame",
)

TIME_COLUMNS = (
    "timestamp",
    "time_stamp",
    "time",
)


# ============================================================
# ARGUMENTS
# ============================================================

def parse_args():

    parser = argparse.ArgumentParser(
        description="RaahiSense full IDD Multimodal detection baseline"
    )

    parser.add_argument(
        "--model",
        type=Path,
        required=True,
        help="Path to the trained YOLOv8s best.pt checkpoint.",
    )

    parser.add_argument(
        "--dataset",
        type=Path,
        required=True,
        help="Path to the IDD Multimodal dataset root.",
    )

    parser.add_argument(
        "--manifests",
        type=Path,
        default=DEFAULT_MANIFEST_DIR,
        help="Directory containing the nine dataset manifests.",
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Output directory for detection results.",
    )

    return parser.parse_args()


# ============================================================
# UTILITY FUNCTIONS
# ============================================================

def write_json(path: Path, data) -> None:

    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.flush()


def choose_column(columns, candidates):

    by_lower = {
        str(column).lower(): column
        for column in columns
    }

    return next(
        (
            by_lower[column.lower()]
            for column in candidates
            if column.lower() in by_lower
        ),
        None,
    )


# ============================================================
# MANIFEST LOADING
# ============================================================

def load_manifest(sequence, split):

    path = MANIFEST_DIR / f"{sequence}_{split}_manifest.csv"

    if not path.is_file():
        raise FileNotFoundError(
            f"Manifest missing: {path}"
        )

    df = pd.read_csv(path)

    if df.empty:
        raise ValueError(
            f"Manifest is empty: {path}"
        )

    image_col = choose_column(
        df.columns,
        IMAGE_COLUMNS
    )

    if image_col is None:
        raise ValueError(
            f"No image path column in {path.name}. "
            f"Columns: {list(df.columns)}"
        )

    frame_col = choose_column(
        df.columns,
        FRAME_COLUMNS
    )

    time_col = choose_column(
        df.columns,
        TIME_COLUMNS
    )

    def resolve(value):

        p = Path(
            str(value).strip().strip('"')
        )

        if p.is_absolute():
            return p

        # Public manifests contain paths relative
        # to the IDD Multimodal dataset root.
        return (DATASET_ROOT / p).resolve()

    df = df.copy()

    df["_path"] = df[image_col].map(resolve)

    df["_frame"] = (
        df[frame_col].astype(str)
        if frame_col
        else [str(i) for i in range(len(df))]
    )

    df["_timestamp"] = (
        df[time_col].astype(str)
        if time_col
        else ""
    )

    missing = [
        str(p)
        for p in df["_path"]
        if not p.is_file()
    ]

    if missing:
        raise FileNotFoundError(
            f"{len(missing)} image(s) missing. "
            f"First missing image: {missing[0]}"
        )

    return df


# ============================================================
# CSV OUTPUT
# ============================================================

def save_rows(path, rows):

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    if not rows:
        path.write_text(
            "",
            encoding="utf-8"
        )
        return

    with path.open(
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=list(rows[0])
        )

        writer.writeheader()
        writer.writerows(rows)


# ============================================================
# DETECTION PROCESSING
# ============================================================

def process_split(model, names, sequence, split):

    print(
        f"\n{'=' * 72}\n"
        f"{sequence.upper()} / {split.upper()}\n"
        f"{'=' * 72}",
        flush=True,
    )

    df = load_manifest(
        sequence,
        split
    )

    paths = df["_path"].tolist()

    n = len(paths)

    batches = math.ceil(n / BATCH)

    folder = OUT / sequence / split

    annotated_dir = folder / "annotated"

    folder.mkdir(
        parents=True,
        exist_ok=True
    )

    if SAVE_ANNOTATED:
        annotated_dir.mkdir(
            parents=True,
            exist_ok=True
        )

    det_rows = []
    frame_rows = []

    class_counts = Counter()

    confidences = []
    inference_times = []

    started = time.perf_counter()

    print(
        f"Frames: {n} | Batches: {batches}",
        flush=True,
    )

    for batch_no, start in enumerate(
        range(0, n, BATCH),
        1
    ):

        end = min(
            start + BATCH,
            n
        )

        batch_started = time.perf_counter()

        results = model.predict(
            source=[
                str(p)
                for p in paths[start:end]
            ],
            imgsz=IMGSZ,
            conf=CONF,
            iou=IOU,
            device=DEVICE,
            batch=BATCH,
            verbose=False,
            save=False,
        )

        batch_detection_count = 0

        for offset, result in enumerate(results):

            idx = start + offset

            row = df.iloc[idx]

            image_path = paths[idx]

            count = 0

            height, width = result.orig_shape

            if (
                result.boxes is not None
                and len(result.boxes)
            ):

                xyxy = (
                    result.boxes.xyxy
                    .cpu()
                    .numpy()
                )

                scores = (
                    result.boxes.conf
                    .cpu()
                    .numpy()
                )

                class_ids = (
                    result.boxes.cls
                    .cpu()
                    .numpy()
                    .astype(int)
                )

                for box_i, (
                    box,
                    score,
                    class_id
                ) in enumerate(
                    zip(
                        xyxy,
                        scores,
                        class_ids
                    )
                ):

                    x1, y1, x2, y2 = map(
                        float,
                        box
                    )

                    bw = max(
                        0.0,
                        x2 - x1
                    )

                    bh = max(
                        0.0,
                        y2 - y1
                    )

                    cx = (x1 + x2) / 2
                    cy = (y1 + y2) / 2

                    class_name = names.get(
                        int(class_id),
                        f"class_{class_id}"
                    )

                    det_rows.append({

                        "sequence": sequence,
                        "split": split,

                        "frame_order": idx,
                        "frame_id": row["_frame"],
                        "timestamp": row["_timestamp"],

                        # Keep portable relative paths.
                        "image_path": str(row["image_path"]),

                        "detection_id": box_i,
                        "class_id": int(class_id),
                        "class_name": class_name,
                        "confidence": float(score),

                        "x1": x1,
                        "y1": y1,
                        "x2": x2,
                        "y2": y2,

                        "bbox_width": bw,
                        "bbox_height": bh,
                        "bbox_area": bw * bh,

                        "center_x": cx,
                        "center_y": cy,

                        "image_width": int(width),
                        "image_height": int(height),

                        "center_x_normalized": (
                            cx / width
                            if width
                            else 0
                        ),

                        "center_y_normalized": (
                            cy / height
                            if height
                            else 0
                        ),
                    })

                    class_counts[class_name] += 1

                    confidences.append(
                        float(score)
                    )

                    count += 1

                    batch_detection_count += 1

            frame_rows.append({

                "sequence": sequence,
                "split": split,

                "frame_order": idx,
                "frame_id": row["_frame"],
                "timestamp": row["_timestamp"],

                # Keep portable relative paths.
                "image_path": str(row["image_path"]),

                "detection_count": count,
                "has_detections": int(count > 0),
            })

            if SAVE_ANNOTATED:

                output = (
                    annotated_dir / image_path.name
                )

                if not cv2.imwrite(
                    str(output),
                    result.plot()
                ):
                    raise IOError(
                        f"Could not write annotated frame: {output}"
                    )

            speed = (
                getattr(result, "speed", {})
                or {}
            )

            if (
                isinstance(speed, dict)
                and speed.get("inference") is not None
            ):

                inference_times.append(
                    float(speed["inference"])
                )

        # Persist each completed batch.
        save_rows(
            folder / "detection_results.csv",
            det_rows
        )

        save_rows(
            folder / "frame_detection_counts.csv",
            frame_rows
        )

        write_json(
            folder / "checkpoint.json",
            {
                "sequence": sequence,
                "split": split,
                "completed_batches": batch_no,
                "total_batches": batches,
                "processed_frames": end,
                "total_frames": n,
                "status": (
                    "running"
                    if end < n
                    else "completed"
                ),
                "updated_unix": time.time(),
            }
        )

        print(
            f"Batch {batch_no}/{batches} | "
            f"Frames {end}/{n} | "
            f"Detections {batch_detection_count} | "
            f"Time {time.perf_counter() - batch_started:.2f}s",
            flush=True,
        )

    elapsed = (
        time.perf_counter() - started
    )

    summary = {

        "sequence": sequence,
        "split": split,

        "frames_expected": n,
        "frames_processed": len(frame_rows),

        "frames_with_detections": sum(
            x["has_detections"]
            for x in frame_rows
        ),

        "frames_without_detections": sum(
            not x["has_detections"]
            for x in frame_rows
        ),

        "total_detections": len(det_rows),

        "average_detections_per_frame": (
            len(det_rows) / n
            if n
            else 0
        ),

        "mean_detection_confidence": (
            float(np.mean(confidences))
            if confidences
            else None
        ),

        "class_counts": dict(class_counts),

        "mean_reported_inference_ms": (
            float(np.mean(inference_times))
            if inference_times
            else None
        ),

        "wall_clock_seconds": elapsed,

        "wall_clock_fps": (
            n / elapsed
            if elapsed
            else None
        ),

        "image_size": IMGSZ,
        "confidence_threshold": CONF,
        "iou_threshold": IOU,
        "batch_size": BATCH,
        "device": str(DEVICE),

        "status": "completed",
    }

    write_json(
        folder / "summary.json",
        summary
    )

    print(
        f"Completed {sequence}/{split}: "
        f"{n} frames, {len(det_rows)} detections",
        flush=True,
    )

    return summary


# ============================================================
# VISUALIZATION
# ============================================================

def make_plots(detections, frames, summaries):

    viz = OUT / "visualizations"

    reports = OUT / "reports"

    viz.mkdir(
        parents=True,
        exist_ok=True
    )

    reports.mkdir(
        parents=True,
        exist_ok=True
    )

    if detections.empty:

        print("No detections to plot.")

        return

    def save_plot(filename):

        plt.tight_layout()

        plt.savefig(
            viz / filename,
            dpi=190
        )

        plt.close()

    # 01. Class distribution

    detections[
        "class_name"
    ].value_counts().sort_values().plot(
        kind="barh",
        figsize=(10, 7)
    )

    plt.title(
        "Full Dataset Detection Count by Class"
    )

    plt.xlabel("Detection count")
    plt.ylabel("Class")

    save_plot(
        "01_class_distribution.png"
    )

    # 02. Confidence distribution

    plt.figure(figsize=(9, 5))

    plt.hist(
        detections["confidence"],
        bins=30,
        edgecolor="black"
    )

    plt.title(
        "Detection Confidence Distribution"
    )

    plt.xlabel("Confidence")
    plt.ylabel("Count")

    save_plot(
        "02_confidence_distribution.png"
    )

    # 03. Detections per frame

    frames["split_label"] = (
        frames["sequence"]
        + "/"
        + frames["split"]
    )

    for label, part in frames.groupby(
        "split_label",
        sort=False
    ):

        plt.figure(figsize=(13, 4))

        plt.plot(
            part["frame_order"],
            part["detection_count"],
            linewidth=0.8
        )

        plt.title(
            f"Detections per Frame - {label}"
        )

        plt.xlabel(
            "Frame order within split"
        )

        plt.ylabel("Detections")

        save_plot(
            "03_detections_per_frame_"
            + label.replace("/", "_")
            + ".png"
        )

    # 04-06. Bounding box distributions

    for col, title, filename in [

        (
            "bbox_width",
            "Bounding Box Width Distribution",
            "04_bbox_width_distribution.png"
        ),

        (
            "bbox_height",
            "Bounding Box Height Distribution",
            "05_bbox_height_distribution.png"
        ),

        (
            "bbox_area",
            "Bounding Box Area Distribution",
            "06_bbox_area_distribution.png"
        ),

    ]:

        plt.figure(figsize=(9, 5))

        plt.hist(
            detections[col].dropna(),
            bins=40,
            edgecolor="black"
        )

        plt.title(title)
        plt.xlabel(col)
        plt.ylabel("Count")

        save_plot(filename)

    # 07. Spatial heatmap

    plt.figure(figsize=(9, 6))

    plt.hist2d(
        detections["center_x_normalized"],
        detections["center_y_normalized"],
        bins=(40, 30),
        cmap="viridis"
    )

    plt.colorbar(
        label="Detection count"
    )

    plt.title(
        "Normalized Detection Centre Heatmap"
    )

    plt.xlabel("Normalized image X")
    plt.ylabel("Normalized image Y")

    save_plot(
        "07_detection_spatial_heatmap.png"
    )

    # 08. Split detection comparison

    summary_df = pd.DataFrame(summaries)

    summary_df["label"] = (
        summary_df["sequence"]
        + "/"
        + summary_df["split"]
    )

    plt.figure(figsize=(12, 5))

    plt.bar(
        summary_df["label"],
        summary_df["total_detections"]
    )

    plt.title(
        "Total Detections by Split"
    )

    plt.ylabel("Detections")

    plt.xticks(
        rotation=40,
        ha="right"
    )

    save_plot(
        "08_split_detection_comparison.png"
    )

    # 09. Average detections per frame

    plt.figure(figsize=(12, 5))

    plt.bar(
        summary_df["label"],
        summary_df["average_detections_per_frame"]
    )

    plt.title(
        "Average Detections per Frame by Split"
    )

    plt.ylabel(
        "Average detections/frame"
    )

    plt.xticks(
        rotation=40,
        ha="right"
    )

    save_plot(
        "09_split_average_detections.png"
    )

    # 10. Class distribution by split

    counts = detections.pivot_table(
        index="class_name",
        columns="split",
        values="confidence",
        aggfunc="count",
        fill_value=0
    )

    plt.figure(figsize=(9, 7))

    plt.imshow(
        counts.values,
        aspect="auto",
        cmap="viridis"
    )

    plt.colorbar(
        label="Detection count"
    )

    plt.yticks(
        range(len(counts.index)),
        counts.index
    )

    plt.xticks(
        range(len(counts.columns)),
        counts.columns
    )

    plt.title(
        "Class Counts by Split"
    )

    plt.xlabel("Split")
    plt.ylabel("Class")

    save_plot(
        "10_class_by_split_heatmap.png"
    )


# ============================================================
# MAIN
# ============================================================

def main():

    global MODEL
    global DATASET_ROOT
    global MANIFEST_DIR
    global OUT

    args = parse_args()

    MODEL = args.model.expanduser().resolve()

    DATASET_ROOT = (
        args.dataset.expanduser().resolve()
    )

    MANIFEST_DIR = (
        args.manifests.expanduser().resolve()
    )

    OUT = (
        args.output.expanduser().resolve()
    )

    print("=" * 72)

    print(
        "RAAHISENSE - FULL DATASET DETECTION"
    )

    print("=" * 72)

    print("Repository:", ROOT)
    print("Model:", MODEL)
    print("Dataset:", DATASET_ROOT)
    print("Manifests:", MANIFEST_DIR)
    print("Output:", OUT)

    # --------------------------------------------------------
    # VALIDATION
    # --------------------------------------------------------

    if not MODEL.is_file():

        raise FileNotFoundError(
            f"Model checkpoint not found: {MODEL}"
        )

    if not DATASET_ROOT.is_dir():

        raise FileNotFoundError(
            f"Dataset directory not found: {DATASET_ROOT}"
        )

    if not MANIFEST_DIR.is_dir():

        raise FileNotFoundError(
            f"Manifest directory not found: {MANIFEST_DIR}"
        )

    # --------------------------------------------------------
    # OUTPUT RESET
    # --------------------------------------------------------

    # WARNING:
    # Only the configured output directory is deleted.

    if OUT.exists():

        if OUT == ROOT or OUT == Path(OUT.anchor):

            raise ValueError(
                f"Unsafe output directory: {OUT}"
            )

        print(
            f"Deleting previous output folder: {OUT}"
        )

        shutil.rmtree(OUT)

    OUT.mkdir(
        parents=True,
        exist_ok=True
    )

    # --------------------------------------------------------
    # DEVICE INFORMATION
    # --------------------------------------------------------

    print(
        "GPU:",
        torch.cuda.get_device_name(0)
        if torch.cuda.is_available()
        else "CPU"
    )

    print(
        "PyTorch:",
        torch.__version__,
        "| CUDA:",
        torch.version.cuda
    )

    print(
        "Device:",
        DEVICE,
        "| Batch:",
        BATCH,
        "| Image size:",
        IMGSZ
    )

    # --------------------------------------------------------
    # VALIDATE ALL MANIFESTS
    # --------------------------------------------------------

    manifest_total = 0

    for seq in SEQUENCES:

        for split in SPLITS:

            part = load_manifest(
                seq,
                split
            )

            manifest_total += len(part)

            print(
                f"Validated {seq}/{split}: "
                f"{len(part)} images"
            )

    if manifest_total != EXPECTED_FRAMES:

        raise ValueError(
            f"Expected {EXPECTED_FRAMES} manifest rows, "
            f"found {manifest_total}"
        )

    # --------------------------------------------------------
    # LOAD YOLO MODEL
    # --------------------------------------------------------

    model = YOLO(
        str(MODEL)
    )

    raw_names = model.names

    names = (
        {
            int(k): str(v)
            for k, v in raw_names.items()
        }
        if isinstance(raw_names, dict)
        else {}
    )

    print(
        "Model loaded. Classes:",
        names
    )

    # --------------------------------------------------------
    # PROCESS ALL NINE SPLITS
    # --------------------------------------------------------

    summaries = []

    for seq in SEQUENCES:

        for split in SPLITS:

            summaries.append(
                process_split(
                    model,
                    names,
                    seq,
                    split
                )
            )

    # --------------------------------------------------------
    # COMBINE RESULTS
    # --------------------------------------------------------

    det_parts = []
    frame_parts = []

    for seq in SEQUENCES:

        for split in SPLITS:

            folder = OUT / seq / split

            det_parts.append(
                pd.read_csv(
                    folder / "detection_results.csv"
                )
            )

            frame_parts.append(
                pd.read_csv(
                    folder / "frame_detection_counts.csv"
                )
            )

    all_det = pd.concat(
        det_parts,
        ignore_index=True
    )

    all_frames = pd.concat(
        frame_parts,
        ignore_index=True
    )

    all_det.to_csv(
        OUT / "detection_results.csv",
        index=False,
        encoding="utf-8-sig"
    )

    all_frames.to_csv(
        OUT / "frame_detection_counts.csv",
        index=False,
        encoding="utf-8-sig"
    )

    # --------------------------------------------------------
    # VISUALIZATIONS
    # --------------------------------------------------------

    make_plots(
        all_det,
        all_frames,
        summaries
    )

    # --------------------------------------------------------
    # FINAL REPORT
    # --------------------------------------------------------

    report = {

        "experiment": (
            "RaahiSense full IDD Multimodal detection baseline"
        ),

        "status": "completed",

        "model": MODEL.name,

        "total_expected_frames": EXPECTED_FRAMES,

        "total_frames_processed": int(
            len(all_frames)
        ),

        "total_detections": int(
            len(all_det)
        ),

        "frames_with_detections": int(
            all_frames["has_detections"].sum()
        ),

        "frames_without_detections": int(
            (
                all_frames["has_detections"] == 0
            ).sum()
        ),

        "average_detections_per_frame": float(
            len(all_det) / len(all_frames)
        ),

        "mean_detection_confidence": (
            float(all_det["confidence"].mean())
            if len(all_det)
            else None
        ),

        "class_counts": (
            all_det["class_name"]
            .value_counts()
            .to_dict()
        ),

        "settings": {

            "image_size": IMGSZ,
            "confidence": CONF,
            "iou": IOU,
            "batch_size": BATCH,
            "device": str(DEVICE),
            "annotated_images_saved": SAVE_ANNOTATED,

        },

        "split_summaries": summaries,

        "metric_note": (
            "Prediction statistics are not accuracy. "
            "Precision, recall, F1 and mAP require "
            "ground-truth annotations for these evaluated frames."
        ),

    }

    write_json(
        OUT / "reports" / "full_detection_summary.json",
        report
    )

    # --------------------------------------------------------
    # FINAL VALIDATION
    # --------------------------------------------------------

    if len(all_frames) != EXPECTED_FRAMES:

        raise RuntimeError(
            f"Final frame count {len(all_frames)} "
            f"!= {EXPECTED_FRAMES}"
        )

    print("\n" + "=" * 72)

    print(
        "FULL DATASET DETECTION COMPLETED"
    )

    print("=" * 72)

    print(
        f"Frames: {len(all_frames)}/{EXPECTED_FRAMES}"
    )

    print(
        f"Detections: {len(all_det)}"
    )

    print(
        "Mean detections/frame: "
        f"{len(all_det) / len(all_frames):.3f}"
    )

    print(
        "Results:",
        OUT
    )


if __name__ == "__main__":

    main()
