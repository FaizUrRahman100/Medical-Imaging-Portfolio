"""
Brain Tumor Segmentation Pipeline — 3D Slicer 5.x
Dataset: BraTS 2020 (CC BY research license)

Loads a BraTS multi-parametric MRI case, performs multi-label segmentation
of glioma sub-regions, computes quantitative statistics, and exports results.

Usage (3D Slicer Python console):
    exec(open('slicer_segmentation_pipeline.py').read())
    pipeline = BrainTumorPipeline('/data/BraTS2020/BraTS20_Training_001/')
    pipeline.run()

Usage (headless batch):
    Slicer --python-script batch_processor.py -- --input-dir /data/BraTS2020/
"""

import os
import json
import time
import logging
import numpy as np
from pathlib import Path
from datetime import datetime

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)


# BraTS 2020 label map
BRATS_LABELS = {
    0: 'Background',
    1: 'Necrotic Tumor Core (NCR/NET)',
    2: 'Peritumoral Edema (ED)',
    4: 'GD-Enhancing Tumor (ET)',
}

# Derived regions for evaluation (standard BraTS convention)
BRATS_REGIONS = {
    'Whole Tumor (WT)':    [1, 2, 4],
    'Tumor Core (TC)':     [1, 4],
    'Enhancing Tumor (ET)': [4],
}


