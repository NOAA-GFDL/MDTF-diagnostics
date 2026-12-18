# This file is part of the MJO_suite module of the MDTF code package (see LICENSE.txt)
"""Shared matplotlib helpers for the Python MJO_suite (NCL colors and levels, map axes, file names)."""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.colors as mcolors  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mticker  # noqa: E402
import numpy as np  # noqa: E402

import mjo_utils as U  # noqa: E402

# ---------------------------------------------------------------------------------------------------
# Colors and contour levels
#
# The figures use exactly the colors and contour levels of the NCL version of this POD, so the Python
# and NCL figures (and the NCL-drawn obs figures on the POD page) can be compared by eye: the same
# color means the same value. The tables below are copied from the NCL 6.6.2 colormap files, and
# ncl_fill() picks colors the way NCL does (cnSpanFillPalette, the default since NCL 6.1, and
# gsnSpreadColors). Checked against the fill colors NCL reports for each plot type.
#
# NOTE: these color choices are kept for comparison with NCL, not because they are the best way to
# show the data. Possible improvements, to make only once the NCL comparison is no longer needed
# (and then the obs figures should be redrawn with the same settings):
#   - EOF maps: BlWhRe with only 4-6 levels (symMinMaxPlt) hides most of the structure; more levels,
#     or levels per EOF instead of one set for all four, would show the patterns better.
#   - Spectra: precip2_17lev is not perceptually uniform (blue -> green -> yellow -> red jumps); a
#     sequential map (e.g. viridis) would read more evenly.
#   - Life cycle: ViBlGrWhYeOrRe uses green for negative OLR (convection), which is unusual.
# ---------------------------------------------------------------------------------------------------
# NCL BlWhRe.rgb (101 colors)
BLWHRE = np.array([(0, 0, 128), (0, 0, 133), (0, 0, 138), (0, 0, 143), (0, 0, 148), (0, 0, 153),
    (0, 0, 158), (0, 0, 164), (0, 0, 169), (0, 0, 174), (0, 0, 179), (0, 0, 184), (0, 0, 189), (0, 0, 194),
    (0, 0, 199), (0, 0, 204), (0, 0, 209), (0, 0, 214), (0, 0, 219), (0, 0, 225), (0, 0, 230), (0, 0, 235),
    (0, 0, 240), (0, 0, 245), (0, 0, 250), (0, 0, 255), (10, 10, 255), (20, 20, 255), (31, 31, 255),
    (41, 41, 255), (51, 51, 255), (61, 61, 255), (71, 71, 255), (82, 82, 255), (92, 92, 255),
    (102, 102, 255), (112, 112, 255), (122, 122, 255), (133, 133, 255), (143, 143, 255), (153, 153, 255),
    (163, 163, 255), (173, 173, 255), (184, 184, 255), (194, 194, 255), (204, 204, 255), (214, 214, 255),
    (224, 224, 255), (235, 235, 255), (245, 245, 255), (255, 255, 255), (255, 245, 245), (255, 235, 235),
    (255, 224, 224), (255, 214, 214), (255, 204, 204), (255, 194, 194), (255, 184, 184), (255, 173, 173),
    (255, 163, 163), (255, 153, 153), (255, 143, 143), (255, 133, 133), (255, 122, 122), (255, 112, 112),
    (255, 102, 102), (255, 92, 92), (255, 82, 82), (255, 71, 71), (255, 61, 61), (255, 51, 51),
    (255, 41, 41), (255, 31, 31), (255, 20, 20), (255, 10, 10), (255, 0, 0), (250, 0, 0), (245, 0, 0),
    (240, 0, 0), (235, 0, 0), (230, 0, 0), (225, 0, 0), (219, 0, 0), (214, 0, 0), (209, 0, 0), (204, 0, 0),
    (199, 0, 0), (194, 0, 0), (189, 0, 0), (184, 0, 0), (179, 0, 0), (174, 0, 0), (169, 0, 0), (164, 0, 0),
    (158, 0, 0), (153, 0, 0), (148, 0, 0), (143, 0, 0), (138, 0, 0), (133, 0, 0), (128, 0, 0)])
