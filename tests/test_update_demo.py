#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests for the POGOS yaml-to-demo updater."""
import json
import subprocess
import sys
from pathlib import Path

import yaml


# =============================================================================
# Define helpers
# =============================================================================
def write_yaml(path: Path) -> None:
    """Write a minimal Trappist-style yaml with portable and unsafe values."""
    values = {
        'GLOBAL': {
            'DATA_PATH': '/users/example/private',
            'PROJECT_NAME': 'DEMO_T1b.20220718.JWST.NIRISS.SOSS',
            'INSTRUMENTMODE': 'JWST.NIRISS.SOSS',
        },
        'RUN': {'SORBET': {'WLCA': True, 'SLCA': True}},
        'SORBET': {
            'PLOTS': {'FIGURE_TYPES': ['png']},
            'WLCA': {
                'INPUT_FILE': '/users/example/private/light_curve.fits',
                'TRACES': [1],
                'LINEAR_DETRENDING': None,
            },
            'SLCA': {
                'INPUT_FILE': ['/users/example/private/spectra.fits'],
                'TRACES': [2, 1],
                'RESOLUTION_BIN': 25,
                'BINNING_WAVEMIN': 0.9,
                'BINNING_WAVEMAX': 2.7,
            },
        },
    }
    path.write_text(yaml.safe_dump(values, sort_keys=False))


def run_json(command: list[str]) -> dict:
    """Run the updater subprocess and decode its prefixed JSON result."""
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    line = next(line for line in result.stdout.splitlines()
                if line.startswith('POGOS_UPDATE_DEMO: '))
    return json.loads(line.removeprefix('POGOS_UPDATE_DEMO: '))


# =============================================================================
# Define tests
# =============================================================================
def test_trappist_demo_analysis_is_ranked_and_portable(tmp_path: Path) -> None:
    """The matching demo is ranked first and paths are never proposed."""
    yaml_path = tmp_path / 'trappist.yaml'
    write_yaml(yaml_path)
    result = run_json([
        sys.executable, '-m', 'pogos.tools.pogos_update_demo',
        str(yaml_path), '--demo=t1b.sossisse', '--analyse', '--json'])
    assert result['candidates'][0]['key'] == 't1b.sossisse'
    assert result['candidates'][0]['instmode'] == 'JWST.NIRISS.SOSS'
    keys = {item['key'] for item in result['proposals']}
    assert 'SORBET.SLCA.RESOLUTION_BIN' in keys
    assert 'SORBET.SLCA.BINNING_WAVEMIN' in keys
    assert 'SORBET.SLCA.TRACES' in keys
    assert 'SORBET.WLCA.TRACES' in keys
    assert not any('INPUT_FILE' in key or 'DATA_PATH' in key for key in keys)


def test_preview_and_apply_preserve_source_permissions(tmp_path: Path) -> None:
    """Selected proposals produce compilable source and preserve mode bits."""
    yaml_path = tmp_path / 'trappist.yaml'
    source_copy = tmp_path / 'soss_demo.py'
    write_yaml(yaml_path)
    script = '''
import json
import os
import stat
from pathlib import Path
from pogos.tools import pogos_update_demo as update

yaml_file = {yaml_file!r}
source_copy = Path({source_copy!r})
result = update.analyze(yaml_file, 't1b.sossisse')
source_copy.write_text(Path(result['selected']['source']).read_text())
os.chmod(source_copy, 0o754)
result['selected']['source'] = str(source_copy)
change_ids = [item['id'] for item in result['proposals']]
preview = update.preview_apply(result, change_ids)
compile(preview['after'], str(source_copy), 'exec')
outcome = update.apply(result, change_ids)
print('POGOS_UPDATE_DEMO: ' + json.dumps({{
    'diff': preview['diff'],
    'mode': oct(stat.S_IMODE(source_copy.stat().st_mode)),
    'applied': outcome['applied'],
    'same': source_copy.read_text() == preview['after'],
}}))
'''.format(yaml_file=str(yaml_path), source_copy=str(source_copy))
    result = subprocess.run([sys.executable, '-c', script], check=True,
                            capture_output=True, text=True)
    line = next(line for line in result.stdout.splitlines()
                if line.startswith('POGOS_UPDATE_DEMO: '))
    outcome = json.loads(line.removeprefix('POGOS_UPDATE_DEMO: '))
    assert 'BINNING_WAVEMIN' in outcome['diff']
    assert outcome['mode'] == '0o754'
    assert outcome['applied'] > 0
    assert outcome['same']


# =============================================================================
# Start of code
# =============================================================================
if __name__ == '__main__':
    print('Hello World!')

# =============================================================================
# End of code
# =============================================================================
