"""
Batch processor for BraTS 2020 — runs the segmentation pipeline
across multiple cases with logging, error recovery, and summary reporting.

Usage:
    Slicer --python-script batch_processor.py -- \
        --input-dir /data/BraTS2020/Training/ \
        --output-dir /results/ \
        --cases 50
"""

import os
import sys
import json
import argparse
import logging
import traceback
from pathlib import Path
from datetime import datetime

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(f'brats_batch_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'),
    ]
)
logger = logging.getLogger(__name__)


def parse_args():
    parser = argparse.ArgumentParser(description='BraTS 2020 batch segmentation')
    parser.add_argument('--input-dir',  required=True, help='BraTS training directory')
    parser.add_argument('--output-dir', required=True, help='Output root directory')
    parser.add_argument('--cases',      type=int, default=None, help='Max cases to process')
    parser.add_argument('--resume',     action='store_true', help='Skip already-processed cases')
    return parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])


def discover_cases(input_dir: Path, max_cases: int = None):
    """Find all BraTS case directories."""
    cases = sorted([d for d in input_dir.iterdir() if d.is_dir() and d.name.startswith('BraTS')])
    if max_cases:
        cases = cases[:max_cases]
    logger.info(f'Discovered {len(cases)} cases in {input_dir}')
    return cases


def run_batch(args):
    from slicer_segmentation_pipeline import BrainTumorPipeline

    input_dir  = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    cases = discover_cases(input_dir, args.cases)
    results_summary = {
        'total': len(cases),
        'succeeded': 0,
        'failed': 0,
        'skipped': 0,
        'cases': {},
    }

    for i, case_dir in enumerate(cases, 1):
        case_id = case_dir.name
        case_output = output_dir / case_id

        # Resume: skip if output already exists
        if args.resume and (case_output / f'{case_id}_statistics.json').exists():
            logger.info(f'[{i}/{len(cases)}] Skipping {case_id} (already processed)')
            results_summary['skipped'] += 1
            continue

        logger.info(f'[{i}/{len(cases)}] Processing {case_id}')
        try:
            pipeline = BrainTumorPipeline(str(case_dir), str(case_output))
            stats = pipeline.run()
            results_summary['cases'][case_id] = {'status': 'success', 'stats': stats}
            results_summary['succeeded'] += 1

            # Clear scene between cases to free memory
            slicer.mrmlScene.Clear(0)

        except Exception as e:
            logger.error(f'Failed on {case_id}: {e}')
            logger.debug(traceback.format_exc())
            results_summary['cases'][case_id] = {'status': 'failed', 'error': str(e)}
            results_summary['failed'] += 1
            slicer.mrmlScene.Clear(0)

    # Write summary report
    summary_path = output_dir / f'batch_summary_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
    with open(summary_path, 'w') as f:
        json.dump(results_summary, f, indent=2)

    logger.info(
        f'Batch complete — {results_summary["succeeded"]} succeeded, '
        f'{results_summary["failed"]} failed, {results_summary["skipped"]} skipped'
    )
    logger.info(f'Summary saved: {summary_path}')
    return results_summary


if __name__ == '__main__':
    args = parse_args()
    run_batch(args)
