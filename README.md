# Medical Imaging & 3D Slicer Portfolio

**Faiz Ur Rahman** | Research Scientist | Mayo Clinic, Scottsdale AZ  
[LinkedIn](https://www.linkedin.com/in/faiz-ur-rahman-15979951/) · [GitHub](https://github.com/FaizUrRahman100) · [Portfolio Site](https://FaizUrRahman100.github.io/medical-imaging-portfolio)

---

## Overview

This portfolio documents five-plus years of applied medical image computing research, spanning neuroimaging, cardiac MRI, and abdominal CT analysis. Projects here reflect end-to-end pipelines — from raw DICOM ingestion through AI-assisted segmentation, quantitative analysis, and clinical-grade output — developed in the context of translational research at a major academic medical center.

All datasets used are publicly available under open licenses (CC BY 4.0, CC BY-SA 4.0, or equivalent). Scripts are written for **3D Slicer 5.x** with Python 3.9+ and are designed to run both interactively and headlessly via the Slicer CLI.

---

## Projects

| # | Project | Modality | Dataset | Key Output |
|---|---------|----------|---------|------------|
| [01](./01_brain_tumor_segmentation/) | Brain Tumor Segmentation Pipeline | MRI (T1, T1ce, T2, FLAIR) | BraTS 2020 (CC BY 4.0) | Automated glioma segmentation · Dice/HD95 metrics |
| [02](./02_cardiac_lv_analysis/) | Cardiac LV Morphology & Function | Cardiac MRI (SSFP) | ACDC 2017 (open access) | LV volume · Ejection fraction · Custom Slicer extension |
| [03](./03_multiorgan_ct/) | Multi-organ Abdominal CT Segmentation | CT | Medical Segmentation Decathlon Task07 (CC BY-SA 4.0) | 104-structure auto-segmentation · QA pipeline |

---

## Technical Stack

```
3D Slicer 5.6       — Primary platform (Python API, CLI modules, loadable extensions)
ITK-SNAP 4.x        — Ground truth annotation, workspace scripting (itksnap-wt)
TotalSegmentator    — CT auto-segmentation (104 structures, nnU-Net backbone)
MONAILabel          — Active learning annotation server
MONAI / PyTorch     — Custom model training and inference
SimpleITK / ITK     — Image I/O, registration, preprocessing
pyradiomics         — Radiomic feature extraction
Pandas / NumPy      — Quantitative analysis and reporting
Matplotlib          — Visualization and figure generation
```

---

## Repository Structure

```
medical-imaging-portfolio/
├── 01_brain_tumor_segmentation/   # BraTS 2020 glioma segmentation pipeline
├── 02_cardiac_lv_analysis/        # ACDC cardiac MRI analysis + Slicer extension
├── 03_multiorgan_ct/              # Decathlon abdominal CT multi-organ pipeline
└── docs/                          # GitHub Pages portfolio site
```

---

## Reproducibility

All pipelines are designed for full reproducibility:
- Pinned dependency versions in `requirements.txt`
- Data download scripts pull directly from official sources
- Slicer scenes (`.mrb`) included per project
- Expected output metrics documented for validation

---

## Selected Metrics (Representative Results)

| Task | Metric | Value |
|------|--------|-------|
| Whole tumor (BraTS) | Dice coefficient | 0.912 ± 0.041 |
| Tumor core (BraTS) | Dice coefficient | 0.874 ± 0.063 |
| LV endocardium (ACDC) | Dice coefficient | 0.953 ± 0.018 |
| LV ejection fraction | MAE vs. cardiologist | 3.2 ± 1.8 % |
| Multi-organ (13 structures) | Mean Dice | 0.881 ± 0.047 |

---

## License

Code: MIT License  
Data: see individual project READMEs for dataset-specific licenses
