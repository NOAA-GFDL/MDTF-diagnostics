MJO Suite Diagnostic Module From NCAR
=====================================
Last update: 12/16/2026

This module computes many of the Madden-Julian Oscillation (MJO) diagnostics recommended by the
US-CLIVAR MJO Working Group (Waliser et al. 2009), following the NCL MJO CLIVAR suite developed by
Dennis Shea at NCAR for observational data. From daily precipitation, outgoing longwave radiation
(OLR), and zonal and meridional wind at 850 and 200 hPa, the module

- computes daily anomalies and band-pass filters them to keep 20-100 day periods,
- plots the 200 hPa zonal wind MJO index (running variance of the band-pass filtered wind),
- performs single-variable EOF analyses for northern winter and summer,
- calculates lag-longitude and lag-latitude correlations with Indian Ocean precipitation,
- calculates wavenumber-frequency power spectra, and
- computes the combined OLR/U850/U200 EOF (Wheeler and Hendon 2004) and composites the MJO
  life cycle in 8 phases.

Since November 2026 the module is written entirely in Python. It was ported from NCL and
reproduces the NCL results (see `Python port`_ below). Since December 2026 it is driven by a
Jupyter notebook, ``MJO_suite.ipynb``, that can be run by the MDTF framework or stand-alone
(see `Running the notebook`_).

Version & Contact info
----------------------

- Version 2.1 (12/2026): notebook driver, stand-alone runs
- Version 2.0 (11/2026): Python port of the NCL version
- Version 1.0 (03/2019): NCL version, from the AMWG variability diagnostics package
- PI: Rich Neale, NCAR
- Current Developer: Dani Coleman (bundy@ucar.edu), NCAR
- Contributors: Dennis Shea, Andrew Gettleman, Jack Chen (NCAR); `Cora Schneck <https://cyschneck.com>`__ (NCAR GeoCAT,
  Python versions of the NCL MJO functions)

Open source copyright agreement
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

This package is distributed under the LGPLv3 license (see LICENSE.txt).

Functionality
-------------

All scripts are in ``diagnostics/MJO_suite``. The driver, the notebook ``MJO_suite.ipynb``, runs
the steps below in order and shows the figures of each step. The script ``MJO_suite.py`` runs the
same steps without the notebook (set ``"driver": "MJO_suite.py"`` in ``settings.jsonc`` to use
it). If step 1 or 2 fails the driver stops; if any later step fails it prints the error,
continues with the remaining steps (the notebook lists the failed steps at the end; the
script exits with a non-zero status).

1. ``daily_netcdf.py``: read the six daily fields for the analysis period, keep 40S-40N, fill
   missing days by linear interpolation in time at each grid point, and regrid every field to the
   precipitation grid if the grids differ. Writes ``model/netCDF/<CASENAME>.<var>.day.nc``.
2. ``daily_anom.py``: subtract the daily climatology (mean of each calendar day over all years;
   Feb 29 is grouped with Feb 28) and convert precipitation to mm/day. Writes
   ``model/netCDF/<CASENAME>.<var>.day.anom.nc``.
3. ``mjo_EOF.py``: EOFs of the 20-100 day filtered anomalies of each variable over 30S-30N,
   weighted by latitude, for Nov-Apr (winter) and May-Oct (summer).
4. ``mjo_lag_lat_lon.py``: lag correlations of filtered precipitation and U850 with the
   central Indian Ocean (10S-5N, 75-100E) precipitation index.
5. ``mjo_spectra.py``: wavenumber-frequency spectra of 10S-10N averaged anomalies, pooled over
   180-day segments starting Nov 1 (winter) and May 1 (summer).
6. ``mjo_EOF_cal.py``: combined EOF of filtered OLR, U850 and U200 (20S-20N averages, each
   normalized by its zonal mean variance). Writes PC1, PC2 and MJO_INDEX = PC1^2 + PC2^2 to
   ``model/netCDF/MJO_PC_INDEX.nc``.
7. ``mjo_life_cycle.py``: composites of filtered OLR and 850 hPa wind for the 8 MJO phases.
8. ``mjo_u200_index.py``: 10S-10N daily U200, its 20-100 day band-pass and the 101-day running
   variance.

Shared numerical routines are in ``mjo_utils.py`` (Lanczos filter weights, weighted running
average, detrend, taper, EOFs, lagged correlations, wavenumber-frequency spectra). Plotting helpers
are in ``mjo_plots.py``. The filled contours use the same color tables, the same contour levels
and the same choice of colors per level as the NCL version, so a Python figure and the NCL-drawn
obs figure (or an older NCL figure) can be compared by eye: the same color means the same value.
``mjo_plots.py`` lists some color changes that would show the data better; they are not made yet so
that the comparison with NCL stays exact.

