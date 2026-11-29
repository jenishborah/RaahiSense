# RaahiSense – Phase 2: Multi-Object Tracking

## 1. Overview

Phase 2 of RaahiSense implements and evaluates multi-object tracking for road users in Indian driving environments.

The tracking pipeline uses the YOLOv8s object detector developed in Phase 1 and evaluates two tracking algorithms:

- **ByteTrack**
- **BoT-SORT**

Both trackers are evaluated on the IDD Multimodal dataset using the same trained detector and detection settings.

The objective is to examine their tracking behaviour, processing speed, track lifespan and fragmentation characteristics before proceeding to trajectory analysis and road-user activity understanding.

## 2. Pipeline

```text
IDD Multimodal Dataset
          |
          v
    Dataset Manifest
          |
          v
   YOLOv8s Detector
      (best.pt)
          |
          +----------------------+
          |                      |
          v                      v
      ByteTrack              BoT-SORT
          |                      |
          v                      v
   Track Observations     Track Observations
          |                      |
          +----------+-----------+
                     |
                     v
             Tracker Analysis
                     |
                     v
          Performance Comparison
                     |
                     v
          Visualizations & Reports
```

## 3. Repository Structure

```text
tracking/
│
├── configs/
│   ├── bytetrack.yaml
│   ├── botsort.yaml
│   └── classes.yaml
│
├── scripts/
│   ├── 07_build_full_dataset_manifest.py
│   ├── 08_full_dataset_detection.py
│   ├── 09_run_bytetrack.py
│   ├── 10_analyze_bytetrack.py
│   ├── 11_run_botsort.py
│   └── 12_compare_trackers.py
│
└── README.md
```

Phase 2 reports and selected visualizations are stored separately:

```text
reports/
└── phase2_tracking/
    ├── dataset_audit/
    ├── detection_baseline/
    └── tracker_comparison/

results/
└── phase2_tracking/
    └── visualizations/
```

## 4. Dataset

The experiments use the IDD Multimodal dataset.

The primary left-camera images are used as the visual input to the detection and tracking pipeline. The dataset also contains supplementary right-camera, LiDAR and OBD data.

Expected external dataset structure:

```text
idd_multimodal/
│
├── primary/
│   ├── d0/
│   │   ├── leftCamImgs/
│   │   ├── train.csv
│   │   ├── val.csv
│   │   └── test.csv
│   │
│   ├── d1/
│   └── d2/
│
├── secondary/
│   ├── d0/
│   ├── d1/
│   └── d2/
│
└── supplement/
    ├── lidar/
    └── obd/
```

### Dataset manifest

The manifest contains references to the image frames used in the experiments.

The completed dataset audit recorded:

| Split | Frames |
|---|---:|
| Train | 6,423 |
| Validation | 2,910 |
| Test | 4,210 |
| **Total** | **13,543** |

All nine sequence-split combinations were checked.

The audit reported:

- 13,543 manifest records.
- 13,543 unique referenced images.
- 13,543 existing images.
- Zero missing images.
- Zero unreferenced images.
- Zero frame gaps.

Public manifests use dataset-relative image paths. GPS latitude, longitude and altitude are excluded.

## 5. Detection Model

The tracking experiments use the previously trained YOLOv8s detector.

| Parameter | Value |
|---|---|
| Model | YOLOv8s |
| Checkpoint | `best.pt` |
| Dataset | IDD Detection |
| Number of classes | 15 |
| Image size | 640 × 640 |
| Confidence threshold | 0.25 |
| IoU threshold | 0.45 |
| Detection batch size | 4 |

The trained model checkpoint is maintained externally and is not included in this repository.

### Detector classes

The detector supports the following classes:

| ID | Class |
|---:|---|
| 0 | motorcycle |
| 1 | rider |
| 2 | car |
| 3 | person |
| 4 | autorickshaw |
| 5 | truck |
| 6 | vehicle fallback |
| 7 | bus |
| 8 | traffic sign |
| 9 | animal |
| 10 | traffic light |
| 11 | bicycle |
| 12 | caravan |
| 13 | train |
| 14 | trailer |

## 6. Tracking Algorithms

### 6.1 ByteTrack

ByteTrack associates detections across consecutive frames using confidence-based matching.

Configuration:

| Parameter | Value |
|---|---:|
| Tracker type | bytetrack |
| High threshold | 0.25 |
| Low threshold | 0.10 |
| New track threshold | 0.25 |
| Track buffer | 30 |
| Match threshold | 0.80 |
| Fuse score | True |

Configuration file:

`tracking/configs/bytetrack.yaml`

### 6.2 BoT-SORT

BoT-SORT combines detection-based association with camera-motion compensation.

Configuration:

| Parameter | Value |
|---|---|
| Tracker type | botsort |
| High threshold | 0.25 |
| Low threshold | 0.10 |
| New track threshold | 0.25 |
| Track buffer | 30 |
| Match threshold | 0.80 |
| Fuse score | True |
| GMC method | sparseOptFlow |
| Proximity threshold | 0.50 |
| Appearance threshold | 0.80 |
| Re-identification | Disabled |

Configuration file:

`tracking/configs/botsort.yaml`

Both configurations use the default tracker parameters used in the experiments. No tracker-specific parameter tuning was performed.

## 7. Scripts and Their Responsibilities

Scripts are numbered to reflect the Phase 2 workflow.

