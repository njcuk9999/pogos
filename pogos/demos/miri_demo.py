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
from pogos.constants import constants as pconst
from pogos.constants import miriam as mconst
from pogos.constants import tsovore as tconst
from pogos.eureka_wrap.constants import eureka_constants as econst
from pogos.constants import sorbet as sbconst

# =============================================================================
# Define variables
# =============================================================================
__NAME__ = 'miri_demos.py'

# =============================================================================
# Define demo classes
# =============================================================================
class MiriImagingDemo_LHS1140_20240707(demos.PogoDemo):
    classname = 'MiriImagingDemo_LHS1140_20240707'
    object = 'LHS-1140'
    keywords = ['eclipse']
    instrument = 'JWST.MIRI.IMAGING'
    description = 'LHS-1140 eclipse observed on 2024-07-07'
    eventlabel = 'LHS-1140_eclipse_20240707'
    date = '2025-10-16'
    author = 'Etienne Artigau'

    def __init__(self):
        self.title = 'JWST.MIRI.IMAGING LHS-1140 eclipse 2024-07-07 [{tflavours}]'
        # in form DEMO_{OBJNAME}.{date}.{telescope}.{inst}.{mode}.{flavours}
        self.id = 'DEMO_LHS1140.20240707.JWST.MIRI.IM.{tflavours}'
        # define the flavours selected by the user
        self.flavours = []
        # define the string flavours (shortened versions of flavours for
        #  title and id)
        self.tflavours = []
        # POGOS data server directory (for files with source: pogos)
        self.url = demos.pogos_data_urls('miri')
        self.download = dict()
        self.redsteps = dict()

        # define the reduction steps (and methods to be run) if these steps
        # are being run
        self.redsteps['Pre-extraction:TSOVORE'] = [self.tsovore]
        self.redsteps['Pre-extraction:PRE_EUREKA'] = [self.pre_eureka]
        self.redsteps['Extraction:MIRIAM'] = [self.miriam]
        self.redsteps['Post-extraction:SORBET.WLCA'] = [self.sorbet,
                                                        self.sorbet_wlca]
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
                   value='DEMO_LHS1140.20240707.JWST.MIRI.IM')

        # Instrument mode i.e. JWST.NIRISS.SOSS or JWST.NIRISS.PRISM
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

        # Instrument mode i.e. JWST.NIRISS.SOSS or JWST.NIRISS.PRISM
        self.cdict.set('INSTRUMENTMODE', group=cgroup, source=__NAME__,
                       value='JWST.MIRI.IMAGING')

        # Files to be processed (see the yaml comments for the local / mast /
        #   pogos forms). Listed files are downloaded from MAST if missing.
        files = ['jw03730009001_03101_00001-seg001_mirimage_uncal.fits',
                 'jw03730009001_03101_00001-seg002_mirimage_uncal.fits',
                 'jw03730009001_03101_00001-seg003_mirimage_uncal.fits',
                 'jw03730009001_03101_00001-seg004_mirimage_uncal.fits',
                 'jw03730009001_03101_00001-seg005_mirimage_uncal.fits']
        files = self.mast_files(files, pid=3730, obsnumber=9, product='uncal')
        self.cdict.set('FILES', group=cgroup, source=__NAME__, value=files)

        # Whether to remove intermediate files
        self.cdict.set('REMOVE_INTERMEDIATES', group=cgroup, source=__NAME__,
                  value=True)

    def pre_eureka(self):
        # Add the sub-constants-dictionary for EUREKA
        Eureka_CDict = econst.Eureka_CDict.copy(source=__NAME__)
        self.cdict.add_sub_cdict('EUREKA', Eureka_CDict, source=__NAME__)

        # =====================================================================
        # Switches to turn of major features
        # =====================================================================
        cgroup = 'RUN'
        # Run EUREKA
        self.cdict.set('PRE_EUREKA', group=cgroup, source=__NAME__, value=True)
        # =====================================================================
        # General settings
        # =====================================================================
        cgroup = 'EUREKA.GENERAL'

        # Description of the EUREKA run e.g. object name, date of observation,
        # is it a transit or an eclipse etc.
        self.cdict.set('DESCRIPTION', group=cgroup, source=__NAME__,
                  value=self.description)

        # define what the event label, should be very similar to description
        #     but no white spaces
        self.cdict.set('EVENTLABEL', group=cgroup, source=__NAME__,
                       value=self.eventlabel)

        # =====================================================================
        # Stage 1: Files
        # =====================================================================
        cgroup = 'EUREKA.STAGE1'
        # Files to be processed (see the yaml comments for the local / mast /
        #   pogos forms). Listed files are downloaded from MAST if missing.
        files = ['jw03730009001_03101_00001-seg001_mirimage_uncal.fits',
                 'jw03730009001_03101_00001-seg002_mirimage_uncal.fits',
                 'jw03730009001_03101_00001-seg003_mirimage_uncal.fits',
                 'jw03730009001_03101_00001-seg004_mirimage_uncal.fits',
                 'jw03730009001_03101_00001-seg005_mirimage_uncal.fits']
        files = self.mast_files(files, pid=3730, obsnumber=9, product='uncal')
        self.cdict.set('FILES', group=cgroup, source=__NAME__, value=files)


    def miriam(self):
        # Add the sub-constants-dictionary for MIRIAM
        MIRIAM_CDict = mconst.MIRIAM_CDict.copy(source=__NAME__)
        self.cdict.add_sub_cdict('MIRIAM', MIRIAM_CDict, source=__NAME__)

        # =====================================================================
        # Switches to turn of major features
        # =====================================================================
        cgroup = 'RUN'
        # Run TSOVORE
        self.cdict.set('MIRIAM', group=cgroup, source=__NAME__, value=True)
        # =====================================================================
        # General settings
        # =====================================================================
        cgroup = 'MIRIAM.GENERAL'

        # Description of the MIRIAM run e.g. object name, date of observation,
        # is it a transit or an eclipse etc.
        self.cdict.set('DESCRIPTION', group=cgroup, source=__NAME__,
                  value=self.description)

        # =====================================================================
        # Input settings
        # =====================================================================
        cgroup = 'MIRIAM.INPUTS'

        # Files to be processed (see the yaml comments for the local / mast /
        #   pogos forms). Listed files are downloaded from MAST if missing.
        files = ['jw03730009001_03101_00001-seg001_mirimage_rateints.fits',
                 'jw03730009001_03101_00001-seg002_mirimage_rateints.fits',
                 'jw03730009001_03101_00001-seg003_mirimage_rateints.fits',
                 'jw03730009001_03101_00001-seg004_mirimage_rateints.fits',
                 'jw03730009001_03101_00001-seg005_mirimage_rateints.fits']
        files = self.mast_files(files, pid=3730, obsnumber=9,
                                product='rateints')
        self.cdict.set('FILES', group=cgroup, source=__NAME__, value=files)

    def sorbet(self):
        # Add the sub-constants-dictionary for SORBET
        # Add the sub-constants-dictionary for MIRIAM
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

    def sorbet_wlca(self):
        # =====================================================================
        # Switches to turn large parts of the code on/off
        # =====================================================================
        # Switch for turning on/off the white light curve transit fit
        self.cdict.set('SORBET.WLCA', group='RUN', source=__NAME__, value=True)

        # set the group for the rest of the constants
        cgroup = 'SORBET.WLCA'
        # =====================================================================
        # Definition of inputs related to the data
        # =====================================================================
        # Path to input file relative to GLOBAL data path defined by the user
        # (from the POGOS server unless an extraction step produces it)
        self.cdict.set('INPUT_FILE', group=cgroup, source=__NAME__,
                       value=self.pogos_files('white_light_curve.fits'))

        # =====================================================================
        # Definition of general inputs SORBET_WLCA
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
        jpd_values['t0_p1'] = 'uniform'
        jpd_values['p_p1'] = 'uniform'
        jpd_values['b_p1'] = 'truncatednormal'
        jpd_values['a_p1'] = 'uniform'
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
        jpv_values = dict()
        jpv_values['P_p1'] = 3.777940
        jpv_values['t0_p1'] = [2460498.5, 2460498.8]
        jpv_values['p_p1'] = [0., 1.]
        jpv_values['b_p1'] = [0.090, 0.65, 0.0, 1.0]
        jpv_values['a_p1'] = [10, 30] # 26.57
        jpv_values['ecc_p1'] = 0.0
        jpv_values['omega_p1'] = 90.0
        jpv_values['q1_{INST_MODE}'] = [0.0, 1.0]
        jpv_values['q2_{INST_MODE}'] = [0.0, 1.0]
        jpv_values['mdilution_{INST_MODE}'] = 1.0
        jpv_values['mflux_{INST_MODE}'] = 0.0
        jpv_values['sigma_w_{INST_MODE}'] = [1, 1000]
        self.cdict.set('JULIET_PRIOR_VALS', group=cgroup, source=__NAME__,
                       value=jpv_values)