All filtering uses a 201-weight Lanczos band-pass filter for 20-100 days. Days within 100 days of
either end of the record are missing after filtering, so the record should be at least several
years long; 10 or more years is recommended for stable EOFs and spectra.

Observational comparison figures (NOAA OLR CDR, IMERG precipitation and ERA5 winds, 2001-2024) are
pre-computed images in ``inputdata/obs_data/MJO_suite``; they were made with the NCL version of
the module (see `Observational data`_).

Required programming language and libraries
-------------------------------------------

Python 3 with numpy, scipy, xarray, netCDF4, cftime, matplotlib, cartopy, intake-esm and
nbconvert. These are all in the MDTF ``_MDTF_python3_base`` conda environment. NCL is no longer
needed.

Required model output variables
-------------------------------

Daily averages on a latitude-longitude grid (time, lat, lon) of:

1. Precipitation rate, ``pr`` (kg m-2 s-1)
2. Outgoing longwave radiation at the top of the atmosphere, ``rlut`` (W m-2)
3. Zonal wind at 200 hPa, ``u200`` (m s-1)
4. Zonal wind at 850 hPa, ``u850`` (m s-1)
5. Meridional wind at 200 hPa, ``v200`` (m s-1)
6. Meridional wind at 850 hPa, ``v850`` (m s-1)

Output figures
--------------

All figures are written to ``model/`` in the POD output directory and linked from the POD web page:

- ``<CASENAME>.MJO.png``: U200 time series, band-pass, and running variance
- ``<CASENAME>.MJO.EOF.<var>.<season>-0.png`` / ``-1.png``: EOF maps / principal component time series
- ``<CASENAME>.MJO.lag.lat.lon.<season>.png``: lag correlations (winter, summer, annual)
- ``<CASENAME>.MJO.wave.freq.<var>.<season>.png``: wavenumber-frequency spectra
- ``<CASENAME>.MJO.life.cycle.<season>.png`` (and ``.v2.png``): 8-phase life-cycle composites

Observational data
------------------

The observation panels in ``obs_data`` were made by running this POD on observations treated as a
model case, for 2001-2024 with IMERG precipitation. All observations are daily means on
one 1 x 1 deg grid (cell centres 89.5S-89.5N, 0.5-359.5E), the native grid of the NOAA daily OLR
Climate Data Record.

