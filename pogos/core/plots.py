# -*- coding: utf-8 -*-
"""
# sorbet plots.py

# General plotting functions for SORBET

Created on 2024-08-13 at 11:23

@author: cook
"""
import os
import time

import matplotlib.pyplot as plt

from aperocore.base import base as aperobase
from aperocore.constants.param_functions import ParamDict
from aperocore.core import drs_log
from pogos.core import base
from sossisse.core import misc

# =============================================================================
# Define variables
# =============================================================================
__NAME__ = 'pogos.sorbet.general.plots'
__version__ = base.__version__
__date__ = base.__date__
__authors__ = base.__authors__
# Get Logging function
WLOG = drs_log.wlog


# =============================================================================
# Define functions used by plots
# =============================================================================
# TODO: same function in sossisse.general.plots -> move to aperocore
def plot_file(params: ParamDict, outname: str, plot_path, title,
              description: str = 'No description',
              func_name = 'Unknown'):
    plot_directory = params.rget(plot_path, required=True)
    # get plot file
    plotfile = os.path.join(plot_directory, 'plots.yaml')
    # read yaml file
    if os.path.exists(plotfile):
        blocks = aperobase.load_yaml(plotfile)
    else:
        blocks = dict()
    # ------------------------------------------------------------------------
    # empty this block
    blocks[outname] = dict()
    # prepare yaml block
    blocks[outname]['title'] = title
    blocks[outname]['description'] = description
    blocks[outname]['time'] = float(time.time())
    blocks[outname]['func'] = func_name
    # ------------------------------------------------------------------------
    # save the yaml file
    aperobase.write_yaml(blocks, plotfile)


# TODO: same function in sossisse.general.plots -> move to aperocore
def save_show_plot(params: ParamDict, outname: str, figure_types: str,
                   plot_path: str, plot_show: str,
                   title: str = '', description: str = 'No description',
                   func_name = 'Unknown', dpi: int = None) -> None:
    """
    Save and show the plot
    :param params: dict, the parameters for the instrument
    :param outname: str, the output name for the plot
    :param dpi: int, optional output resolution in dots per inch

    :return: None
    """
    plot_directory = params.rget(plot_path, required=True)
    output_figure_types = params.rget(figure_types, required=True)
    # save to yaml file (for html writing)
    plot_file(params, outname, plot_path, title, description, func_name)
    # loop around figure types
    for figtype in output_figure_types:
        # construct the basename with extension
        basename = f'{outname}.{figtype}'
        # contstruct the full path
        abspath = os.path.join(plot_directory, basename)
        # say that we are plotting graph
        msg = f'Plotting graph: {basename}'
        WLOG(params, '', msg)
        # save the figure
        save_kwargs = dict()
        if dpi is not None:
            save_kwargs['dpi'] = dpi
        plt.savefig(abspath, **save_kwargs)
    # if we want to show the plot do it now
    if params[plot_show]:
        # describe the figure for the gui plot stream (ignored elsewhere)
        plt.gcf().gui_info = dict(title=title, description=description,
                                  name=outname, func=func_name)
        # deal with description
        if len(description) > 0:
            msg = f'PLOT: {title} \n\n{description}'
            WLOG(params, '', msg, colour='magenta')
        # show the plot
        plt.show(block=True)
    # finally close the plot
    plt.close()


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
