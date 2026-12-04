#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
# CODE NAME HERE

# CODE DESCRIPTION HERE

Created on 2026-06-17 10:35:00

@author: cook
"""
import os
import glob
import shutil
from typing import Any, Dict, Optional

from aperocore.constants import custom_const_classes
from aperocore.constants.param_functions import ParamDict
from aperocore.core import drs_log
from aperocore.core import drs_misc
from pogos.core import base
from pogos.core import general as pogos_general
from pogos.core import input_validation
from pogos.core import progress
from pogos.eureka_wrap.core import progress_plan as eplan
from pogos.eureka_wrap.constants import eureka_ecf as ecf

# =============================================================================
# Define variables
# =============================================================================
__NAME__ = 'pogos.sossisse_wrap.core.core'
__PACKAGE__ = base.__PACKAGE__
__version__ = base.__version__
__authors__ = base.__authors__
__date__ = base.__date__
__release__ = base.__release__
# get the Drs Exceptions
AperoCodedException = drs_log.AperoCodedException
AperoCodedWarning = drs_log.AperoCodedWarning
# get display func
display_func = drs_misc.display_func
# Get Logging function
WLOG = drs_log.wlog

# =============================================================================
# Define functions
# =============================================================================
def setup_eureka_pre_extract(params: ParamDict) -> ParamDict:
    # deal with user (or pogos) not running pre-extract Eureka steps
    if not params['RUN.PRE_EUREKA']:
        # return updated params
        return params

    # Make the directories
    make_eureka_dirs(params, stage=1)
    make_eureka_dirs(params, stage=2)

    # return updated params
    return params


def setup_eureka_extract(params: ParamDict) -> ParamDict:
    # deal with user (or pogos) not running pre-extract Eureka steps
    if not params['RUN.EXT_EUREKA']:
        # return updated params
        return params
    # Make the directories
    make_eureka_dirs(params, stage=3)

    # return updated params
    return params


def setup_eureka_post_extract(params: ParamDict) -> ParamDict:
    # deal with user (or pogos) not running pre-extract Eureka steps
    if not params['RUN.POST_EUREKA']:
        # return updated params
        return params
    # Make the directories
    make_eureka_dirs(params, stage=4)
    make_eureka_dirs(params, stage=5)
    make_eureka_dirs(params, stage=6)

    # return updated params
    return params


def run_eureka_pre_extract(params: ParamDict) -> ParamDict:
    # Status tab: steps named in pogos.eureka_wrap.core.progress_plan
    progress.start_substep(eplan.EU_IMPORT)
    # Try importing Eureka
    params, eplots, s1, s2, s3, s4, s5, s6 = import_eureka(params)
    # deal with user (or pogos) not running pre-extract Eureka steps
    if not params['RUN.PRE_EUREKA']:
        # nothing produced -> no instance to pass on
        return None
    # -------------------------------------------------------------------------
    # Make the directories
    progress.start_substep(eplan.EU_DIRS)
    make_eureka_dirs(params, stage=1)
    make_eureka_dirs(params, stage=2)
    # -------------------------------------------------------------------------
    # get the event label and ecf_path + generate ecf_file
    progress.start_substep(eplan.EU_ECF)
    eventlabel = params['EUREKA.GENERAL.EVENTLABEL']
    ecf_path = ecf.ecf_from_params(params, stage=1)
    _ = ecf.ecf_from_params(params, stage=2)

    # deal with test mode (return here)
    if params['EUREKA.GENERAL.TESTMODE']:
        return _eureka_result(params, stage=2)
    # Resolve and validate Stage 1 inputs before Eureka loads them.
    progress.start_substep(eplan.EU_VALIDATE)
    _validate_eureka_stage_inputs(params, stage=1)
    # -------------------------------------------------------------------------
    # Run the Stage 1 + Stage 2 steps from Eureka
    # -------------------------------------------------------------------------
    progress.start_substep(eplan.EU_S1)
    meta = s1.rampfitJWST(eventlabel, ecf_path=ecf_path)
    progress.start_substep(eplan.EU_S2)
    meta = s2.calibrateJWST(eventlabel, ecf_path=ecf_path)
    # return the Stage 2 result (the input for the extraction step)
    return _eureka_result(params, stage=2, output_dir=meta.outputdir)


def run_eureka_extract(params: ParamDict, pre_inst=None) -> ParamDict:
    # Status tab: steps named in pogos.eureka_wrap.core.progress_plan
    progress.start_substep(eplan.EU_IMPORT)
    # Try importing Eureka
    params, eplots, s1, s2, s3, s4, s5, s6 = import_eureka(params)
    # deal with user (or pogos) not running pre-extract Eureka steps
    if not params['RUN.EXT_EUREKA']:
        # nothing produced -> no instance to pass on
        return None
    # -------------------------------------------------------------------------
    # Make the directories
    progress.start_substep(eplan.EU_DIRS)
    make_eureka_dirs(params, stage=3)
    # -------------------------------------------------------------------------
    # push the outputs from the pre-extraction step into the Stage 3 input
    #   directory (mirrors TSOVORE -> SOSSISSE/MIRIAM)
    progress.start_substep(eplan.EU_ROUTE)
    input_dir = _eureka_stage_input_dir(params, stage=3)
    pogos_general.route_step_inputs(params, pre_inst, input_dir)
    # -------------------------------------------------------------------------
    # get the event label and ecf_path + generate ecf_file
    progress.start_substep(eplan.EU_ECF)
    eventlabel = params['EUREKA.GENERAL.EVENTLABEL']
    ecf_path = ecf.ecf_from_params(params, stage=3)

    # deal with test mode (return here)
    if params['EUREKA.GENERAL.TESTMODE']:
        return _eureka_result(params, stage=3)
    # Resolve and validate routed Stage 3 inputs before Eureka loads them.
    progress.start_substep(eplan.EU_VALIDATE)
    allow_routed = _has_eureka_routable_files(pre_inst)
    _validate_eureka_stage_inputs(params, stage=3,
                                  allow_routed=allow_routed)
    # -------------------------------------------------------------------------
    # Run the Stage 3 steps from Eureka
    # -------------------------------------------------------------------------
    progress.start_substep(eplan.EU_S3)
    spec, meta = s3.reduce(eventlabel, ecf_path=ecf_path)
    # return the Stage 3 result (the input for the post-extraction step)
    return _eureka_result(params, stage=3, output_dir=meta.outputdir)


def run_eureka_post_extract(params: ParamDict, ext_inst=None) -> ParamDict:
    # Status tab: steps named in pogos.eureka_wrap.core.progress_plan
    progress.start_substep(eplan.EU_IMPORT)
    # Try importing Eureka
    params, eplots, s1, s2, s3, s4, s5, s6 = import_eureka(params)
    # deal with user (or pogos) not running pre-extract Eureka steps
    if not params['RUN.POST_EUREKA']:
        # nothing produced -> no instance to pass on
        return None
    # Make the directories
    progress.start_substep(eplan.EU_DIRS)
    make_eureka_dirs(params, stage=4)
    make_eureka_dirs(params, stage=5)
    make_eureka_dirs(params, stage=6)
    # -------------------------------------------------------------------------
    # push the outputs from the extraction step into the Stage 4 input
    #   directory (mirrors EXTRACT -> POST_EXTRACT for SOSSISSE/MIRIAM -> SORBET)
    progress.start_substep(eplan.EU_ROUTE)
    pogos_general.route_step_inputs(params, ext_inst,
                                    _eureka_stage_input_dir(params, stage=4))
    # -------------------------------------------------------------------------
    # get the event label and ecf_path + generate ecf_file
    progress.start_substep(eplan.EU_ECF)
    eventlabel = params['EUREKA.GENERAL.EVENTLABEL']
    ecf_path = ecf.ecf_from_params(params, stage=4)
    _ = ecf.ecf_from_params(params, stage=5)
    _ = ecf.ecf_from_params(params, stage=6)
    # deal with test mode (return here)
    if params['EUREKA.GENERAL.TESTMODE']:
        return _eureka_result(params, stage=6, output_dir=
                              _eureka_stage_output_dir(params, stage=6))
    # Resolve and validate routed Stage 4 inputs before Eureka loads them.
    progress.start_substep(eplan.EU_VALIDATE)
    allow_routed = _has_eureka_routable_files(ext_inst)
    _validate_eureka_stage_inputs(params, stage=4,
                                  allow_routed=allow_routed)
    # -------------------------------------------------------------------------
    # Run the Stage 4+5+6 steps from Eureka
    # -------------------------------------------------------------------------
    progress.start_substep(eplan.EU_S4)
    spec, lc, meta = s4.genlc(eventlabel, ecf_path=ecf_path)
    progress.start_substep(eplan.EU_S5)
    meta = s5.fitlc(eventlabel, ecf_path=ecf_path)
    progress.start_substep(eplan.EU_S6)
    meta, lc = s6.plot_spectra(eventlabel, ecf_path=ecf_path)
    # return the Stage 6 result
    return _eureka_result(params, stage=6, output_dir=meta.outputdir)


# =============================================================================
# Define worker function
# =============================================================================
def _eureka_input_files(params: ParamDict, stage: int) -> list:
    """
    Discover the files currently available in an Eureka stage input.

    :param params: ParamDict, the parameter dictionary of constants
    :param stage: int, the Eureka stage number
    :return: list, absolute matching input file paths
    """
    input_dir = _eureka_stage_input_dir(params, stage)
    if stage == 4:
        patterns = ['*.h5', '*.fits']
    else:
        suffix = params[f'EUREKA.STAGE{stage}.suffix']
        patterns = [f'*{suffix}*.fits']
    files = []
    for pattern in patterns:
        files.extend(glob.glob(os.path.join(input_dir, pattern)))
    return sorted(set(os.path.abspath(path) for path in files))


def _has_eureka_routable_files(
        instances: Optional[Dict[str, Any]]) -> bool:
    """Return whether predecessor results expose files that can be routed."""
    if not instances:
        return False
    for instance in instances.values():
        _, files = pogos_general.step_output_files(instance)
        if files:
            return True
    return False


def _stage_declared_eureka_inputs(params: ParamDict, stage: int) -> list:
    """
    Stage declared local files and return their absolute paths.

    The EUREKA.STAGE{n}.FILES values are POGOS data-management metadata and
    are never passed directly to Eureka. Online files are normally already
    linked into this directory by pogos.core.file_download.

    :param params: ParamDict, the parameter dictionary of constants
    :param stage: int, the Eureka stage number
    :return: list, absolute staged file paths
    """
    key = f'EUREKA.STAGE{stage}.FILES'
    value = params.get(key, None)
    fileobj = custom_const_classes.get_fileobj(value)
    if fileobj is not None:
        declared = fileobj.files
    elif isinstance(value, custom_const_classes.FileObject):
        declared = value.files
    elif isinstance(value, str):
        declared = [value]
    elif isinstance(value, (list, tuple)):
        declared = list(value)
    else:
        declared = []
    input_dir = os.path.abspath(_eureka_stage_input_dir(params, stage))
    os.makedirs(input_dir, exist_ok=True)
    files = []
    missing = []
    for declared_file in declared:
        source = os.path.expanduser(str(declared_file))
        if os.path.isabs(source):
            target = os.path.join(input_dir, os.path.basename(source))
            if os.path.realpath(source) != os.path.realpath(target):
                if not os.path.isfile(source):
                    missing.append(source)
                    continue
                shutil.copy2(source, target)
        else:
            target = os.path.join(input_dir, source)
        if os.path.isfile(target):
            files.append(os.path.abspath(target))
        else:
            missing.append(target)
    if missing:
        emsg = 'Missing Eureka Stage {0} declared input file(s): {1}'
        raise base.PogosException(emsg.format(stage, ', '.join(missing)))
    return sorted(set(files))


def _validate_eureka_stage_inputs(params: ParamDict, stage: int,
                                 allow_routed: bool = False) -> None:
    """
    Validate files in an Eureka entry stage before Eureka starts.

    Routed files take precedence when an earlier POGOS reduction level ran.
    Otherwise POGOS requires EUREKA.STAGE{stage}.FILES to select local,
    MAST, or POGOS-managed inputs explicitly.

    :param params: ParamDict, the parameter dictionary of constants
    :param stage: int, the Eureka stage number
    :param allow_routed: bool, whether predecessor step outputs may be used
    :return: None
    """
    files = _eureka_input_files(params, stage)
    if allow_routed and files:
        fits_files = [path for path in files if path.lower().endswith('.fits')]
        if fits_files:
            input_validation.check_input_data_headers(params, fits_files)
        return
    declared_files = _stage_declared_eureka_inputs(params, stage)
    if not declared_files:
        emsg = ('EUREKA.STAGE{0}.FILES must identify the POGOS-managed input '
                'files when no earlier reduction level supplies Stage {0}.')
        raise base.PogosException(emsg.format(stage))
    expected_files = _eureka_input_files(params, stage)
    missing = set(declared_files) - set(expected_files)
    if missing:
        suffix = 'HDF5/FITS' if stage == 4 else params[
            f'EUREKA.STAGE{stage}.suffix']
        emsg = ('Declared Eureka Stage {0} input file(s) do not match the '
                'expected {1} inputs: {2}')
        raise base.PogosException(emsg.format(stage, suffix,
                                              ', '.join(sorted(missing))))
    fits_files = [path for path in declared_files
                  if path.lower().endswith('.fits')]
    if fits_files:
        input_validation.check_input_data_headers(params, fits_files)


def _eureka_topdir(params: ParamDict) -> str:
    """Return the absolute Eureka top directory for this run."""
    data_path = params.rget('GLOBAL.DATA_PATH', required=True)
    project_name = params.rget('GLOBAL.PROJECT_NAME', required=True)
    return os.path.join(data_path, 'projects', project_name, 'eureka')


def _eureka_stage_input_dir(params: ParamDict, stage: int) -> str:
    """Return the absolute input directory for a given Eureka stage."""
    # stages 1-3 have explicit POGOS path constants
    inkey = f'EUREKA.PATHS.IN_S{stage}_PATH'
    if inkey in params and params[inkey] is not None:
        return str(params[inkey])
    # stages 4-6 use {topdir}/{inputdir}
    inputdir = str(params[f'EUREKA.STAGE{stage}.inputdir'])
    return os.path.join(_eureka_topdir(params), inputdir)


def _eureka_stage_output_dir(params: ParamDict, stage: int) -> str:
    """Return the absolute output directory for a given Eureka stage."""
    # stages 1-3 have explicit POGOS path constants
    outkey = f'EUREKA.PATHS.OUT_S{stage}_PATH'
    if outkey in params and params[outkey] is not None:
        return str(params[outkey])
    # stages 4-6 use {topdir}/{outputdir}
    outputdir = str(params[f'EUREKA.STAGE{stage}.outputdir'])
    return os.path.join(_eureka_topdir(params), outputdir)


def _eureka_result(params: ParamDict, stage: int,
                   output_dir: Optional[str] = None) -> dict:
    """
    Build a uniform POGOS step-result for a Eureka stage so the next reduction
    level can pick up its outputs (mirrors the TSOVORE/SOSSISSE instances).

    :param params: ParamDict, the parameter dictionary of constants
    :param stage: int, the Eureka stage that produced the outputs
    :param output_dir: str or None, override the output directory
    :return: dict, the step result
    """
    # get the output directory for this stage
    if output_dir is None:
        output_dir = _eureka_stage_output_dir(params, stage)
    output_files = []
    if output_dir is not None and os.path.isdir(output_dir):
        output_files = sorted(glob.glob(os.path.join(output_dir, '*.fits')))
        if stage == 3:
            output_files = sorted(glob.glob(
                os.path.join(output_dir, 'S3_*SpecData.h5')))
    # build and return the uniform step result
    return pogos_general.make_step_result('eureka', output_dir,
                                          output_files=output_files,
                                          stage=stage)


def import_eureka(params: ParamDict):
    # set function name
    func_name = f'{__NAME__}.import_eureka()'
    try:
        import eureka.lib.plots as eplots
        import eureka.S1_detector_processing.s1_process as s1
        import eureka.S2_calibrations.s2_calibrate as s2
        import eureka.S3_data_reduction.s3_reduce as s3
        import eureka.S4_generate_lightcurves.s4_genLC as s4
        import eureka.S5_lightcurve_fitting.s5_fit as s5
        import eureka.S6_planet_spectra.s6_spectra as s6
        return params, eplots, s1, s2, s3, s4, s5, s6
    except ImportError:
        # set RUN.*_EUREKA to False
        if not params['EUREKA.GENERAL.TESTMODE']:
            params.set('RUN.PRE_EUREKA', value=False, source=func_name)
            params.set('RUN.EXT_EUREKA', value=False, source=func_name)
            params.set('RUN.POST_EUREKA', value=False, source=func_name)
        # log a message that Eureka is not installed
        wmsg = 'Eureka is not installed. Skipping Eureka'
        WLOG(params, 'warning', wmsg)
        return params, None, None, None, None, None, None, None


def make_eureka_dirs(params: ParamDict,
                     stage: Optional[int] = None) -> None:
    # set the function name
    func_name = f'{__NAME__}.make_eureka_dirs()'
    # set basid prepare directory parameters
    mode = 'eureka'

    # set topdir
    topdir = _eureka_topdir(params)

    # Deal with the stages
    for _stage in [1, 2, 3]:
        if stage in [None, _stage]:
            # set the absolute pogos in path
            pogos_inkey = f'EUREKA.PATHS.IN_S{_stage}_PATH'
            pogos_outkey = f'EUREKA.PATHS.OUT_S{_stage}_PATH'
            # get the inpath and outpath from Eureka
            e_inpath = str(params[f'EUREKA.STAGE{_stage}.inputdir'])
            e_outpath = str(params[f'EUREKA.STAGE{_stage}.outputdir'])
            # starting point is setting the pogos_inkey to the eureka in key
            params.set(pogos_inkey, value=e_inpath, source=func_name)
            # similarly for outkey
            params.set(pogos_outkey, value=e_outpath, source=func_name)
            # run the prepare directory function
            pogos_general.prepare_directory(params, 'input', pogos_inkey, mode)
            pogos_general.prepare_directory(params, 'output', pogos_outkey, mode)
            # set top path
            params.set(f'EUREKA.STAGE{_stage}.topdir', value=topdir,
                       source=func_name)
    # Stages 4-6 use Eureka's relative inputdir/outputdir values. POGOS creates
    # the corresponding directories without changing values written to ECFs.
    for _stage in [4, 5, 6]:
        if stage in [None, _stage]:
            params.set(f'EUREKA.STAGE{_stage}.topdir', value=topdir,
                       source=func_name)
            input_dir = _eureka_stage_input_dir(params, _stage)
            output_dir = _eureka_stage_output_dir(params, _stage)
            os.makedirs(input_dir, exist_ok=True)
            os.makedirs(output_dir, exist_ok=True)
    # push top dir into ecf path / ecf
    ecf_path = os.path.join(topdir, 'ecf')
    params.set('EUREKA.PATHS.ECF_PATH', value=ecf_path, source=func_name)


def eureka_unique_id() -> str:
    """
    Assign a miriam id based on the time now and return it and the
    time now

    :return: the process id and the human time at creation
    :rtype: Tuple[str, str]
    """
    # get unix char code
    unixtime, humantime, rval = pogos_general.unix_char_code()
    # write sid
    sid = 'MID-{0:020d}-{1}'.format(int(unixtime), rval)
    # return sid
    return sid


# =============================================================================
# Start of code
# =============================================================================
# Main code here
if __name__ == "__main__":
    # ----------------------------------------------------------------------
    # print 'Hello World!'
    print("Hello World!")

# =============================================================================
# End of code
# =============================================================================