# NCL ViBlGrWhYeOrRe.rgb (101 colors)
VIBLGRWHYEORRE = np.array([(87, 0, 136), (81, 0, 144), (75, 0, 152), (70, 0, 160), (64, 0, 168),
    (58, 0, 176), (52, 0, 184), (46, 0, 192), (41, 0, 199), (35, 0, 207), (29, 0, 215), (23, 0, 223),
    (17, 0, 231), (12, 0, 239), (6, 0, 247), (0, 0, 255), (1, 11, 240), (1, 22, 225), (2, 34, 210),
    (2, 45, 195), (3, 56, 180), (3, 67, 165), (4, 78, 150), (4, 90, 135), (5, 101, 120), (5, 112, 105),
    (6, 123, 90), (6, 134, 75), (7, 145, 60), (7, 157, 45), (8, 168, 30), (8, 179, 15), (24, 184, 31),
    (41, 189, 47), (57, 194, 63), (74, 199, 79), (90, 204, 95), (107, 209, 111), (123, 214, 127),
    (140, 220, 143), (156, 225, 159), (173, 230, 175), (189, 235, 191), (206, 240, 207), (222, 245, 223),
    (239, 250, 239), (255, 255, 255), (255, 255, 255), (255, 255, 255), (255, 255, 255), (255, 255, 255),
    (255, 255, 255), (255, 255, 255), (255, 255, 255), (255, 255, 255), (255, 255, 238), (255, 255, 221),
    (255, 255, 204), (255, 255, 187), (255, 255, 170), (255, 255, 153), (255, 255, 136), (255, 255, 119),
    (255, 255, 102), (255, 255, 85), (255, 255, 68), (255, 255, 51), (255, 255, 34), (255, 255, 17),
    (255, 255, 0), (255, 249, 0), (255, 244, 0), (255, 238, 0), (255, 233, 0), (255, 227, 0), (255, 221, 0),
    (255, 216, 0), (255, 210, 0), (255, 204, 0), (255, 199, 0), (255, 193, 0), (255, 188, 0), (255, 182, 0),
    (255, 176, 0), (255, 171, 0), (255, 165, 0), (255, 154, 0), (255, 143, 0), (255, 132, 0), (255, 121, 0),
    (255, 110, 0), (255, 99, 0), (255, 88, 0), (255, 77, 0), (255, 66, 0), (255, 55, 0), (255, 44, 0),
    (255, 33, 0), (255, 22, 0), (255, 11, 0), (255, 0, 0)])
# NCL precip2_17lev.rgb (18 colors)
PRECIP2_17LEV = np.array([(255, 255, 255), (235, 246, 255), (214, 226, 255), (181, 201, 255),
    (142, 178, 255), (127, 150, 255), (114, 133, 248), (99, 112, 248), (0, 158, 30), (60, 188, 61),
    (179, 209, 110), (185, 249, 110), (255, 249, 19), (255, 163, 9), (229, 0, 0), (189, 0, 0), (129, 0, 0),
    (0, 0, 0)])


