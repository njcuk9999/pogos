#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Obtain POGOS input files from their source (local, MAST or POGOS server)

Every file constant (FileObjectConst) of an enabled reduction step is
checked: online files (source: mast / pogos) are downloaded when missing and
the yaml file is updated with the filelist so later runs use the local copy.

The main input of a step (e.g. SOSSISSE.GENERAL.FILES) is not downloaded
when an earlier reduction level is enabled in the same run - it will be
produced by that step instead (e.g. TSOVORE -> SOSSISSE).

Online files are kept once in {GLOBAL.DATA_PATH}/downloads/ (see
aperocore.constants.file_sources) under mast/{pid}{obsnumber} or
pogos/{instrument_mode} and symlinked into the run directories; files already
there are linked instead of downloaded again.

Created on 2026-11-25

@author: cook
"""
import json
import os
import shutil
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from aperocore.constants import custom_const_classes
from aperocore.constants import file_sources
from aperocore.constants.param_functions import ParamDict
from aperocore.core import drs_log

from pogos.core import definitions
from pogos.core import general

# =============================================================================
# Define variables
# =============================================================================
__NAME__ = 'pogos.core.file_download'
# get the logger
WLOG = drs_log.wlog
# The main input of each step: replaced by outputs of an earlier level
#   (key -> name of the step it belongs to)
MAIN_INPUTS = {'TSOVORE.INPUTS.FILES': 'TSOVORE',
               'SOSSISSE.GENERAL.FILES': 'SOSSISSE',
               'MIRIAM.INPUTS.FILES': 'MIRIAM',
               'SORBET.WLCA.INPUT_FILE': 'SORBET.WLCA',
               'SORBET.SLCA.INPUT_FILE': 'SORBET.SLCA'}
for _step in definitions.RED_STEPS:
    if _step.input_files is not None:
        MAIN_INPUTS[_step.input_files.files_key] = _step.name
# The default directory names for SOSSISSE path keys (relative to RUN_PATH)
SOSSISSE_DIRS = {'RAWPATH': 'inputs', 'CALIBPATH': 'calibration'}
# The download cache directory (relative to GLOBAL.DATA_PATH)
DOWNLOAD_DIR = 'downloads'
# Duplicate external-file choices passed from pogos_run_demos to its tasks
MESSLOCAL_CHOICES_ENV = 'POGOS_MESSLOCAL_CHOICES'
# Ordered reduction levels
LEVELS = [level.name for level in definitions.REDUCTION_LEVELS]


# =============================================================================
# Define functions
# =============================================================================
def step_for_key(key: str) -> Optional[Any]:
    """
    Get the reduction step a parameter key belongs to

    :param key: str, the parameter key e.g. SOSSISSE.GENERAL.FLATFILE

    :return: RedStep or None, the owning step
    """
    key_upper = key.upper()
    # longest prefix wins (SORBET.WLCA before SORBET)
    best = None
    for step in definitions.RED_STEPS:
        owned_keys = []
        if step.input_files is not None:
            owned_keys = [step.input_files.files_key,
                          step.input_files.path_key]
        if (key_upper in [owned_key.upper() for owned_key in owned_keys]
                or key_upper.startswith(step.name.upper() + '.')):
            if best is None or len(step.name) > len(best.name):
                best = step
    return best


def chained_keys(params: ParamDict) -> List[str]:
    """
    Main input keys that an earlier enabled reduction level produces

    :param params: ParamDict, the parameter dictionary of constants

    :return: list of str, keys that must not be downloaded
    """
    # the levels that have at least one enabled step
    enabled_levels = set()
    for step in definitions.RED_STEPS:
        if step.is_enabled(params):
            enabled_levels.add(step.level.name)
    # a main input is chained if any earlier level is enabled
    keys = []
    for key, step_name in MAIN_INPUTS.items():
        step = step_for_key(key)
        if step is None:
            continue
        level_index = LEVELS.index(step.level.name)
        if any(level in enabled_levels for level in LEVELS[:level_index]):
            keys.append(key)
    return keys


def enabled_file_keys(params: ParamDict) -> List[str]:
    """
    File object keys that belong to enabled reduction steps

    :param params: ParamDict, the parameter dictionary of constants

    :return: list of str, the parameter keys
    """
    keys = []
    for key in file_sources.find_file_keys(params):
        step = step_for_key(key)
        if step is not None and step.is_enabled(params):
            keys.append(key)
    return keys


def download_directory(params: ParamDict) -> str:
    """
    The shared download cache of a POGOS path

    :param params: ParamDict, the parameter dictionary of constants

    :return: str, {GLOBAL.DATA_PATH}/downloads
    """
    data_path = params.rget('GLOBAL.DATA_PATH', required=True)
    return os.path.join(os.path.abspath(str(data_path)), DOWNLOAD_DIR)


def _external_matches(filename: str, fileobj: Any) -> bool:
    """Whether a basename is required by one external file object."""
    exact = [os.path.basename(str(name)) for name in fileobj.files]
    if exact:
        return filename in exact
    if fileobj.source != 'mast':
        return False
    prefix = 'jw{0}{1}'.format(str(fileobj.pid).zfill(5),
                               str(fileobj.obsnumber).zfill(3))
    suffix = '_{0}.fits'.format(fileobj.product).lower()
    return (filename.startswith(prefix)
            and filename.lower().endswith(suffix)
            and all(match in filename for match in fileobj.get_match()))


def _external_index(root: str, fileobjs: List[Any]) -> Dict[str, List[str]]:
    """Index only basenames required by the supplied file objects."""
    index: Dict[str, List[str]] = dict()
    for directory, _, filenames in os.walk(os.path.abspath(root)):
        for filename in filenames:
            if not any(_external_matches(filename, fileobj)
                       for fileobj in fileobjs):
                continue
            path = os.path.join(directory, filename)
            if os.path.isfile(path):
                index.setdefault(filename, []).append(path)
    return index


def _file_details(path: str) -> str:
    """Describe an external candidate's size and modification time."""
    stat = os.stat(path)
    size = float(stat.st_size)
    units = ['B', 'KB', 'MB', 'GB', 'TB']
    unit = 0
    while size >= 1024 and unit < len(units) - 1:
        size /= 1024.0
        unit += 1
    stamp = time.strftime('%Y-%m-%d %H:%M:%S',
                          time.localtime(stat.st_mtime))
    if unit == 0:
        amount = '{0:.0f} {1}'.format(size, units[unit])
    else:
        amount = '{0:.1f} {1}'.format(size, units[unit])
    return '{0} | {1} | modified {2}'.format(path, amount, stamp)


