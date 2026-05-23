"""
SlicerCardiacAnalysis — 3D Slicer Loadable Extension

Provides a dedicated module panel for cardiac LV/RV segmentation
and functional metrics computation from cine cardiac MRI.

Install via: Extensions Manager → Install from File → select this directory
"""

import os
import logging
import qt
import ctk
import slicer
from slicer.ScriptedLoadableModule import (
    ScriptedLoadableModule,
    ScriptedLoadableModuleWidget,
    ScriptedLoadableModuleLogic,
    ScriptedLoadableModuleTest,
)

logger = logging.getLogger(__name__)


class CardiacAnalysis(ScriptedLoadableModule):
    """Module metadata — displayed in 3D Slicer Extensions Manager."""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent.title       = 'Cardiac LV Analysis'
        self.parent.categories  = ['Cardiac', 'Segmentation']
        self.parent.dependencies = []
        self.parent.contributors = ['Faiz (Mayo Clinic, Scottsdale AZ)']
        self.parent.helpText    = (
            'Automated segmentation of the left ventricle (endocardium, myocardium) '
            'and right ventricle from short-axis cine cardiac MRI. '
            'Computes EDV, ESV, ejection fraction, and LV mass.'
        )
        self.parent.acknowledgementText = (
            'Developed using ACDC 2017 dataset (CREATIS, INSA-Lyon). '
            'Supported by Mayo Clinic Radiology Research.'
        )


class CardiacAnalysisWidget(ScriptedLoadableModuleWidget):
    """UI panel — rendered in the 3D Slicer module panel."""

    def setup(self):
        super().setup()
        self.logic = CardiacAnalysisLogic()

        # ── Input Section ─────────────────────────────────────────────
        inputCollapsible = ctk.ctkCollapsibleButton()
        inputCollapsible.text = 'Input Volumes'
        self.layout.addWidget(inputCollapsible)
        inputLayout = qt.QFormLayout(inputCollapsible)

        self.edVolumeSelector = slicer.qMRMLNodeComboBox()
        self.edVolumeSelector.nodeTypes = ['vtkMRMLScalarVolumeNode']
        self.edVolumeSelector.setMRMLScene(slicer.mrmlScene)
        self.edVolumeSelector.toolTip = 'Select end-diastolic (ED) cardiac MRI volume'
        inputLayout.addRow('ED Volume:', self.edVolumeSelector)

        self.esVolumeSelector = slicer.qMRMLNodeComboBox()
        self.esVolumeSelector.nodeTypes = ['vtkMRMLScalarVolumeNode']
        self.esVolumeSelector.setMRMLScene(slicer.mrmlScene)
        self.esVolumeSelector.toolTip = 'Select end-systolic (ES) cardiac MRI volume'
        inputLayout.addRow('ES Volume:', self.esVolumeSelector)

        # ── Segmentation Section ──────────────────────────────────────
        segCollapsible = ctk.ctkCollapsibleButton()
        segCollapsible.text = 'Segmentation'
        self.layout.addWidget(segCollapsible)
        segLayout = qt.QVBoxLayout(segCollapsible)

        self.runButton = qt.QPushButton('Run Segmentation + Compute Metrics')
        self.runButton.toolTip = 'Segment LV/RV at ED and ES, then compute functional metrics'
        self.runButton.enabled = True
        segLayout.addWidget(self.runButton)

        self.progressBar = qt.QProgressBar()
        self.progressBar.value = 0
        segLayout.addWidget(self.progressBar)

        # ── Results Section ───────────────────────────────────────────
        resultsCollapsible = ctk.ctkCollapsibleButton()
        resultsCollapsible.text = 'Functional Metrics'
        self.layout.addWidget(resultsCollapsible)
        resultsLayout = qt.QFormLayout(resultsCollapsible)

        self.edvLabel  = qt.QLabel('—')
        self.esvLabel  = qt.QLabel('—')
        self.svLabel   = qt.QLabel('—')
        self.efLabel   = qt.QLabel('—')
        self.massLabel = qt.QLabel('—')

        resultsLayout.addRow('EDV (mL):',     self.edvLabel)
        resultsLayout.addRow('ESV (mL):',     self.esvLabel)
        resultsLayout.addRow('SV (mL):',      self.svLabel)
        resultsLayout.addRow('EF (%):',       self.efLabel)
        resultsLayout.addRow('LV Mass (g):',  self.massLabel)

        self.exportButton = qt.QPushButton('Export Results (CSV + NIfTI)')
        self.exportButton.enabled = False
        self.layout.addWidget(self.exportButton)

        # Connections
        self.runButton.clicked.connect(self.onRunClicked)
        self.exportButton.clicked.connect(self.onExportClicked)

        self.layout.addStretch(1)

    def onRunClicked(self):
        ed_node = self.edVolumeSelector.currentNode()
        es_node = self.esVolumeSelector.currentNode()

        if not ed_node or not es_node:
            slicer.util.errorDisplay('Please select both ED and ES volumes.')
            return

        self.runButton.enabled = False
        self.progressBar.value = 10
        slicer.app.processEvents()

        try:
            metrics = self.logic.run(ed_node, es_node,
                                     progress_callback=self._update_progress)
            self._display_metrics(metrics)
            self.exportButton.enabled = True
        except Exception as e:
            slicer.util.errorDisplay(f'Segmentation failed: {e}')
            logger.exception('Segmentation error')
        finally:
            self.runButton.enabled = True

    def _update_progress(self, value: int):
        self.progressBar.value = value
        slicer.app.processEvents()

    def _display_metrics(self, metrics):
        self.edvLabel.text  = f'{metrics.edv_ml:.1f}'
        self.esvLabel.text  = f'{metrics.esv_ml:.1f}'
        self.svLabel.text   = f'{metrics.sv_ml:.1f}'
        self.efLabel.text   = f'{metrics.ef_pct:.1f}'
        self.massLabel.text = f'{metrics.lv_mass_g:.1f}'

    def onExportClicked(self):
        output_dir = qt.QFileDialog.getExistingDirectory(
            None, 'Select export directory', os.path.expanduser('~')
        )
        if output_dir:
            self.logic.export(output_dir)
            slicer.util.infoDisplay(f'Results exported to:\n{output_dir}')