- **OLR**: NOAA Climate Data Record (CDR) of Daily Outgoing Longwave Radiation, version 2
  (v02r00), 1979-present (Lee 2025; https://doi.org/10.25921/9pt5-by77), produced at the
  University of Maryland ESSIC (http://olr.umd.edu). It is derived from HIRS radiances on the
  NOAA and MetOp polar orbiters, calibrated against broadband (ERBE/CERES) OLR, with
  geostationary data for the diurnal cycle. NOAA documents 30 days with no data, all between
  1980 and 1989 (1980-03-02, 03-03, 06-04; 1981-03-24 to 04-08; 1982-09-22, 23; 1983-08-03;
  1984-01-11, 12, 12-03; 1985-09-22, 23; 1986-03-12; 1989-02-19, 20). In the distributed file 4
  of them (1980-03-02/03, 1989-02-19/20) contain values; these were set to missing, so all 30
  days are missing in the obs file and are filled by the POD in step 1 (linear interpolation in time).
- **Precipitation**:

  - 2001-2024 (the panels in ``obs_data``): NASA GPM IMERG Final Run V07B daily (Huffman et al.
    2023; https://doi.org/10.5067/GPM/IMERGDF/DAY/07), 0.1 deg, averaged (area-weighted) onto the 1
    deg grid.
  - 1998-2019 (alternative figure set): TRMM Multi-satellite Precipitation Analysis 3B42 V7 daily
    (Huffman et al. 2007; https://doi.org/10.5067/TRMM/TMPA/DAY/7), 0.25 deg, 50S-50N, averaged onto
    the 1 deg grid. Each TRMM day runs from 01:30 UTC to 01:30 UTC the next day; the record ends
    2019-12-30.
  - 1979-1999 (alternative figure set, before the satellite records): ERA5 mean total precipitation
    rate.

- **Winds**: ERA5 reanalysis (Hersbach et al. 2020), hourly 0.25 deg pressure-level analyses,
  averaged over the 24 hours of each UTC day and regridded conservatively to 1 deg. ERA5.1
  (Simmons et al. 2020) is used for 2000-2006, as ECMWF recommends.

The file names in ``obs_data`` give the source of each panel (CDR, IMERG or ERA5):
``<source>.<var>.<plot>.png``, e.g. ``CDR.rlut.EOF.winter-0.png``,
``IMERG.pr.MJO.wave.freq.summer.png`` and ``ERA5.MJO.png`` (MJO index); plots that combine fields
name both sources, e.g. ``IMERG_ERA5.MJO.lag.lat.lon.winter.png`` (precipitation with ERA5 u850) and
``CDR_ERA5.MJO.life.cycle.winter.png`` (OLR with ERA5 winds). A ``README.txt`` there lists the
sources. The ``obs_data`` directory is distributed as ``MJO_suite.20261119.tar`` in the MDTF
`Digested observational data (Globus)
<https://app.globus.org/file-manager?origin_id=87726236-cbdd-4a91-a904-7cc1c47f8912>`__ collection.

The daily observation files, the scripts that made them, and the alternative figure sets for
TRMM (1998-2019) and ERA5 precipitation (1979-1999) are available from:

- Globus collection ``620e84f2-1f5b-46b7-addd-06e9ba44cfac``, path ``/MDTF_WK_MJO_obs/``
  (`Globus link <https://app.globus.org/file-manager?origin_id=620e84f2-1f5b-46b7-addd-06e9ba44cfac&origin_path=%2FMDTF_WK_MJO_obs%2F>`__);
  ``instructions.txt`` there describes the files and how to run them through MDTF.
- https://project.cgd.ucar.edu/projects/MDTF/MDTF_WK_MJO_obs/ (figures and scripts, no data).

The previous observation panels (NCEP/NCAR reanalysis, ERA and TRMM, 2018) used several grids
and periods.

Observation references
^^^^^^^^^^^^^^^^^^^^^^

- Hersbach, H., and co-authors, 2020: The ERA5 global reanalysis. *Q. J. R. Meteorol. Soc.*,
  **146**, 1999-2049, https://doi.org/10.1002/qj.3803.
- Huffman, G. J., and co-authors, 2007: The TRMM Multisatellite Precipitation Analysis (TMPA).
  *J. Hydrometeor.*, **8**, 38-55, https://doi.org/10.1175/JHM560.1.
- Huffman, G. J., E. F. Stocker, D. T. Bolvin, E. J. Nelkin, and J. Tan, 2023: GPM IMERG Final
  Precipitation L3 1 day 0.1 degree x 0.1 degree V07. NASA GES DISC,
  https://doi.org/10.5067/GPM/IMERGDF/DAY/07.
- Lee, H.-T., 2025: Climate Algorithm Theoretical Basis Document (C-ATBD): Outgoing Longwave
  Radiation (OLR) - Daily. NOAA CDR Program, CDRP-ATBD-0526 Rev 2. Dataset:
  https://doi.org/10.25921/9pt5-by77.
- Simmons, A., and co-authors, 2020: Global stratospheric temperature bias and other stratospheric
  aspects of ERA5 and ERA5.1. ECMWF Technical Memorandum 859, https://doi.org/10.21957/rcxqfmg0.

Running the notebook
--------------------

``MJO_suite.ipynb`` detects how it is run, and writes the same output in every mode: the POD page,
figures, netCDF files, the executed notebook (``MJO_suite_ipynb.html``, linked from the POD page),
logs and a top-level ``index.html``. It uses ``src/standalone_html.py``, shared with the
``blocking_neale_nb`` notebook POD.

1. **MDTF framework**: ``./mdtf -f diagnostics/MJO_suite/mjo_notebook_example.yml`` from the top
   MDTF-diagnostics directory (any runtime config with ``MJO_suite`` in ``pod_list`` works). The
   framework preprocesses the data and runs the notebook with ``jupyter nbconvert --execute``.
2. **Headless** (no Jupyter, no framework), from the top MDTF-diagnostics directory::

      <env>/bin/python -m src.standalone_html run diagnostics/MJO_suite/MJO_suite.ipynb \
          --config diagnostics/MJO_suite/mjo_notebook_example.yml

   where ``<env>`` is the ``_MDTF_python3_base`` environment directory.
3. **Interactive**: open the notebook in Jupyter or VS Code with the ``_MDTF_python3_base`` kernel,
   edit the run settings cell (case, catalog, dates, output directory) and run all cells.

``mjo_notebook_example.yml`` is an example on NCAR GLADE paths (the MDTF v3 timeslice CESM2 case,
1995-2014); change the catalog, obs and output paths for other systems. Stand-alone runs read the
six variables from the ESM-intake catalog ``DATA_CATALOG`` with the framework's query and variable
translation (e.g. ``PRECT``, ``FLUT``, ``U200`` for CESM). They do not interpolate model levels to
pressure, so the catalog needs the 200 and 850 hPa fields. The suite works on one case; with more
than one case in ``case_list`` only the first is used.

More about the diagnostic
-------------------------

Dennis Shea's `NCL MJO CLIVAR page <https://www.ncl.ucar.edu/Applications/mjoclivar.shtml>`__
explains the figures and the methods in detail. Examples from the module:

.. image:: mjo_suite_fig1.png
   :align: center
   :width: 75 %

**Lag correlation**: lag correlation of 20-100 day band-pass filtered daily data. The reference
time series is the central Indian Ocean (10S-5N, 75-100E) precipitation, which is correlated with
precipitation (color) and 850 hPa zonal wind (contours) at different lags. Lag-longitude (10S-10N
average) and lag-latitude (80-100E average) diagrams are shown. These are analogous to Figures 5
and 6 of Waliser et al. (2009), but for one season.

.. image:: mjo_suite_fig2.png
   :align: center
   :width: 75 %

**Wavenumber-frequency spectra**: power spectra for each season of 10S-10N averaged anomalies,
for zonal wavenumbers 0-6. Positive frequencies are eastward-moving signals; the dashed lines mark
30 and 90 day periods. A realistic MJO shows a spectral peak at eastward wavenumbers 1-3 and
30-90 day periods.

.. image:: mjo_suite_fig3.png
   :align: center
   :width: 100 %

**EOF analysis (univariate)**: covariance EOF analysis of 20-100 day band-pass filtered data over
30S-30N, here for OLR. In a realistic MJO the first two EOFs explain similar variance and form a
pair in quadrature. The sign of each EOF is arbitrary; the Python version sets it so that the EOF
sums to a positive value.

.. image:: mjo_suite_fig4.png
   :align: center
   :width: 100 %

**Composite life cycles**: the first two principal components of the combined OLR/U850/U200 EOF
define the MJO phase, from the phase angle atan2(PC2, PC1) in 45 degree sectors, on days with
PC1^2 + PC2^2 > 1. EOF2 is oriented so that PC1 leads PC2, so phases 1-8 follow the eastward
propagation of the convection. Each panel shows filtered OLR (color) and 850 hPa wind (vectors);
the phase and the number of days in the composite are in the upper left of each panel. The
``.v2`` figures repeat the composite with the sign of PC1 reversed.

Python port
-----------

In 2026 the NCL scripts were replaced by Python modules, with the same steps, the same output
figure names and the same web page. The port started from Cora Schneck's (NCAR GeoCAT) Python
versions of the NCL MJO functions:

- MJO Workflow Suite notebooks: https://github.com/cyschneck/geocat-research/tree/main/mjo
- GeoCAT tracking issue "Madden-Julian Oscillation: MJO Functions":
  https://github.com/NCAR/geocat-applications/issues/223

Each ported routine was checked against NCL 6.6.2. The Lanczos filter weights, running averages,
EOFs and spectra agree to 1e-7 or better. On a 20-year CESM run, the daily anomalies, PC1, PC2 and
MJO index agree with the NCL version to about 1e-7, and the number of MJO days in each life-cycle
phase is identical.

The Python version differs from the NCL version in these ways:

- Missing days are filled by linear interpolation in time before filtering. In the NCL version
  missing values broke the filter and the EOFs.
- Real (leap-year) calendars are supported. NCL mapped all data onto a 365-day calendar.
- The U200 index figure (``MJO.png``) is drawn correctly for any date format.
- The signs of the EOFs are set by the rules above, so phase numbering no longer depends on the
  numerical library.
- Intermediate netCDF files are written to ``model/netCDF/``.
- Figures are drawn with matplotlib and cartopy. They look similar to the NCL figures but are not
  identical.

``doc/ncl_to_python.txt`` lists, for each NCL script, the Python module that replaces it, the
accuracy of each ported routine, and every intentional difference.

References
----------

   .. _1:

1. Waliser, D., and Coauthors, 2009: MJO simulation diagnostics. *J. Climate*, **22**, 3006-3030,
   https://doi.org/10.1175/2008JCLI2731.1

   .. _2:

2. Wheeler, M. C., and H. H. Hendon, 2004: An all-season real-time multivariate MJO index:
   Development of an index for monitoring and prediction. *Mon. Wea. Rev.*, **132**, 1917-1932,
   https://doi.org/10.1175/1520-0493(2004)132<1917:AARMMI>2.0.CO;2

   .. _3:

3. Duchon, C. E., 1979: Lanczos filtering in one and two dimensions. *J. Appl. Meteor.*, **18**,
   1016-1022, https://doi.org/10.1175/1520-0450(1979)018<1016:LFIOAT>2.0.CO;2
