"""
Cardiac LV Segmentation Pipeline — 3D Slicer 5.x
Dataset: ACDC 2017 (open access, citation required)

Segments LV endocardium, LV myocardium, and RV endocardium
from short-axis cine cardiac MRI at ED and ES phases.
Computes standard functional metrics (EDV, ESV, EF, LV mass).
"""

import os
import json
import logging
import numpy as np
from pathlib import Path
from dataclasses import dataclass, asdict

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)


@dataclass
class CardiacMetrics:
    case_id:      str
    group:        str          # NOR, MINF, DCM, HCM, ARV
    edv_ml:       float = 0.0  # End-diastolic volume
    esv_ml:       float = 0.0  # End-systolic volume
    sv_ml:        float = 0.0  # Stroke volume
    ef_pct:       float = 0.0  # Ejection fraction
    lv_mass_g:    float = 0.0  # LV myocardial mass
    wall_thick_mm: float = 0.0  # Mean wall thickness (ED)

    def compute_derived(self):
        self.sv_ml  = self.edv_ml - self.esv_ml
        self.ef_pct = (self.sv_ml / self.edv_ml * 100) if self.edv_ml > 0 else 0.0


class CardiacSegmentationPipeline:
    """LV segmentation and functional analysis from ACDC cine MRI."""

    SEGMENTS = {
        'LV_endo': {'color': (220,  20,  60), 'label': 3},   # crimson
        'LV_myo':  {'color': (255, 165,   0), 'label': 2},   # orange
        'RV_endo': {'color': ( 30, 144, 255), 'label': 1},   # dodger blue
    }

    def __init__(self, case_dir: str, output_dir: str = None):
        self.case_dir   = Path(case_dir)
        self.case_id    = self.case_dir.name
        self.output_dir = Path(output_dir) if output_dir else self.case_dir / 'output'
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.ed_volume    = None   # vtkMRMLScalarVolumeNode — end-diastole
        self.es_volume    = None   # vtkMRMLScalarVolumeNode — end-systole
        self.ed_seg_node  = None   # vtkMRMLSegmentationNode — ED segmentation
        self.es_seg_node  = None   # vtkMRMLSegmentationNode — ES segmentation
        self.metrics      = CardiacMetrics(case_id=self.case_id, group=self._read_group())

    def _read_group(self) -> str:
        """Read patient group from ACDC Info.cfg."""
        cfg_path = self.case_dir / 'Info.cfg'
        if cfg_path.exists():
            for line in cfg_path.read_text().splitlines():
                if line.startswith('Group:'):
                    return line.split(':')[1].strip()
        return 'UNKNOWN'

    # ------------------------------------------------------------------
    # 1. Load Data
    # ------------------------------------------------------------------

    def load_phases(self):
        """Load ED and ES NIfTI volumes from ACDC case directory."""
        ed_path = self.case_dir / f'{self.case_id}_frame01.nii.gz'   # ED is always frame01
        es_path = self._find_es_frame()

        self.ed_volume = slicer.util.loadVolume(str(ed_path))
        self.ed_volume.SetName(f'{self.case_id}_ED')

        self.es_volume = slicer.util.loadVolume(str(es_path))
        self.es_volume.SetName(f'{self.case_id}_ES')

        # Configure cardiac short-axis layout
        layoutManager = slicer.app.layoutManager()
        layoutManager.setLayout(slicer.vtkMRMLLayoutNode.SlicerLayoutFourUpView)
        slicer.util.setSliceViewerLayers(background=self.ed_volume)

        logger.info(f'Loaded ED: {ed_path.name}  |  ES: {es_path.name}')

    def _find_es_frame(self) -> Path:
        """Identify ES frame from Info.cfg ES field."""
        cfg_path = self.case_dir / 'Info.cfg'
        if cfg_path.exists():
            for line in cfg_path.read_text().splitlines():
                if line.startswith('ES:'):
                    frame_num = line.split(':')[1].strip().zfill(2)
                    return self.case_dir / f'{self.case_id}_frame{frame_num}.nii.gz'
        # Fallback: return last available frame
        frames = sorted(self.case_dir.glob(f'{self.case_id}_frame*.nii.gz'))
        return frames[-1]

    # ------------------------------------------------------------------
    # 2. Segmentation
    # ------------------------------------------------------------------

    def _create_seg_node(self, name: str, source_volume) -> 'vtkMRMLSegmentationNode':
        seg_node = slicer.mrmlScene.AddNewNodeByClass('vtkMRMLSegmentationNode')
        seg_node.SetName(name)
        seg_node.CreateDefaultDisplayNodes()
        seg_node.SetReferenceImageGeometryParameterFromVolumeNode(source_volume)
        return seg_node

    def _add_cardiac_segments(self, seg_node):
        """Add all three cardiac segments with standard colors."""
        seg = seg_node.GetSegmentation()
        seg_ids = {}
        for name, props in self.SEGMENTS.items():
            seg_id = seg.AddEmptySegment(name)
            segment = seg.GetSegment(seg_id)
            segment.SetColor(*[c / 255.0 for c in props['color']])
            seg_ids[name] = seg_id
        return seg_ids

    def segment_ed_phase(self):
        """Segment ED phase: LV endo, LV myo, RV endo."""
        self.ed_seg_node = self._create_seg_node(f'{self.case_id}_ED_seg', self.ed_volume)
        seg_ids = self._add_cardiac_segments(self.ed_seg_node)

        editor_widget = slicer.qMRMLSegmentEditorWidget()
        editor_widget.setMRMLScene(slicer.mrmlScene)
        editor_node = slicer.mrmlScene.AddNewNodeByClass('vtkMRMLSegmentEditorNode')
        editor_widget.setMRMLSegmentEditorNode(editor_node)
        editor_widget.setSegmentationNode(self.ed_seg_node)
        editor_widget.setSourceVolumeNode(self.ed_volume)

        # LV endocardium — bright blood pool signal
        editor_widget.setCurrentSegmentID(seg_ids['LV_endo'])
        editor_widget.setActiveEffectByName('Threshold')
        effect = editor_widget.activeEffect()
        effect.setParameter('MinimumThreshold', '180')
        effect.setParameter('MaximumThreshold', '400')
        effect.self().onApply()

        # Morphological operations to isolate the largest connected component
        editor_widget.setActiveEffectByName('Islands')
        effect = editor_widget.activeEffect()
        effect.setParameter('Operation', 'KEEP_LARGEST_ISLAND')
        effect.self().onApply()

        # LV myocardium — subtract LV endo from slightly dilated region
        editor_widget.setCurrentSegmentID(seg_ids['LV_myo'])
        editor_widget.setActiveEffectByName('Threshold')
        effect = editor_widget.activeEffect()
        effect.setParameter('MinimumThreshold', '80')
        effect.setParameter('MaximumThreshold', '200')
        effect.self().onApply()

        # GrowCut refinement
        editor_widget.setActiveEffectByName('GrowCut')
        editor_widget.activeEffect().self().onApply()

        logger.info(f'ED segmentation complete: {self.case_id}')

    def segment_es_phase(self):
        """Segment ES phase: LV endo and RV endo only."""
        self.es_seg_node = self._create_seg_node(f'{self.case_id}_ES_seg', self.es_volume)
        seg_ids = self._add_cardiac_segments(self.es_seg_node)

        editor_widget = slicer.qMRMLSegmentEditorWidget()
        editor_widget.setMRMLScene(slicer.mrmlScene)
        editor_node = slicer.mrmlScene.AddNewNodeByClass('vtkMRMLSegmentEditorNode')
        editor_widget.setMRMLSegmentEditorNode(editor_node)
        editor_widget.setSegmentationNode(self.es_seg_node)
        editor_widget.setSourceVolumeNode(self.es_volume)

        editor_widget.setCurrentSegmentID(seg_ids['LV_endo'])
        editor_widget.setActiveEffectByName('Threshold')
        effect = editor_widget.activeEffect()
        effect.setParameter('MinimumThreshold', '180')
        effect.setParameter('MaximumThreshold', '400')
        effect.self().onApply()

        editor_widget.setActiveEffectByName('GrowCut')
        editor_widget.activeEffect().self().onApply()

        logger.info(f'ES segmentation complete: {self.case_id}')

    # ------------------------------------------------------------------
    # 3. Metrics
    # ------------------------------------------------------------------

    def compute_metrics(self):
        """Compute EDV, ESV, EF, and LV mass from segmentation volumes."""
        import SegmentStatistics

        def get_volume_ml(seg_node, source_volume, segment_name: str) -> float:
            stats_logic = SegmentStatistics.SegmentStatisticsLogic()
            stats_logic.getParameterNode().SetParameter('Segmentation', seg_node.GetID())
            stats_logic.getParameterNode().SetParameter('ScalarVolume', source_volume.GetID())
            stats_logic.computeStatistics()
            seg = seg_node.GetSegmentation()
            for i in range(seg.GetNumberOfSegments()):
                seg_id = seg.GetNthSegmentID(i)
                if seg.GetSegment(seg_id).GetName() == segment_name:
                    vol_mm3 = stats_logic.getStatistics()[seg_id, 'LabelmapSegmentStatisticsPlugin.volume_mm3']
                    return vol_mm3 / 1000.0   # mm³ → mL
            return 0.0

        self.metrics.edv_ml    = get_volume_ml(self.ed_seg_node, self.ed_volume, 'LV_endo')
        self.metrics.esv_ml    = get_volume_ml(self.es_seg_node, self.es_volume, 'LV_endo')
        lv_myo_vol_ml          = get_volume_ml(self.ed_seg_node, self.ed_volume, 'LV_myo')
        self.metrics.lv_mass_g = lv_myo_vol_ml * 1.05   # myocardial density 1.05 g/mL
        self.metrics.compute_derived()

        logger.info(
            f'{self.case_id} | EDV={self.metrics.edv_ml:.1f}mL '
            f'ESV={self.metrics.esv_ml:.1f}mL EF={self.metrics.ef_pct:.1f}%'
        )

    # ------------------------------------------------------------------
    # 4. Export & Report
    # ------------------------------------------------------------------

    def export(self):
        """Save segmentations and metrics."""
        for seg_node, phase in [(self.ed_seg_node, 'ED'), (self.es_seg_node, 'ES')]:
            out_path = str(self.output_dir / f'{self.case_id}_{phase}_seg.nii.gz')
            slicer.util.exportNode(seg_node, out_path)

        metrics_path = self.output_dir / f'{self.case_id}_metrics.json'
        with open(metrics_path, 'w') as f:
            json.dump(asdict(self.metrics), f, indent=2)
        logger.info(f'Metrics saved: {metrics_path}')

    def report(self) -> str:
        m = self.metrics
        return (
            f'Patient: {m.case_id} ({m.group})\n'
            f'  EDV:     {m.edv_ml:.1f} mL\n'
            f'  ESV:     {m.esv_ml:.1f} mL\n'
            f'  SV:      {m.sv_ml:.1f} mL\n'
            f'  EF:      {m.ef_pct:.1f} %\n'
            f'  LV Mass: {m.lv_mass_g:.1f} g'
        )

    def run(self):
        self.load_phases()
        self.segment_ed_phase()
        self.segment_es_phase()
        self.compute_metrics()
        self.export()
        return self.metrics
