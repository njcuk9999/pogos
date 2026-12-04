#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests for POGOS-managed Eureka input and step routing."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from aperocore.constants.custom_const_classes import FileObject
from pogos.core import base
from pogos.core import file_download
from pogos.eureka_wrap.constants import eureka_ecf
from pogos.eureka_wrap.core import general as eureka_general


class _Params(dict):
    def rget(self, key, required=False):
        value = self.get(key)
        if required and value is None:
            raise KeyError(key)
        return value

    def set(self, key, value, source=None, instance=None):
        _ = source, instance
        self[key] = value


def _eureka_params(tmp_path, stage, files=None):
    input_dir = tmp_path / f'stage{stage}-input'
    output_dir = tmp_path / f'stage{stage}-output'
    values = {
        'GLOBAL.DATA_PATH': str(tmp_path),
        'GLOBAL.PROJECT_NAME': 'project',
        f'EUREKA.STAGE{stage}.inputdir': str(input_dir),
        f'EUREKA.STAGE{stage}.outputdir': str(output_dir),
        f'EUREKA.STAGE{stage}.FILES': files,
    }
    if stage != 4:
        values[f'EUREKA.STAGE{stage}.suffix'] = (
            'uncal' if stage == 1 else 'calints')
        values[f'EUREKA.PATHS.IN_S{stage}_PATH'] = str(input_dir)
    return _Params(values)


def test_eureka_file_keys_belong_to_entry_steps():
    from pogos.core import definitions

    assert (file_download.step_for_key('EUREKA.STAGE1.FILES')
            is definitions.PRE_EUREKA)
    assert (file_download.step_for_key('EUREKA.STAGE3.FILES')
            is definitions.EXT_EUREKA)
    assert (file_download.step_for_key('EUREKA.STAGE4.FILES')
            is definitions.POST_EUREKA)


def test_ecf_from_params_uses_root_scope(tmp_path):
    stage_keys = ['inputdir', 'TOPDIR', 'FILES']
    stage_params = SimpleNamespace(keys=lambda: stage_keys)

    class EcfParams(_Params):
        def __init__(self, values):
            super().__init__(values)
            self.instances = {}

        def get(self, key, default=None):
            if key == 'EUREKA.STAGE1':
                return stage_params
            return super().get(key, default)

    params = EcfParams({
        'EUREKA.PATHS.ECF_PATH': str(tmp_path / 'ecf'),
        'EUREKA.GENERAL.EVENTLABEL': 'event',
        'EUREKA.STAGE1.inputdir': 'RuntimeInput',
        'EUREKA.STAGE1.TOPDIR': str(tmp_path),
    })
    params.instances.update({
        'EUREKA.STAGE1.inputdir': SimpleNamespace(
            name='inputdir', value='StaleDefault', dtype=str,
            description='Input directory'),
        'EUREKA.STAGE1.FILES': SimpleNamespace(
            name='FILES', value=['input.fits'], dtype=list,
            description='POGOS-only files'),
    })

    output = Path(eureka_ecf.ecf_from_params(params, stage=1))
    ecf_file = output / 'S1_event.ecf'

    assert output.is_dir()
    assert ecf_file.is_file()
    content = ecf_file.read_text()
    assert content.startswith('inputdir')
    assert 'RuntimeInput' in content
    assert f'topdir                   {tmp_path}' in content
    assert 'FILES' not in content


def test_eureka_later_inputs_are_chained_from_enabled_levels():
    params = _Params({
        'RUN.PRE_EUREKA': True,
        'RUN.EXT_EUREKA': True,
        'RUN.POST_EUREKA': True,
    })

    chained = set(file_download.chained_keys(params))

    assert 'EUREKA.STAGE3.FILES' in chained
    assert 'EUREKA.STAGE4.FILES' in chained
    assert 'EUREKA.STAGE1.FILES' not in chained


def test_eureka_standalone_stage_requires_declared_files(tmp_path):
    params = _eureka_params(tmp_path, stage=1)

    with pytest.raises(base.PogosException, match=r'EUREKA\.STAGE1\.FILES'):
        eureka_general._validate_eureka_stage_inputs(params, stage=1)


def test_eureka_stages_absolute_local_file(tmp_path, monkeypatch):
    source = tmp_path / 'external' / 'input_uncal.fits'
    source.parent.mkdir()
    source.write_text('fits')
    params = _eureka_params(
        tmp_path, stage=1,
        files=FileObject(filelist=str(source), source='local'))
    checked = []
    monkeypatch.setattr(eureka_general.input_validation,
                        'check_input_data_headers',
                        lambda in_params, files: checked.extend(files))

    eureka_general._validate_eureka_stage_inputs(params, stage=1)

    staged = tmp_path / 'stage1-input' / source.name
    assert staged.read_text() == 'fits'
    assert checked == [str(staged)]


def test_eureka_stage2_result_routes_timestamped_outputs(tmp_path,
                                                          monkeypatch):
    params = _eureka_params(tmp_path, stage=1)
    stage2_dir = (tmp_path / 'projects' / 'project' / 'eureka' / 'Stage2'
                  / 'S2_2026-12-04_event_run1')
    stage2_dir.mkdir(parents=True)
    rateints_file = stage2_dir / 'event_mirimage_calints.fits'
    rateints_file.write_text('fits')
    result = eureka_general._eureka_result(
        params, stage=2, output_dir=str(stage2_dir))
    miriam_dir = tmp_path / 'miriam-input'
    monkeypatch.setattr(eureka_general, 'WLOG', lambda *args, **kwargs: None)
    routed = eureka_general.pogos_general.route_step_inputs(
        params, {'pre_eureka': result}, str(miriam_dir))

    assert result['output_dir'] == str(stage2_dir)
    assert result['output_files'] == [str(rateints_file)]
    assert routed == [str(miriam_dir / rateints_file.name)]
    assert (miriam_dir / rateints_file.name).read_text() == 'fits'


def test_eureka_stage3_result_routes_hdf5_to_stage4(tmp_path, monkeypatch):
    params = _eureka_params(tmp_path, stage=4)
    stage3_dir = tmp_path / 'projects' / 'project' / 'eureka' / 'Stage3'
    stage3_dir.mkdir(parents=True)
    spec_file = stage3_dir / 'S3_event_ap1_bg1_SpecData.h5'
    spec_file.write_text('hdf5')
    params['EUREKA.PATHS.OUT_S3_PATH'] = str(stage3_dir)
    params['EUREKA.STAGE3.outputdir'] = str(stage3_dir)
    result = eureka_general._eureka_result(params, stage=3)
    stage4_dir = tmp_path / 'stage4-input'
    monkeypatch.setattr(eureka_general, 'WLOG', lambda *args, **kwargs: None)
    eureka_general.pogos_general.route_step_inputs(
        params, {'ext_eureka': result}, str(stage4_dir))

    eureka_general._validate_eureka_stage_inputs(
        params, stage=4, allow_routed=True)

    assert result['output_files'] == [str(spec_file)]
    assert (stage4_dir / spec_file.name).read_text() == 'hdf5'
