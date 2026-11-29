# RaahiSense – Phase 2 Tracking Reports

## 1. Overview

This directory contains the reports generated during Phase 2 of RaahiSense, which evaluates multi-object tracking using ByteTrack and BoT-SORT on the IDD Multimodal dataset.

The reports document dataset integrity, detection baseline statistics, tracker performance and comparative analysis.

The experiments cover three sequences (d0, d1 and d2), each with training, validation and test splits, resulting in nine sequence-split combinations and 13,543 processed frames.

## 2. Directory Structure

```text
reports/
└── phase2_tracking/
    │
    ├── README.md
    │
    ├── dataset_audit/
    │   ├── d0_train_manifest.csv
    │   ├── d0_val_manifest.csv
    │   ├── d0_test_manifest.csv
    │   ├── d1_train_manifest.csv
    │   ├── d1_val_manifest.csv
    │   ├── d1_test_manifest.csv
    │   ├── d2_train_manifest.csv
    │   ├── d2_val_manifest.csv
    │   ├── d2_test_manifest.csv
    │   ├── idd_multimodal_full_manifest.csv
    │   └── dataset_manifest_audit.json
    │
    ├── detection_baseline/
    │
    └── tracker_comparison/
        ├── bytetrack_all_splits_analysis.csv
        ├── classwise_tracking_observations.csv
        ├── overall_tracker_comparison.csv
        ├── tracker_comparison_summary.json
        ├── tracker_split_comparison.csv
        └── track_lifespan_analysis.csv
```

## 3. Dataset Audit Reports

Location: `dataset_audit/`

The dataset audit reports establish the integrity and organisation of the image frames used in the experiments.

### 3.1 Split Manifests

Nine CSV files describe the frames belonging to each sequence and split.

Each manifest contains:

- Sequence identifier.
- Split name.
- Frame index.
- Image filename.
- Timestamp.
- Dataset-relative image path.

These files provide the frame references used by the Phase 2 processing pipeline.

### 3.2 Full Dataset Manifest

`idd_multimodal_full_manifest.csv`

Combines the records from all nine sequence-split combinations into one manifest.

### 3.3 Dataset Audit Summary

`dataset_manifest_audit.json`

Contains the dataset integrity audit results, including:

| Audit item | Result |
|---|---:|
| Manifest records | 13,543 |
| Unique referenced images | 13,543 |
| Existing images | 13,543 |
| Missing images | 0 |
| Unreferenced images | 0 |
| Frame gaps | 0 |

GPS latitude, longitude and altitude are excluded from the public manifest outputs.

## 4. Detection Baseline Reports

Location: `detection_baseline/`

This directory is intended to contain the summary of the YOLOv8s detection experiment.

The baseline experiment processed 13,543 frames and generated 203,435 detection observations.

The reported mean detections per frame were approximately 15.02, and the mean detection confidence was approximately 0.632.

The mean confidence is a detector-output statistic, not a measure of detection accuracy.

The detector checkpoint is maintained outside the public repository.

## 5. Tracker Comparison Reports

Location: `tracker_comparison/`

These files contain the quantitative comparison of ByteTrack and BoT-SORT.

| File | Description |
|---|---|
| `overall_tracker_comparison.csv` | Overall performance metrics for both trackers. |
| `tracker_split_comparison.csv` | Comparison across all nine sequence-split combinations. |
| `track_lifespan_analysis.csv` | Track lifespan statistics. |
| `bytetrack_all_splits_analysis.csv` | Detailed ByteTrack analysis across all splits. |
| `classwise_tracking_observations.csv` | Class-wise distribution of tracking observations. |
| `tracker_comparison_summary.json` | Machine-readable experiment summary and methodological notes. |

## 6. Visualization Reports

Location: `results/phase2_tracking/visualizations/`

The visualization directory contains charts and selected contact sheets generated from the saved tracking outputs.

### 6.1 Performance Charts

| Chart | Description |
|---|---|
| `01_track_observations_by_split.png` | Track observation counts across the nine splits. |
| `02_unique_track_ids_by_split.png` | Split-local track ID counts. |
| `03_fps_by_split.png` | Processing throughput across the splits. |
| `04_mean_track_lifespan.png` | Mean observed track lifespan comparison. |
| `05_fragmentation_proxy.png` | Comparison using the gap-based fragmentation proxy. |
| `06_classwise_observations.png` | Class-wise tracking observation distribution. |
| `07_track_lifespan_distribution.png` | Distribution of observed track lifespans. |

### 6.2 Contact Sheets

The contact sheets provide selected visual examples of the tracking outputs for the three sequences and their respective splits.

They are intended for qualitative inspection of tracker behaviour, object association and temporal continuity.

### 6.3 Four-Panel Visualizations

The experiment generated 45 four-panel visualizations, with five selected visualizations per sequence-split combination.

These individual images are retained locally but excluded from Git tracking to avoid publishing a large collection of generated images.

The charts and contact sheets remain included in the repository.

## 7. Overall Tracker Results

Both trackers processed the same 13,543 frames.

| Metric | ByteTrack | BoT-SORT |
|---|---:|---:|
| Track observations | 161,411 | 170,024 |
| Sum of split-local track IDs | 5,307 | 4,969 |
| Wall-clock time (seconds) | 666.18 | 985.49 |
| Overall throughput (FPS) | 20.33 | 13.74 |
| Mean track lifespan (frames) | 34.86 | 38.42 |
| Median track lifespan (frames) | 16 | 20 |
| Mean fragmentation proxy per track | 0.965 | 1.141 |

### 7.1 Main Observations

- BoT-SORT generated 8,613 more track observations than ByteTrack.
- ByteTrack achieved higher throughput under the recorded execution conditions.
- BoT-SORT recorded higher mean and median track lifespans.
- ByteTrack recorded a lower mean fragmentation proxy.

These observations describe the saved experiment outputs. They do not establish that either tracker has higher identity accuracy.

## 8. Interpretation Guidelines

The following distinctions are necessary when interpreting the reports:

**Track observations:** These are recorded bounding-box observations associated with track IDs. They are not unique physical objects.

**Track IDs:** IDs are local to each independently processed split. Their sum cannot be interpreted as the number of globally unique road users.

**Track lifespan:** Lifespan is measured in frame indices, not seconds.

**Fragmentation proxy:** The metric counts observed segments separated by frame gaps. It is not a validated ID-switch metric.

**FPS:** Throughput is based on the recorded wall-clock execution time and hardware.

**Tracking accuracy:** MOTA, IDF1 and HOTA are not reported because verified object-level tracking ground truth was not established for this comparison.

## 9. Reproducibility and Data Management

The repository contains the manifests, summary reports, comparison tables, charts and selected visualizations needed to inspect the published Phase 2 results.

The following remain external:

- Raw IDD Multimodal dataset.
- Trained YOLOv8s checkpoint.
- Bulk detection and tracking outputs.
- Individual four-panel comparison images.

The experiment summary JSON files use sanitized external-path descriptions. Public reports should not expose local machine paths or private dataset information.

## 10. Related Documentation

- [Tracking implementation guide](../../tracking/README.md)
- [Phase 2 tracking methodology](../../docs/phase2_tracking_methodology.md)

---

**RaahiSense – Phase 2: Multi-Object Tracking**