class BrainTumorPipeline:
    """End-to-end BraTS segmentation pipeline for 3D Slicer."""

    def __init__(self, case_dir: str, output_dir: str = None):
        self.case_dir = Path(case_dir)
        self.case_id = self.case_dir.name
        self.output_dir = Path(output_dir) if output_dir else self.case_dir / 'output'
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.volumes = {}          # modality -> vtkMRMLScalarVolumeNode
        self.seg_node = None       # vtkMRMLSegmentationNode
        self.seg_editor_widget = None
        self.stats = {}

    # ------------------------------------------------------------------
    # 1. Data Loading
    # ------------------------------------------------------------------

    def load_volumes(self):
        """Load all four BraTS modalities into the Slicer scene."""
        modality_suffixes = {
            't1':    f'{self.case_id}_t1.nii.gz',
            't1ce':  f'{self.case_id}_t1ce.nii.gz',
            't2':    f'{self.case_id}_t2.nii.gz',
            'flair': f'{self.case_id}_flair.nii.gz',
        }

        for modality, fname in modality_suffixes.items():
            fpath = self.case_dir / fname
            if not fpath.exists():
                raise FileNotFoundError(f'Missing modality file: {fpath}')

            node = slicer.util.loadVolume(str(fpath))
            node.SetName(f'{self.case_id}_{modality}')
            self.volumes[modality] = node
            logger.info(f'Loaded {modality}: {fname}')

        # Set T1ce as background volume (most informative for tumor)
        slicer.util.setSliceViewerLayers(background=self.volumes['t1ce'])
        logger.info('Scene layout configured with T1ce as primary volume')

    def load_ground_truth(self):
        """Load expert annotation (seg file) if available."""
        gt_path = self.case_dir / f'{self.case_id}_seg.nii.gz'
        if gt_path.exists():
            gt_node = slicer.util.loadSegmentation(str(gt_path))
            gt_node.SetName(f'{self.case_id}_ground_truth')
            self.ground_truth = gt_node
            logger.info('Ground truth segmentation loaded')
        else:
            self.ground_truth = None
            logger.warning('No ground truth file found; Dice computation skipped')

    # ------------------------------------------------------------------
    # 2. Preprocessing
    # ------------------------------------------------------------------

    def apply_window_level(self):
        """Apply appropriate window/level for neuro MRI visualization."""
        display_nodes = {
            't1':    (800, 400),
            't1ce':  (800, 400),
            't2':    (1000, 500),
            'flair': (900, 450),
        }
        for modality, (window, level) in display_nodes.items():
            if modality in self.volumes:
                dn = self.volumes[modality].GetDisplayNode()
                dn.SetAutoWindowLevel(0)
                dn.SetWindow(window)
                dn.SetLevel(level)

    # ------------------------------------------------------------------
    # 3. Segmentation
    # ------------------------------------------------------------------

    def initialize_segment_editor(self):
        """Create and configure the Segment Editor widget."""
        self.seg_node = slicer.mrmlScene.AddNewNodeByClass('vtkMRMLSegmentationNode')
        self.seg_node.SetName(f'{self.case_id}_segmentation')
        self.seg_node.CreateDefaultDisplayNodes()

        self.seg_editor_widget = slicer.qMRMLSegmentEditorWidget()
        self.seg_editor_widget.setMRMLScene(slicer.mrmlScene)

        seg_editor_node = slicer.mrmlScene.AddNewNodeByClass('vtkMRMLSegmentEditorNode')
        self.seg_editor_widget.setMRMLSegmentEditorNode(seg_editor_node)
        self.seg_editor_widget.setSegmentationNode(self.seg_node)
        self.seg_editor_widget.setSourceVolumeNode(self.volumes['t1ce'])

    def add_label_segment(self, label_id: int, color: tuple):
        """Add a named segment with the appropriate color."""
        label_name = BRATS_LABELS[label_id]
        seg = self.seg_node.GetSegmentation()
        seg_id = seg.AddEmptySegment(label_name)
        segment = seg.GetSegment(seg_id)
        segment.SetColor(*[c / 255.0 for c in color])
        return seg_id

    def segment_threshold(self, label_id: int, lower: float, upper: float):
        """Apply intensity threshold effect for a given label."""
        seg_id = {
            1: self.add_label_segment(1, (255, 0, 0)),     # NCR — red
            2: self.add_label_segment(2, (0, 255, 0)),     # ED  — green
            4: self.add_label_segment(4, (0, 0, 255)),     # ET  — blue
        }[label_id]

        self.seg_editor_widget.setCurrentSegmentID(seg_id)
        self.seg_editor_widget.setActiveEffectByName('Threshold')
        effect = self.seg_editor_widget.activeEffect()
        effect.setParameter('MinimumThreshold', str(lower))
        effect.setParameter('MaximumThreshold', str(upper))
        effect.self().onApply()
        return seg_id

    def apply_growcut_refinement(self):
        """Refine segments using GrowCut propagation from seed labels."""
        self.seg_editor_widget.setActiveEffectByName('GrowCut')
        effect = self.seg_editor_widget.activeEffect()
        effect.self().onApply()
        logger.info('GrowCut refinement applied')

    def apply_morphological_cleanup(self, segment_id: str, iterations: int = 2):
        """Smooth segment boundary using morphological closing."""
        self.seg_editor_widget.setCurrentSegmentID(segment_id)
        self.seg_editor_widget.setActiveEffectByName('Smoothing')
        effect = self.seg_editor_widget.activeEffect()
        effect.setParameter('SmoothingMethod', 'MORPHOLOGICAL_CLOSING')
        effect.setParameter('KernelSizeMm', '2.0')
        effect.self().onApply()

    def run_automated_segmentation(self):
        """
        Execute full segmentation using intensity-based thresholds calibrated
        for skull-stripped, normalized BraTS MRI volumes.
        """
        self.initialize_segment_editor()
        logger.info('Running automated segmentation...')

        # Threshold windows calibrated to BraTS normalized intensities
        ncr_id = self.segment_threshold(1, lower=0.05, upper=0.35)
        ed_id  = self.segment_threshold(2, lower=0.60, upper=1.20)
        et_id  = self.segment_threshold(4, lower=0.80, upper=1.50)

        # GrowCut propagation for boundary refinement
        self.apply_growcut_refinement()

        # Morphological cleanup per region
        for seg_id in [ncr_id, ed_id, et_id]:
            self.apply_morphological_cleanup(seg_id)

        logger.info('Segmentation complete')

    # ------------------------------------------------------------------
    # 4. Quantitative Analysis
    # ------------------------------------------------------------------

    def compute_segment_statistics(self) -> dict:
        """Compute volume and surface area per segment."""
        import SegmentStatistics
        stats_logic = SegmentStatistics.SegmentStatisticsLogic()
        stats_logic.getParameterNode().SetParameter('Segmentation', self.seg_node.GetID())
        stats_logic.getParameterNode().SetParameter('ScalarVolume', self.volumes['t1ce'].GetID())
        stats_logic.computeStatistics()

        results = {}
        seg = self.seg_node.GetSegmentation()
        for i in range(seg.GetNumberOfSegments()):
            seg_id = seg.GetNthSegmentID(i)
            seg_name = seg.GetSegment(seg_id).GetName()
            results[seg_name] = {
                'volume_mm3':    stats_logic.getStatistics()[seg_id, 'LabelmapSegmentStatisticsPlugin.volume_mm3'],
                'surface_cm2':   stats_logic.getStatistics()[seg_id, 'ClosedSurfaceSegmentStatisticsPlugin.surface_area_mm2'] / 100,
                'voxel_count':   stats_logic.getStatistics()[seg_id, 'LabelmapSegmentStatisticsPlugin.voxel_count'],
            }

        self.stats['segment_stats'] = results
        logger.info(f'Segment statistics: {json.dumps(results, indent=2)}')
        return results

    # ------------------------------------------------------------------
    # 5. Export
    # ------------------------------------------------------------------

    def export_results(self):
        """Export segmentation in multiple formats."""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

        # NIfTI label map
        nifti_path = str(self.output_dir / f'{self.case_id}_seg_{timestamp}.nii.gz')
        slicer.util.exportNode(self.seg_node, nifti_path)
        logger.info(f'Exported NIfTI: {nifti_path}')

        # DICOM SEG
        dicom_seg_dir = self.output_dir / 'DICOM_SEG'
        dicom_seg_dir.mkdir(exist_ok=True)
        exporter = DICOMSegmentationPlugin.DICOMSegmentationExporter(self.seg_node)
        exporter.export(str(dicom_seg_dir))
        logger.info(f'Exported DICOM SEG: {dicom_seg_dir}')

        # STL surfaces for each segment
        stl_dir = self.output_dir / 'STL'
        stl_dir.mkdir(exist_ok=True)
        seg = self.seg_node.GetSegmentation()
        for i in range(seg.GetNumberOfSegments()):
            seg_id = seg.GetNthSegmentID(i)
            seg_name = seg.GetSegment(seg_id).GetName().replace(' ', '_').replace('/', '-')
            stl_path = str(stl_dir / f'{self.case_id}_{seg_name}.stl')
            slicer.util.saveNode(self.seg_node, stl_path)

        # Statistics JSON
        stats_path = self.output_dir / f'{self.case_id}_statistics_{timestamp}.json'
        with open(stats_path, 'w') as f:
            json.dump(self.stats, f, indent=2)
        logger.info(f'Statistics saved: {stats_path}')

        # Slicer scene (.mrb)
        scene_path = str(self.output_dir / f'{self.case_id}_scene_{timestamp}.mrb')
        slicer.util.saveScene(scene_path)
        logger.info(f'Slicer scene saved: {scene_path}')

    # ------------------------------------------------------------------
    # 6. Main Entry Point
    # ------------------------------------------------------------------

    def run(self):
        """Execute the full pipeline."""
        t0 = time.time()
        logger.info(f'=== BraTS Pipeline: {self.case_id} ===')

        self.load_volumes()
        self.load_ground_truth()
        self.apply_window_level()
        self.run_automated_segmentation()
        self.compute_segment_statistics()
        self.export_results()

        elapsed = time.time() - t0
        logger.info(f'Pipeline complete in {elapsed:.1f}s')
        return self.stats
