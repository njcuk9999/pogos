#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
# CODE NAME HERE

# CODE DESCRIPTION HERE

Created on 2024-10-29 at 09:32

@author: cook
"""
import base64
import json
import sys
from pathlib import Path

# Fail fast if local folders would shadow installed packages.
_shadow_dirs = ('aperocore', 'pogos', 'sossisse')
if any((Path.cwd() / name).exists() for name in _shadow_dirs):
    raise SystemExit(
        f'Error: Current directory contains one of {"/".join(_shadow_dirs)}; '
        'please run pogos_setup from another directory.'
    )

from aperocore.constants import load_functions
from aperocore.constants import param_functions
from aperocore.core import drs_log
from aperocore.core import drs_text
from pogos.constants import constants as pogo_constants
from pogos.constants.constants import CDict
from pogos.core import base as pogos_base
from pogos.core import definitions
from pogos.core import general
from pogos.core import recipe_helpers
from pogos.core import startup


# =============================================================================
# Define variables
# =============================================================================
__NAME__ = 'pogos.recipes.pogos_edit'
__PACKAGE__ = pogos_base.__PACKAGE__
__version__ = pogos_base.__version__
__authors__ = pogos_base.__authors__
__date__ = pogos_base.__date__
__release__ = pogos_base.__release__
# set description
__description__ = ('Copy a POGOS demo yaml file to walk the user through '
                   'setting up a new yaml file and matching file structure.')
__inputs__ = ['GLOBAL.DEMO_FILE', 'GLOBAL.LIST_YAMLS']
# get parameter dictionary
ParamDict = param_functions.ParamDict
# get constant dictionary
ConstDict = pogo_constants.ConstDict
# get the logger
WLOG = drs_log.wlog

# =============================================================================
# Define functions
# =============================================================================
def _pop_gui_edit_args(argv):
    """Remove and decode the GUI's complete non-interactive answer set."""
    prefix = '--gui_edit='
    matches = [arg[len(prefix):] for arg in argv if arg.startswith(prefix)]
    argv[:] = [arg for arg in argv if not arg.startswith(prefix)]
    if not matches:
        return None
    if len(matches) != 1:
        raise SystemExit('pogos_edit accepts only one --gui_edit argument.')
    try:
        decoded = base64.urlsafe_b64decode(matches[0].encode('ascii'))
        answers = json.loads(decoded.decode('utf-8'))
    except (ValueError, UnicodeError, json.JSONDecodeError) as error:
        raise SystemExit('Invalid --gui_edit argument: {0}'.format(error))
    if not isinstance(answers, dict):
        raise SystemExit('Invalid --gui_edit argument: expected an object.')
    required = {'project_name', 'description', 'required_params'}
    if not required.issubset(answers):
        raise SystemExit('Invalid --gui_edit argument: missing answers.')
    if not isinstance(answers['required_params'], dict):
        raise SystemExit('Invalid --gui_edit argument: parameter answers '
                         'must be an object.')
    return answers


def main(**kwargs):
    # print splash
    general.start_splash('POGOS Edit')
    gui_answers = _pop_gui_edit_args(sys.argv)
    # listing functionality
    if startup.quick_args(sys.argv): return
    # get other configs (either internal like SORBET or external like SOSSISSE)
    other_const = startup.initial_setup()
    # get parameters
    params = load_functions.get_all_params(name=__NAME__,
                                           description=__description__,
                                           inputargs=__inputs__,
                                           param_file_path='GLOBAL.DEMO_FILE',
                                           config_list=[CDict],
                                           external_const=other_const,
                                           kwargs=kwargs)
    # -------------------------------------------------------------------------
    # Print some basic properties to make sure user has correct file
    WLOG(params, 'info', 'Loaded demo file:')
    # print some info loaded from the demo file
    variables = ['GLOBAL.DEMO_FILE', 'GLOBAL.DATA_PATH', 'GLOBAL.PROJECT_NAME',
                 'GLOBAL.INSTRUMENTMODE']
    # determine which submodules are being run
    for step in definitions.RED_STEPS:
        if step.run_key in params:
            variables.append(step.run_key)
    # print out the variables
    for variable in variables:
        WLOG(params, '', '    - {0} = {1}'.format(variable, params[variable]),
             colour='magenta', no_timestamp=True)

    if gui_answers is None:
        prompt = ('\nPlease check the above values. '
                  '\n\nIs this the correct demo file you wish to copy and modify? '
                  '\n\nIf you answer "no" we will exit now.')
        valid_start = drs_text.user_input(prompt, dtype='YN', required=True)
        if not valid_start:
            general.end_splash()
            return

    # -------------------------------------------------------------------------
    # question: new description
    # -------------------------------------------------------------------------
    # this is common to all sub-modules
    # ---------------------------------------------------------------------
    description = None if gui_answers is None else gui_answers['description']
    params = startup.copy_ask_description(params, description=description)

    # -------------------------------------------------------------------------
    # question: new project name
    # -------------------------------------------------------------------------
    project_name = (None if gui_answers is None else
                    gui_answers['project_name'])
    params = startup.copy_ask_project_name(params, project_name=project_name)

    # -------------------------------------------------------------------------
    # clear out files
    # -------------------------------------------------------------------------
    filesets = startup.copy_clear_files(params)

    # -------------------------------------------------------------------------
    # Ask for required parameters in modules
    # -------------------------------------------------------------------------
    required_params = (None if gui_answers is None else
                       gui_answers['required_params'])
    params = startup.copy_ask_req_module_params(
        params, values=required_params)

    # -------------------------------------------------------------------------
    # setup using parameters (same as pogos_setup)
    cdict = startup.setup(params, start_from_demo=False)
    # -------------------------------------------------------------------------
    # setup enabled modules (same as pogos_setup)
    params = recipe_helpers.setup_enabled_modules(params, cdict, WLOG)

    # -------------------------------------------------------------------------
    # Tell user where they may need to copy files
    if len(filesets) > 0:
        msg = ('You will need to copy your inputs files to one or more of '
               'the following directories. '
               '\n\nPlease note if using multiple '
               'steps, you may only need to copy files to the first step.')
        WLOG(params, 'info', msg, colour='magenta', no_timestamp=True)
        WLOG(params, 'info', '', colour='magenta', no_timestamp=True)
        for fileset in filesets:
            # get the param value
            pvalue = params[filesets[fileset]]
            msg = '    - {0}: {1}'.format(fileset, pvalue)
            WLOG(params, '', msg, colour='magenta', no_timestamp=True)

    # -------------------------------------------------------------------------
    # final remarks on reading the yaml file
    msg = ('\n\nIt is important to note that pogos_edit only copies the '
           'demo yaml file and sets up the basic directory structure. '
           '\n\nPlease open the new yaml file and check all parameters '
           'before running on your own data.'
           '\n\nThe yaml file is located here: {0}\n\n')
    margs = [params['GLOBAL.YAML_FILE']]
    WLOG(params, 'info', msg.format(*margs), colour='magenta',
         no_timestamp=True)

    # -------------------------------------------------------------------------
    # Also tell the user they will need to change values in each of the
    # sub-module sections (like Object name etc
    # -------------------------------------------------------------------------
    # print splash
    general.end_splash()

# =============================================================================
# Start of code
# =============================================================================
# Main code here
if __name__ == "__main__":
    # ----------------------------------------------------------------------
    _ = main()

# =============================================================================
# End of code
# =============================================================================