class MiriImagingDemo_LHS1140_20261111(demos.PogoDemo):
    classname = 'MiriImagingDemo_LHS1140_20261111'
    object = 'LHS-1140'
    keywords = ['eclipse']
    instrument = 'JWST.MIRI.IMAGING'
    description = 'LHS-1140 eclipse observed on 2026-11-11'
    eventlabel = 'LHS-1140_eclipse_20261111'
    date = '2026-11-11'
    author = 'Salma Sahli'

    def __init__(self):
        self.title = 'JWST.MIRI.IMAGING LHS-1140 eclipse 2026-11-11 [{tflavours}]'
        # in form DEMO_{OBJNAME}.{date}.{telescope}.{inst}.{mode}.{flavours}
        self.id = 'DEMO_LHS1140.20261111.JWST.MIRI.IM.{tflavours}'
        # define the flavours selected by the user
        self.flavours = []
        # define the string flavours (shortened versions of flavours for
        #  title and id)
        self.tflavours = []
        # POGOS data server directory (for files with source: pogos)
        self.url = demos.pogos_data_urls('miri')
        self.download = dict()
        self.redsteps = dict()

        # define the reduction steps (and methods to be run) if these steps
        # are being run
        self.redsteps['Pre-extraction:TSOVORE'] = [self.tsovore]
        self.redsteps['Pre-extraction:PRE_EUREKA'] = [self.pre_eureka]
        self.redsteps['Extraction:MIRIAM'] = [self.miriam]
        self.redsteps['Post-extraction:SORBET.WLCA'] = [self.sorbet,
                                                        self.sorbet_wlca]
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
                   value='DEMO_LHS1140.20261111.JWST.MIRI.IM')

        # Instrument mode i.e. JWST.NIRISS.SOSS or JWST.NIRISS.PRISM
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

        # Instrument mode i.e. JWST.NIRISS.SOSS or JWST.NIRISS.PRISM
        self.cdict.set('INSTRUMENTMODE', group=cgroup, source=__NAME__,
                       value='JWST.MIRI.IMAGING')

        # Files to be processed (see the yaml comments for the local / mast /
        #   pogos forms). Listed files are downloaded from MAST if missing.
        files = ['jw12498003001_03101_00001-seg001_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg002_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg003_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg004_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg005_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg006_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg007_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg008_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg009_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg010_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg011_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg012_mirimage_uncal.fits']

        files = self.mast_files(files, pid=12498, obsnumber=3, product='uncal')
        self.cdict.set('FILES', group=cgroup, source=__NAME__, value=files)

        # Whether to remove intermediate files
        self.cdict.set('REMOVE_INTERMEDIATES', group=cgroup, source=__NAME__,
                  value=True)

    def pre_eureka(self):
        # Add the sub-constants-dictionary for EUREKA
        Eureka_CDict = econst.Eureka_CDict.copy(source=__NAME__)
        self.cdict.add_sub_cdict('EUREKA', Eureka_CDict, source=__NAME__)

        # =====================================================================
        # Switches to turn of major features
        # =====================================================================
        cgroup = 'RUN'
        # Run EUREKA
        self.cdict.set('PRE_EUREKA', group=cgroup, source=__NAME__, value=True)
        # =====================================================================
        # General settings
        # =====================================================================
        cgroup = 'EUREKA.GENERAL'

        # Description of the EUREKA run e.g. object name, date of observation,
        # is it a transit or an eclipse etc.
        self.cdict.set('DESCRIPTION', group=cgroup, source=__NAME__,
                       value=self.description)

        # define what the event label, should be very similar to description
        #     but no white spaces
        self.cdict.set('EVENTLABEL', group=cgroup, source=__NAME__,
                       value=self.eventlabel)

        # =====================================================================
        # Stage 1: Files
        # =====================================================================
        cgroup = 'EUREKA.STAGE1'
        # Files to be processed (see the yaml comments for the local / mast /
        #   pogos forms). Listed files are downloaded from MAST if missing.
        files = ['jw12498003001_03101_00001-seg001_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg002_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg003_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg004_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg005_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg006_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg007_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg008_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg009_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg010_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg011_mirimage_uncal.fits',
                 'jw12498003001_03101_00001-seg012_mirimage_uncal.fits']
        files = self.mast_files(files, pid=12498, obsnumber=3, product='uncal')
        self.cdict.set('FILES', group=cgroup, source=__NAME__, value=files)

    def miriam(self):
        # Add the sub-constants-dictionary for MIRIAM
        MIRIAM_CDict = mconst.MIRIAM_CDict.copy(source=__NAME__)
        self.cdict.add_sub_cdict('MIRIAM', MIRIAM_CDict, source=__NAME__)

        # =====================================================================
        # Switches to turn of major features
        # =====================================================================
        cgroup = 'RUN'
        # Run TSOVORE
        self.cdict.set('MIRIAM', group=cgroup, source=__NAME__, value=True)
        # =====================================================================
        # General settings
        # =====================================================================
        cgroup = 'MIRIAM.GENERAL'

        # Description of the MIRIAM run e.g. object name, date of observation,
        # is it a transit or an eclipse etc.
        self.cdict.set('DESCRIPTION', group=cgroup, source=__NAME__,
                  value=self.description)

        # =====================================================================
        # Input settings
        # =====================================================================
        cgroup = 'MIRIAM.INPUTS'

        # Files to be processed (see the yaml comments for the local / mast /
        #   pogos forms). Listed files are downloaded from MAST if missing.
        files = ['jw12498003001_03101_00001-seg001_mirimage_rateints.fits',
                 'jw12498003001_03101_00001-seg002_mirimage_rateints.fits',
                 'jw12498003001_03101_00001-seg003_mirimage_rateints.fits',
                 'jw12498003001_03101_00001-seg004_mirimage_rateints.fits',
                 'jw12498003001_03101_00001-seg005_mirimage_rateints.fits',
                 'jw12498003001_03101_00001-seg006_mirimage_rateints.fits',
                 'jw12498003001_03101_00001-seg007_mirimage_rateints.fits',
                 'jw12498003001_03101_00001-seg008_mirimage_rateints.fits',
                 'jw12498003001_03101_00001-seg009_mirimage_rateints.fits',
                 'jw12498003001_03101_00001-seg010_mirimage_rateints.fits',
                 'jw12498003001_03101_00001-seg011_mirimage_rateints.fits',
                 'jw12498003001_03101_00001-seg012_mirimage_rateints.fits']
        files = self.mast_files(files, pid=12498, obsnumber=3,
                                product='rateints')
        self.cdict.set('FILES', group=cgroup, source=__NAME__, value=files)

    def sorbet(self):
        # Add the sub-constants-dictionary for SORBET
        # Add the sub-constants-dictionary for MIRIAM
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

    def sorbet_wlca(self):
        # =====================================================================
        # Switches to turn large parts of the code on/off
        # =====================================================================
        # Switch for turning on/off the white light curve transit fit
        self.cdict.set('SORBET.WLCA', group='RUN', source=__NAME__, value=True)

        # set the group for the rest of the constants
        cgroup = 'SORBET.WLCA'
        # =====================================================================
        # Definition of inputs related to the data
        # =====================================================================
        # Path to input file relative to GLOBAL data path defined by the user
        # (from the POGOS server unless an extraction step produces it)
        self.cdict.set('INPUT_FILE', group=cgroup, source=__NAME__,
                       value=self.pogos_files('white_light_curve.fits'))

        # =====================================================================
        # Definition of general inputs SORBET_WLCA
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
        jpd_values['t0_p1'] = 'uniform'
        jpd_values['p_p1'] = 'uniform'
        jpd_values['b_p1'] = 'truncatednormal'
        jpd_values['a_p1'] = 'uniform'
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
        jpv_values = dict()
        jpv_values['P_p1'] = 3.777940
        jpv_values['t0_p1'] = [2460498.5, 2460498.8]
        jpv_values['p_p1'] = [0., 1.]
        jpv_values['b_p1'] = [0.090, 0.65, 0.0, 1.0]
        jpv_values['a_p1'] = [10, 30] # 26.57
        jpv_values['ecc_p1'] = 0.0
        jpv_values['omega_p1'] = 90.0
        jpv_values['q1_{INST_MODE}'] = [0.0, 1.0]
        jpv_values['q2_{INST_MODE}'] = [0.0, 1.0]
        jpv_values['mdilution_{INST_MODE}'] = 1.0
        jpv_values['mflux_{INST_MODE}'] = 0.0
        jpv_values['sigma_w_{INST_MODE}'] = [1, 1000]
        self.cdict.set('JULIET_PRIOR_VALS', group=cgroup, source=__NAME__,
                       value=jpv_values)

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
