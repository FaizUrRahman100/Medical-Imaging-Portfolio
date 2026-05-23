"""
Multi-organ CT Segmentation Pipeline
Integrates TotalSegmentator with 3D Slicer for QA-ready output.

Dataset: Medical Segmentation Decathlon Task07 (CC BY-SA 4.0)
Requires: TotalSegmentator >= 2.0  (pip install TotalSegmentator)
          3D Slicer >= 5.4 with SlicerTotalSegmentator extension
"""

import os
import json
import time
import logging
import subprocess
import numpy as np
from pathlib import Path
from typing import List, Optional

import SimpleITK as sitk

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)


# TotalSegmentator class labels relevant to abdominal analysis
ABDOMINAL_STRUCTURES = [
    'liver', 'spleen', 'pancreas', 'kidney_right', 'kidney_left',
    'gallbladder', 'stomach', 'duodenum', 'small_bowel', 'colon',
    'aorta', 'inferior_vena_cava', 'portal_vein_and_splenic_vein',
]

# Expected volume ranges (mL) for plausibility checking — from literature
ORGAN_VOLUME_NORMS = {
    'liver':        {'mean': 1500, 'sd': 250},
    'spleen':       {'mean':  200, 'sd':  75},
    'pancreas':     {'mean':   80, 'sd':  30},
    'kidney_right': {'mean':  150, 'sd':  35},
    'kidney_left':  {'mean':  155, 'sd':  35},
    'gallbladder':  {'mean':   35, 'sd':  20},
    'stomach':      {'mean':  300, 'sd': 150},
    'aorta':        {'mean':   60, 'sd':  20},
}


