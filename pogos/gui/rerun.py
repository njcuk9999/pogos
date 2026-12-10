#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Create temporary YAML files for partial POGOS reruns."""
import glob
import os
import tempfile
from typing import Any, Dict, List, Optional, Sequence, Tuple

import yaml

from pogos.core import definitions
from pogos.core import recipe_helpers

# =============================================================================
# Define variables
# =============================================================================
__NAME__ = 'pogos.gui.rerun'


# =============================================================================
# Define functions
# =============================================================================
def _nested_value(values: Dict[str, Any], key: str) -> Any:
    """
    Return one dotted key from nested YAML values.

    :param values: Dict[str, Any], parsed YAML mapping.
    :param key: str, dotted key using the RUN parameter spelling.

    :return: Any, stored value or None when absent.
    """
    current: Any = values
    for name in key.split('.'):
        if not isinstance(current, dict) or name not in current:
            return None
        current = current[name]
    return current


def _set_nested(values: Dict[str, Any], key: str, value: Any) -> None:
    """
    Set one dotted key in nested YAML values.

    :param values: Dict[str, Any], parsed YAML mapping to update.
    :param key: str, dotted key using the RUN parameter spelling.
    :param value: Any, value to store.

    :return: None.
    """
    current = values
    names = key.split('.')
    for name in names[:-1]:
        child = current.get(name)
        if not isinstance(child, dict):
            child = dict()
            current[name] = child
        current = child
    current[names[-1]] = value


def _stage_steps(level: str, flavour: str) -> Tuple[Any, ...]:
    """
    Return all red steps represented by one status flavour stage.

    :param level: str, reduction level from the status record.
    :param flavour: str, grouped flavour from the status record.

    :return: Tuple[Any, ...], matching RedStep definitions.
    """
    return tuple(step for step in definitions.RED_STEPS
                 if step.level.name == level
                 and recipe_helpers.step_flavour(step) == flavour)


def selected_stages(stages: Sequence[Dict[str, Any]], level: str,
                    flavour: str, from_stage: bool
                    ) -> List[Tuple[str, str]]:
    """
    Select a flavour stage, or that stage and every later planned stage.

    :param stages: Sequence[Dict[str, Any]], parsed run stages in plan order.
    :param level: str, target reduction level.
    :param flavour: str, target grouped flavour.
    :param from_stage: bool, include every planned stage after the target.

    :return: List[Tuple[str, str]], selected non-preamble stage identities.
    """
    planned = [(str(stage.get('level')), str(stage.get('flavour')))
               for stage in stages
               if stage.get('level') != 'Preamble']
    target = (level, flavour)
    if target not in planned:
        raise ValueError('This run did not plan {0} / {1}.'.format(
            level, flavour))
    start = planned.index(target)
    return planned[start:] if from_stage else [target]


def _header(yaml_file: str) -> str:
    """
    Preserve leading comments that carry POGOS version metadata.

    :param yaml_file: str, source YAML path.

    :return: str, leading comment text ending in a newline when present.
    """
    lines = []
    with open(yaml_file, 'r') as source:
        for line in source:
            if not line.lstrip().startswith('#') and line.strip():
                break
            if line.lstrip().startswith('#'):
                lines.append(line.rstrip())
    return ''.join(line + '\n' for line in lines)


def _configured_sorbet_inputs(values: Dict[str, Any]) -> None:
    """
    Fill SORBET input names from products staged by a completed run.

    :param values: Dict[str, Any], temporary YAML mapping to update.

    :return: None.
    """
    sorbet = values.get('SORBET')
    global_values = values.get('GLOBAL')
    if not isinstance(sorbet, dict) or not isinstance(global_values, dict):
        return
    data_path = global_values.get('DATA_PATH')
    project = global_values.get('PROJECT_NAME')
    if not data_path or not project:
        return
    module_path = os.path.join(str(data_path), 'projects', str(project),
                               'sorbet')
    sossisse_traces = _nested_value(values, 'SOSSISSE.GENERAL.TRACES')
    for method, patterns in (('WLCA', ('*_wlc.fits', '*.fits')),
                             ('SLCA', ('*_slc.fits', '*spectr*.fits',
                                       '*.fits'))):
        method_values = sorbet.get(method)
        if not isinstance(method_values, dict):
            continue
        configured_path = method_values.get('INPUT_PATH')
        if not configured_path:
            continue
        input_path = str(configured_path)
        if not os.path.isabs(input_path):
            input_path = os.path.join(module_path, input_path)
        configured_file = method_values.get('INPUT_FILE')
        configured_files = ([configured_file]
                            if isinstance(configured_file, str)
                            else list(configured_file or []))
        if (configured_files and all(os.path.isfile(
                os.path.join(input_path, str(name)))
                for name in configured_files)):
            continue
        candidates = []
        for pattern in patterns:
            candidates.extend(glob.glob(os.path.join(input_path, pattern)))
        candidates = sorted(set(candidates), key=os.path.getmtime,
                            reverse=True)
        if not candidates:
            continue
        filename = os.path.basename(candidates[0])
        if method == 'SLCA':
            count = len(sossisse_traces) if isinstance(
                sossisse_traces, list) and sossisse_traces else 1
            method_values['INPUT_FILE'] = [filename] * count
            method_values['TRACES'] = (list(sossisse_traces)
                                       if sossisse_traces else None)
        else:
            method_values['INPUT_FILE'] = filename
            method_values['TRACES'] = (list(sossisse_traces)
                                       if sossisse_traces else None)


def create_yaml(yaml_file: str, stages: Sequence[Dict[str, Any]],
                level: str, flavour: str, from_stage: bool
                ) -> str:
    """
    Write an isolated temporary YAML for one flavour-level rerun.

    :param yaml_file: str, user YAML to copy without modifying it.
    :param stages: Sequence[Dict[str, Any]], parsed run stages in plan order.
    :param level: str, target reduction level.
    :param flavour: str, target grouped flavour.
    :param from_stage: bool, run selected and following planned stages.

    :raises ValueError: if the YAML or selected stage cannot be rerun.

    :return: str, absolute path to the temporary YAML file.
    """
    source = os.path.realpath(os.path.expanduser(str(yaml_file)))
    with open(source, 'r') as input_file:
        values = yaml.safe_load(input_file)
    if not isinstance(values, dict):
        raise ValueError('The selected yaml does not contain a mapping.')
    selected = selected_stages(stages, level, flavour, from_stage)
    originals = dict()
    for step in definitions.RED_STEPS:
        originals[step.run_key] = bool(_nested_value(values, step.run_key))
        _set_nested(values, step.run_key, False)
    enabled = []
    for stage_level, stage_flavour in selected:
        for step in _stage_steps(stage_level, stage_flavour):
            if originals.get(step.run_key, False):
                _set_nested(values, step.run_key, True)
                enabled.append(step.run_key)
    if not enabled:
        selected_names = ', '.join('{0}:{1}'.format(*stage)
                                   for stage in selected)
        raise ValueError('The yaml no longer enables the selected stage(s): '
                         + selected_names)
    if any(key.startswith('RUN.SORBET.') for key in enabled):
        _configured_sorbet_inputs(values)
    directory = tempfile.mkdtemp(prefix='pogos-rerun-')
    output = os.path.join(directory, os.path.basename(source))
    contents = _header(source) + yaml.safe_dump(values, sort_keys=False,
                                                 allow_unicode=True)
    with open(output, 'w') as rerun_file:
        rerun_file.write(contents)
    return output


# =============================================================================
# End of code
# =============================================================================
