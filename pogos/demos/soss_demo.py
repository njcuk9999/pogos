#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
# CODE NAME HERE

# CODE DESCRIPTION HERE

Created on 2025-03-25 at 09:57

@author: cook
"""


from pogos.core import definitions
from pogos.demos import demos
from sossisse.core import constants as sconst
from pogos.constants import constants as pconst
from pogos.constants import tsovore as tconst
from pogos.constants import sorbet as sbconst

# =============================================================================
# Define variables
# =============================================================================
__NAME__ = 'soss_demo.py'

# =============================================================================
# Define demo classes
# =============================================================================
class SossTrappist1bDemo(demos.PogoDemo):
    classname = 'SossTrappist1bDemo'
    object = 'Trappist 1b'
    keywords = ['transit']
    instrument = 'JWST.NIRISS.SOSS'
    description = 'Trappist 1b transit observed on 2022-07-18'
    date = '2025-03-25'
    author = 'Etienne Artigau + Charles Cadieux'

    def __init__(self):
        self.title = 'JWST.NIRISS.SOSS Trappist 1b transit [{tflavours}]'
        # in form DEMO_{OBJNAME}.{date}.{telescope}.{inst}.{mode}.{flavours}
        self.id = 'DEMO_T1b.20220718.JWST.NIRISS.SOSS.{tflavours}'
        # define the flavours selected by the user
        self.flavours = []
        # define the string flavours (shortened versions of flavours for
        #  title and id)
        self.tflavours = []
        # POGOS data server directory (for files with source: pogos)
        self.url = demos.pogos_data_urls('soss')
        self.download = dict()
        self.redsteps = dict()

        # define the reduction steps (and methods to be run) if these steps
        # are being run
        self.redsteps['Pre-extraction:TSOVORE'] = [self.tsovore]
        self.redsteps['Extraction:SOSSISSE'] = [self.sossisse]
        self.redsteps['Post-extraction:SORBET.WLCA'] = [self.sorbet,
                                                        self.sorbet_wlca]
        self.redsteps['Post-extraction:SORBET.SLCA'] = [self.sorbet,
                                                        self.sorbet_slca]
        # start cdict as a copy of the main POGOS constants dictionary
        self.cdict = pconst.CDict.copy(source=__NAME__)
        # the startup method fills the cdict with the global settings
        # and sets default values
        self.startup()

    def startup(self):
        # =====================================================================
        # global settings (generally don't touch these)
        # =====================================================================
        cgroup = 'GLOBAL'

        self.cdict.set('PROJECT_NAME', group=cgroup, source=__NAME__,
                   value='DEMO_T1b.20220718.JWST.NIRISS.SOSS')

        # Instrument mode i.e. JWST.NIRISS.SOSS or JWST.NIRISS.PRISM
        self.cdict.set('INSTRUMENTMODE', group=cgroup, source=__NAME__,
                       value=self.instrument)
        # =====================================================================
        # Turn all modes off by default
        # =====================================================================
        for step in definitions.RED_STEPS:
            self.cdict.set(step.name, group='RUN', source=__NAME__,
                           value=False)

    # TODO: Add tsovore
    def tsovore(self):
        # Add the sub-constants-dictionary for TSOVORE
        TSOvore_CDict = tconst.TSOVORE_CDict.copy(source=__NAME__)
        self.cdict.add_sub_cdict('TSOVORE', TSOvore_CDict, source=__NAME__)

        # =====================================================================
        # Switches to turn of major features
        # =====================================================================
        cgroup = 'RUN'
        # Run TSOVORE
        self.cdict.set('TSOVORE', group=cgroup, source=__NAME__, value=True)
        # =====================================================================
        # General settings
        # =====================================================================
        cgroup = 'TSOVORE.GENERAL'

        # Description of the TSOVORE run e.g. object name, date of observation,
        # is it a transit or an eclipse etc.
        self.cdict.set('DESCRIPTION', group=cgroup, source=__NAME__,
                       value=self.description)

        # =====================================================================
        # Input settings
        # =====================================================================
        cgroup = 'TSOVORE.INPUTS'

        # Instrument mode i.e. JWST.NIRISS.SOSS or JWST.NIRISS.PRISM
        self.cdict.set('INSTRUMENTMODE', group=cgroup, source=__NAME__,
                       value='JWST.NIRISS.SOSS')

        # Files to be processed (see the yaml comments for the local / mast /
        #   pogos forms). Listed files are downloaded from MAST if missing.
        files = ['jw02589001001_04101_00001-seg001_nis_uncal.fits',
                 'jw02589001001_04101_00001-seg002_nis_uncal.fits']
        files = self.mast_files(files, pid=2589, obsnumber=1, product='uncal')
        self.cdict.set('FILES', group=cgroup, source=__NAME__, value=files)

        # Whether to remove intermediate files
        self.cdict.set('REMOVE_INTERMEDIATES', group=cgroup, source=__NAME__,
                  value=True)

    def sossisse(self):
        # Add the sub-constants-dictionary for SOSSISSE
        SOSSISSE_CDict = sconst.CDict.copy(source=__NAME__)
        self.cdict.add_sub_cdict('SOSSISSE', SOSSISSE_CDict, source=__NAME__)

        # =====================================================================
        # Switches to turn of major features
        # =====================================================================
        cgroup = 'RUN'
        # Run SOSSISSE
        self.cdict.set('SOSSISSE', group=cgroup, source=__NAME__, value=True)
        # =====================================================================
        # Switches to turn large parts of the code on/off
        # =====================================================================
        cgroup = 'SOSSISSE.RUN'

        # Switch for turning on/off the linear reconstruction step
        self.cdict.set('LINEAR_RECON', group=cgroup, source=__NAME__,
                       value=True)

        # Switch for turning on/off the spectral extraction
        self.cdict.set('SPECTRAL_EXTRACTION', group=cgroup, source=__NAME__,
                       value=True)

        # =====================================================================
        # Definition of inputs related to the data
        # =====================================================================
        cgroup = 'SOSSISSE.INPUTS'

        # Description of the SOSSISSE run e.g. object name, date of observation,
        # is it a transit or an eclipse etc.
        self.cdict.set('DESCRIPTION', group=cgroup, source=__NAME__,
                       value=self.description)

        # Instrument mode
        self.cdict.set('INSTRUMENTMODE', group=cgroup, source=__NAME__,
                       value=self.instrument)

        # Name of the object (must match the object directory name)
        self.cdict.set('OBJECTNAME', group=cgroup, source=__NAME__,
                       value='Trappist1b')

        # =====================================================================
        # Definition of general inputs
        # =====================================================================
        cgroup = 'SOSSISSE.GENERAL'

        # Files to be processed (see the yaml comments for the local / mast /
        #   pogos forms). Listed files are downloaded from MAST if missing.
        files = ['jw02589001001_04101_00001-seg001_nis_rateints.fits',
                 'jw02589001001_04101_00001-seg002_nis_rateints.fits']
        files = self.mast_files(files, pid=2589, obsnumber=1,
                                product='rateints')
        self.cdict.set('FILES', group=cgroup, source=__NAME__, value=files)

        # background file --> leave as None if the is no background available for
        #    the mode - if empty DO_BACKGROUND is set to False regardless of the value
        self.cdict.set('BKGFILE', group=cgroup, source=__NAME__,
                       value=self.pogos_files('model_background256.fits'))

        # do background correction - must have BKGFILE defined to do this
        self.cdict.set('DO_BACKGROUND', value=True, group=cgroup,
                       source=__NAME__)

        # flat field file --> leave as '' if there is no flat field available
        #     for the mode
        self.cdict.set('FLATFILE', group=cgroup, source=__NAME__,
                       value=self.pogos_files('jwst_niriss_flat_0275.fits'))

        # trace position file
        self.cdict.set('POS_FILE', group=cgroup, source=__NAME__,
                       value=self.pogos_files('SOSS_ref_trace_table_SUBSTRIP256.fits'))

        # Wavelength calibration file
        self.cdict.set('WAVE_FILE', group=cgroup, source=__NAME__,
                       value=None)


        # Define which orders to use e.g.
        # - 1
        # - 2
        self.cdict.set('TRACES', group=cgroup, source=__NAME__,
                       value=[1, 2])

        # =====================================================================
        # Definition of inputs related to plots
        # =====================================================================
        cgroup = 'SOSSISSE.PLOTS'

        # File formats written for SOSSISSE figures
        self.cdict.set('FIGURE_TYPES', group=cgroup, source=__NAME__,
                       value=['png'])

        # =====================================================================
        # Definition of inputs related to the position within data cube
        #     timeseries
        # =====================================================================
        cgroup = 'SOSSISSE.WLC.INPUTS'

        # Mask samples flagged by the configured data-quality values
        self.cdict.set('APPLY_DQ_FLAGS', group=cgroup, source=__NAME__,
                       value=True)
        self.cdict.set('DQ_METHOD', group=cgroup, source=__NAME__,
                       value='across timeseries')
        self.cdict.set('DQ_THRESHOLD', group=cgroup, source=__NAME__,
                       value=0.3)

        # Integrations used to construct a model PSF.
        #     This should be a list of [start, end] lists
        #     These should be out-of-transit (if any) and without flares.
        #     If you observed constantly a variable object (brown dwarf, phase curve),
        #     you should enter the first to last as frame IDs, except significant
        #     flares.
        #     Note that on a first pass of data reduction, you may not know the
        #     optimal parameters. You can enter a guess and fine-tune in a second step.
        #     As a starting point, BASELINE_INTS can be [0, NINTS-1] where NINTS can
        #     be found in your fits header.
        #     Note the 1st frame is zero (pythonic numbering)
        #     Note that leaving this blank sets the baseline from 0 to NINTS-1
        #     E.g.
        #         BASELINE_INTS:
        #               - [0, 89]
        #               - [111, 153]
        self.cdict.set('BASELINE_INTS', group=cgroup, source=__NAME__,
                       value=[[0, 89], [111, 153]])

        # define the area around which we will optimize the background
        #   this should be a length 4 list (x start, x end, y start, y end)
        self.cdict.set('BACKGROUND_GLITCH_BOX', group=cgroup, source=__NAME__,
                       value=[650, 750, 200, 240])

        # define the area around which the background will be optimized
        #    should be a list (start, end, step)
        self.cdict.set('BACKGROUND_SHIFTS', group=cgroup, source=__NAME__,
                       value=[-5.0, 5.2, 0.2])

        # =====================================================================
        # Definition of inputs related to handling of the data within each
        #     frame
        # =====================================================================
        cgroup = 'SOSSISSE.WLC.GENERAL'

        # Apply the configured 1/f detector-noise correction
        self.cdict.set('APPLY_1F_CORR', group=cgroup, source=__NAME__,
                       value=True)

        # Trace extraction width. Set to 0 to use the full image
        self.cdict.set('LINRECON_TRACE_WIDTH', group=cgroup, source=__NAME__,
                       value=40)

        # define the width for masking the white light curve trace
        #         Default
        self.cdict.set('TRACE_WIDTH_MASKING', group=cgroup, source=__NAME__,
                       value=40)
        # Set the range of dys to scan over number of -nbypix/trace_y_scale to
        #     +nbyix/trace_y_scale
        self.cdict.set('TRACE_Y_SCALE', group=cgroup, source=__NAME__,
                       value=10)
        # Set the range of dys to scan over number of -nbxpix/trace_x_scale to
        #     +nbxpix/trace_x_scale
        self.cdict.set('TRACE_X_SCALE', group=cgroup, source=__NAME__,
                       value=10)

    def sorbet(self):
        # Add the sub-constants-dictionary for SORBET once. Both flavours can
        # be selected, and adding the copy twice would reset earlier values.
        if 'SORBET.GENERAL.DESCRIPTION' not in self.cdict.storage:
            SORBET_CDict = sbconst.SORBET_CDict.copy(source=__NAME__)
            self.cdict.add_sub_cdict('SORBET', SORBET_CDict, source=__NAME__)

        # =====================================================================
        # Constants for SORBET: Suite Of Reduction tools for Both Eclipse
        # and Transit
        # =====================================================================
        cgroup = 'SORBET.GENERAL'

        # Description of the SORBET run e.g. object name, date of observation,
        # is it a transit or an eclipse etc.
        self.cdict.set('DESCRIPTION', group=cgroup, source=__NAME__,
                       value=self.description)

        # =====================================================================
        # Definition of inputs related to plots
        # =====================================================================
        cgroup = 'SORBET.PLOTS'

        # File formats written for SORBET figures
        self.cdict.set('FIGURE_TYPES', group=cgroup, source=__NAME__,
                       value=['png'])

    def sorbet_wlca(self):
        # =====================================================================
        # Switches to turn large parts of the code on/off
        # =====================================================================
        # Switch for turning on/off the white light curve transit fit
        self.cdict.set('SORBET.WLCA', group='RUN', source=__NAME__,
                       value=True)

        # set the group
        cgroup = 'SORBET.WLCA'
        # =====================================================================
        # Definition of inputs related to the data
        # =====================================================================
        # Path to input file relative to GLOBAL data path defined by the user
        self.cdict.set('INPUT_FILE', group=cgroup, source=__NAME__,
                       value='white_light_curve.fits')

        # =====================================================================
        # Definition of general inputs SORBET_WLCA
        # =====================================================================
        # Juliet parameters used for the white light curve fit
        jps_values = ['P_p1', 't0_p1', 'p_p1', 'b_p1', 'a_p1',
                      'ecc_p1', 'omega_p1',
                      'q1_{INST_MODE}', 'q2_{INST_MODE}',
                      'mdilution_{INST_MODE}', 'mflux_{INST_MODE}',
                      'sigma_w_{INST_MODE}',
                      'GP_sigma_{INST_MODE}', 'GP_rho_{INST_MODE}']
        self.cdict.set('JULIET_PARAMETERS', group=cgroup, source=__NAME__,
                       value=jps_values)

        # Prior distributions for the white light curve fit
        jpd_values = dict()
        jpd_values['P_p1'] = 'fixed'
        jpd_values['t0_p1'] = 'fixed'
        jpd_values['p_p1'] = 'uniform'
        jpd_values['b_p1'] = 'fixed'
        jpd_values['a_p1'] = 'fixed'
        jpd_values['ecc_p1'] = 'fixed'
        jpd_values['omega_p1'] = 'fixed'
        jpd_values['q1_{INST_MODE}'] = 'uniform'
        jpd_values['q2_{INST_MODE}'] = 'uniform'
        jpd_values['mdilution_{INST_MODE}'] = 'fixed'
        jpd_values['mflux_{INST_MODE}'] = 'fixed'
        jpd_values['sigma_w_{INST_MODE}'] = 'loguniform'
        jpd_values['GP_sigma_{INST_MODE}'] = 'loguniform'
        jpd_values['GP_rho_{INST_MODE}'] = 'loguniform'
        self.cdict.set('JULIET_PRIOR_DISTS', group=cgroup, source=__NAME__,
                       value=jpd_values)

        # Priors for the default juliet parameterization
        # Following Lim et al. 2023
        jpv_values = dict()
        jpv_values['P_p1'] = 1.51087081
        jpv_values['t0_p1'] = 2459779.210475
        jpv_values['p_p1'] = [0.01, 0.22]
        jpv_values['b_p1'] = 0.098
        jpv_values['a_p1'] = 20.66
        jpv_values['ecc_p1'] = 0.0
        jpv_values['omega_p1'] = 90.0
        jpv_values['q1_{INST_MODE}'] = [0.0, 1.0]
        jpv_values['q2_{INST_MODE}'] = [0.0, 1.0]
        jpv_values['mdilution_{INST_MODE}'] = 1.0
        jpv_values['mflux_{INST_MODE}'] = 0.0
        jpv_values['sigma_w_{INST_MODE}'] = [1, 1000]
        jpv_values['GP_sigma_{INST_MODE}'] = [1e-6, 1e6]
        jpv_values['GP_rho_{INST_MODE}'] = [1e-3, 1e3]
        self.cdict.set('JULIET_PRIOR_VALS', group=cgroup, source=__NAME__,
                       value=jpv_values)

        # =====================================================================
        # Definition of white light curve detrending
        # =====================================================================
        self.cdict.set('LINEAR_DETRENDING', group=cgroup, source=__NAME__,
                       value=None)
        self.cdict.set('LINEAR_DETRENDING_TYPE', group=cgroup,
                       source=__NAME__, value='null')

    def sorbet_slca(self):
        # =====================================================================
        # Switches to turn large parts of the code on/off
        # =====================================================================
        # Switch for turning on/off the white light curve transit fit
        self.cdict.set('SORBET.SLCA', group='RUN', source=__NAME__,
                       value=True)

        cgroup = 'SORBET.SLCA'
        # =====================================================================
        # Definition of inputs related to the data
        # =====================================================================
        # Path to input file relative to GLOBAL data path defined by the user
        self.cdict.set('INPUT_FILE', group=cgroup, source=__NAME__,
                       value=['spectroscopy_light_curves.fits'])

        # Trace orders, must be a list the same length as INPUT_FILE
        #     (Set each item to 1 if there is only one order) otherwise set each item
        #     to the order number
        self.cdict.set('TRACES', group=cgroup, source=__NAME__,
                       value=[1])

        # =====================================================================
        # Definition of spectral binning
        # =====================================================================
        # Degrade the spectral resolution before fitting
        self.cdict.set('RESOLUTION_BIN', group=cgroup, source=__NAME__,
                       value=20)

        # Centre wavelengths limiting the logarithmic spectral bins
        self.cdict.set('BINNING_WAVEMIN', group=cgroup, source=__NAME__,
                       value=0.85)
        self.cdict.set('BINNING_WAVEMAX', group=cgroup, source=__NAME__,
                       value=2.80)

        # =====================================================================
        # Definition of general inputs SORBET_SLCA
        # =====================================================================
        # Prior distributions for the default juliet parameterization
        jps_values = ['P_p1', 't0_p1', 'p_p1', 'b_p1', 'a_p1',
                      'ecc_p1', 'omega_p1',
                      'q1_{INST_MODE}', 'q2_{INST_MODE}',
                      'mdilution_{INST_MODE}', 'mflux_{INST_MODE}',
                      'sigma_w_{INST_MODE}']
        self.cdict.set('JULIET_PARAMETERS', group=cgroup, source=__NAME__,
                       value=jps_values)

        # Prior distributions for the default juliet parameterization
        jpd_values = dict()
        jpd_values['P_p1'] = 'fixed'
        jpd_values['t0_p1'] = 'fixed'
        jpd_values['p_p1'] = 'uniform'
        jpd_values['b_p1'] = 'fixed'
        jpd_values['a_p1'] = 'fixed'
        jpd_values['ecc_p1'] = 'fixed'
        jpd_values['omega_p1'] = 'fixed'
        jpd_values['q1_{INST_MODE}'] = 'uniform'
        jpd_values['q2_{INST_MODE}'] = 'uniform'
        jpd_values['mdilution_{INST_MODE}'] = 'fixed'
        jpd_values['mflux_{INST_MODE}'] = 'fixed'
        jpd_values['sigma_w_{INST_MODE}'] = 'loguniform'
        self.cdict.set('JULIET_PRIOR_DISTS', group=cgroup, source=__NAME__,
                       value=jpd_values)
        # Priors for the default juliet parameterization
        # Following Lim et al. 2023
        jpv_values = dict()
        jpv_values['P_p1'] = 1.51087081
        jpv_values['t0_p1'] = 2459779.210475
        jpv_values['p_p1'] = [0.01, 0.22]
        jpv_values['b_p1'] = 0.098
        jpv_values['a_p1'] = 20.66
        jpv_values['ecc_p1'] = 0.0
        jpv_values['omega_p1'] = 90.0
        jpv_values['q1_{INST_MODE}'] = [0.0, 1.0]
        jpv_values['q2_{INST_MODE}'] = [0.0, 1.0]
        jpv_values['mdilution_{INST_MODE}'] = 1.0
        jpv_values['mflux_{INST_MODE}'] = 0.0
        jpv_values['sigma_w_{INST_MODE}'] = [1, 1000]
        self.cdict.set('JULIET_PRIOR_VALS', group=cgroup, source=__NAME__,
                       value=jpv_values)

        # Fit temporal slope by default
        self.cdict.set('LINEAR_DETRENDING', group=cgroup, source=__NAME__,
                       value='time')


class SossWasp39bDemo(demos.PogoDemo):
    classname = 'SossWasp39bDemo'
    object = 'WASP 39b'
    keywords = ['transit']
    instrument = 'JWST.NIRISS.SOSS'
    description = 'WASP 39b transit observed on 2022-07-27 (SUBSTRIP256)'
    date = '2026-11-25'
    author = 'Loic Albert'

    def __init__(self):
        self.title = 'JWST.NIRISS.SOSS WASP 39b transit [{tflavours}]'
        # in form DEMO_{OBJNAME}.{date}.{telescope}.{inst}.{mode}.{flavours}
        self.id = 'DEMO_WASP39b.20220727.JWST.NIRISS.SOSS.{tflavours}'
        # define the flavours selected by the user
        self.flavours = []
        # define the string flavours (shortened versions of flavours for
        #  title and id)
        self.tflavours = []
        # POGOS data server directory (for files with source: pogos)
        self.url = demos.pogos_data_urls('soss')
        self.download = dict()
        self.redsteps = dict()

        # define the reduction steps (and methods to be run) if these steps
        # are being run
        self.redsteps['Pre-extraction:TSOVORE'] = [self.tsovore]
        self.redsteps['Extraction:SOSSISSE'] = [self.sossisse]
        # start cdict as a copy of the main POGOS constants dictionary
        self.cdict = pconst.CDict.copy(source=__NAME__)
        # the startup method fills the cdict with the global settings
        # and sets default values
        self.startup()

    def startup(self):
        # =====================================================================
        # global settings (generally don't touch these)
        # =====================================================================
        cgroup = 'GLOBAL'

        self.cdict.set('PROJECT_NAME', group=cgroup, source=__NAME__,
                       value='DEMO_WASP39b.20220727.JWST.NIRISS.SOSS')

        # Instrument mode i.e. JWST.NIRISS.SOSS or JWST.NIRSPEC.BOTS.PRISM
        self.cdict.set('INSTRUMENTMODE', group=cgroup, source=__NAME__,
                       value=self.instrument)
        # =====================================================================
        # Turn all modes off by default
        # =====================================================================
        for step in definitions.RED_STEPS:
            self.cdict.set(step.name, group='RUN', source=__NAME__,
                           value=False)

    def tsovore(self):
        # Add the sub-constants-dictionary for TSOVORE
        TSOvore_CDict = tconst.TSOVORE_CDict.copy(source=__NAME__)
        self.cdict.add_sub_cdict('TSOVORE', TSOvore_CDict, source=__NAME__)

        # =====================================================================
        # Switches to turn of major features
        # =====================================================================
        cgroup = 'RUN'
        # Run TSOVORE
        self.cdict.set('TSOVORE', group=cgroup, source=__NAME__, value=True)
        # =====================================================================
        # General settings
        # =====================================================================
        cgroup = 'TSOVORE.GENERAL'

        # Description of the TSOVORE run e.g. object name, date of observation,
        # is it a transit or an eclipse etc.
        self.cdict.set('DESCRIPTION', group=cgroup, source=__NAME__,
                       value=self.description)

        # =====================================================================
        # Input settings
        # =====================================================================
        cgroup = 'TSOVORE.INPUTS'

        # Instrument mode i.e. JWST.NIRISS.SOSS or JWST.NIRSPEC.BOTS.PRISM
        self.cdict.set('INSTRUMENTMODE', group=cgroup, source=__NAME__,
                       value=self.instrument)

        # Files to be processed (see the yaml comments for the local / mast /
        #   pogos forms). Listed files are downloaded from MAST if missing.
        files = ['jw01366001001_04101_00001-seg001_nis_uncal.fits',
                 'jw01366001001_04101_00001-seg002_nis_uncal.fits',
                 'jw01366001001_04101_00001-seg003_nis_uncal.fits',
                 'jw01366001001_04101_00001-seg004_nis_uncal.fits']
        files = self.mast_files(files, pid=1366, obsnumber=1,
                                product='uncal')
        self.cdict.set('FILES', group=cgroup, source=__NAME__, value=files)

        # Whether to remove intermediate files
        self.cdict.set('REMOVE_INTERMEDIATES', group=cgroup, source=__NAME__,
                       value=True)

    def sossisse(self):
        # Add the sub-constants-dictionary for SOSSISSE
        SOSSISSE_CDict = sconst.CDict.copy(source=__NAME__)
        self.cdict.add_sub_cdict('SOSSISSE', SOSSISSE_CDict, source=__NAME__)

        # =====================================================================
        # Switches to turn of major features
        # =====================================================================
        cgroup = 'RUN'
        # Run SOSSISSE
        self.cdict.set('SOSSISSE', group=cgroup, source=__NAME__, value=True)
        # =====================================================================
        # Switches to turn large parts of the code on/off
        # =====================================================================
        cgroup = 'SOSSISSE.RUN'

        # Switch for turning on/off the linear reconstruction step
        self.cdict.set('LINEAR_RECON', group=cgroup, source=__NAME__,
                       value=True)

        # Switch for turning on/off the spectral extraction
        self.cdict.set('SPECTRAL_EXTRACTION', group=cgroup, source=__NAME__,
                       value=True)

        # =====================================================================
        # Definition of inputs related to the data
        # =====================================================================
        cgroup = 'SOSSISSE.INPUTS'

        # Description of the SOSSISSE run e.g. object name, date of observation,
        # is it a transit or an eclipse etc.
        self.cdict.set('DESCRIPTION', group=cgroup, source=__NAME__,
                       value=self.description)

        # Instrument mode
        self.cdict.set('INSTRUMENTMODE', group=cgroup, source=__NAME__,
                       value=self.instrument)

        # Name of the object (must match the object directory name)
        self.cdict.set('OBJECTNAME', group=cgroup, source=__NAME__,
                       value='WASP39b')

        # =====================================================================
        # Definition of general inputs
        # =====================================================================
        cgroup = 'SOSSISSE.GENERAL'

        # Files to be processed (see the yaml comments for the local / mast /
        #   pogos forms). Cleaned files from the POGOS data server.
        files = ['jw01366001001_04101_00001-seg001_nis_1_clean.fits',
                 'jw01366001001_04101_00001-seg002_nis_1_clean.fits',
                 'jw01366001001_04101_00001-seg003_nis_1_clean.fits',
                 'jw01366001001_04101_00001-seg004_nis_1_clean.fits']
        files = self.pogos_files(files)
        self.cdict.set('FILES', group=cgroup, source=__NAME__, value=files)

        # background file --> leave as None if the is no background available
        #    for the mode - if empty DO_BACKGROUND is set to False regardless
        #    of the value
        self.cdict.set('BKGFILE', group=cgroup, source=__NAME__,
                       value=None)

        # do background correction - must have BKGFILE defined to do this
        self.cdict.set('DO_BACKGROUND', value=False, group=cgroup,
                       source=__NAME__)

        # flat field file --> leave as None if there is no flat field
        #     available for the mode
        self.cdict.set('FLATFILE', group=cgroup, source=__NAME__,
                       value=None)

        # trace position file (POGOS data server)
        self.cdict.set('POS_FILE', group=cgroup, source=__NAME__,
                       value=self.pogos_files(
                           'SOSS_ref_trace_table_SUBSTRIP256.fits'))

        # Wavelength calibration file (x1dints product -> ext1d reader)
        #     Note SOSS wavelengths currently come from POS_FILE
        wavefile = ['jw01366001001_04101_00001-seg001_nis_x1dints.fits']
        wavefile = self.mast_files(wavefile, pid=1366, obsnumber=1,
                                   product='x1dints')
        self.cdict.set('WAVE_FILE', group=cgroup, source=__NAME__,
                       value=wavefile)

        # Define which orders to use e.g.
        # - 1
        # - 2
        self.cdict.set('TRACES', group=cgroup, source=__NAME__,
                       value=[1, 2])

        # =====================================================================
        # Definition of inputs related to the position within data cube
        #     timeseries
        # =====================================================================
        cgroup = 'SOSSISSE.WLC.INPUTS'

        # Integrations used to construct a model PSF.
        #     This should be a list of [start, end] lists
        #     These should be out-of-transit (if any) and without flares.
        #     If you observed constantly a variable object (brown dwarf,
        #     phase curve), you should enter the first to last as frame IDs,
        #     except significant flares.
        #     Note that on a first pass of data reduction, you may not know the
        #     optimal parameters. You can enter a guess and fine-tune in a
        #     second step.
        #     As a starting point, BASELINE_INTS can be [0, NINTS-1] where
        #     NINTS can be found in your fits header.
        #     Note the 1st frame is zero (pythonic numbering)
        #     Note that leaving this blank sets the baseline from 0 to NINTS-1
        #     E.g.
        #         BASELINE_INTS:
        #               - [0, 89]
        #               - [111, 153]
        self.cdict.set('BASELINE_INTS', group=cgroup, source=__NAME__,
                       value=None)

        # =====================================================================
        # Definition of inputs related to handling of the data within each
        #     frame
        # =====================================================================
        cgroup = 'SOSSISSE.WLC.GENERAL'

        # Trace extraction width. Set to 0 to use the full image
        self.cdict.set('LINRECON_TRACE_WIDTH', group=cgroup, source=__NAME__,
                       value=40)

        # define the width for masking the white light curve trace
        #         Default
        self.cdict.set('TRACE_WIDTH_MASKING', group=cgroup, source=__NAME__,
                       value=40)
        # Set the range of dys to scan over number of -nbypix/trace_y_scale to
        #     +nbyix/trace_y_scale
        self.cdict.set('TRACE_Y_SCALE', group=cgroup, source=__NAME__,
                       value=10)
        # Set the range of dys to scan over number of -nbxpix/trace_x_scale to
        #     +nbxpix/trace_x_scale
        self.cdict.set('TRACE_X_SCALE', group=cgroup, source=__NAME__,
                       value=10)


class SossHatP11bDemo(demos.PogoDemo):
    classname = 'SossHatP11bDemo'
    object = 'HAT-P-11b'
    keywords = ['transit']
    instrument = 'JWST.NIRISS.SOSS'
    description = 'HAT-P-11b transit observed on 2025-08-08 (SUBSTRIP96)'
    date = '2026-11-25'
    author = 'Loic Albert'

    def __init__(self):
        self.title = 'JWST.NIRISS.SOSS HAT-P-11b transit [{tflavours}]'
        # in form DEMO_{OBJNAME}.{date}.{telescope}.{inst}.{mode}.{flavours}
        self.id = 'DEMO_HATP11b.20250808.JWST.NIRISS.SOSS.{tflavours}'
        # define the flavours selected by the user
        self.flavours = []
        # define the string flavours (shortened versions of flavours for
        #  title and id)
        self.tflavours = []
        # POGOS data server directory (for files with source: pogos)
        self.url = demos.pogos_data_urls('soss')
        self.download = dict()
        self.redsteps = dict()

        # define the reduction steps (and methods to be run) if these steps
        # are being run
        self.redsteps['Pre-extraction:TSOVORE'] = [self.tsovore]
        self.redsteps['Extraction:SOSSISSE'] = [self.sossisse]
        # start cdict as a copy of the main POGOS constants dictionary
        self.cdict = pconst.CDict.copy(source=__NAME__)
        # the startup method fills the cdict with the global settings
        # and sets default values
        self.startup()

    def startup(self):
        # =====================================================================
        # global settings (generally don't touch these)
        # =====================================================================
        cgroup = 'GLOBAL'

        self.cdict.set('PROJECT_NAME', group=cgroup, source=__NAME__,
                       value='DEMO_HATP11b.20250808.JWST.NIRISS.SOSS')

        # Instrument mode i.e. JWST.NIRISS.SOSS or JWST.NIRSPEC.BOTS.PRISM
        self.cdict.set('INSTRUMENTMODE', group=cgroup, source=__NAME__,
                       value=self.instrument)
        # =====================================================================
        # Turn all modes off by default
        # =====================================================================
        for step in definitions.RED_STEPS:
            self.cdict.set(step.name, group='RUN', source=__NAME__,
                           value=False)

    def tsovore(self):
        # Add the sub-constants-dictionary for TSOVORE
        TSOvore_CDict = tconst.TSOVORE_CDict.copy(source=__NAME__)
        self.cdict.add_sub_cdict('TSOVORE', TSOvore_CDict, source=__NAME__)

        # =====================================================================
        # Switches to turn of major features
        # =====================================================================
        cgroup = 'RUN'
        # Run TSOVORE
        self.cdict.set('TSOVORE', group=cgroup, source=__NAME__, value=True)
        # =====================================================================
        # General settings
        # =====================================================================
        cgroup = 'TSOVORE.GENERAL'

        # Description of the TSOVORE run e.g. object name, date of observation,
        # is it a transit or an eclipse etc.
        self.cdict.set('DESCRIPTION', group=cgroup, source=__NAME__,
                       value=self.description)

        # =====================================================================
        # Input settings
        # =====================================================================
        cgroup = 'TSOVORE.INPUTS'

        # Instrument mode i.e. JWST.NIRISS.SOSS or JWST.NIRSPEC.BOTS.PRISM
        self.cdict.set('INSTRUMENTMODE', group=cgroup, source=__NAME__,
                       value=self.instrument)

        # Files to be processed (see the yaml comments for the local / mast /
        #   pogos forms). Listed files are downloaded from MAST if missing.
        files = ['jw05924001001_04102_00001-seg001_nis_uncal.fits',
                 'jw05924001001_04102_00001-seg002_nis_uncal.fits',
                 'jw05924001001_04102_00001-seg003_nis_uncal.fits',
                 'jw05924001001_04102_00001-seg004_nis_uncal.fits',
                 'jw05924001001_04102_00001-seg005_nis_uncal.fits']
        files = self.mast_files(files, pid=5924, obsnumber=1,
                                product='uncal')
        self.cdict.set('FILES', group=cgroup, source=__NAME__, value=files)

        # Whether to remove intermediate files
        self.cdict.set('REMOVE_INTERMEDIATES', group=cgroup, source=__NAME__,
                       value=True)

    def sossisse(self):
        # Add the sub-constants-dictionary for SOSSISSE
        SOSSISSE_CDict = sconst.CDict.copy(source=__NAME__)
        self.cdict.add_sub_cdict('SOSSISSE', SOSSISSE_CDict, source=__NAME__)

        # =====================================================================
        # Switches to turn of major features
        # =====================================================================
        cgroup = 'RUN'
        # Run SOSSISSE
        self.cdict.set('SOSSISSE', group=cgroup, source=__NAME__, value=True)
        # =====================================================================
        # Switches to turn large parts of the code on/off
        # =====================================================================
        cgroup = 'SOSSISSE.RUN'

        # Switch for turning on/off the linear reconstruction step
        self.cdict.set('LINEAR_RECON', group=cgroup, source=__NAME__,
                       value=True)

        # Switch for turning on/off the spectral extraction
        self.cdict.set('SPECTRAL_EXTRACTION', group=cgroup, source=__NAME__,
                       value=True)

        # =====================================================================
        # Definition of inputs related to the data
        # =====================================================================
        cgroup = 'SOSSISSE.INPUTS'

        # Description of the SOSSISSE run e.g. object name, date of observation,
        # is it a transit or an eclipse etc.
        self.cdict.set('DESCRIPTION', group=cgroup, source=__NAME__,
                       value=self.description)

        # Instrument mode
        self.cdict.set('INSTRUMENTMODE', group=cgroup, source=__NAME__,
                       value=self.instrument)

        # Name of the object (must match the object directory name)
        self.cdict.set('OBJECTNAME', group=cgroup, source=__NAME__,
                       value='HATP11b')

        # =====================================================================
        # Definition of general inputs
        # =====================================================================
        cgroup = 'SOSSISSE.GENERAL'

        # Files to be processed (see the yaml comments for the local / mast /
        #   pogos forms). Listed files are downloaded from MAST if missing.
        files = ['jw05924001001_04102_00001-seg001_nis_rateints.fits',
                 'jw05924001001_04102_00001-seg002_nis_rateints.fits',
                 'jw05924001001_04102_00001-seg003_nis_rateints.fits',
                 'jw05924001001_04102_00001-seg004_nis_rateints.fits',
                 'jw05924001001_04102_00001-seg005_nis_rateints.fits']
        files = self.mast_files(files, pid=5924, obsnumber=1,
                                product='rateints')
        self.cdict.set('FILES', group=cgroup, source=__NAME__, value=files)

        # background file --> leave as None if the is no background available
        #    for the mode - if empty DO_BACKGROUND is set to False regardless
        #    of the value
        self.cdict.set('BKGFILE', group=cgroup, source=__NAME__,
                       value=None)

        # do background correction - must have BKGFILE defined to do this
        self.cdict.set('DO_BACKGROUND', value=False, group=cgroup,
                       source=__NAME__)

        # flat field file --> leave as None if there is no flat field
        #     available for the mode
        self.cdict.set('FLATFILE', group=cgroup, source=__NAME__,
                       value=None)

        # trace position file (POGOS data server)
        self.cdict.set('POS_FILE', group=cgroup, source=__NAME__,
                       value=self.pogos_files(
                           'SOSS_ref_trace_table_SUBSTRIP96.fits'))

        # Wavelength calibration file (x1dints product -> ext1d reader)
        #     Note SOSS wavelengths currently come from POS_FILE
        wavefile = ['jw05924001001_04102_00001-seg001_nis_x1dints.fits']
        wavefile = self.mast_files(wavefile, pid=5924, obsnumber=1,
                                   product='x1dints')
        self.cdict.set('WAVE_FILE', group=cgroup, source=__NAME__,
                       value=wavefile)

        # Define which orders to use e.g.
        # - 1
        # - 2
        self.cdict.set('TRACES', group=cgroup, source=__NAME__,
                       value=[1])

        # =====================================================================
        # Definition of inputs related to the position within data cube
        #     timeseries
        # =====================================================================
        cgroup = 'SOSSISSE.WLC.INPUTS'

        # Integrations used to construct a model PSF.
        #     This should be a list of [start, end] lists
        #     These should be out-of-transit (if any) and without flares.
        #     If you observed constantly a variable object (brown dwarf,
        #     phase curve), you should enter the first to last as frame IDs,
        #     except significant flares.
        #     Note that on a first pass of data reduction, you may not know the
        #     optimal parameters. You can enter a guess and fine-tune in a
        #     second step.
        #     As a starting point, BASELINE_INTS can be [0, NINTS-1] where
        #     NINTS can be found in your fits header.
        #     Note the 1st frame is zero (pythonic numbering)
        #     Note that leaving this blank sets the baseline from 0 to NINTS-1
        #     E.g.
        #         BASELINE_INTS:
        #               - [0, 89]
        #               - [111, 153]
        self.cdict.set('BASELINE_INTS', group=cgroup, source=__NAME__,
                       value=None)

        # =====================================================================
        # Definition of inputs related to handling of the data within each
        #     frame
        # =====================================================================
        cgroup = 'SOSSISSE.WLC.GENERAL'

        # Trace extraction width. Set to 0 to use the full image
        self.cdict.set('LINRECON_TRACE_WIDTH', group=cgroup, source=__NAME__,
                       value=40)

        # define the width for masking the white light curve trace
        #         Default
        self.cdict.set('TRACE_WIDTH_MASKING', group=cgroup, source=__NAME__,
                       value=40)
        # Set the range of dys to scan over number of -nbypix/trace_y_scale to
        #     +nbyix/trace_y_scale
        self.cdict.set('TRACE_Y_SCALE', group=cgroup, source=__NAME__,
                       value=10)
        # Set the range of dys to scan over number of -nbxpix/trace_x_scale to
        #     +nbxpix/trace_x_scale
        self.cdict.set('TRACE_X_SCALE', group=cgroup, source=__NAME__,
                       value=10)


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