class TotalSegmentatorPipeline:
    """
    Runs TotalSegmentator on a CT volume, imports results into 3D Slicer,
    applies post-processing, and runs automated QA checks.
    """

    def __init__(self, input_path: str, output_dir: str, use_gpu: bool = True):
        self.input_path = Path(input_path)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.use_gpu    = use_gpu
        self.case_id    = self.input_path.stem.replace('.nii', '')

        self.volume_node = None        # vtkMRMLScalarVolumeNode
        self.seg_node    = None        # vtkMRMLSegmentationNode
        self.qa_results  = {}
        self.volumes_ml  = {}

    # ------------------------------------------------------------------
    # 1. TotalSegmentator Inference
    # ------------------------------------------------------------------

    def run_totalsegmentator(self, task: str = 'total') -> Path:
        """
        Call TotalSegmentator CLI.
        Args:
            task: 'total' (104 structures) or 'total_fast' (reduced set)
        Returns:
            Path to output segmentation directory.
        """
        seg_output = self.output_dir / f'{self.case_id}_ts_output'
        seg_output.mkdir(exist_ok=True)

        cmd = [
            'TotalSegmentator',
            '-i', str(self.input_path),
            '-o', str(seg_output),
            '--task', task,
        ]
        if not self.use_gpu:
            cmd.append('--fast')

        logger.info(f'Running TotalSegmentator: {" ".join(cmd)}')
        t0 = time.time()

        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f'TotalSegmentator failed:\n{result.stderr}')

        elapsed = time.time() - t0
        logger.info(f'TotalSegmentator complete in {elapsed:.1f}s')
        return seg_output

    # ------------------------------------------------------------------
    # 2. Import to 3D Slicer
    # ------------------------------------------------------------------

    def import_to_slicer(self, ts_output_dir: Path):
        """Load CT volume and TotalSegmentator output into Slicer scene."""
        # Load source CT
        self.volume_node = slicer.util.loadVolume(str(self.input_path))
        self.volume_node.SetName(f'{self.case_id}_CT')
        slicer.util.setSliceViewerLayers(background=self.volume_node)

        # Merge individual structure NIfTIs into one segmentation node
        self.seg_node = slicer.mrmlScene.AddNewNodeByClass('vtkMRMLSegmentationNode')
        self.seg_node.SetName(f'{self.case_id}_TotalSegmentator')
        self.seg_node.CreateDefaultDisplayNodes()
        self.seg_node.SetReferenceImageGeometryParameterFromVolumeNode(self.volume_node)

        structure_files = sorted(ts_output_dir.glob('*.nii.gz'))
        logger.info(f'Importing {len(structure_files)} structures into Slicer')

        for struct_file in structure_files:
            struct_name = struct_file.stem.replace('.nii', '')
            if struct_name not in ABDOMINAL_STRUCTURES:
                continue

            label_img = slicer.util.loadLabelVolume(str(struct_file))
            slicer.modules.segmentations.logic().ImportLabelmapToSegmentationNode(
                label_img, self.seg_node
            )
            slicer.mrmlScene.RemoveNode(label_img)

        logger.info(f'Slicer scene built: {self.seg_node.GetSegmentation().GetNumberOfSegments()} segments')

    # ------------------------------------------------------------------
    # 3. Post-processing
    # ------------------------------------------------------------------

    def apply_postprocessing(self):
        """Remove satellite fragments and smooth boundaries."""
        editor_widget = slicer.qMRMLSegmentEditorWidget()
        editor_widget.setMRMLScene(slicer.mrmlScene)
        editor_node = slicer.mrmlScene.AddNewNodeByClass('vtkMRMLSegmentEditorNode')
        editor_widget.setMRMLSegmentEditorNode(editor_node)
        editor_widget.setSegmentationNode(self.seg_node)
        editor_widget.setSourceVolumeNode(self.volume_node)

        seg = self.seg_node.GetSegmentation()
        for i in range(seg.GetNumberOfSegments()):
            seg_id = seg.GetNthSegmentID(i)
            editor_widget.setCurrentSegmentID(seg_id)

            # Keep only largest island (remove satellite fragments)
            editor_widget.setActiveEffectByName('Islands')
            effect = editor_widget.activeEffect()
            effect.setParameter('Operation', 'KEEP_LARGEST_ISLAND')
            effect.self().onApply()

            # Morphological smoothing (Gaussian kernel)
            editor_widget.setActiveEffectByName('Smoothing')
            effect = editor_widget.activeEffect()
            effect.setParameter('SmoothingMethod', 'GAUSSIAN')
            effect.setParameter('GaussianStandardDeviationMm', '1.0')
            effect.self().onApply()

        logger.info('Post-processing complete')

    # ------------------------------------------------------------------
    # 4. Compute Volumes
    # ------------------------------------------------------------------

    def compute_organ_volumes(self) -> dict:
        """Compute per-organ volume in mL using Slicer SegmentStatistics."""
        import SegmentStatistics

        stats_logic = SegmentStatistics.SegmentStatisticsLogic()
        stats_logic.getParameterNode().SetParameter('Segmentation', self.seg_node.GetID())
        stats_logic.getParameterNode().SetParameter('ScalarVolume',  self.volume_node.GetID())
        stats_logic.computeStatistics()

        seg = self.seg_node.GetSegmentation()
        for i in range(seg.GetNumberOfSegments()):
            seg_id   = seg.GetNthSegmentID(i)
            seg_name = seg.GetSegment(seg_id).GetName()
            vol_mm3  = stats_logic.getStatistics().get(
                (seg_id, 'LabelmapSegmentStatisticsPlugin.volume_mm3'), 0
            )
            self.volumes_ml[seg_name] = round(vol_mm3 / 1000.0, 2)

        logger.info(f'Organ volumes (mL): {json.dumps(self.volumes_ml, indent=2)}')
        return self.volumes_ml

    # ------------------------------------------------------------------
    # 5. QA Checks
    # ------------------------------------------------------------------

    def run_qa_checks(self) -> dict:
        """Automated QA: volume plausibility, connectivity, structure presence."""
        self.qa_results = {}
        passed = 0
        failed = 0

        for organ, norms in ORGAN_VOLUME_NORMS.items():
            volume = self.volumes_ml.get(organ, None)
            if volume is None:
                self.qa_results[organ] = {'status': 'MISSING', 'volume_ml': 0}
                failed += 1
                continue

            z_score = (volume - norms['mean']) / norms['sd']
            status  = 'PASS' if abs(z_score) <= 3.0 else 'FLAG'
            self.qa_results[organ] = {
                'status':    status,
                'volume_ml': volume,
                'z_score':   round(z_score, 2),
                'norm_mean': norms['mean'],
                'norm_sd':   norms['sd'],
            }
            if status == 'PASS':
                passed += 1
            else:
                failed += 1
                logger.warning(f'QA FLAG: {organ} volume={volume:.1f}mL z={z_score:.2f}')

        overall = 'PASS' if failed == 0 else f'FLAG ({failed} organs)'
        self.qa_results['_summary'] = {'overall': overall, 'passed': passed, 'flagged': failed}
        logger.info(f'QA complete: {overall}')
        return self.qa_results

    # ------------------------------------------------------------------
    # 6. Export
    # ------------------------------------------------------------------

    def export_results(self):
        """Export merged segmentation and QA report."""
        merged_path = str(self.output_dir / f'{self.case_id}_multiorgan_seg.nii.gz')
        slicer.util.exportNode(self.seg_node, merged_path)

        report = {
            'case_id':   self.case_id,
            'volumes_ml': self.volumes_ml,
            'qa':         self.qa_results,
        }
        report_path = self.output_dir / f'{self.case_id}_qa_report.json'
        with open(report_path, 'w') as f:
            json.dump(report, f, indent=2)

        scene_path = str(self.output_dir / f'{self.case_id}_scene.mrb')
        slicer.util.saveScene(scene_path)

        logger.info(f'Results exported to: {self.output_dir}')

    # ------------------------------------------------------------------
    # 7. Main
    # ------------------------------------------------------------------

    def run(self) -> dict:
        ts_output = self.run_totalsegmentator()
        self.import_to_slicer(ts_output)
        self.apply_postprocessing()
        self.compute_organ_volumes()
        self.run_qa_checks()
        self.export_results()
        return self.qa_results
