# Phase 2: Multi-Object Tracking Methodology

## 1. Introduction

The second phase of RaahiSense focuses on multi-object tracking of road users in Indian driving environments. Following the development of the YOLOv8s-based object detection model, this phase extends frame-level object detection into temporal object association across consecutive video frames.

The purpose is to maintain consistent track identities for detected road users and generate structured track observations that can support subsequent trajectory extraction and road-user activity understanding.

Two tracking algorithms, ByteTrack and BoT-SORT, are evaluated using the same trained YOLOv8s detector and the IDD Multimodal dataset.

The comparison examines processing throughput, track observations, track lifespan and a fragmentation proxy. The evaluation is descriptive and does not claim identity accuracy in the absence of verified object-level tracking ground truth.

## 2. Research Objectives

The objectives of this phase are:

1. To integrate the trained YOLOv8s detector with multi-object tracking algorithms.
2. To process the IDD Multimodal dataset across its available sequences and splits.
3. To evaluate ByteTrack and BoT-SORT under consistent detection settings.
4. To examine track observations and track lifespan characteristics.
5. To compare processing throughput under the recorded hardware and execution conditions.
6. To generate structured tracking outputs and visual evidence for subsequent trajectory analysis.

## 3. Dataset Description

### 3.1 IDD Multimodal Dataset

The experiments use the IDD Multimodal dataset. Its primary left-camera images provide the visual input for object detection and tracking.

The dataset also contains supplementary right-camera images, LiDAR data and OBD data. These supplementary modalities are not used as inputs to the Phase 2 tracker comparison.

The dataset is organised into three sequences: d0, d1 and d2. Each sequence contains training, validation and test splits.

### 3.2 Dataset Distribution

The dataset manifest audit identified the following image counts:

| Sequence | Training | Validation | Testing | Total |
|---|---:|---:|---:|---:|
| d0 | 2,211 | 930 | 1,390 | 4,531 |
| d1 | 2,166 | 870 | 1,315 | 4,351 |
| d2 | 2,046 | 1,110 | 1,505 | 4,661 |
| **Total** | **6,423** | **2,910** | **4,210** | **13,543** |

All nine sequence-split combinations were included in the experiment.

### 3.3 Dataset Integrity Audit

A dataset manifest was generated to identify the frames referenced by the dataset split files.

The audit recorded:

- Total manifest records: 13,543.
- Unique referenced images: 13,543.
- Existing referenced images: 13,543.
- Missing images: 0.
- Unreferenced images: 0.
- Frame gaps: 0 across the nine sequence-split combinations.

The public manifests store image paths relative to the dataset root. GPS latitude, longitude and altitude fields are excluded from the published manifests.

## 4. Object Detection Baseline

### 4.1 YOLOv8s Detector

The previously trained YOLOv8s model is used as the object detection component of the tracking pipeline.

The detector was trained on the IDD Detection dataset and supports 15 classes relevant to road-user and traffic-scene understanding.

The trained checkpoint is named `best.pt`. The checkpoint is maintained outside the public repository.

### 4.2 Detection Configuration

| Parameter | Value |
|---|---|
| Model architecture | YOLOv8s |
| Input image size | 640 × 640 |
| Confidence threshold | 0.25 |
| IoU threshold | 0.45 |
| Batch size | 4 |
| Inference device | NVIDIA GPU |

The detection baseline processed all 13,543 frames and generated 203,435 detections.

The mean number of detections per frame was approximately 15.02, and every processed frame contained at least one detection.

The mean detection confidence was approximately 0.632. This value represents the average confidence of the generated detections and must not be interpreted as detection accuracy.

### 4.3 Class Distribution

The observed detection counts were:

| Class | Detection observations |
|---|---:|
| Motorcycle | 66,933 |
| Car | 51,128 |
| Rider | 39,065 |
| Person | 24,931 |
| Autorickshaw | 9,579 |
| Truck | 4,057 |
| Bus | 3,724 |
| Vehicle fallback | 1,784 |
| Traffic sign | 993 |
| Bicycle | 946 |
| Animal | 289 |
| Traffic light | 6 |
| Caravan | 0 |
| Train | 0 |
| Trailer | 0 |
| **Total** | **203,435** |

These values represent detector outputs, not manually verified object counts.

## 5. Multi-Object Tracking Methodology

### 5.1 General Tracking Pipeline

The tracking pipeline receives consecutive left-camera frames and applies the trained YOLOv8s detector to identify road users.

The resulting bounding boxes, class labels and confidence scores are passed to the selected tracker.

The tracker associates detections across frames and assigns track identifiers to maintain temporal continuity.

The resulting track observations contain information required for subsequent trajectory processing.

The processing sequence is:

1. Load a dataset frame.
2. Run YOLOv8s object detection.
3. Extract bounding boxes, class labels and confidence scores.
4. Associate detections with existing tracks.
5. Assign or maintain track identifiers.
6. Store track observations with frame references.
7. Repeat for the sequence.
8. Generate tracker summaries and visual outputs.

### 5.2 ByteTrack

ByteTrack is used as the first tracking algorithm.

It performs detection association using confidence-based matching. Its configuration uses both high-confidence and low-confidence detection thresholds to support association across consecutive frames.

The experiment uses the following configuration:

| Parameter | Value |
|---|---:|
| Tracker type | ByteTrack |
| High detection threshold | 0.25 |
| Low detection threshold | 0.10 |
| New track threshold | 0.25 |
| Track buffer | 30 |
| Match threshold | 0.80 |
| Fuse score | True |

The configuration is maintained in `tracking/configs/bytetrack.yaml`.

### 5.3 BoT-SORT

BoT-SORT is used as the second tracking algorithm.

In addition to detection-based association, the selected configuration uses sparse optical-flow-based global motion compensation.

Appearance-based re-identification is disabled in this experiment.

The configuration is:

| Parameter | Value |
|---|---|
| Tracker type | BoT-SORT |
| High detection threshold | 0.25 |
| Low detection threshold | 0.10 |
| New track threshold | 0.25 |
| Track buffer | 30 |
| Match threshold | 0.80 |
| Fuse score | True |
| Global motion compensation | sparseOptFlow |
| Proximity threshold | 0.50 |
| Appearance threshold | 0.80 |
| Re-identification | Disabled |

The configuration is maintained in `tracking/configs/botsort.yaml`.

### 5.4 Consistency of Experimental Settings

Both tracking algorithms use the same:

- YOLOv8s checkpoint.
- Input image size.
- Detection confidence threshold.
- Detection IoU threshold.
- Dataset manifests.
- Dataset sequences and splits.

The tracker-specific configurations remain different because they correspond to the respective algorithms.

The default tracker parameters used in the experiment were not subjected to tracker-specific hyperparameter tuning.

## 6. Experimental Execution

The experiment covers three sequences and three splits per sequence, resulting in nine sequence-split combinations.

Both trackers were executed independently on all nine combinations.

A fresh model instance was used for each split, with persistent tracking enabled within that split. Track identifiers are therefore local to each independently processed split.

The tracking scripts perform detection in tracking mode rather than consuming the previously saved detection CSV files as their tracker input. Consequently, the detection and tracking stages involve separate inference executions.

The tracker comparison script reads the saved outputs from both experiments. It does not perform new detection or tracking inference.

## 7. Evaluation Metrics

The comparison uses descriptive metrics calculated from the saved tracking outputs.

### 7.1 Total Frames Processed

The total number of frames processed by each tracker.

\[
F = \sum_{s=1}^{n} F_s
\]

where \(F_s\) is the number of processed frames in a sequence-split combination.

### 7.2 Track Observations

A track observation represents a bounding-box record associated with a track identifier in a particular frame.

The total number of track observations is:

\[
O = \sum_{i=1}^{N} O_i
\]

where \(O_i\) represents an individual recorded track observation.

Track observations are not equivalent to unique physical objects.

### 7.3 Processing Throughput

Processing throughput is measured as the number of frames processed per second.

\[
FPS = \frac{F}{T}
\]

where:

- \(F\) is the number of processed frames.
- \(T\) is the measured wall-clock processing time in seconds.

The reported throughput is based on the recorded execution conditions and hardware.

### 7.4 Track Lifespan

Track lifespan is calculated from the observed frame-index range of a track.

It describes the number of frame positions spanned by an observed track and is reported in frames, not seconds.

The mean and median lifespan are used to describe the distribution of observed track durations.

### 7.5 Fragmentation Proxy

The experiment uses a fragmentation proxy based on observed track segments separated by frame gaps.

A gap-separated segment is counted when observations belonging to a track are separated by missing frame indices.

This metric provides a descriptive indication of discontinuities in the saved observations.

It is not a validated identity-switch metric and must not be interpreted as a direct measurement of ID switches.

### 7.6 Tracking Accuracy Metrics

Metrics such as MOTA, IDF1 and HOTA are not reported.

Their calculation requires verified object-level tracking ground truth and an appropriate evaluation procedure. The current comparison does not establish those conditions.

## 8. Experimental Results

Both algorithms processed the same 13,543 frames.

### 8.1 Overall Comparison

| Metric | ByteTrack | BoT-SORT |
|---|---:|---:|
| Frames processed | 13,543 | 13,543 |
| Track observations | 161,411 | 170,024 |
| Sum of split-local track IDs | 5,307 | 4,969 |
| Wall-clock time (seconds) | 666.18 | 985.49 |
| Wall-clock time (minutes) | 11.10 | 16.42 |
| Overall throughput (FPS) | 20.33 | 13.74 |
| Mean track lifespan (frames) | 34.86 | 38.42 |
| Median track lifespan (frames) | 16 | 20 |
| Mean fragmentation proxy per track | 0.965 | 1.141 |