class CardiacAnalysisLogic(ScriptedLoadableModuleLogic):
    """Core logic — callable from both the UI and Python scripts."""

    def __init__(self):
        super().__init__()
        self.ed_seg_node = None
        self.es_seg_node = None
        self.last_metrics = None

    def run(self, ed_volume, es_volume, progress_callback=None):
        from scripts.lv_segmentation import CardiacSegmentationPipeline
        import tempfile

        tmpdir = tempfile.mkdtemp()
        pipeline = CardiacSegmentationPipeline.__new__(CardiacSegmentationPipeline)
        pipeline.case_id    = ed_volume.GetName().replace('_ED', '')
        pipeline.output_dir = Path(tmpdir)
        pipeline.ed_volume  = ed_volume
        pipeline.es_volume  = es_volume

        if progress_callback:
            progress_callback(20)
        pipeline.segment_ed_phase()

        if progress_callback:
            progress_callback(60)
        pipeline.segment_es_phase()

        if progress_callback:
            progress_callback(80)
        pipeline.compute_metrics()

        if progress_callback:
            progress_callback(100)

        self.ed_seg_node  = pipeline.ed_seg_node
        self.es_seg_node  = pipeline.es_seg_node
        self.last_metrics = pipeline.metrics
        return pipeline.metrics

    def export(self, output_dir: str):
        if not self.last_metrics:
            raise RuntimeError('No metrics available — run segmentation first')
        import json
        from dataclasses import asdict
        path = os.path.join(output_dir, f'{self.last_metrics.case_id}_metrics.json')
        with open(path, 'w') as f:
            json.dump(asdict(self.last_metrics), f, indent=2)