def _messlocal_choices() -> Dict[str, str]:
    """Read duplicate choices supplied by the all-demos controller."""
    try:
        choices = json.loads(os.environ.get(MESSLOCAL_CHOICES_ENV, '{}'))
    except (TypeError, ValueError):
        return dict()
    return choices if isinstance(choices, dict) else dict()


def _choose_external(name: str, candidates: List[str]) -> Optional[str]:
    """Choose one duplicate external file, or return None if unanswered."""
    candidates = sorted(os.path.abspath(path) for path in candidates)
    selected = str(_messlocal_choices().get(name, ''))
    if selected in candidates:
        return selected
    lines = ['Multiple external files are named {0}:'.format(name)]
    for index, path in enumerate(candidates, 1):
        lines.append('  [{0}] {1}'.format(index, _file_details(path)))
    prompt = '\n'.join(lines) + '\nSelect one [1-{0}], or 0 to cancel: '.format(
        len(candidates))
    while True:
        try:
            answer = input(prompt).strip()
        except (EOFError, OSError):
            return None
        if answer == '0':
            return None
        try:
            selected_index = int(answer)
        except ValueError:
            selected_index = 0
        if 1 <= selected_index <= len(candidates):
            return candidates[selected_index - 1]
        print('Please enter a number from 0 to {0}.'.format(len(candidates)),
              file=sys.stderr)