def ncl_fill(table, levels):
    """(cmap, norm) for contourf(..., levels=levels, extend="both") with NCL's fill colors.

    NCL fills len(levels)+1 bands (values below the first level and above the last get the end
    colors) and spreads them over the whole color table: band i gets table row
    round(i * (ncolors-1) / len(levels)), rounding halves up.
    """
    table = np.asarray(table, float) / 255.
    nband = len(levels) + 1
    idx = [(2 * i * (len(table) - 1) + (nband - 1)) // (2 * (nband - 1)) for i in range(nband)]
    cols = table[idx]
    cmap = mcolors.ListedColormap(cols[1:-1])
    cmap.set_under(cols[0])
    cmap.set_over(cols[-1])
    return cmap, mcolors.BoundaryNorm(levels, cmap.N)


def ncl_colorbar(fig, cf, **kw):
    """Horizontal label bar like NCL's: every band, including the two end bands, as an equal box."""
    kw.setdefault("orientation", "horizontal")
    cb = fig.colorbar(cf, extendrect=True, extendfrac="auto", drawedges=True, **kw)
    cb.outline.set_linewidth(0.8)
    cb.dividers.set_linewidth(0.5)
    return cb


_NICE_STEPS = (1., 2., 2.5, 4., 5., 10., 20., 25., 40., 50., 100., 200., 250., 400., 500.)


def nice_mnmxintvl(xmin, xmax, max_levels, outside=False):
    """NCL nice_mnmxintvl: (min, max, step) of 'nice' contour levels, at most max_levels of them.

    Matches NCL 6.6.2 on 356 random ranges (checked with NCL); NCL computes in float32, so a range
    that is an exact multiple of the step can come out one step different.
    """
    d = 10. ** (np.floor(np.log10(xmax - xmin)) - 2.)
    for t in _NICE_STEPS:
        step = t * d
        if np.ceil(xmax / step) - np.floor(xmin / step) <= max_levels:
            break
    if outside:
        return np.floor(xmin / step) * step, np.ceil(xmax / step) * step, step
    return np.ceil(xmin / step) * step, np.floor(xmax / step) * step, step


_XY_STEPS = (1., 2., 3., 4., 5., 10., 20., 30., 40., 50., 100., 200., 300., 400., 500.)


def ncl_xy_range(ymin, ymax):
    """Y-axis limits NCL picks for an XY plot when trYMinF/trYMaxF are not set: the data range
    rounded outward to a step of 1, 2, 3, 4 or 5 x 10^n, with at most 7 steps. Found by fitting
    300 random ranges drawn with gsn_csm_xy in NCL 6.6.2 (all 300 match). Computed in float32
    as NCL does."""
    f = np.float32
    lo, hi = f(ymin), f(ymax)
    if not (np.isfinite(lo) and np.isfinite(hi)) or hi <= lo:
        return float(ymin), float(ymax)
    d = 10. ** (np.floor(np.log10(float(hi - lo))) - 2.)
    for t in _XY_STEPS:
        step = f(t * d)
        if np.ceil(f(hi / step)) - np.floor(f(lo / step)) <= 7:
            break
    return float(np.floor(f(lo / step)) * step), float(np.ceil(f(hi / step)) * step)


def plain_number(v, pos=None):
    """Tick label as a plain decimal (NCL style: 0.00004, not 4e-05 or an offset)."""
    return "0" if v == 0 else np.format_float_positional(np.float32(v), trim="-")


def sym_levels(data, nlev=8):
    """Contour levels symmetric about zero, as NCL symMinMaxPlt(data, nlev, False, res)."""
    mx = float(np.nanmax(np.abs(data)))
    if not np.isfinite(mx) or mx == 0:
        mx = 1.0
    lo, hi, step = nice_mnmxintvl(-mx, mx, nlev, False)
    n = int(round((hi - lo) / step))
    return np.round(lo + step * np.arange(n + 1), 12)


def fig_path(name):
    """PNG path in $WORK_DIR/model/ (the names MJO_suite.html links to)."""
    d = os.path.join(U.env("WORK_DIR"), "model")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name + ".png")


SAVED = []   # paths of the figures written, in order (the notebook shows each step's new ones)


def save(fig, name):
    path = fig_path(name)
    SAVED.append(path)
    fig.savefig(path, dpi=110, bbox_inches="tight")
    plt.close(fig)
    print(f"MJO_suite wrote {path}")
    return path


def lon_formatter(x, pos=None):
    x = ((x + 180) % 360) - 180
    if np.isclose(x, 0) or np.isclose(abs(x), 180):
        return f"{abs(int(round(x)))}"
    return f"{abs(int(round(x)))}{'E' if x > 0 else 'W'}"


def lat_formatter(y, pos=None):
    if np.isclose(y, 0):
        return "0"
    return f"{abs(int(round(y)))}{'N' if y > 0 else 'S'}"


def map_axes(fig, nrow, ncol, index, lat_s, lat_n, central_lon, lon_step=60, lat_step=15):
    import cartopy.crs as ccrs
    proj = ccrs.PlateCarree(central_longitude=central_lon)
    ax = fig.add_subplot(nrow, ncol, index, projection=proj)
    ax.set_extent([0, 359.99, lat_s, lat_n], crs=ccrs.PlateCarree())
    ax.coastlines(resolution="110m", linewidth=0.5)
    ax.set_xticks(np.arange(-180, 180, lon_step), crs=ccrs.PlateCarree())   # multiples of lon_step, as NCL
    ax.set_yticks(np.arange(np.ceil(lat_s / lat_step) * lat_step, lat_n + 0.1, lat_step),
                  crs=ccrs.PlateCarree())
    from cartopy.mpl.ticker import LatitudeFormatter, LongitudeFormatter
    ax.xaxis.set_major_formatter(LongitudeFormatter(degree_symbol=""))
    ax.yaxis.set_major_formatter(LatitudeFormatter(degree_symbol=""))
    ax.tick_params(labelsize=7)
    return ax


def cyclic(data, lon):
    """Append the first longitude at +360 so filled maps have no gap at the dateline seam."""
    from cartopy.util import add_cyclic_point
    return add_cyclic_point(data, coord=lon)