### 8.2 Track Observation Comparison

BoT-SORT produced 170,024 track observations, compared with 161,411 for ByteTrack.

The difference is:

\[
170024 - 161411 = 8613
\]

This represents approximately 5.33% more recorded track observations for BoT-SORT relative to ByteTrack.

A larger number of track observations does not necessarily indicate more accurate tracking or a greater number of correctly identified physical objects.

### 8.3 Processing Throughput

ByteTrack achieved an overall wall-clock throughput of approximately 20.33 FPS, while BoT-SORT achieved approximately 13.74 FPS.

Under the recorded execution conditions, ByteTrack processed frames at a higher rate.

The observed runtime difference is specific to the hardware and execution conditions used for this experiment.

### 8.4 Track Lifespan

BoT-SORT recorded a higher mean track lifespan of approximately 38.42 frames, compared with 34.86 frames for ByteTrack.

Its median track lifespan was 20 frames, compared with 16 frames for ByteTrack.

These results describe the observed track lifespan distributions. They do not independently establish identity consistency.

### 8.5 Fragmentation Proxy

ByteTrack recorded a mean fragmentation proxy of approximately 0.965, compared with approximately 1.141 for BoT-SORT.

The lower value indicates fewer gap-separated observed segments under the proxy used in this analysis.

It should not be interpreted as a lower ID-switch rate because the proxy is not a validated identity-switch metric.

## 9. Interpretation and Limitations

The experiment demonstrates that both trackers can generate track observations across all 13,543 processed frames.

The recorded results show different operational characteristics:

- ByteTrack achieved higher processing throughput.
- BoT-SORT generated more track observations.
- BoT-SORT recorded higher mean and median track lifespans.
- ByteTrack recorded a lower fragmentation proxy.

These results are descriptive and should not be used to claim that one tracker has superior identity accuracy.

The following limitations apply:

1. Track identifiers are local to each independently processed split.
2. The sum of split-local track IDs is not a globally unique object count.
3. Track observations represent track-box records, not unique objects.
4. The fragmentation proxy is based on frame gaps and is not a validated ID-switch metric.
5. Track lifespan is measured in frame indices, not seconds.
6. MOTA, IDF1 and HOTA are not available without verified object-level tracking ground truth.
7. Runtime comparisons depend on the recorded hardware and execution conditions.
8. All three dataset splits were processed for inference and tracking. This does not constitute supervised tracker training.

## 10. Outputs and Reproducibility

The Phase 2 implementation maintains the following outputs:

- Dataset manifests and audit reports.
- Detection baseline summary.
- ByteTrack experiment summary.
- BoT-SORT experiment summary.
- Tracker comparison tables.
- Track lifespan analysis.
- Class-wise tracking observations.
- Tracker performance charts.
- Selected contact sheets and visualizations.

The corresponding repository locations are:

```text
reports/phase2_tracking/
├── dataset_audit/
├── detection_baseline/
└── tracker_comparison/

results/phase2_tracking/
└── visualizations/
```

Large datasets, model checkpoints, bulk inference CSV files and individual four-panel comparison images are maintained outside the public repository.

## 11. Transition to Phase 3

The tracking observations generated in Phase 2 form the basis for the next stage of RaahiSense.

The next stage will focus on extracting temporal information from the tracked road users and understanding their activities in relation to the ego vehicle.

The planned processing stages are:

1. Track observation validation.
2. Track-level trajectory construction.
3. Temporal feature extraction.
4. Road-user movement and activity analysis.
5. Ego-vehicle context integration.
6. Structured timestamped event generation.

Image-coordinate features such as pixel displacement and pixel velocity must be distinguished from physical measurements. Conversion into real-world units requires suitable camera calibration or another validated measurement method.

Subsequent stages will use these outputs to support evidence-based road-user activity understanding in Indian driving environments.

## 12. Conclusion

Phase 2 implemented a multi-object tracking pipeline using YOLOv8s with ByteTrack and BoT-SORT on 13,543 frames from the IDD Multimodal dataset.

Both trackers were evaluated using consistent detection settings across nine sequence-split combinations.

The comparison identified differences in processing throughput, track observations, lifespan and the gap-based fragmentation proxy. These results provide a descriptive baseline for subsequent trajectory and temporal activity analysis.

The current evaluation does not establish tracking identity accuracy. Further validation using suitable tracking ground truth would be required for standard identity and tracking accuracy metrics.

The outputs of this phase are intended to support the development of the subsequent road-user activity understanding and vehicle-context integration stages of RaahiSense.