def resolve_messlocal_duplicates(root: str,
                                  fileobjs: List[Any]) -> Dict[str, str]:
    """Prompt once for duplicate basenames required by selected demos."""
    choices: Dict[str, str] = dict()
    index = _external_index(root, fileobjs)
    for name in sorted(index):
        if not name.lower().endswith('.fits') or len(index[name]) < 2:
            continue
        selected = _choose_external(name, index[name])
        if selected is None:
            paths = '\n    '.join(_file_details(path)
                                  for path in sorted(index[name]))
            raise file_sources.FileSourceError(
                'No file selected for {0}:\n    {1}'.format(name, paths))
        choices[name] = selected
    return choices


def _link_external(params: ParamDict, source: str, target: str) -> None:
    """Link an external file into the cache, falling back to a copy."""
    os.makedirs(os.path.dirname(target), exist_ok=True)
    if os.path.lexists(target):
        os.remove(target)
    try:
        os.symlink(os.path.abspath(source), target)
        action = 'Linking'
    except OSError:
        try:
            os.link(source, target)
            action = 'Hardlinking'
        except OSError:
            shutil.copy2(source, target)
            action = 'Copying'
    WLOG(params, '', '\t\t{0}: {1}'.format(action, target))


def _external_names(fileobj: Any, index: Dict[str, List[str]]) -> List[str]:
    """Return exact or inferred external names for one file object."""
    names = [os.path.basename(str(name)) for name in fileobj.files]
    if names or fileobj.source != 'mast':
        return names
    prefix = 'jw{0}{1}'.format(str(fileobj.pid).zfill(5),
                               str(fileobj.obsnumber).zfill(3))
    suffix = '_{0}.fits'.format(fileobj.product).lower()
    matches = fileobj.get_match()
    return sorted(filename for filename in index
                  if filename.startswith(prefix)
                  and filename.lower().endswith(suffix)
                  and all(match in filename for match in matches))


def stage_messy_local(params: ParamDict, root: str,
                      yaml_file: Optional[str] = None) -> Dict[str, Any]:
    """Find required inputs anywhere below root and stage them in cache."""
    root = os.path.abspath(os.path.expanduser(root))
    if not os.path.isdir(root):
        raise file_sources.FileSourceError(
            'External data directory does not exist: {0}'.format(root))
    download_dir = download_directory(params)
    skip = set(key.upper() for key in chained_keys(params))
    operations: List[Tuple[str, str, Any, str]] = []
    inferred: Dict[str, Tuple[Any, List[str]]] = dict()
    required = []
    for key in enabled_file_keys(params):
        if key.upper() in skip:
            continue
        fileobj = custom_const_classes.get_fileobj(params[key])
        if fileobj is not None and fileobj.online:
            required.append((key, fileobj))
    index = _external_index(root, [fileobj for _, fileobj in required])
    for key, fileobj in required:
        names = _external_names(fileobj, index)
        cache_dir = file_sources.cache_directory(download_dir, fileobj)
        if cache_dir is None:
            msg = '{0}: cannot determine a cache directory for local staging'
            WLOG(params, 'warning', msg.format(key))
            continue
        if len(fileobj.files) == 0 and fileobj.source == 'mast':
            if not names:
                label = 'jw{0}{1}, product {2}'.format(
                    str(fileobj.pid).zfill(5),
                    str(fileobj.obsnumber).zfill(3), fileobj.product)
                msg = '{0}: no local files match {1}; will try MAST'
                WLOG(params, 'info', msg.format(key, label))
                continue
            inferred[key] = (fileobj, names)
        for name in names:
            target = os.path.join(cache_dir, name)
            if os.path.isfile(target):
                continue
            candidates = index.get(name, [])
            if len(candidates) == 0:
                msg = '{0}: {1} not found locally; will try {2}'
                WLOG(params, 'info',
                     msg.format(key, name, fileobj.source.upper()))
            elif len(candidates) > 1:
                selected = _choose_external(name, candidates)
                if selected is None:
                    msg = '{0}: no local choice for {1}; will try {2}'
                    WLOG(params, 'info',
                         msg.format(key, name, fileobj.source.upper()))
                else:
                    operations.append((key, selected, fileobj, target))
            else:
                operations.append((key, candidates[0], fileobj, target))
    for _, source, fileobj, target in operations:
        _link_external(params, source, target)
        file_sources.record_download(download_dir, target, fileobj, 'local',
                                     source)
    updates: Dict[str, Any] = dict()
    for key, (fileobj, names) in inferred.items():
        instance = params.instances[key]
        new_fileobj = fileobj.copy()
        new_fileobj.filelist = names
        new_value = instance.wrap(new_fileobj)
        params.set(key, new_value, source=__NAME__, instance=instance)
        updates[key] = instance.yaml_value(new_value)
    if yaml_file is not None and updates:
        file_sources.update_yaml_file(yaml_file, updates)
    return updates


