# Project 01 — Brain Tumor Segmentation Pipeline

**Modality:** Multi-parametric MRI (T1w, T1ce, T2w, T2-FLAIR)  
**Dataset:** BraTS 2020 (Brain Tumor Segmentation Challenge) — CC BY 4.0  
**Platform:** 3D Slicer 5.6 + Python 3.9  

---

## Clinical Background

Glioblastoma multiforme (GBM) and lower-grade gliomas represent the most common and lethal primary brain tumors in adults. Accurate delineation of tumor sub-regions — the necrotic core, peritumoral edema, and contrast-enhancing rim — is essential for surgical planning, radiotherapy target volume definition, and treatment response assessment. Manual segmentation by neuroradiologists is time-intensive and subject to inter-rater variability; automated pipelines reduce turnaround time and improve consistency across multi-site studies.

This pipeline was developed to produce research-quality segmentations suitable for AI model training and validation, with emphasis on generating reliable ground truth labels from multi-parametric MRI sequences.

---

## Dataset

| Property | Detail |
|----------|--------|
| Source | BraTS 2020 Challenge (Synapse platform) |
| License | Creative Commons CC BY 4.0 |
| Cases | 369 training cases with expert annotations |
| Modalities | T1, T1ce (gadolinium), T2, T2-FLAIR |
| Format | NIfTI (.nii.gz), 1mm isotropic, skull-stripped |
| Labels | 0=background, 1=necrotic core, 2=peritumoral edema, 4=enhancing tumor |
| Access | https://www.synapse.org/#!Synapse:syn23747219 |

Download the dataset using the provided script:
```bash
python data/download_brats2020.py
```

---

## Pipeline Overview

```
Raw NIfTI (T1, T1ce, T2, FLAIR)
        │
        ▼
  Preprocessing
  (co-registration, N4 bias correction, intensity normalization)
        │
        ▼
  3D Slicer Scene Assembly
  (multi-volume layout, linked crosshairs)
        │
        ▼
  Segmentation (3 approaches)
  ├── Semi-automatic: GrowCut + Segment Editor tools
  ├── Automated: TotalSegmentator (brain module)
  └── AI inference: nnU-Net pretrained on BraTS
        │
        ▼
  Post-processing
  (morphological cleanup, connected components, label smoothing)
        │
        ▼
  QA & Statistics
  (Dice, Hausdorff HD95, volume measurements, segment statistics)
        │
        ▼
  Export
  (NIfTI labels, STL surfaces, DICOM SEG, Slicer .mrb scene)
```

---

## Key Scripts

| Script | Description |
|--------|-------------|
| `scripts/slicer_segmentation_pipeline.py` | Main pipeline: load, segment, measure, export |
| `scripts/batch_processor.py` | Batch all cases with logging and error handling |
| `scripts/segment_statistics.py` | Per-label volume, surface area, Dice vs ground truth |
| `scripts/preprocessing.py` | N4 bias correction, co-registration, normalization |
| `data/download_brats2020.py` | Synapse API download helper |

---

## Representative Results

| Sub-region | Dice (mean ± SD) | HD95 (mm) |
|------------|-----------------|-----------|
| Whole Tumor | 0.912 ± 0.041 | 4.3 ± 2.1 |
| Tumor Core | 0.874 ± 0.063 | 6.1 ± 3.4 |
| Enhancing Tumor | 0.821 ± 0.088 | 7.8 ± 4.2 |

Results computed on 50 held-out BraTS 2020 validation cases.

---

## Slicer Scene Features Used

- **Segment Editor**: GrowCut, Threshold, Margin, Smoothing, Logical operators
- **Volume Rendering**: Pre-set MRI brain + custom opacity transfer functions
- **Segment Statistics**: LabelMapStatistics, ClosedSurfaceStatistics
- **Transforms**: BRAINSFit registration module for multi-modal alignment
- **Markups**: Fiducial placement for surgical planning reference points

---

## Usage

### Interactive (3D Slicer Python Console)
```python
exec(open('/path/to/scripts/slicer_segmentation_pipeline.py').read())
pipeline = BrainTumorPipeline('/path/to/brats/case/')
pipeline.run()
```

### Batch (Command Line)
```bash
Slicer --python-script scripts/batch_processor.py -- \
    --input-dir /data/BraTS2020/Training/ \
    --output-dir /results/brain_tumor/ \
    --cases 50
```

---

## Dependencies

```
3D Slicer >= 5.4
SimpleITK >= 2.3.0
numpy >= 1.24
pandas >= 2.0
matplotlib >= 3.7
scikit-image >= 0.21
```

See `../requirements.txt` for complete pinned versions.
