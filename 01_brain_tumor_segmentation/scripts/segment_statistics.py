"""
Segment statistics and Dice/HD95 evaluation for BraTS segmentations.
Compares automated segmentation against ground truth annotation.
"""

import numpy as np
import SimpleITK as sitk
from pathlib import Path


def compute_dice(pred: np.ndarray, gt: np.ndarray) -> float:
    intersection = np.logical_and(pred, gt).sum()
    denom = pred.sum() + gt.sum()
    return (2.0 * intersection / denom) if denom > 0 else 1.0


def compute_hd95(pred: np.ndarray, gt: np.ndarray, spacing: tuple = (1.0, 1.0, 1.0)) -> float:
    """95th percentile Hausdorff distance via SimpleITK."""
    pred_img = sitk.GetImageFromArray(pred.astype(np.uint8))
    gt_img   = sitk.GetImageFromArray(gt.astype(np.uint8))
    pred_img.SetSpacing(spacing)
    gt_img.SetSpacing(spacing)

    hausdorff = sitk.HausdorffDistanceImageFilter()
    hausdorff.Execute(pred_img, gt_img)

    # Approximate HD95 via distance transform sampling
    dt_pred = sitk.GetArrayFromImage(sitk.SignedMaurerDistanceMap(pred_img, squaredDistance=False))
    dt_gt   = sitk.GetArrayFromImage(sitk.SignedMaurerDistanceMap(gt_img,   squaredDistance=False))

    surface_pred = pred & ~sitk.GetArrayFromImage(sitk.BinaryErode(pred_img))
    surface_gt   = gt   & ~sitk.GetArrayFromImage(sitk.BinaryErode(gt_img))

    forward  = np.abs(dt_gt[surface_pred > 0])
    backward = np.abs(dt_pred[surface_gt > 0])

    if len(forward) == 0 or len(backward) == 0:
        return 0.0

    return float(np.percentile(np.concatenate([forward, backward]), 95))


def evaluate_brats_case(pred_path: str, gt_path: str) -> dict:
    """
    Evaluate a single BraTS case against ground truth.
    Returns Dice and HD95 for all three BraTS regions.
    """
    pred_img = sitk.ReadImage(pred_path)
    gt_img   = sitk.ReadImage(gt_path)
    spacing  = pred_img.GetSpacing()

    pred = sitk.GetArrayFromImage(pred_img)
    gt   = sitk.GetArrayFromImage(gt_img)

    regions = {
        'Whole Tumor (WT)':     ([1, 2, 4], [1, 2, 4]),
        'Tumor Core (TC)':      ([1, 4],    [1, 4]),
        'Enhancing Tumor (ET)': ([4],       [4]),
    }

    results = {}
    for region_name, (pred_labels, gt_labels) in regions.items():
        pred_mask = np.isin(pred, pred_labels)
        gt_mask   = np.isin(gt,   gt_labels)

        results[region_name] = {
            'dice':  round(compute_dice(pred_mask, gt_mask), 4),
            'hd95':  round(compute_hd95(pred_mask, gt_mask, spacing), 2),
            'pred_volume_mm3': float(pred_mask.sum() * np.prod(spacing)),
            'gt_volume_mm3':   float(gt_mask.sum()   * np.prod(spacing)),
        }

    return results


def evaluate_dataset(pred_dir: str, gt_dir: str, output_csv: str = None) -> dict:
    """Evaluate all cases in a directory and summarize results."""
    import pandas as pd

    pred_dir = Path(pred_dir)
    gt_dir   = Path(gt_dir)
    rows = []

    for pred_path in sorted(pred_dir.glob('*_seg.nii.gz')):
        case_id = pred_path.stem.replace('_seg', '')
        gt_path = gt_dir / f'{case_id}_seg.nii.gz'

        if not gt_path.exists():
            continue

        metrics = evaluate_brats_case(str(pred_path), str(gt_path))
        row = {'case_id': case_id}
        for region, vals in metrics.items():
            row[f'{region}_dice'] = vals['dice']
            row[f'{region}_hd95'] = vals['hd95']
        rows.append(row)

    df = pd.DataFrame(rows)

    summary = {
        region: {
            'mean_dice': round(df[f'{region}_dice'].mean(), 4),
            'std_dice':  round(df[f'{region}_dice'].std(),  4),
            'mean_hd95': round(df[f'{region}_hd95'].mean(), 2),
        }
        for region in ['Whole Tumor (WT)', 'Tumor Core (TC)', 'Enhancing Tumor (ET)']
    }

    if output_csv:
        df.to_csv(output_csv, index=False)

    return {'per_case': df.to_dict('records'), 'summary': summary}