def module_directory(params: ParamDict, key: str, path_key: str) -> str:
    """
    Absolute directory for a module path key (even if still relative)

    :param params: ParamDict, the parameter dictionary of constants
    :param key: str, the file parameter key (unused, for the callback API)
    :param path_key: str, the directory parameter key

    :return: str, the absolute directory
    """
    _ = key
    # SOSSISSE has its own directory layout
    if path_key.upper().startswith('SOSSISSE.PATHS.'):
        return _sossisse_directory(params, path_key)
    # other modules use the POGOS layout, named from the parameter module
    pmode = path_key.split('.')[0].lower()
    return general.resolve_directory(params, 'input', path_key, pmode)


def online_summary(params: ParamDict,
                   keys: Optional[List[str]] = None) -> Dict[str, str]:
    """
    Describe the online file parameters that still need downloading

    :param params: ParamDict, the parameter dictionary of constants
    :param keys: list of keys to check (default: enabled steps)

    :return: dict, key -> source for each key needing a download
    """
    if keys is None:
        keys = enabled_file_keys(params)
    skip = set(key.upper() for key in chained_keys(params))
    summary = dict()
    for key in keys:
        fileobj = custom_const_classes.get_fileobj(params[key])
        if fileobj is None or not fileobj.online or key.upper() in skip:
            continue
        instance = params.instances.get(key)
        path_key = (file_sources.module_prefix(key, instance)
                    + instance.path_key)
        directory = module_directory(params, key, path_key)
        download_dir = download_directory(params)
        if file_sources.needs_download(fileobj, directory, download_dir):
            summary[key] = fileobj.source
    return summary


def download_files(params: ParamDict, yaml_file: Optional[str] = None,
                   demolocal: Optional[str] = None,
                   demosymlink: bool = False) -> Dict[str, Any]:
    """
    Download all online files of enabled steps (if not already present)

    :param params: ParamDict, the parameter dictionary of constants (updated)
    :param yaml_file: str or None, the yaml file to update with filelists
    :param demolocal: str or None, local mirror of the POGOS data server
    :param demosymlink: bool, symlink (True) or copy (False) from demolocal

    :return: dict, key -> new yaml value for updated keys
    """
    keys = enabled_file_keys(params)
    skip = chained_keys(params)
    # nothing to do if there are no online files
    if len(online_summary(params, keys)) == 0:
        return dict()
    WLOG(params, 'info', 'Checking online input files')
    rkwargs = dict(keys=keys, skip_keys=skip, yaml_file=yaml_file,
                   demolocal=demolocal, demosymlink=demosymlink,
                   get_directory=module_directory,
                   download_dir=download_directory(params))
    try:
        return file_sources.resolve_files(params, **rkwargs)
    except file_sources.FileSourceError as error:
        # report as a normal POGOS error (outside the except block so the
        #   network traceback is not chained onto it)
        emsg = str(error)
    WLOG(params, 'error', emsg)
    return dict()


def link_downloaded(params: ParamDict) -> None:
    """
    Symlink files already in the download cache into the run directories
    (never goes online)

    :param params: ParamDict, the parameter dictionary of constants

    :return: None
    """
    rkwargs = dict(keys=enabled_file_keys(params),
                   skip_keys=chained_keys(params),
                   get_directory=module_directory,
                   download_dir=download_directory(params), link_only=True)
    file_sources.resolve_files(params, **rkwargs)