| Script | Responsibility |
|---|---|
| `07_build_full_dataset_manifest.py` | Builds and audits the full dataset manifest. |
| `08_full_dataset_detection.py` | Runs YOLOv8s detection across the manifest frames. |
| `09_run_bytetrack.py` | Runs ByteTrack on the dataset sequences. |
| `10_analyze_bytetrack.py` | Analyses the saved ByteTrack observations. |
| `11_run_botsort.py` | Runs BoT-SORT on the dataset sequences. |
| `12_compare_trackers.py` | Compares saved tracker outputs and generates reports and visualizations. |

**Important:** The completed experiments have already been executed. Running the detection and tracker scripts again is unnecessary if the existing experiment outputs are available.

Script `12_compare_trackers.py` analyses saved results. It does not rerun detection or tracking.

## 8. Requirements

The project was developed and tested in a Windows environment using Python and an NVIDIA GPU.

Main dependencies include:

- Python
- PyTorch with CUDA support
- Ultralytics
- NumPy
- Pandas
- Matplotlib
- OpenCV
- PyYAML

The recorded experiment environment used:

| Component | Version / Specification |
|---|---|
| Python | 3.14.0 |
| PyTorch | 2.11.0+cu128 |
| Ultralytics | 8.4.220 |
| GPU | NVIDIA RTX 2050, 4 GB VRAM |

These are the recorded experiment environment details, not a guarantee that every dependency combination will work on another machine.

## 9. External Dependencies

The following files are required to reproduce the inference experiments:

1. IDD Multimodal dataset.
2. Trained YOLOv8s checkpoint (`best.pt`).
3. Python environment with compatible CUDA and Ultralytics dependencies.

The dataset and checkpoint are not distributed in this repository.

The scripts accept external paths through command-line arguments. Default paths may need to be changed for another machine.

## 10. Running the Scripts

Open PowerShell from the repository root:

```powershell
cd C:\RaahiSense_GitHub\RaahiSense
```

Activate the virtual environment, if configured:

```powershell
.\.venv\Scripts\Activate.ps1
```

### Check script arguments

The following commands display available arguments. They do not execute model inference.

```powershell
python .\tracking\scripts\08_full_dataset_detection.py --help

python .\tracking\scripts\09_run_bytetrack.py --help

python .\tracking\scripts\11_run_botsort.py --help

python .\tracking\scripts\12_compare_trackers.py --help
```

### Reproducing the comparison from saved outputs

If the original experiment outputs are available, run:

```powershell
python .\tracking\scripts\12_compare_trackers.py `
  --experiment-root "C:\RaahiSense_Test_Evaluation"
```

This reads the existing detection and tracking outputs and writes comparison reports and selected visualizations into the repository.

It does not rerun detection or tracking.

For a new experiment, first verify the external dataset and model paths, then use the relevant script's `--help` output to configure its arguments.

**Warning:** The full detection script resets its configured output directory before processing. Check the output path before running it.

## 11. Experimental Results

Both trackers processed the same 13,543 frames.

| Metric | ByteTrack | BoT-SORT |
|---|---:|---:|
| Frames processed | 13,543 | 13,543 |
| Track observations | 161,411 | 170,024 |
| Sum of split-local track IDs | 5,307 | 4,969 |
| Wall-clock time (seconds) | 666.18 | 985.49 |
| Overall throughput (FPS) | 20.33 | 13.74 |
| Mean track lifespan (frames) | 34.86 | 38.42 |
| Median track lifespan (frames) | 16 | 20 |
| Mean fragmentation proxy per track | 0.965 | 1.141 |

### Initial observations

- BoT-SORT produced 8,613 more track observations than ByteTrack.
- ByteTrack achieved higher processing throughput in the recorded experiment.
- BoT-SORT recorded higher mean and median track lifespans.
- ByteTrack recorded a lower fragmentation proxy.

These observations describe the outputs of the experiment. They do not establish that either tracker has higher identity accuracy.

## 12. Evaluation Limitations

The following limitations must be considered when interpreting the results:

1. Track IDs are local to each independently processed split.
2. The sum of split-local track IDs is not a globally unique object count.
3. Track observations are track-box records, not unique objects.
4. The fragmentation proxy counts observed segments separated by frame gaps.
5. The fragmentation proxy is not a validated ID-switch metric.
6. Track lifespan is measured in frame indices, not seconds.
7. MOTA, IDF1 and HOTA require verified object-level tracking ground truth.
8. Runtime comparisons are specific to the recorded hardware and execution conditions.
9. Train, validation and test splits were processed for inference and tracking; this was not supervised tracker training.

## 13. Next Research Stage

The outputs of Phase 2 will provide the input for subsequent RaahiSense research stages:

1. Track-level trajectory extraction.
2. Temporal feature calculation.
3. Road-user activity understanding.
4. Integration of ego-vehicle context.
5. Timestamped road-user event representation.
6. Evidence retrieval and ranking.
7. Grounded explanation generation using a locally deployed small language model.
8. Simulation-based validation and ARM edge deployment.

Trajectory features derived from image coordinates must be distinguished from physical measurements. For example, pixel displacement per second is not equivalent to metres per second without an appropriate calibration method.

## 14. Research Reproducibility

The repository maintains:

- Dataset manifests and audit reports.
- Tracker configuration files.
- Experiment scripts.
- Tracker comparison tables.
- Summary JSON reports.
- Selected charts and contact sheets.

Large raw datasets, model checkpoints, bulk inference outputs and individual four-panel comparison images are maintained outside the public repository.

The reported results should be interpreted alongside the methodological limitations described above.

---

**RaahiSense – Evidence-Based Road-User Activity Understanding and Vehicle Context Integration in Indian Driving Environments.**