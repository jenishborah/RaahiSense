
from pathlib import Path
import argparse
import csv
import json


# ============================================================
# CONFIGURATION
# ============================================================

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[2]

DEFAULT_DATASET = REPO_ROOT / "data" / "idd_multimodal"
DEFAULT_OUTPUT = (
    REPO_ROOT / "reports" / "phase2_tracking" / "dataset_audit"
)

SEQUENCES = ["d0", "d1", "d2"]
SPLITS = ["train", "val", "test"]

# Public manifest fields.
# GPS and altitude fields are deliberately excluded.
MANIFEST_FIELDS = [
    "sequence",
    "split",
    "frame_index",
    "filename",
    "timestamp",
    "image_path",
]


def parse_args():
    parser = argparse.ArgumentParser(
        description="Build and audit the IDD Multimodal dataset manifest."
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_DATASET,
        help="Path to the IDD Multimodal dataset root.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Directory for manifests and audit report.",
    )
    return parser.parse_args()


# ============================================================
# MAIN
# ============================================================

def main():
    args = parse_args()

    dataset = args.dataset.expanduser().resolve()
    output = args.output.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)

    if not dataset.exists():
        raise FileNotFoundError(
            f"Dataset directory not found: {dataset}\n"
            "Provide the dataset location using --dataset."
        )

    print("=" * 75)
    print("RAAHISENSE - FULL DATASET MANIFEST BUILDER")
    print("=" * 75)
    print(f"Dataset: {dataset}")
    print(f"Output : {output}")

    all_records = []
    split_summary = []
    errors = []
    referenced_images = set()

    for sequence in SEQUENCES:

        sequence_root = dataset / "primary" / sequence
        image_dir = sequence_root / "leftCamImgs"

        print(f"\nProcessing sequence: {sequence}")

        if not image_dir.exists():
            errors.append(f"Missing image directory: {image_dir}")
            continue

        for split in SPLITS:

            csv_path = sequence_root / f"{split}.csv"

            if not csv_path.exists():
                errors.append(f"Missing CSV: {csv_path}")
                continue

            split_records = []
            frame_indices = []
            timestamps = set()

            with open(csv_path, "r", newline="", encoding="utf-8") as f:
                reader = csv.DictReader(f)

                required_columns = {"timestamp", "image_idx"}

                if not required_columns.issubset(
                    set(reader.fieldnames or [])
                ):
                    errors.append(
                        f"Invalid columns in {csv_path}: {reader.fieldnames}"
                    )
                    continue

                for row in reader:

                    try:
                        frame_idx = int(row["image_idx"])
                    except (ValueError, TypeError):
                        errors.append(
                            f"Invalid image_idx in {csv_path}: {row}"
                        )
                        continue

                    filename = f"{frame_idx:07d}.jpg"
                    image_file = image_dir / filename

                    if not image_file.exists():
                        errors.append(f"Missing image: {image_file}")
                        continue

                    key = f"{sequence}/{filename}"

                    if key in referenced_images:
                        errors.append(
                            f"Duplicate image reference: {key}"
                        )

                    referenced_images.add(key)

                    # Relative path, portable across machines.
                    relative_image_path = (
                        Path("primary") / sequence / "leftCamImgs" / filename
                    ).as_posix()

                    record = {
                        "sequence": sequence,
                        "split": split,
                        "frame_index": frame_idx,
                        "filename": filename,
                        "timestamp": row["timestamp"],
                        "image_path": relative_image_path,
                    }

                    split_records.append(record)
                    frame_indices.append(frame_idx)
                    timestamps.add(row["timestamp"])

            manifest_path = (
                output / f"{sequence}_{split}_manifest.csv"
            )

            if split_records:
                with open(
                    manifest_path, "w", newline="", encoding="utf-8"
                ) as f:
                    writer = csv.DictWriter(
                        f,
                        fieldnames=MANIFEST_FIELDS
                    )
                    writer.writeheader()
                    writer.writerows(split_records)

            sorted_indices = sorted(frame_indices)
            gaps = []

            if sorted_indices:
                expected = set(
                    range(sorted_indices[0], sorted_indices[-1] + 1)
                )
                gaps = sorted(expected - set(sorted_indices))

            summary = {
                "sequence": sequence,
                "split": split,
                "frame_count": len(split_records),
                "first_frame": (
                    min(frame_indices) if frame_indices else None
                ),
                "last_frame": (
                    max(frame_indices) if frame_indices else None
                ),
                "unique_timestamps": len(timestamps),
                "frame_gaps": len(gaps),
                "gap_indices": gaps[:50],
                "manifest": manifest_path.name,
            }

            split_summary.append(summary)
            all_records.extend(split_records)

            print(
                f"  {split:5s}: {len(split_records):5d} frames | "
                f"Gaps: {len(gaps)}"
            )

    # ========================================================
    # AUDIT IMAGE DIRECTORIES
    # ========================================================

    print("\nAuditing image directories...")

    directory_summary = []

    for sequence in SEQUENCES:

        image_dir = dataset / "primary" / sequence / "leftCamImgs"

        if not image_dir.exists():
            continue

        images = sorted(image_dir.glob("*.jpg"))

        referenced = [
            record for record in all_records
            if record["sequence"] == sequence
        ]

        referenced_names = {
            record["filename"] for record in referenced
        }

        actual_names = {image.name for image in images}

        unreferenced = sorted(actual_names - referenced_names)
        missing = sorted(referenced_names - actual_names)

        directory_summary.append({
            "sequence": sequence,
            "actual_images": len(images),
            "referenced_images": len(referenced_names),
            "unreferenced_images": len(unreferenced),
            "missing_images": len(missing),
            "unreferenced_examples": unreferenced[:20],
        })

    # ========================================================
    # SAVE COMBINED MANIFEST
    # ========================================================

    combined_path = output / "idd_multimodal_full_manifest.csv"

    if all_records:
        with open(
            combined_path, "w", newline="", encoding="utf-8"
        ) as f:
            writer = csv.DictWriter(
                f,
                fieldnames=MANIFEST_FIELDS
            )
            writer.writeheader()
            writer.writerows(all_records)

    # ========================================================
    # SAVE REPORT
    # ========================================================

    total_actual = sum(
        item["actual_images"] for item in directory_summary
    )

    total_referenced = sum(
        item["referenced_images"] for item in directory_summary
    )

    total_unreferenced = sum(
        item["unreferenced_images"] for item in directory_summary
    )

    report = {
        "dataset": "IDD Multimodal",
        "total_manifest_records": len(all_records),
        "total_unique_referenced_images": len(referenced_images),
        "total_actual_images": total_actual,
        "total_unreferenced_images": total_unreferenced,
        "split_summary": split_summary,
        "directory_summary": directory_summary,
        "errors": errors,
        "combined_manifest": combined_path.name,
        "privacy_note": (
            "Public manifests omit latitude, longitude and altitude. "
            "Image paths are relative to the dataset root."
        ),
    }

    report_path = output / "dataset_manifest_audit.json"

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=4)

    # ========================================================
    # PRINT REPORT
    # ========================================================

    print("\n" + "=" * 75)
    print("FULL DATASET AUDIT REPORT")
    print("=" * 75)

    print(f"Total manifest records : {len(all_records)}")
    print(f"Unique referenced      : {len(referenced_images)}")
    print(f"Actual images          : {total_actual}")
    print(f"Unreferenced images    : {total_unreferenced}")
    print(f"Errors                 : {len(errors)}")

    print("\nSEQUENCE SUMMARY")

    for item in directory_summary:
        print(
            f"{item['sequence']}: "
            f"Actual={item['actual_images']}, "
            f"Referenced={item['referenced_images']}, "
            f"Unreferenced={item['unreferenced_images']}, "
            f"Missing={item['missing_images']}"
        )

    print("\nSPLIT SUMMARY")

    for item in split_summary:
        print(
            f"{item['sequence']}/{item['split']}: "
            f"{item['frame_count']} frames | "
            f"{item['first_frame']} -> {item['last_frame']} | "
            f"Gaps={item['frame_gaps']}"
        )

    if errors:
        print("\nERRORS:")
        for error in errors[:30]:
            print(" -", error)

    print("\nCombined manifest:", combined_path)
    print("Audit report:", report_path)

    print("=" * 75)

    if not errors and total_referenced == total_actual:
        print("SUCCESS: All dataset images are accounted for.")
    elif not errors:
        print("AUDIT COMPLETE: Review unreferenced images before inference.")
    else:
        print("AUDIT NEEDS ATTENTION: Resolve errors before inference.")

    print("=" * 75)


if __name__ == "__main__":
    main()