def setup_downloads(params: ParamDict, ask: bool = True) -> Dict[str, Any]:
    """
    Setup-time handling of online input files

    Uses GLOBAL.LOCAL_DOWNLOAD_DATA, GLOBAL.DEMO_SCAN_LOCAL_DATA and
    GLOBAL.DEMO_SYMLINK_DATA if set, otherwise asks the user whether to
    download now or at the first run.

    :param params: ParamDict, the parameter dictionary of constants
    :param ask: bool, if False download now without asking

    :return: dict, key -> new yaml value for updated keys
    """
    demolocal_value = params.get('GLOBAL.LOCAL_DOWNLOAD_DATA', None)
    yaml_value = params.get('GLOBAL.YAML_FILE', None)
    demolocal = None if demolocal_value is None else str(demolocal_value)
    yaml_file = None if yaml_value is None else str(yaml_value)
    demosymlink = bool(params.get('GLOBAL.DEMO_SYMLINK_DATA', False))
    demoscan = bool(params.get('GLOBAL.DEMO_SCAN_LOCAL_DATA', False))
    if demoscan and demolocal is None:
        WLOG(params, 'error', '--demoscan requires --demolocal')
    if demoscan and demolocal is not None:
        try:
            stage_messy_local(params, demolocal, yaml_file=yaml_file)
        except file_sources.FileSourceError as error:
            emsg = str(error)
        else:
            emsg = ''
        if emsg:
            WLOG(params, 'error', emsg)
    # files staged or downloaded before (e.g. by another project) are linked
    link_downloaded(params)
    summary = online_summary(params)
    # nothing to download
    if len(summary) == 0:
        return dict()
    # command line pre-answer of the download prompt (--download=now/run)
    download_mode = params.get('GLOBAL.DOWNLOAD_MODE', None)
    if demolocal is None and download_mode is not None:
        # "run": leave the downloads for the first run (no prompt)
        if str(download_mode).lower() == 'run':
            msg = ('Online input files will be downloaded at the start of '
                   'the first run')
            WLOG(params, 'info', msg)
            return dict()
        # "now": download without asking
        ask = False
    # ask the user (unless a local mirror was given)
    if ask and demolocal is None:
        now, demolocal, demosymlink = file_sources.ask_download_now(params,
                                                                    summary)
        if not now:
            msg = ('Online input files will be downloaded at the start of '
                   'the first run')
            WLOG(params, 'info', msg)
            return dict()
    # download (yaml updated in place)
    dkwargs = dict(yaml_file=yaml_file, demolocal=demolocal,
                   demosymlink=demosymlink)
    return download_files(params, **dkwargs)


# =============================================================================
# Define worker functions
# =============================================================================
def _sossisse_directory(params: ParamDict, path_key: str) -> str:
    """
    Absolute SOSSISSE directory (mirrors sossisse run_time_params)

    :param params: ParamDict, the parameter dictionary of constants
    :param path_key: str, e.g. SOSSISSE.PATHS.RAWPATH

    :return: str, the absolute directory
    """
    value = params.get(path_key, None)
    if value is not None:
        return os.path.abspath(str(value))
    # the run path defaults to DATA_PATH/projects/PROJECT/sossisse
    run_path = params.get('SOSSISSE.PATHS.RUN_PATH', None)
    if run_path is None:
        data_path = params.rget('GLOBAL.DATA_PATH', required=True)
        project = params.rget('GLOBAL.PROJECT_NAME', required=True)
        run_path = os.path.join(data_path, 'projects', project, 'sossisse')
    name = path_key.split('.')[-1].upper()
    subdir = SOSSISSE_DIRS.get(name, name.lower())
    return os.path.abspath(os.path.join(str(run_path), subdir))


# =============================================================================
# Start of code
# =============================================================================
if __name__ == '__main__':
    print('Hello World!')

# =============================================================================
# End of code
# =============================================================================
