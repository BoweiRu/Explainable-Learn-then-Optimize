#!/usr/bin/env python3
"""Fig5: redraw twelve panels from .npy and apply the final PowerPoint geometry.

Run: python plot_Fig5.py [--data-root ../Code] [--output-dir DIR]
Dependencies: numpy, matplotlib==3.9.2, brokenaxes==0.6.2, deap, pymupdf.
No source SVG, PPT, image, or original plotting script is opened at runtime.
The twelve drawing functions below retain the original numerical operations.
v003 thickens mean curves and adopts the Fig4 system-heading style;
v029 uses the singular label "Lower bound". In-memory NEW vector
drawings are positioned with the transcribed PPT geometry, never source SVGs.
"""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import warnings
import xml.etree.ElementTree as ET

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import matplotlib.patheffects as patheffects
from matplotlib import cm
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
from matplotlib.offsetbox import AnchoredOffsetbox, HPacker, TextArea
from matplotlib.patches import FancyArrowPatch, Polygon
from matplotlib.ticker import MaxNLocator, MultipleLocator, StrMethodFormatter, FormatStrFormatter
from brokenaxes import brokenaxes
from deap import base, creator, tools
import mpl_toolkits.mplot3d.axis3d as axis3d
import numpy as np
import fitz

HERE = Path(__file__).resolve().parent
INPUT_FILES = {}
PLOTTED = {}
MEAN_LINEWIDTH = 5.0  # v002 was 3.5; only the mean strokes and legend samples change.
SYSTEM_FONT_PPT_PT = 24.0
SUBPANEL_FONT_PPT_PT = 20.0
HEADER_STYLE_REFERENCE = 'Fig4/Fig4_complete_native_v038/plot_fig4.py:system_annotations'
AXIS_MINIMA_LABEL = 'Lower bound'
AXIS_MINIMA_MARKER_SIZE_PT = 26
AXIS_MINIMA_LABEL_FONTSIZE_PT = 19
# The 2D panels are placed at a smaller scale than the cropped 3D panels.
# 24.5 pt in a2/c2 matches the mean displayed size of 19 pt in the four 3D panels.
AXIS_MINIMA_2D_LABEL_FONTSIZE_PT = 24.5
LOWER_ROW_SHIFT_CANVAS = 60
CANVAS_BOTTOM_EXTENSION = 133
# Vertical adjustment measured against the system title baselines.
FIRST_SUBPANEL_LABEL_RISE_CANVAS = 39.5
# The PPT rectangle origins, text baselines and connector anchors for d–f
# are all below this line in the transcribed canvas coordinates.
LOWER_ROW_ANCHOR_DIVIDER = 3000
XLO_OUTLINE = '#4e2d83'
XLO_OUTLINE_WIDTH_PT = 1.5
COMPARISON_MARKER_ALPHA = 0.52
AXIS_MINIMA_RECORDS = []
AXIS_MINIMA_LABEL_OFFSETS_PT = {
    'a2': (65, -37), 'b2': (48, -25), 'c2': (68, -37),
    'd2': (34, -35), 'e2': (27, -29), 'f2': (55, -43),
}
LAYOUT = {'source_ppt': 'Fig. 5 PowerPoint layout',
 'slide': 1,
 'canvas': {'width': 6634, 'height': 6099, 'emu_scale': 0.000360892, 'translate': [853, 2682]},
 'pictures': [{'panel': 'a1',
               'box': [-2271395.0, -6914515.0, 6098540.0, 4065905.0],
               'crop': {},
               'reference_media': 'image2.svg'},
              {'panel': 'b1',
               'box': [3826510.0, -6914515.0, 6098540.0, 4065905.0],
               'crop': {},
               'reference_media': 'image4.svg'},
              {'panel': 'b2',
               'box': [3826510.0, -2442210.0, 6098540.0, 3476625.0],
               'crop': {'l': 0.0365, 't': 0.26537, 'r': 0.05201, 'b': 0.11111},
               'reference_media': 'image6.svg'},
              {'panel': 'c2',
               'box': [9921240.0, -2442210.0, 6098540.0, 3484880.0],
               'crop': {},
               'reference_media': 'image8.svg'},
              {'panel': 'c1',
               'box': [9921240.0, -6914515.0, 6098540.0, 4065905.0],
               'crop': {},
               'reference_media': 'image10.svg'},
              {'panel': 'd1',
               'box': [-2271395.0, 1513205.0, 6098540.0, 4065905.0],
               'crop': {},
               'reference_media': 'image12.svg'},
              {'panel': 'd2',
               'box': [-2271395.0, 5989320.0, 6098540.0, 3479165.0],
               'crop': {'l': 0.05039, 't': 0.26537, 'r': 0.04892, 'b': 0.11806},
               'reference_media': 'image14.svg'},
              {'panel': 'e1',
               'box': [3826510.0, 1513205.0, 6098540.0, 4065905.0],
               'crop': {},
               'reference_media': 'image16.svg'},
              {'panel': 'e2',
               'box': [3826510.0, 5989320.0, 6098540.0, 3478530.0],
               'crop': {'l': 0.026, 't': 0.27065, 'r': 0.05772, 'b': 0.10213},
               'reference_media': 'image18.svg'},
              {'panel': 'f1',
               'box': [9921240.0, 1513205.0, 6098540.0, 4065905.0],
               'crop': {},
               'reference_media': 'image20.svg'},
              {'panel': 'f2',
               'box': [9921240.0, 5918200.0, 6098540.0, 3550285.0],
               'crop': {'l': 0.08588, 't': 0.23537, 'r': 0.03573, 'b': 0.15102},
               'reference_media': 'image22.svg'},
              {'panel': 'a2',
               'box': [-2271395.0, -2442210.0, 6098400.0, 3484800.0],
               'crop': {},
               'reference_media': 'image30.svg'}],
 'texts': [{'text': 'a 𝑑=23',
            'box': [-2271395.0, -7381240.0, 1369060.0, 461645.0],
            'font_pt': 24.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'a1',
            'box': [3173095.0, -7319645.0, 540385.0, 400050.0],
            'font_pt': 20.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'b1',
            'box': [9267825.0, -7319645.0, 540385.0, 400050.0],
            'font_pt': 20.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'b 𝑑=29',
            'box': [3828415.0, -7381240.0, 1384935.0, 461645.0],
            'font_pt': 24.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'c 𝑑=50',
            'box': [9923145.0, -7385050.0, 1369060.0, 461645.0],
            'font_pt': 24.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'c1',
            'box': [15367000.0, -7323455.0, 540385.0, 400050.0],
            'font_pt': 20.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'b2',
            'box': [9274810.0, -2846070.0, 540385.0, 400050.0],
            'font_pt': 20.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'c2',
            'box': [15371445.0, -2846070.0, 540385.0, 400050.0],
            'font_pt': 20.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'a2',
            'box': [3173095.0, -2846070.0, 540385.0, 400050.0],
            'font_pt': 20.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'd 𝑑=55',
            'box': [-2271395.0, 1046480.0, 1384935.0, 461645.0],
            'font_pt': 24.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'd1',
            'box': [3173095.0, 1108075.0, 540385.0, 400050.0],
            'font_pt': 20.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'e1',
            'box': [9267825.0, 1108075.0, 540385.0, 400050.0],
            'font_pt': 20.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'e 𝑑=60',
            'box': [3828415.0, 1042670.0, 1369060.0, 461645.0],
            'font_pt': 24.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'f 𝑑=100',
            'box': [9923145.0, 1042670.0, 1470025.0, 461645.0],
            'font_pt': 24.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'f1',
            'box': [15367000.0, 1104265.0, 540385.0, 400050.0],
            'font_pt': 20.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'e2',
            'box': [9274810.0, 5581650.0, 540385.0, 400050.0],
            'font_pt': 20.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'd2',
            'box': [3173095.0, 5581650.0, 540385.0, 400050.0],
            'font_pt': 20.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'f2',
            'box': [15371445.0, 5581650.0, 540385.0, 400050.0],
            'font_pt': 20.0,
            'bold': True,
            'align': 'l',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 45720, 'bIns': 45720}},
           {'text': 'Learning',
            'box': [-1924685.0, -6914515.0, 1306195.0, 260985.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Optimization',
            'box': [-478155.0, -6914515.0, 3209925.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Initialization',
            'box': [-1780540.0, -6295390.0, 1764665.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Initialization',
            'box': [-1889760.0, -5353050.0, 1525905.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Initialization',
            'box': [4345940.0, -6073140.0, 1764665.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Initialization',
            'box': [4215130.0, -4928235.0, 1525905.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Initialization',
            'box': [10384790.0, -6067425.0, 1764665.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Initialization',
            'box': [10255250.0, -4981575.0, 1525905.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Initialization',
            'box': [-1831340.0, 2303145.0, 1764665.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Initialization',
            'box': [-1935480.0, 3319145.0, 1525905.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Initialization',
            'box': [4168140.0, 3933825.0, 1525905.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Initialization',
            'box': [4330065.0, 2409190.0, 1764665.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Initialization',
            'box': [10256520.0, 3440430.0, 1525905.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Initialization',
            'box': [10310495.0, 2278380.0, 1764665.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Learning',
            'box': [10271760.0, -6787515.0, 1306195.0, 260985.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Optimization',
            'box': [11718290.0, -6787515.0, 3209925.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Learning',
            'box': [4168140.0, -6914515.0, 1306195.0, 260985.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Optimization',
            'box': [5614670.0, -6914515.0, 3209925.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Learning',
            'box': [-1925320.0, 1510665.0, 1306195.0, 260985.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Optimization',
            'box': [-478790.0, 1510665.0, 3209925.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Learning',
            'box': [4178300.0, 1510665.0, 1306195.0, 260985.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Optimization',
            'box': [5624830.0, 1510665.0, 3209925.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Learning',
            'box': [10280015.0, 1510665.0, 1306195.0, 260985.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}},
           {'text': 'Optimization',
            'box': [11726545.0, 1510665.0, 3209925.0, 261620.0],
            'font_pt': 17.0,
            'bold': False,
            'align': 'ctr',
            'insets_emu': {'lIns': 91440, 'rIns': 91440, 'tIns': 0, 'bIns': 0}}],
 'lines': [{'p0': [-1516380.0, -6605270.0],
            'p1': [-1012190.0, -6605270.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [-1058545.0, -6605270.0],
            'p1': [3657600.0, -6605270.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [-1042035.0, -6011545.0],
            'p1': [-761365.0, -6011545.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [-1512570.0, -5372735.0],
            'p1': [-756285.0, -5372735.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [5059680.0, -6093460.0],
            'p1': [5383530.0, -6093460.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [4587875.0, -4947920.0],
            'p1': [5379720.0, -4947920.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [11155680.0, -6088380.0],
            'p1': [11306810.0, -6088380.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [10693400.0, -5001260.0],
            'p1': [11305540.0, -5001260.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [-1040130.0, 2285365.0],
            'p1': [-895985.0, 2285365.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [-1504315.0, 3299460.0],
            'p1': [-892175.0, 3299460.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [4599305.0, 3914140.0],
            'p1': [5355590.0, 3914140.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [5061585.0, 2388235.0],
            'p1': [5349875.0, 2388235.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [10675620.0, 3420745.0],
            'p1': [11215370.0, 3420745.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [11170920.0, 2258060.0],
            'p1': [11207115.0, 2258060.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [-1099185.0, -3273425.0],
            'p1': [-988060.0, -3330575.0],
            'width_emu': 15875,
            'head': {},
            'tail': {}},
           {'p0': [-1551940.0, -3273425.0],
            'p1': [-1440815.0, -3330575.0],
            'width_emu': 15875,
            'head': {},
            'tail': {}},
           {'p0': [10680065.0, -6478270.0],
            'p1': [11184255.0, -6478270.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [11137900.0, -6478270.0],
            'p1': [15854045.0, -6478270.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [5001895.0, -3273425.0],
            'p1': [5113020.0, -3330575.0],
            'width_emu': 15875,
            'head': {},
            'tail': {}},
           {'p0': [4536440.0, -3273425.0],
            'p1': [4647565.0, -3330575.0],
            'width_emu': 15875,
            'head': {},
            'tail': {}},
           {'p0': [4576445.0, -6605270.0],
            'p1': [5080635.0, -6605270.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [5034280.0, -6605270.0],
            'p1': [9750425.0, -6605270.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [11093450.0, -3273425.0],
            'p1': [11204575.0, -3330575.0],
            'width_emu': 15875,
            'head': {},
            'tail': {}},
           {'p0': [10631170.0, -3273425.0],
            'p1': [10742295.0, -3330575.0],
            'width_emu': 15875,
            'head': {},
            'tail': {}},
           {'p0': [-1517015.0, 1819910.0],
            'p1': [-1049020.0, 1819910.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [-1062990.0, 1819910.0],
            'p1': [3677920.0, 1819910.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [-1094740.0, 5154930.0],
            'p1': [-983615.0, 5097780.0],
            'width_emu': 15875,
            'head': {},
            'tail': {}},
           {'p0': [-1564640.0, 5154930.0],
            'p1': [-1453515.0, 5097780.0],
            'width_emu': 15875,
            'head': {},
            'tail': {}},
           {'p0': [4586605.0, 1819910.0],
            'p1': [5054600.0, 1819910.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [5046980.0, 1819910.0],
            'p1': [9787890.0, 1819910.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [5010785.0, 5154930.0],
            'p1': [5121910.0, 5097780.0],
            'width_emu': 15875,
            'head': {},
            'tail': {}},
           {'p0': [4540885.0, 5154930.0],
            'p1': [4652010.0, 5097780.0],
            'width_emu': 15875,
            'head': {},
            'tail': {}},
           {'p0': [10688320.0, 1819910.0],
            'p1': [11156315.0, 1819910.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [11144250.0, 1819910.0],
            'p1': [15788005.0, 1819910.0],
            'width_emu': 14605,
            'head': {'type': 'stealth', 'w': 'med', 'len': 'lg'},
            'tail': {'type': 'stealth', 'w': 'med', 'len': 'lg'}},
           {'p0': [11091545.0, 5154930.0],
            'p1': [11202670.0, 5097780.0],
            'width_emu': 15875,
            'head': {},
            'tail': {}},
           {'p0': [10631170.0, 5154930.0],
            'p1': [10742295.0, 5097780.0],
            'width_emu': 15875,
            'head': {},
            'tail': {}}],
 'measured_text_baselines': [{'text': 'a ',
                              'x': 66.27099999999996,
                              'y': 142.0,
                              'font_px': 110.0,
                              'bold': True},
                             {'text': 'a1',
                              'x': 2031.15,
                              'y': 143.0,
                              'font_px': 92.0,
                              'bold': True},
                             {'text': 'b1',
                              'x': 4230.6900000000005,
                              'y': 143.0,
                              'font_px': 92.0,
                              'bold': True},
                             {'text': 'b ',
                              'x': 2267.65,
                              'y': 142.0,
                              'font_px': 110.0,
                              'bold': True},
                             {'text': 'c ',
                              'x': 4467.1900000000005,
                              'y': 140.0,
                              'font_px': 110.0,
                              'bold': True},
                             {'text': 'c1',
                              'x': 6431.83,
                              'y': 142.0,
                              'font_px': 92.0,
                              'bold': True},
                             {'text': 'b2',
                              'x': 4233.21,
                              'y': 1757.0,
                              'font_px': 92.0,
                              'bold': True},
                             {'text': 'c2',
                              'x': 6433.44,
                              'y': 1757.0,
                              'font_px': 92.0,
                              'bold': True},
                             {'text': 'a2',
                              'x': 2031.15,
                              'y': 1757.0,
                              'font_px': 92.0,
                              'bold': True},
                             {'text': 'd ',
                              'x': 66.27099999999996,
                              'y': 3183.0,
                              'font_px': 110.0,
                              'bold': True},
                             {'text': 'd1',
                              'x': 2031.15,
                              'y': 3184.0,
                              'font_px': 92.0,
                              'bold': True},
                             {'text': 'e1',
                              'x': 4230.6900000000005,
                              'y': 3184.0,
                              'font_px': 92.0,
                              'bold': True},
                             {'text': 'e ',
                              'x': 2267.65,
                              'y': 3182.0,
                              'font_px': 110.0,
                              'bold': True},
                             {'text': 'f ',
                              'x': 4467.1900000000005,
                              'y': 3182.0,
                              'font_px': 110.0,
                              'bold': True},
                             {'text': 'f1',
                              'x': 6431.83,
                              'y': 3183.0,
                              'font_px': 92.0,
                              'bold': True},
                             {'text': 'e2',
                              'x': 4233.21,
                              'y': 4799.0,
                              'font_px': 92.0,
                              'bold': True},
                             {'text': 'd2',
                              'x': 2031.15,
                              'y': 4799.0,
                              'font_px': 92.0,
                              'bold': True},
                             {'text': 'f2',
                              'x': 6433.44,
                              'y': 4799.0,
                              'font_px': 92.0,
                              'bold': True},
                             {'text': 'Learning',
                              'x': 241.98400000000004,
                              'y': 260.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Optimization',
                              'x': 1042.807,
                              'y': 263.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Initialization',
                              'x': 324.885,
                              'y': 486.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Initialization',
                              'x': 242.385,
                              'y': 826.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Initialization',
                              'x': 2535.8900000000003,
                              'y': 566.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Initialization',
                              'x': 2445.59,
                              'y': 979.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Initialization',
                              'x': 4715.26,
                              'y': 568.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Initialization',
                              'x': 4625.43,
                              'y': 960.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Initialization',
                              'x': 306.552,
                              'y': 3589.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Initialization',
                              'x': 225.885,
                              'y': 3956.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Initialization',
                              'x': 2428.6400000000003,
                              'y': 4178.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Initialization',
                              'x': 2530.16,
                              'y': 3627.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Initialization',
                              'x': 4625.889999999999,
                              'y': 4000.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Initialization',
                              'x': 4688.45,
                              'y': 3580.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Learning',
                              'x': 4643.59,
                              'y': 305.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Optimization',
                              'x': 5444.41,
                              'y': 308.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Learning',
                              'x': 2440.84,
                              'y': 260.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Optimization',
                              'x': 3241.66,
                              'y': 263.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Learning',
                              'x': 241.755,
                              'y': 3300.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Optimization',
                              'x': 1042.578,
                              'y': 3303.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Learning',
                              'x': 2444.51,
                              'y': 3300.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Optimization',
                              'x': 3245.33,
                              'y': 3303.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Learning',
                              'x': 4646.57,
                              'y': 3300.0,
                              'font_px': 78.0,
                              'bold': False},
                             {'text': 'Optimization',
                              'x': 5447.39,
                              'y': 3303.0,
                              'font_px': 78.0,
                              'bold': False}]}
SYSTEMS = [('Malaria', 23, 5), ('Junction', 29, 5), ('Reactor', 50, 2), ('Aircraft', 55, 5), ('Corridor', 60, 9), ('WFG3', 100, 4)]


def draw_a1(data_root):
    """Malaria / Algorithm convergence curve.py; original numerical and plotting operations."""
    root_dir = str(data_root / 'Malaria' / "Optimization")
    rhd_MOBO23 = []
    for i in range(10):
        rhd_MOBO23.append(load_npy(os.path.join(root_dir, 'MOBO23\\Results\\RHD-MOBO23-Malaria-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_MOBO23 = np.concatenate(rhd_MOBO23, axis=0)
    rhd_MOBO5 = []
    for i in range(10):
        rhd_MOBO5.append(load_npy(os.path.join(root_dir, 'MOBO5\\Results\\RHD-MOBO5-Malaria-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_MOBO5 = np.concatenate(rhd_MOBO5, axis=0)
    rhd_NSGA23 = []
    for i in range(10):
        rhd_NSGA23.append(load_npy(os.path.join(root_dir, 'NSGA23\\Results\\RHD-NSGA23-Malaria-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_NSGA23 = np.concatenate(rhd_NSGA23, axis=0)
    rhd_NSGA5 = []
    for i in range(10):
        rhd_NSGA5.append(load_npy(os.path.join(root_dir, 'NSGA5\\Results\\RHD-NSGA5-Malaria-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_NSGA5 = np.concatenate(rhd_NSGA5, axis=0)
    rhd_XLO5 = []
    for i in range(10):
        rhd_XLO5.append(load_npy(os.path.join(root_dir, 'XLO\\Results\\RHD-XLO-Malaria-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_XLO5 = np.concatenate(rhd_XLO5, axis=0)
    index_MOBO23 = np.arange(RHD_MOBO23.shape[1])
    index_MOBO5 = np.arange(RHD_MOBO5.shape[1])
    index_NSGA23 = np.arange(RHD_NSGA23.shape[1]) * 10
    index_NSGA5 = np.arange(RHD_NSGA5.shape[1]) * 10
    index_XLO5 = np.arange(RHD_XLO5.shape[1]) - 10
    std_RHD_MOBO23 = np.std(RHD_MOBO23, axis=0)
    std_RHD_MOBO5 = np.std(RHD_MOBO5, axis=0)
    std_RHD_NSGA23 = np.std(RHD_NSGA23, axis=0)
    std_RHD_NSGA5 = np.std(RHD_NSGA5, axis=0)
    std_RHD_XLO5 = np.std(RHD_XLO5, axis=0)
    fig = plt.figure(figsize=(12, 8))
    bax = brokenaxes(xlims=((0, 0), (40, 200)), width_ratios=[1e-05, 1000], hspace=0.03, despine=True, d=0)
    line1 = bax.plot(index_NSGA23 + 50, np.mean(RHD_NSGA23, axis=0), linestyle='-', color=mcolors.to_rgba('#70CDBE'), label='NSGA-II (23)', linewidth=MEAN_LINEWIDTH, zorder=6)
    line2 = bax.plot(index_MOBO23 + 50, np.mean(RHD_MOBO23, axis=0), linestyle='-', color=mcolors.to_rgba('#F9B3AD'), label='MOBO (23)', linewidth=MEAN_LINEWIDTH, zorder=7)
    line3 = bax.plot(index_NSGA5 + 50, np.mean(RHD_NSGA5, axis=0), linestyle='-', color=mcolors.to_rgba('#FFDD8E'), label='NSGA-II (5)', linewidth=MEAN_LINEWIDTH, zorder=8)
    line4 = bax.plot(index_MOBO5 + 50, np.mean(RHD_MOBO5, axis=0), linestyle='-', color=mcolors.to_rgba('#8FB4DC'), label='MOBO (5)', linewidth=MEAN_LINEWIDTH, zorder=9)
    line5 = bax.plot(index_XLO5 + 50, np.mean(RHD_XLO5, axis=0), linestyle='-', color=mcolors.to_rgba('#AC99D2'), label='XLO (5)', linewidth=MEAN_LINEWIDTH, zorder=10)
    bax.fill_between(index_NSGA23 + 50, np.mean(RHD_NSGA23, axis=0) - std_RHD_NSGA23, np.mean(RHD_NSGA23, axis=0) + std_RHD_NSGA23, color=mcolors.to_rgba('#70CDBE'), alpha=0.2, zorder=2)
    bax.fill_between(index_MOBO23 + 50, np.mean(RHD_MOBO23, axis=0) - std_RHD_MOBO23, np.mean(RHD_MOBO23, axis=0) + std_RHD_MOBO23, color=mcolors.to_rgba('#F9B3AD'), alpha=0.2, zorder=3)
    bax.fill_between(index_NSGA5 + 50, np.mean(RHD_NSGA5, axis=0) - std_RHD_NSGA5, np.mean(RHD_NSGA5, axis=0) + std_RHD_NSGA5, color=mcolors.to_rgba('#FFDD8E'), alpha=0.2, zorder=1)
    bax.fill_between(index_MOBO5 + 50, np.mean(RHD_MOBO5, axis=0) - std_RHD_MOBO5, np.mean(RHD_MOBO5, axis=0) + std_RHD_MOBO5, color=mcolors.to_rgba('#8FB4DC'), alpha=0.2, zorder=4)
    bax.fill_between(index_XLO5 + 50, np.mean(RHD_XLO5, axis=0) - std_RHD_XLO5, np.mean(RHD_XLO5, axis=0) + std_RHD_XLO5, color=mcolors.to_rgba('#AC99D2'), alpha=0.2, zorder=5)
    bax.set_xlabel('Number of sample point evaluations', fontsize=28, labelpad=35, fontname='Arial')
    bax.set_ylabel('Relative hypervolume ratio', fontsize=28, labelpad=65, fontname='Arial')
    bax.tick_params(axis='both', labelsize=22, length=8, width=2.5)
    for ax in bax.axs:
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.spines['left'].set_linewidth(2.5)
        ax.spines['bottom'].set_linewidth(2.5)
    font_prop = FontProperties(family='Arial', size=28, weight='normal')
    legend = bax.legend(loc='upper right', frameon=True, edgecolor='black', prop=font_prop, handlelength=3, handletextpad=0.8, borderaxespad=0.3, labelspacing=0.3, markerscale=1.3)
    legend.get_frame().set_linewidth(2.5)
    legend.get_frame().set_facecolor('none')
    plt.subplots_adjust(right=0.97)
    return fig, locals()


def draw_a2(data_root):
    """Malaria / Pareto front.py; original numerical and plotting operations."""
    root_dir = str(data_root / 'Malaria' / "Optimization")
    PF_NSGA23 = []
    for j in range(10):
        PF_NSGA23.append(load_npy(os.path.join(root_dir, 'NSGA23\\Results\\PF-NSGA23-Malaria-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_NSGA23 = np.array(np.concatenate(PF_NSGA23, axis=0))
    PF_MOBO23 = []
    for j in range(10):
        PF_MOBO23.append(load_npy(os.path.join(root_dir, 'MOBO23\\Results\\PF-MOBO23-Malaria-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_MOBO23 = np.array(np.concatenate(PF_MOBO23, axis=0))
    PF_NSGA5 = []
    for j in range(10):
        PF_NSGA5.append(load_npy(os.path.join(root_dir, 'NSGA5\\Results\\PF-NSGA5-Malaria-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_NSGA5 = np.concatenate(PF_NSGA5, axis=0)
    PF_MOBO5 = []
    for j in range(10):
        PF_MOBO5.append(load_npy(os.path.join(root_dir, 'MOBO5\\Results\\PF-MOBO5-Malaria-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_MOBO5 = np.concatenate(PF_MOBO5, axis=0)
    PF_XLO5 = []
    for j in range(10):
        PF_XLO5.append(load_npy(os.path.join(root_dir, 'XLO\\Results\\PF-XLO-Malaria-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_XLO5 = np.concatenate(PF_XLO5, axis=0)
    all_PF_NSGA23 = np.unique(all_PF_NSGA23, axis=0)
    all_PF_MOBO23 = np.unique(all_PF_MOBO23, axis=0)
    all_PF_NSGA5 = np.unique(all_PF_NSGA5, axis=0)
    all_PF_MOBO5 = np.unique(all_PF_MOBO5, axis=0)
    all_PF_XLO5 = np.unique(all_PF_XLO5, axis=0)
    (fig, ax) = plt.subplots(figsize=(14, 8))
    ax.scatter(all_PF_NSGA23[:, 0], all_PF_NSGA23[:, 1], s=200, color=mcolors.to_rgba('#70CDBE'), edgecolor='k', alpha=1, linewidths=0.8, label='NSGA-II (23)', marker='^', zorder=1)
    ax.scatter(all_PF_MOBO23[:, 0], all_PF_MOBO23[:, 1], s=200, color=mcolors.to_rgba('#F9B3AD'), edgecolor='k', alpha=1, linewidths=0.8, label='MOBO (23)', marker='o')
    ax.scatter(all_PF_NSGA5[:, 0], all_PF_NSGA5[:, 1], s=200, color=mcolors.to_rgba('#FFDD8E'), edgecolor='k', alpha=1, linewidths=0.8, label='NSGA-II (5)', marker='v')
    ax.scatter(all_PF_MOBO5[:, 0], all_PF_MOBO5[:, 1], s=200, color=mcolors.to_rgba('#8FB4DC'), edgecolor='k', alpha=1, linewidths=0.8, label='MOBO (5)', marker='s')
    ax.scatter(all_PF_XLO5[:, 0], all_PF_XLO5[:, 1], s=450, color=mcolors.to_rgba('#AC99D2'), edgecolor='k', alpha=1, linewidths=0.8, label='XLO (5)', marker='*')
    ax.set_xlabel('$\\ell_{\\mathrm{Bin}}(\\mathbf{p})$', labelpad=10, fontsize=28, fontname='Arial')
    ax.set_ylabel('$\\ell_{\\mathrm{LN}}(\\mathbf{d})$', labelpad=10, fontsize=28, fontname='Arial')
    ax.tick_params(axis='both', labelsize=22, length=8, width=2.5)
    tick_font = FontProperties(family='Arial', size=22)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.xaxis.set_major_formatter(StrMethodFormatter('{x:.0f}'))
    ax.yaxis.set_major_formatter(StrMethodFormatter('{x:.0f}'))
    ax.tick_params(labelsize=20)
    for lbl in ax.get_xticklabels() + ax.get_yticklabels():
        lbl.set_fontproperties(tick_font)
    ax.spines['right'].set_visible(False)
    ax.spines['top'].set_visible(False)
    ax.spines['left'].set_linewidth(2.5)
    ax.spines['bottom'].set_linewidth(2.5)
    ax.spines['left'].set_visible(True)
    ax.spines['bottom'].set_visible(True)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    font_prop = FontProperties(family='Arial', size=28, weight='normal')
    legend = ax.legend(loc='upper right', frameon=True, edgecolor='black', prop=font_prop, handletextpad=0.5, borderaxespad=0.5, labelspacing=0.3, markerscale=1.3)
    legend.get_frame().set_linewidth(2.5)
    fig.tight_layout()
    return fig, locals()


def draw_b1(data_root):
    """Junction / Algorithm convergence curve.py; original numerical and plotting operations."""
    root_dir = str(data_root / 'Junction' / "Optimization")
    rhd_MOBO29 = []
    for i in range(10):
        rhd_MOBO29.append(load_npy(os.path.join(root_dir, 'MOBO29\\Results\\RHD-MOBO29-Junction-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_MOBO29 = np.concatenate(rhd_MOBO29, axis=0)
    rhd_MOBO5 = []
    for i in range(10):
        rhd_MOBO5.append(load_npy(os.path.join(root_dir, 'MOBO5\\Results\\RHD-MOBO5-Junction-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_MOBO5 = np.concatenate(rhd_MOBO5, axis=0)
    rhd_NSGA29 = []
    for i in range(10):
        rhd_NSGA29.append(load_npy(os.path.join(root_dir, 'NSGA29\\Results\\RHD-NSGA29-Junction-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_NSGA29 = np.concatenate(rhd_NSGA29, axis=0)
    rhd_NSGA5 = []
    for i in range(10):
        rhd_NSGA5.append(load_npy(os.path.join(root_dir, 'NSGA5\\Results\\RHD-NSGA5-Junction-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_NSGA5 = np.concatenate(rhd_NSGA5, axis=0)
    rhd_XLO5 = []
    for i in range(10):
        rhd_XLO5.append(load_npy(os.path.join(root_dir, 'XLO\\Results\\RHD-XLO-Junction-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_XLO5 = np.concatenate(rhd_XLO5, axis=0)
    index_MOBO29 = np.arange(RHD_MOBO29.shape[1])
    index_MOBO5 = np.arange(RHD_MOBO5.shape[1])
    index_NSGA29 = np.arange(RHD_NSGA29.shape[1]) * 10
    index_NSGA5 = np.arange(RHD_NSGA5.shape[1]) * 10
    index_XLO5 = np.arange(RHD_XLO5.shape[1]) - 10
    std_RHD_MOBO29 = np.std(RHD_MOBO29, axis=0)
    std_RHD_MOBO5 = np.std(RHD_MOBO5, axis=0)
    std_RHD_NSGA29 = np.std(RHD_NSGA29, axis=0)
    std_RHD_NSGA5 = np.std(RHD_NSGA5, axis=0)
    std_RHD_XLO5 = np.std(RHD_XLO5, axis=0)
    fig = plt.figure(figsize=(12, 8))
    bax = brokenaxes(xlims=((0, 0), (60, 200)), width_ratios=[1e-05, 1000], hspace=0.03, despine=True, d=0)
    line1 = bax.plot(index_NSGA29 + 70, np.mean(RHD_NSGA29, axis=0), linestyle='-', color=mcolors.to_rgba('#70CDBE'), label='NSGA-II (29)', linewidth=MEAN_LINEWIDTH, zorder=6)
    line2 = bax.plot(index_MOBO29 + 70, np.mean(RHD_MOBO29, axis=0), linestyle='-', color=mcolors.to_rgba('#F9B3AD'), label='MOBO (29)', linewidth=MEAN_LINEWIDTH, zorder=7)
    line3 = bax.plot(index_NSGA5 + 70, np.mean(RHD_NSGA5, axis=0), linestyle='-', color=mcolors.to_rgba('#FFDD8E'), label='NSGA-II (5)', linewidth=MEAN_LINEWIDTH, zorder=8)
    line4 = bax.plot(index_MOBO5 + 70, np.mean(RHD_MOBO5, axis=0), linestyle='-', color=mcolors.to_rgba('#8FB4DC'), label='MOBO (5)', linewidth=MEAN_LINEWIDTH, zorder=9)
    line5 = bax.plot(index_XLO5 + 70, np.mean(RHD_XLO5, axis=0), linestyle='-', color=mcolors.to_rgba('#AC99D2'), label='XLO (5)', linewidth=MEAN_LINEWIDTH, zorder=10)
    bax.fill_between(index_NSGA29 + 70, np.mean(RHD_NSGA29, axis=0) - std_RHD_NSGA29, np.mean(RHD_NSGA29, axis=0) + std_RHD_NSGA29, color=mcolors.to_rgba('#70CDBE'), alpha=0.2, zorder=2)
    bax.fill_between(index_MOBO29 + 70, np.mean(RHD_MOBO29, axis=0) - std_RHD_MOBO29, np.mean(RHD_MOBO29, axis=0) + std_RHD_MOBO29, color=mcolors.to_rgba('#F9B3AD'), alpha=0.2, zorder=3)
    bax.fill_between(index_NSGA5 + 70, np.mean(RHD_NSGA5, axis=0) - std_RHD_NSGA5, np.mean(RHD_NSGA5, axis=0) + std_RHD_NSGA5, color=mcolors.to_rgba('#FFDD8E'), alpha=0.2, zorder=1)
    bax.fill_between(index_MOBO5 + 70, np.mean(RHD_MOBO5, axis=0) - std_RHD_MOBO5, np.mean(RHD_MOBO5, axis=0) + std_RHD_MOBO5, color=mcolors.to_rgba('#8FB4DC'), alpha=0.2, zorder=4)
    bax.fill_between(index_XLO5 + 70, np.mean(RHD_XLO5, axis=0) - std_RHD_XLO5, np.mean(RHD_XLO5, axis=0) + std_RHD_XLO5, color=mcolors.to_rgba('#AC99D2'), alpha=0.2, zorder=5)
    bax.set_xlabel('Number of sample point evaluations', fontsize=28, labelpad=35, fontname='Arial')
    bax.set_ylabel('Relative hypervolume ratio', fontsize=28, labelpad=65, fontname='Arial')
    bax.tick_params(axis='both', labelsize=22, length=8, width=2.5)
    for ax in bax.axs:
        ax.yaxis.set_major_formatter(FormatStrFormatter('%.2f'))
    for ax in bax.axs:
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.spines['left'].set_linewidth(2.5)
        ax.spines['bottom'].set_linewidth(2.5)
    font_prop = FontProperties(family='Arial', size=28, weight='normal')
    legend = bax.legend(loc='upper right', frameon=True, edgecolor='black', prop=font_prop, handlelength=3, handletextpad=0.8, borderaxespad=0.3, labelspacing=0.3, markerscale=1.3)
    legend.get_frame().set_linewidth(2.5)
    plt.subplots_adjust(right=0.97)
    return fig, locals()


def draw_b2(data_root):
    """Junction / Pareto front.py; original numerical and plotting operations."""
    root_dir = str(data_root / 'Junction' / "Optimization")
    PF_NSGA29 = []
    for j in range(10):
        PF_NSGA29.append(load_npy(os.path.join(root_dir, 'NSGA29\\Results\\PF-NSGA29-Junction-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_NSGA29 = np.array(np.concatenate(PF_NSGA29, axis=0))
    PF_MOBO29 = []
    for j in range(10):
        PF_MOBO29.append(load_npy(os.path.join(root_dir, 'MOBO29\\Results\\PF-MOBO29-Junction-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_MOBO29 = np.array(np.concatenate(PF_MOBO29, axis=0))
    PF_NSGA5 = []
    for j in range(10):
        PF_NSGA5.append(load_npy(os.path.join(root_dir, 'NSGA5\\Results\\PF-NSGA5-Junction-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_NSGA5 = np.concatenate(PF_NSGA5, axis=0)
    PF_MOBO5 = []
    for j in range(10):
        PF_MOBO5.append(load_npy(os.path.join(root_dir, 'MOBO5\\Results\\PF-MOBO5-Junction-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_MOBO5 = np.concatenate(PF_MOBO5, axis=0)
    PF_XLO5 = []
    for j in range(10):
        PF_XLO5.append(load_npy(os.path.join(root_dir, 'XLO\\Results\\PF-XLO-Junction-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_XLO5 = np.concatenate(PF_XLO5, axis=0)
    all_PF_NSGA29 = np.unique(all_PF_NSGA29, axis=0)
    all_PF_MOBO29 = np.unique(all_PF_MOBO29, axis=0)
    all_PF_NSGA5 = np.unique(all_PF_NSGA5, axis=0)
    all_PF_MOBO5 = np.unique(all_PF_MOBO5, axis=0)
    all_PF_XLO5 = np.unique(all_PF_XLO5, axis=0)
    fig = plt.figure(figsize=(12, 10))
    ax = fig.add_subplot(111, projection='3d')
    norm = plt.Normalize(vmin=min(min(all_PF_NSGA29[:, -1]), min(all_PF_MOBO29[:, -1]), min(all_PF_NSGA5[:, -1]), min(all_PF_MOBO5[:, -1]), min(all_PF_XLO5[:, -1])), vmax=max(max(all_PF_NSGA29[:, -1]), max(all_PF_MOBO29[:, -1]), max(all_PF_NSGA5[:, -1]), max(all_PF_MOBO5[:, -1]), max(all_PF_XLO5[:, -1])))
    color_list = ['#FFDD8E', '#70CDBE', '#8FB4DC', '#AC99D2']
    cmap = mcolors.LinearSegmentedColormap.from_list('custom_gradient', color_list, N=256)
    sc1 = ax.scatter(all_PF_NSGA29[:, 0], all_PF_NSGA29[:, 1], all_PF_NSGA29[:, 2], c=all_PF_NSGA29[:, -1], cmap=cmap, marker='^', s=100, edgecolor='k', alpha=1, linewidths=0.7, label='NSGA-II (29)', zorder=1)
    sc2 = ax.scatter(all_PF_MOBO29[:, 0], all_PF_MOBO29[:, 1], all_PF_MOBO29[:, 2], c=all_PF_MOBO29[:, -1], cmap=cmap, marker='o', s=100, edgecolor='k', alpha=1, linewidths=0.7, label='MOBO (29)', zorder=2)
    sc3 = ax.scatter(all_PF_NSGA5[:, 0], all_PF_NSGA5[:, 1], all_PF_NSGA5[:, 2], c=all_PF_NSGA5[:, -1], cmap=cmap, marker='v', s=100, edgecolor='k', alpha=1, linewidths=0.7, label='NSGA-II (5)', zorder=3)
    sc4 = ax.scatter(all_PF_MOBO5[:, 0], all_PF_MOBO5[:, 1], all_PF_MOBO5[:, 2], c=all_PF_MOBO5[:, -1], cmap=cmap, marker='s', s=100, edgecolor='k', alpha=1, linewidths=0.7, label='MOBO (5)', zorder=4)
    sc5 = ax.scatter(all_PF_XLO5[:, 0], all_PF_XLO5[:, 1], all_PF_XLO5[:, 2], c=all_PF_XLO5[:, -1], cmap=cmap, marker='*', s=190, edgecolor='k', alpha=1, linewidths=0.7, label='XLO (5)', zorder=5)
    ax.view_init(elev=20, azim=235)
    ax.set_xlabel('$\\mathrm{WMAPE(\\mathbf{v})}$', labelpad=15, fontsize=23, fontname='Arial')
    ax.set_ylabel('$\\mathrm{WMAPE(\\mathbf{t})}$', labelpad=15, fontsize=23, fontname='Arial')
    ax.set_zlabel('', labelpad=8)
    ax.text2D(-0.052, 0.5, '$\\mathrm{WMAPE(\\mathbf{l})}$', transform=ax.transAxes, fontsize=23, fontname='Arial', rotation=91, va='center', ha='center')
    ax.tick_params(axis='both', labelsize=18, length=100, width=2.5)
    ax.tick_params(axis='x', pad=0)
    ax.tick_params(axis='y', pad=0)
    ax.tick_params(axis='z', pad=8)
    ax.xaxis.set_major_locator(MultipleLocator(0.02))
    font_prop = FontProperties(family='Arial', size=23, weight='normal')
    legend_items = [Line2D([0], [0], marker='^', color='black', linestyle='None', markersize=15, label='NSGA-II (29)'), Line2D([0], [0], marker='o', color='black', linestyle='None', markersize=15, label='MOBO (29)'), Line2D([0], [0], marker='v', color='black', linestyle='None', markersize=15, label='NSGA-II (5)'), Line2D([0], [0], marker='s', color='black', linestyle='None', markersize=15, label='MOBO (5)'), Line2D([0], [0], marker='*', color='black', linestyle='None', markersize=20, label='XLO (5)')]
    legend = ax.legend(handles=legend_items, bbox_to_anchor=(1.0, 0.88), frameon=True, edgecolor='black', prop=font_prop, handletextpad=0.3, borderaxespad=0.3, labelspacing=0.3, markerscale=1.1)
    legend.get_frame().set_linewidth(2.5)
    fig.subplots_adjust(left=0.1, right=0.8, top=0.8, bottom=0.1)
    cbar = plt.colorbar(sc5, ax=ax, shrink=0.45, aspect=8, pad=0.02)
    cbar.outline.set_linewidth(1)
    cbar.ax.yaxis.set_major_locator(MaxNLocator(nbins=4))
    cb_tick_font = FontProperties(family='Arial', size=18, weight='normal')
    cbar.ax.tick_params(width=2, length=10)
    for tick in cbar.ax.get_yticklabels():
        tick.set_fontproperties(cb_tick_font)
    cbar.set_label('$\\mathrm{WMAPE(\\mathbf{q})}$', labelpad=-50, y=-0.05, rotation=360, fontsize=25)
    cbar.ax.set_position([0.79, 0.18, 0.9, 0.29])
    ax.grid(True, linestyle='--', linewidth=0.5, alpha=0.7)
    return fig, locals()


def draw_c1(data_root):
    """Reactor / Algorithm convergence curve.py; original numerical and plotting operations."""
    root_dir = str(data_root / 'Reactor' / "Optimization")
    rhd_NSGA50 = []
    for i in range(5):
        rhd_NSGA50.append(load_npy(os.path.join(root_dir, 'NSGA50\\Results\\RHD-NSGA50-Reactor-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_NSGA50 = np.concatenate(rhd_NSGA50, axis=0)
    rhd_NSGA2 = []
    for i in range(5):
        rhd_NSGA2.append(load_npy(os.path.join(root_dir, 'NSGA2\\Results\\RHD-NSGA2-Reactor-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_NSGA2 = np.concatenate(rhd_NSGA2, axis=0)
    rhd_MOBO50 = []
    for i in range(5):
        rhd_MOBO50.append(load_npy(os.path.join(root_dir, 'MOBO50\\Results\\RHD-MOBO50-Reactor-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_MOBO50 = np.concatenate(rhd_MOBO50, axis=0)
    rhd_MOBO2 = []
    for i in range(5):
        rhd_MOBO2.append(load_npy(os.path.join(root_dir, 'MOBO2\\Results\\RHD-MOBO2-Reactor-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_TSO2 = np.concatenate(rhd_MOBO2, axis=0)
    rhd_XLO2 = []
    for i in range(5):
        rhd_XLO2.append(load_npy(os.path.join(root_dir, 'XLO\\Results\\RHD-XLO-Reactor-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_XLO2 = np.concatenate(rhd_XLO2, axis=0)
    index_MOBO50 = np.arange(RHD_MOBO50.shape[1])
    index_NB2 = np.arange(RHD_TSO2.shape[1])
    index_NSGA50 = np.arange(RHD_NSGA50.shape[1]) * 10
    index_NSGA2 = np.arange(RHD_NSGA2.shape[1]) * 10
    index_XLO2 = np.arange(RHD_XLO2.shape[1]) - 10
    std_RHD_MOBO50 = np.std(RHD_MOBO50, axis=0)
    std_RHD_NB2 = np.std(RHD_TSO2, axis=0)
    std_RHD_NSGA50 = np.std(RHD_NSGA50, axis=0)
    std_RHD_NSGA2 = np.std(RHD_NSGA2, axis=0)
    std_RHD_XLO2 = np.std(RHD_XLO2, axis=0)
    fig = plt.figure(figsize=(12, 8))
    bax = brokenaxes(xlims=((0, 0), (150, 500)), width_ratios=[1e-05, 1000], hspace=0.03, despine=True, d=0)
    line1 = bax.plot(index_NSGA50 + 160, np.mean(RHD_NSGA50, axis=0), linestyle='-', color=mcolors.to_rgba('#70CDBE'), label='NSGA-II (50)', linewidth=MEAN_LINEWIDTH, zorder=6)
    line2 = bax.plot(index_MOBO50 + 160, np.mean(RHD_MOBO50, axis=0), linestyle='-', color=mcolors.to_rgba('#F9B3AD'), label='MOBO (50)', linewidth=MEAN_LINEWIDTH, zorder=7)
    line3 = bax.plot(index_NSGA2 + 160, np.mean(RHD_NSGA2, axis=0), linestyle='-', color=mcolors.to_rgba('#FFDD8E'), label='NSGA-II (2)', linewidth=MEAN_LINEWIDTH, zorder=8)
    line4 = bax.plot(index_NB2 + 160, np.mean(RHD_TSO2, axis=0), linestyle='-', color=mcolors.to_rgba('#8FB4DC'), label='MOBO (2)', linewidth=MEAN_LINEWIDTH, zorder=9)
    line5 = bax.plot(index_XLO2 + 160, np.mean(RHD_XLO2, axis=0), linestyle='-', color=mcolors.to_rgba('#AC99D2'), label='XLO (2)', linewidth=MEAN_LINEWIDTH, zorder=10)
    bax.fill_between(index_NSGA50 + 160, np.mean(RHD_NSGA50, axis=0) - std_RHD_NSGA50, np.mean(RHD_NSGA50, axis=0) + std_RHD_NSGA50, color=mcolors.to_rgba('#70CDBE'), alpha=0.2, zorder=2)
    bax.fill_between(index_MOBO50 + 160, np.mean(RHD_MOBO50, axis=0) - std_RHD_MOBO50, np.mean(RHD_MOBO50, axis=0) + std_RHD_MOBO50, color=mcolors.to_rgba('#F9B3AD'), alpha=0.2, zorder=3)
    bax.fill_between(index_NSGA2 + 160, np.mean(RHD_NSGA2, axis=0) - std_RHD_NSGA2, np.mean(RHD_NSGA2, axis=0) + std_RHD_NSGA2, color=mcolors.to_rgba('#FFDD8E'), alpha=0.2, zorder=1)
    bax.fill_between(index_NB2 + 160, np.mean(RHD_TSO2, axis=0) - std_RHD_NB2, np.mean(RHD_TSO2, axis=0) + std_RHD_NB2, color=mcolors.to_rgba('#8FB4DC'), alpha=0.2, zorder=4)
    bax.fill_between(index_XLO2 + 160, np.mean(RHD_XLO2, axis=0) - std_RHD_XLO2, np.mean(RHD_XLO2, axis=0) + std_RHD_XLO2, color=mcolors.to_rgba('#AC99D2'), alpha=0.2, zorder=5)
    bax.set_xlabel('Number of sample point evaluations', fontsize=28, labelpad=35, fontname='Arial')
    bax.set_ylabel('Relative hypervolume ratio', fontsize=28, labelpad=53, fontname='Arial')
    bax.tick_params(axis='both', labelsize=22, length=8, width=2.5)
    for ax in bax.axs:
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.spines['left'].set_linewidth(2.5)
        ax.spines['bottom'].set_linewidth(2.5)
    font_prop = FontProperties(family='Arial', size=28, weight='normal')
    legend = bax.legend(loc='upper right', frameon=True, edgecolor='black', prop=font_prop, handlelength=3, handletextpad=0.8, borderaxespad=0.3, labelspacing=0.3, markerscale=1.3)
    legend.get_frame().set_linewidth(2.5)
    plt.subplots_adjust(right=0.97)
    return fig, locals()


def draw_c2(data_root):
    """Reactor / Pareto front.py; original numerical and plotting operations."""
    root_dir = str(data_root / 'Reactor' / "Optimization")
    PF_NSGA50 = []
    for j in range(5):
        PF_NSGA50.append(load_npy(os.path.join(root_dir, 'NSGA50\\Results\\PF-NSGA50-Reactor-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_NSGA50 = np.array(np.concatenate(PF_NSGA50, axis=0))
    PF_MOBO50 = []
    for j in range(5):
        PF_MOBO50.append(load_npy(os.path.join(root_dir, 'MOBO50\\Results\\PF-MOBO50-Reactor-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_MOBO50 = np.array(np.concatenate(PF_MOBO50, axis=0))
    PF_NSGA2 = []
    for j in range(5):
        PF_NSGA2.append(load_npy(os.path.join(root_dir, 'NSGA2\\Results\\PF-NSGA2-Reactor-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_NSGA2 = np.concatenate(PF_NSGA2, axis=0)
    PF_MOBO2 = []
    for j in range(5):
        PF_MOBO2.append(load_npy(os.path.join(root_dir, 'MOBO2\\Results\\PF-MOBO2-Reactor-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_MOBO2 = np.concatenate(PF_MOBO2, axis=0)
    PF_XLO2 = []
    for j in range(5):
        PF_XLO2.append(load_npy(os.path.join(root_dir, 'XLO\\Results\\PF-XLO-Reactor-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_XLO2 = np.concatenate(PF_XLO2, axis=0)
    all_PF_NSGA50 = np.unique(all_PF_NSGA50, axis=0)
    all_PF_MOBO50 = np.unique(all_PF_MOBO50, axis=0)
    all_PF_NSGA2 = np.unique(all_PF_NSGA2, axis=0)
    all_PF_MOBO2 = np.unique(all_PF_MOBO2, axis=0)
    all_PF_XLO2 = np.unique(all_PF_XLO2, axis=0)
    (fig, ax) = plt.subplots(figsize=(14, 8))
    ax.scatter(all_PF_NSGA50[:, 0], all_PF_NSGA50[:, 1], s=200, color=mcolors.to_rgba('#70CDBE'), edgecolor='k', alpha=1, linewidths=0.8, label='NSGA-II (50)', marker='^', zorder=1)
    ax.scatter(all_PF_MOBO50[:, 0], all_PF_MOBO50[:, 1], s=200, color=mcolors.to_rgba('#F9B3AD'), edgecolor='k', alpha=1, linewidths=0.8, label='MOBO (50)', marker='o')
    ax.scatter(all_PF_NSGA2[:, 0], all_PF_NSGA2[:, 1], s=200, color=mcolors.to_rgba('#FFDD8E'), edgecolor='k', alpha=1, linewidths=0.8, label='NSGA-II (2)', marker='v')
    ax.scatter(all_PF_MOBO2[:, 0], all_PF_MOBO2[:, 1], s=200, color=mcolors.to_rgba('#8FB4DC'), edgecolor='k', alpha=1, linewidths=0.8, label='MOBO (2)', marker='s')
    ax.scatter(all_PF_XLO2[:, 0], all_PF_XLO2[:, 1], s=450, color=mcolors.to_rgba('#AC99D2'), edgecolor='k', alpha=1, linewidths=0.8, label='XLO (2)', marker='*')
    ax.set_xlabel('$N^{*}$', labelpad=10, fontsize=28, fontname='Arial')
    ax.set_ylabel('MSE', labelpad=10, fontsize=28, fontname='Arial')
    tick_font = FontProperties(family='Arial', size=20)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.xaxis.set_major_formatter(StrMethodFormatter('{x:.0f}'))
    ax.yaxis.set_major_formatter(StrMethodFormatter('{x:.0f}'))
    ax.tick_params(labelsize=20)
    for lbl in ax.get_xticklabels() + ax.get_yticklabels():
        lbl.set_fontproperties(tick_font)
    ax.tick_params(axis='both', labelsize=22, length=8, width=2.5)
    ax.spines['right'].set_visible(False)
    ax.spines['top'].set_visible(False)
    ax.spines['left'].set_visible(True)
    ax.spines['bottom'].set_visible(True)
    ax.spines['left'].set_linewidth(2.5)
    ax.spines['bottom'].set_linewidth(2.5)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    font_prop = FontProperties(family='Arial', size=28, weight='normal')
    legend = ax.legend(loc='upper right', frameon=True, edgecolor='black', prop=font_prop, handletextpad=0.5, borderaxespad=0.5, labelspacing=0.3, markerscale=1.3)
    legend.get_frame().set_linewidth(2.5)
    fig.tight_layout()
    return fig, locals()


def draw_d1(data_root):
    """Aircraft / Algorithm convergence curve.py; original numerical and plotting operations."""
    root_dir = str(data_root / 'Aircraft' / "Optimization")
    rhd_NSGA55 = []
    for i in range(5):
        rhd_NSGA55.append(load_npy(os.path.join(root_dir, 'NSGA55\\Results\\RHD-NSGA55-Aircraft-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_NSGA55 = np.concatenate(rhd_NSGA55, axis=0)
    rhd_NSGA5 = []
    for i in range(5):
        rhd_NSGA5.append(load_npy(os.path.join(root_dir, 'NSGA5\\Results\\RHD-NSGA5-Aircraft-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_NSGA5 = np.concatenate(rhd_NSGA5, axis=0)
    rhd_MOBO55 = []
    for i in range(5):
        rhd_MOBO55.append(load_npy(os.path.join(root_dir, 'MOBO55\\Results\\RHD-MOBO55-Aircraft-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_MOBO55 = np.concatenate(rhd_MOBO55, axis=0)
    rhd_MOBO5 = []
    for i in range(5):
        rhd_MOBO5.append(load_npy(os.path.join(root_dir, 'MOBO5\\Results\\RHD-MOBO5-Aircraft-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_TSO5 = np.concatenate(rhd_MOBO5, axis=0)
    rhd_UniMOBO5 = []
    for i in range(5):
        rhd_UniMOBO5.append(load_npy(os.path.join(root_dir, 'XLO\\Results\\RHD-XLO-Aircraft-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_UniMOBO5 = np.concatenate(rhd_UniMOBO5, axis=0)
    index_MOBO55 = np.arange(RHD_MOBO55.shape[1])
    index_NB5 = np.arange(RHD_TSO5.shape[1])
    index_NSGA55 = np.arange(RHD_NSGA55.shape[1]) * 10
    index_NSGA5 = np.arange(RHD_NSGA5.shape[1]) * 10
    index_UniMOBO5 = np.arange(RHD_UniMOBO5.shape[1]) - 10
    std_RHD_MOBO55 = np.std(RHD_MOBO55, axis=0)
    std_RHD_NB5 = np.std(RHD_TSO5, axis=0)
    std_RHD_NSGA55 = np.std(RHD_NSGA55, axis=0)
    std_RHD_NSGA5 = np.std(RHD_NSGA5, axis=0)
    std_RHD_UniMOBO5 = np.std(RHD_UniMOBO5, axis=0)
    fig = plt.figure(figsize=(12, 8))
    bax = brokenaxes(xlims=((0, 0), (180, 500)), width_ratios=[1e-05, 1000], hspace=0.03, despine=True, d=0)
    line1 = bax.plot(index_NSGA55 + 190, np.mean(RHD_NSGA55, axis=0), linestyle='-', color=mcolors.to_rgba('#70CDBE'), label='NSGA-II (55)', linewidth=MEAN_LINEWIDTH, zorder=6)
    line2 = bax.plot(index_MOBO55 + 190, np.mean(RHD_MOBO55, axis=0), linestyle='-', color=mcolors.to_rgba('#F9B3AD'), label='MOBO (55)', linewidth=MEAN_LINEWIDTH, zorder=7)
    line3 = bax.plot(index_NSGA5 + 190, np.mean(RHD_NSGA5, axis=0), linestyle='-', color=mcolors.to_rgba('#FFDD8E'), label='NSGA-II (5)', linewidth=MEAN_LINEWIDTH, zorder=8)
    line4 = bax.plot(index_NB5 + 190, np.mean(RHD_TSO5, axis=0), linestyle='-', color=mcolors.to_rgba('#8FB4DC'), label='MOBO (5)', linewidth=MEAN_LINEWIDTH, zorder=9)
    line5 = bax.plot(index_UniMOBO5 + 190, np.mean(RHD_UniMOBO5, axis=0), linestyle='-', color=mcolors.to_rgba('#AC99D2'), label='XLO (5)', linewidth=MEAN_LINEWIDTH, zorder=10)
    bax.fill_between(index_NSGA55 + 190, np.mean(RHD_NSGA55, axis=0) - std_RHD_NSGA55, np.mean(RHD_NSGA55, axis=0) + std_RHD_NSGA55, color=mcolors.to_rgba('#70CDBE'), alpha=0.2, zorder=2)
    bax.fill_between(index_MOBO55 + 190, np.mean(RHD_MOBO55, axis=0) - std_RHD_MOBO55, np.mean(RHD_MOBO55, axis=0) + std_RHD_MOBO55, color=mcolors.to_rgba('#F9B3AD'), alpha=0.2, zorder=3)
    bax.fill_between(index_NSGA5 + 190, np.mean(RHD_NSGA5, axis=0) - std_RHD_NSGA5, np.mean(RHD_NSGA5, axis=0) + std_RHD_NSGA5, color=mcolors.to_rgba('#FFDD8E'), alpha=0.2, zorder=1)
    bax.fill_between(index_NB5 + 190, np.mean(RHD_TSO5, axis=0) - std_RHD_NB5, np.mean(RHD_TSO5, axis=0) + std_RHD_NB5, color=mcolors.to_rgba('#8FB4DC'), alpha=0.2, zorder=4)
    bax.fill_between(index_UniMOBO5 + 190, np.mean(RHD_UniMOBO5, axis=0) - std_RHD_UniMOBO5, np.mean(RHD_UniMOBO5, axis=0) + std_RHD_UniMOBO5, color=mcolors.to_rgba('#AC99D2'), alpha=0.2, zorder=5)
    bax.set_xlabel('Number of sample point evaluations', fontsize=28, labelpad=35, fontname='Arial')
    bax.set_ylabel('Relative hypervolume ratio', fontsize=28, labelpad=80, fontname='Arial')
    bax.tick_params(axis='both', labelsize=22, length=8, width=2.5)
    for ax in bax.axs:
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.spines['left'].set_linewidth(2.5)
        ax.spines['bottom'].set_linewidth(2.5)
    font_prop = FontProperties(family='Arial', size=28, weight='normal')
    legend = bax.legend(loc='upper right', frameon=True, edgecolor='black', prop=font_prop, handlelength=3, handletextpad=0.8, borderaxespad=0.3, labelspacing=0.3, markerscale=1.3)
    legend.get_frame().set_linewidth(2.5)
    plt.subplots_adjust(right=0.975)
    return fig, locals()


def draw_d2(data_root):
    """Aircraft / Pareto front.py; original numerical and plotting operations."""
    root_dir = str(data_root / 'Aircraft' / "Optimization")
    PF_NSGA55 = []
    for j in range(5):
        PF_NSGA55.append(load_npy(os.path.join(root_dir, 'NSGA55\\Results\\PF-NSGA55-Aircraft-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_NSGA55 = np.array(np.concatenate(PF_NSGA55, axis=0))
    PF_MOBO55 = []
    for j in range(5):
        PF_MOBO55.append(load_npy(os.path.join(root_dir, 'MOBO55\\Results\\PF-MOBO55-Aircraft-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_MOBO55 = np.array(np.concatenate(PF_MOBO55, axis=0))
    PF_NSGA5 = []
    for j in range(5):
        PF_NSGA5.append(load_npy(os.path.join(root_dir, 'NSGA5\\Results\\PF-NSGA5-Aircraft-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_NSGA5 = np.concatenate(PF_NSGA5, axis=0)
    PF_MOBO5 = []
    for j in range(5):
        PF_MOBO5.append(load_npy(os.path.join(root_dir, 'MOBO5\\Results\\PF-MOBO5-Aircraft-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_MOBO5 = np.concatenate(PF_MOBO5, axis=0)
    PF_XLO5 = []
    for j in range(5):
        PF_XLO5.append(load_npy(os.path.join(root_dir, 'XLO\\Results\\PF-XLO-Aircraft-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_XLO5 = np.concatenate(PF_XLO5, axis=0)
    all_PF_NSGA55 = np.unique(all_PF_NSGA55, axis=0)
    all_PF_MOBO55 = np.unique(all_PF_MOBO55, axis=0)
    all_PF_NSGA5 = np.unique(all_PF_NSGA5, axis=0)
    all_PF_MOBO5 = np.unique(all_PF_MOBO5, axis=0)
    all_PF_XLO5 = np.unique(all_PF_XLO5, axis=0)
    fig = plt.figure(figsize=(12, 10))
    ax = fig.add_subplot(111, projection='3d')
    sc1 = ax.scatter(all_PF_NSGA55[:, 0], all_PF_NSGA55[:, 2], all_PF_NSGA55[:, 1], color=mcolors.to_rgba('#70CDBE'), marker='^', s=100, edgecolor='k', alpha=1, linewidths=0.7, label='NSGA-II (55)', zorder=1)
    sc2 = ax.scatter(all_PF_MOBO55[:, 0], all_PF_MOBO55[:, 2], all_PF_MOBO55[:, 1], color=mcolors.to_rgba('#F9B3AD'), marker='o', s=100, edgecolor='k', alpha=1, linewidths=0.7, label='MOBO (55)', zorder=2)
    sc3 = ax.scatter(all_PF_NSGA5[:, 0], all_PF_NSGA5[:, 2], all_PF_NSGA5[:, 1], color=mcolors.to_rgba('#FFDD8E'), marker='v', s=100, edgecolor='k', alpha=1, linewidths=0.7, label='NSGA-II (5)', zorder=3)
    sc4 = ax.scatter(all_PF_MOBO5[:, 0], all_PF_MOBO5[:, 2], all_PF_MOBO5[:, 1], color=mcolors.to_rgba('#8FB4DC'), marker='s', s=100, edgecolor='k', alpha=1, linewidths=0.7, label='MOBO (5)', zorder=4)
    sc5 = ax.scatter(all_PF_XLO5[:, 0], all_PF_XLO5[:, 2], all_PF_XLO5[:, 1], color=mcolors.to_rgba('#AC99D2'), marker='*', s=190, edgecolor='k', alpha=1, linewidths=0.7, label='XLO (5)', zorder=5)
    ax.view_init(elev=20, azim=295)
    ax.set_xlabel('$D$', labelpad=15, fontsize=23, fontname='Arial')
    ax.set_ylabel('$W$', labelpad=15, fontsize=23, fontname='Arial')
    ax.set_zlabel('', labelpad=8)
    ax.text2D(-0.048, 0.44, '$\\alpha$', transform=ax.transAxes, fontsize=23, fontname='Arial', rotation=91, va='center', ha='center')
    ax.zaxis._axinfo['juggled'] = (1, 2, 0)
    axis3d.Axis._AXINFO['z']['tickdir'] = 1
    ax.tick_params(axis='both', labelsize=18, length=100, width=2.5)
    ax.tick_params(axis='x', pad=0)
    ax.tick_params(axis='y', pad=0)
    ax.tick_params(axis='z', pad=8)
    font_prop = FontProperties(family='Arial', size=23, weight='normal')
    legend_items = [Line2D([0], [0], marker='^', color=mcolors.to_rgba('#70CDBE'), linestyle='None', markersize=15, label='NSGA-II (55)', markeredgecolor='black', markeredgewidth=0.8), Line2D([0], [0], marker='o', color=mcolors.to_rgba('#F9B3AD'), linestyle='None', markersize=15, label='MOBO (55)', markeredgecolor='black', markeredgewidth=0.8), Line2D([0], [0], marker='v', color=mcolors.to_rgba('#FFDD8E'), linestyle='None', markersize=15, label='NSGA-II (5)', markeredgecolor='black', markeredgewidth=0.8), Line2D([0], [0], marker='s', color=mcolors.to_rgba('#8FB4DC'), linestyle='None', markersize=15, label='MOBO (5)', markeredgecolor='black', markeredgewidth=0.8), Line2D([0], [0], marker='*', color=mcolors.to_rgba('#AC99D2'), linestyle='None', markersize=20, label='XLO (5)', markeredgecolor='black', markeredgewidth=0.8)]
    legend = ax.legend(handles=legend_items, bbox_to_anchor=(1.41, 0.63), frameon=True, edgecolor='black', prop=font_prop, handletextpad=0.3, borderaxespad=0.3, labelspacing=0.3, markerscale=1.1)
    legend.get_frame().set_linewidth(2.5)
    fig.subplots_adjust(left=0.1, right=0.8, top=0.8, bottom=0.1)
    ax.grid(True, linestyle='--', linewidth=0.5, alpha=0.7)
    fig.subplots_adjust(right=0.7)
    return fig, locals()


def draw_e1(data_root):
    """Corridor / Algorithm convergence curve.py; original numerical and plotting operations."""
    root_dir = str(data_root / 'Corridor' / "Optimization")
    rhd_NSGA60 = []
    for i in range(10):
        rhd_NSGA60.append(load_npy(os.path.join(root_dir, 'NSGA60\\Results\\RHD-NSGA60-Corridor-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_NSGA60 = np.concatenate(rhd_NSGA60, axis=0)
    rhd_NSGA9 = []
    for i in range(10):
        rhd_NSGA9.append(load_npy(os.path.join(root_dir, 'NSGA9\\Results\\RHD-NSGA9-Corridor-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_NSGA9 = np.concatenate(rhd_NSGA9, axis=0)
    rhd_MOBO60 = []
    for i in range(10):
        rhd_MOBO60.append(load_npy(os.path.join(root_dir, 'MOBO60\\Results\\RHD-MOBO60-Corridor-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_MOBO60 = np.concatenate(rhd_MOBO60, axis=0)
    rhd_MOBO9 = []
    for i in range(10):
        rhd_MOBO9.append(load_npy(os.path.join(root_dir, 'MOBO9\\Results\\RHD-MOBO9-Corridor-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_TSO9 = np.concatenate(rhd_MOBO9, axis=0)
    rhd_UniMOBO9 = []
    for i in range(10):
        rhd_UniMOBO9.append(load_npy(os.path.join(root_dir, 'XLO\\Results\\RHD-XLO-Corridor-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_UniMOBO9 = np.concatenate(rhd_UniMOBO9, axis=0)
    index_MOBO60 = np.arange(RHD_MOBO60.shape[1])
    index_NB9 = np.arange(RHD_TSO9.shape[1])
    index_NSGA60 = np.arange(RHD_NSGA60.shape[1]) * 10
    index_NSGA9 = np.arange(RHD_NSGA9.shape[1]) * 10
    index_UniMOBO9 = np.arange(RHD_UniMOBO9.shape[1]) - 20
    std_RHD_MOBO60 = np.std(RHD_MOBO60, axis=0)
    std_RHD_NB9 = np.std(RHD_TSO9, axis=0)
    std_RHD_NSGA60 = np.std(RHD_NSGA60, axis=0)
    std_RHD_NSGA9 = np.std(RHD_NSGA9, axis=0)
    std_RHD_UniMOBO9 = np.std(RHD_UniMOBO9, axis=0)
    fig = plt.figure(figsize=(12, 8))
    bax = brokenaxes(xlims=((0, 0), (180, 500)), width_ratios=[1e-05, 1000], hspace=0.03, despine=True, d=0)
    line1 = bax.plot(index_NSGA60 + 200, np.mean(RHD_NSGA60, axis=0), linestyle='-', color=mcolors.to_rgba('#70CDBE'), label='NSGA-II (60)', linewidth=MEAN_LINEWIDTH, zorder=6)
    line2 = bax.plot(index_MOBO60 + 200, np.mean(RHD_MOBO60, axis=0), linestyle='-', color=mcolors.to_rgba('#F9B3AD'), label='MOBO (60)', linewidth=MEAN_LINEWIDTH, zorder=7)
    line3 = bax.plot(index_NSGA9 + 200, np.mean(RHD_NSGA9, axis=0), linestyle='-', color=mcolors.to_rgba('#FFDD8E'), label='NSGA-II (9)', linewidth=MEAN_LINEWIDTH, zorder=8)
    line4 = bax.plot(index_NB9 + 200, np.mean(RHD_TSO9, axis=0), linestyle='-', color=mcolors.to_rgba('#8FB4DC'), label='MOBO (9)', linewidth=MEAN_LINEWIDTH, zorder=9)
    line5 = bax.plot(index_UniMOBO9 + 200, np.mean(RHD_UniMOBO9, axis=0), linestyle='-', color=mcolors.to_rgba('#AC99D2'), label='XLO (9)', linewidth=MEAN_LINEWIDTH, zorder=10)
    bax.fill_between(index_NSGA60 + 200, np.mean(RHD_NSGA60, axis=0) - std_RHD_NSGA60, np.mean(RHD_NSGA60, axis=0) + std_RHD_NSGA60, color=mcolors.to_rgba('#70CDBE'), alpha=0.2, zorder=2)
    bax.fill_between(index_MOBO60 + 200, np.mean(RHD_MOBO60, axis=0) - std_RHD_MOBO60, np.mean(RHD_MOBO60, axis=0) + std_RHD_MOBO60, color=mcolors.to_rgba('#F9B3AD'), alpha=0.2, zorder=3)
    bax.fill_between(index_NSGA9 + 200, np.mean(RHD_NSGA9, axis=0) - std_RHD_NSGA9, np.mean(RHD_NSGA9, axis=0) + std_RHD_NSGA9, color=mcolors.to_rgba('#FFDD8E'), alpha=0.2, zorder=1)
    bax.fill_between(index_NB9 + 200, np.mean(RHD_TSO9, axis=0) - std_RHD_NB9, np.mean(RHD_TSO9, axis=0) + std_RHD_NB9, color=mcolors.to_rgba('#8FB4DC'), alpha=0.2, zorder=4)
    bax.fill_between(index_UniMOBO9 + 200, np.mean(RHD_UniMOBO9, axis=0) - std_RHD_UniMOBO9, np.mean(RHD_UniMOBO9, axis=0) + std_RHD_UniMOBO9, color=mcolors.to_rgba('#AC99D2'), alpha=0.2, zorder=5)
    bax.set_xlabel('Number of sample point evaluations', fontsize=28, labelpad=35, fontname='Arial')
    bax.set_ylabel('Relative hypervolume ratio', fontsize=28, labelpad=72, fontname='Arial')
    bax.tick_params(axis='both', labelsize=22, length=8, width=2.5)
    for ax in bax.axs:
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.spines['left'].set_linewidth(2.5)
        ax.spines['bottom'].set_linewidth(2.5)
    font_prop = FontProperties(family='Arial', size=28, weight='normal')
    legend = bax.legend(loc='upper right', frameon=True, edgecolor='black', prop=font_prop, handlelength=3, handletextpad=0.8, borderaxespad=0.3, labelspacing=0.3, markerscale=1.3)
    legend.get_frame().set_linewidth(2.5)
    plt.subplots_adjust(right=0.975)
    bax.axs[0].yaxis.set_major_locator(MultipleLocator(0.005))
    bax.axs[1].yaxis.set_major_locator(MultipleLocator(0.005))
    return fig, locals()


def draw_e2(data_root):
    """Corridor / Pareto front.py; original numerical and plotting operations."""
    root_dir = str(data_root / 'Corridor' / "Optimization")
    PF_NSGA60 = []
    for j in range(10):
        PF_NSGA60.append(load_npy(os.path.join(root_dir, 'NSGA60\\Results\\PF-NSGA60-Corridor-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_NSGA60 = np.concatenate(PF_NSGA60, axis=0)
    PF_NSGA9 = []
    for j in range(10):
        PF_NSGA9.append(load_npy(os.path.join(root_dir, 'NSGA9\\Results\\PF-NSGA9-Corridor-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_NSGA9 = np.concatenate(PF_NSGA9, axis=0)
    PF_MOBO60 = []
    for i in range(10):
        PF_MOBO60.append(load_npy(os.path.join(root_dir, 'MOBO60\\Results\\PF-MOBO60-Corridor-repetition-' + str(i) + '.npy'), root_dir))
    all_PF_MOBO60 = np.concatenate(PF_MOBO60, axis=0)
    PF_MOBO9 = []
    for i in range(10):
        PF_MOBO9.append(load_npy(os.path.join(root_dir, 'MOBO9\\Results\\PF-MOBO9-Corridor-repetition-' + str(i) + '.npy'), root_dir))
    all_PF_MOBO9 = np.concatenate(PF_MOBO9, axis=0)
    PF_XLO9 = []
    for i in range(10):
        PF_XLO9.append(load_npy(os.path.join(root_dir, 'XLO\\Results\\PF-XLO-Corridor-repetition-' + str(i) + '.npy'), root_dir))
    all_PF_XLO9 = np.concatenate(PF_XLO9, axis=0)
    all_PF_NSGA60 = np.unique(all_PF_NSGA60, axis=0)
    all_PF_MOBO60 = np.unique(all_PF_MOBO60, axis=0)
    all_PF_NSGA9 = np.unique(all_PF_NSGA9, axis=0)
    all_PF_MOBO9 = np.unique(all_PF_MOBO9, axis=0)
    all_PF_XLO9 = np.unique(all_PF_XLO9, axis=0)
    fig = plt.figure(figsize=(12, 10))
    ax = fig.add_subplot(111, projection='3d')
    norm = plt.Normalize(vmin=min(min(all_PF_NSGA60[:, 1]), min(all_PF_MOBO60[:, 1]), min(all_PF_NSGA9[:, 1]), min(all_PF_MOBO9[:, 1]), min(all_PF_XLO9[:, 1])), vmax=max(max(all_PF_NSGA60[:, 1]), max(all_PF_MOBO60[:, 1]), max(all_PF_NSGA9[:, 1]), max(all_PF_MOBO9[:, 1]), max(all_PF_XLO9[:, 1])))
    color_list = ['#FFDD8E', '#70CDBE', '#8FB4DC', '#AC99D2']
    cmap = mcolors.LinearSegmentedColormap.from_list('custom_gradient', color_list, N=256)
    sc1 = ax.scatter(all_PF_NSGA60[:, 1], all_PF_NSGA60[:, 2], all_PF_NSGA60[:, 3], c=all_PF_NSGA60[:, 0], cmap=cmap, marker='^', s=100, edgecolor='k', alpha=1, linewidths=0.7, label='NSGA-II (100)', zorder=1)
    sc2 = ax.scatter(all_PF_MOBO60[:, 1], all_PF_MOBO60[:, 2], all_PF_MOBO60[:, 3], c=all_PF_MOBO60[:, 0], cmap=cmap, marker='o', s=100, edgecolor='k', alpha=1, linewidths=0.7, label='MOBO (100)', zorder=1)
    sc3 = ax.scatter(all_PF_NSGA9[:, 1], all_PF_NSGA9[:, 2], all_PF_NSGA9[:, 3], c=all_PF_NSGA9[:, 0], cmap=cmap, marker='v', s=100, edgecolor='k', alpha=1, linewidths=0.7, label='NSGA-II (9)', zorder=1)
    sc4 = ax.scatter(all_PF_MOBO9[:, 1], all_PF_MOBO9[:, 2], all_PF_MOBO9[:, 3], c=all_PF_MOBO9[:, 0], cmap=cmap, marker='s', s=100, edgecolor='k', alpha=1, linewidths=0.7, label='MOBO (9)', zorder=1)
    sc5 = ax.scatter(all_PF_XLO9[:, 1], all_PF_XLO9[:, 2], all_PF_XLO9[:, 3], c=all_PF_XLO9[:, 0], cmap=cmap, marker='*', s=190, edgecolor='k', alpha=1, linewidths=0.7, label='XLO (9)', zorder=5)
    ax.view_init(elev=20, azim=210)
    ax.set_xlabel('$\\mathrm{WMAPE(\\mathbf{v})}$', labelpad=15, fontsize=23, fontname='Arial')
    ax.set_ylabel('$\\mathrm{WMAPE(\\mathbf{t})}$', labelpad=15, fontsize=23, fontname='Arial')
    ax.text2D(-0.065, 0.45, '$\\mathrm{WMAPE(\\mathbf{l})}$', transform=ax.transAxes, fontsize=23, fontname='Arial', rotation=91, va='center', ha='center')
    ax.tick_params(axis='both', labelsize=18, length=100, width=2.5)
    ax.tick_params(axis='x', pad=0)
    ax.tick_params(axis='y', pad=0)
    ax.tick_params(axis='z', pad=8)
    font_prop = FontProperties(family='Arial', size=23, weight='normal')
    legend_items = [Line2D([0], [0], marker='^', color='black', linestyle='None', markersize=15, label='NSGA-II (60)'), Line2D([0], [0], marker='o', color='black', linestyle='None', markersize=15, label='MOBO (60)'), Line2D([0], [0], marker='v', color='black', linestyle='None', markersize=15, label='NSGA-II (9)'), Line2D([0], [0], marker='s', color='black', linestyle='None', markersize=15, label='MOBO (9)'), Line2D([0], [0], marker='*', color='black', linestyle='None', markersize=20, label='XLO (9)')]
    legend = ax.legend(handles=legend_items, bbox_to_anchor=(1.42, 0.87), frameon=True, edgecolor='black', prop=font_prop, handletextpad=0.3, borderaxespad=0.3, labelspacing=0.3, markerscale=1.1)
    legend.get_frame().set_linewidth(2.5)
    fig.subplots_adjust(left=0.1, right=0.8, top=0.8, bottom=0.1)
    cbar = plt.colorbar(sc5, ax=ax, shrink=0.4, aspect=8, pad=0.02)
    cbar.outline.set_linewidth(1)
    cbar.ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
    cb_tick_font = FontProperties(family='Arial', size=18, weight='normal')
    cbar.ax.tick_params(width=2, length=10)
    for tick in cbar.ax.get_yticklabels():
        tick.set_fontproperties(cb_tick_font)
    cbar.set_label('$\\mathrm{WMAPE(\\mathbf{q})}$', labelpad=-50, y=-0.05, rotation=360, fontsize=23)
    cbar.ax.set_position([0.78, 0.172, 0.88, 0.29])
    ax.grid(True, linestyle='--', linewidth=0.5, alpha=0.7)
    return fig, locals()


def draw_f1(data_root):
    """WFG3 / Algorithm convergence curve.py; original numerical and plotting operations."""
    root_dir = str(data_root / 'WFG3' / "Optimization")
    rhd_EIM100 = []
    for i in [0, 1, 3, 4, 5, 6, 7, 9]:
        rhd_EIM100.append(load_npy(os.path.join(root_dir, 'MOBO100\\Results\\RHD-MOBO100-WFG3-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_EIM100 = np.concatenate(rhd_EIM100, axis=0)
    rhd_NSGA100 = []
    for i in range(10):
        rhd_NSGA100.append(load_npy(os.path.join(root_dir, 'NSGA100\\Results\\RHD-NSGA100-WFG3-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_NSGA100 = np.concatenate(rhd_NSGA100, axis=0)
    rhd_NSGA4 = []
    for i in range(10):
        rhd_NSGA4.append(load_npy(os.path.join(root_dir, 'NSGA4\\Results\\RHD-NSGA4-WFG3-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_NSGA4 = np.concatenate(rhd_NSGA4, axis=0)
    rhd_TSO4 = []
    for i in range(10):
        rhd_TSO4.append(load_npy(os.path.join(root_dir, 'MOBO4\\Results\\RHD-MOBO4-WFG3-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_NB4 = np.concatenate(rhd_TSO4, axis=0)
    rhd_XLO4 = []
    for i in range(10):
        rhd_XLO4.append(load_npy(os.path.join(root_dir, 'XLO\\Results\\RHD-XLO-WFG3-repetition-' + str(i) + '.npy'), root_dir).reshape(1, -1))
    RHD_XLO4 = np.concatenate(rhd_XLO4, axis=0)
    index_EIM100 = np.arange(RHD_EIM100.shape[1])
    index_NB4 = np.arange(RHD_NB4.shape[1])
    index_NSGA100 = np.arange(RHD_NSGA100.shape[1]) * 10
    index_NSGA4 = np.arange(RHD_NSGA4.shape[1]) * 10
    index_XLO4 = np.arange(RHD_XLO4.shape[1]) - 10
    std_RHD_EIM100 = np.std(RHD_EIM100, axis=0)
    std_RHD_NB4 = np.std(RHD_NB4, axis=0)
    std_RHD_NSGA100 = np.std(RHD_NSGA100, axis=0)
    std_RHD_NSGA4 = np.std(RHD_NSGA4, axis=0)
    std_RHD_XLO4 = np.std(RHD_XLO4, axis=0)
    fig = plt.figure(figsize=(12, 8))
    bax = brokenaxes(xlims=((0, 0), (400, 1000)), width_ratios=[1e-05, 1000], hspace=0.03, despine=True, d=0)
    line1 = bax.plot(index_NSGA100 + 410, np.mean(RHD_NSGA100, axis=0), linestyle='-', color=mcolors.to_rgba('#70CDBE'), label='NSGA-II (100)', linewidth=MEAN_LINEWIDTH, zorder=6)
    line2 = bax.plot(index_EIM100 + 410, np.mean(RHD_EIM100, axis=0), linestyle='-', color=mcolors.to_rgba('#F9B3AD'), label='MOBO (100)', linewidth=MEAN_LINEWIDTH, zorder=7)
    line3 = bax.plot(index_NSGA4 + 410, np.mean(RHD_NSGA4, axis=0), linestyle='-', color=mcolors.to_rgba('#FFDD8E'), label='NSGA-II (4)', linewidth=MEAN_LINEWIDTH, zorder=8)
    line4 = bax.plot(index_NB4 + 410, np.mean(RHD_NB4, axis=0), linestyle='-', color=mcolors.to_rgba('#8FB4DC'), label='MOBO (4)', linewidth=MEAN_LINEWIDTH, zorder=9)
    line5 = bax.plot(index_XLO4 + 410, np.mean(RHD_XLO4, axis=0), linestyle='-', color=mcolors.to_rgba('#AC99D2'), label='XLO (4)', linewidth=MEAN_LINEWIDTH, zorder=10)
    bax.fill_between(index_NSGA100 + 410, np.mean(RHD_NSGA100, axis=0) - std_RHD_NSGA100, np.mean(RHD_NSGA100, axis=0) + std_RHD_NSGA100, color=mcolors.to_rgba('#70CDBE'), alpha=0.2, zorder=2)
    bax.fill_between(index_EIM100 + 410, np.mean(RHD_EIM100, axis=0) - std_RHD_EIM100, np.mean(RHD_EIM100, axis=0) + std_RHD_EIM100, color=mcolors.to_rgba('#F9B3AD'), alpha=0.2, zorder=3)
    bax.fill_between(index_NSGA4 + 410, np.mean(RHD_NSGA4, axis=0) - std_RHD_NSGA4, np.mean(RHD_NSGA4, axis=0) + std_RHD_NSGA4, color=mcolors.to_rgba('#FFDD8E'), alpha=0.2, zorder=1)
    bax.fill_between(index_NB4 + 410, np.mean(RHD_NB4, axis=0) - std_RHD_NB4, np.mean(RHD_NB4, axis=0) + std_RHD_NB4, color=mcolors.to_rgba('#8FB4DC'), alpha=0.2, zorder=4)
    bax.fill_between(index_XLO4 + 410, np.mean(RHD_XLO4, axis=0) - std_RHD_XLO4, np.mean(RHD_XLO4, axis=0) + std_RHD_XLO4, color=mcolors.to_rgba('#AC99D2'), alpha=0.2, zorder=5)
    bax.set_xlabel('Number of sample point evaluations', fontsize=28, labelpad=35, fontname='Arial')
    bax.set_ylabel('Relative hypervolume ratio', fontsize=28, labelpad=65, fontname='Arial')
    bax.tick_params(axis='both', labelsize=22, length=8, width=2.5)
    for ax in bax.axs:
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.spines['left'].set_linewidth(2.5)
        ax.spines['bottom'].set_linewidth(2.5)
    font_prop = FontProperties(family='Arial', size=28, weight='normal')
    legend = bax.legend(bbox_to_anchor=(1, 0.85), frameon=True, edgecolor='black', prop=font_prop, handlelength=3, handletextpad=0.8, borderaxespad=0.3, labelspacing=0.3, markerscale=1.3)
    legend.get_frame().set_linewidth(2.5)
    plt.subplots_adjust(right=0.96)
    return fig, locals()


def draw_f2(data_root):
    """WFG3 / Pareto front.py; original numerical and plotting operations."""
    root_dir = str(data_root / 'WFG3' / "Optimization")
    def nsga2_elite_selection(F, k):
        if not hasattr(creator, 'FitnessMulti'):
            creator.create('FitnessMulti', base.Fitness, weights=(-1.0,) * F.shape[1])
        if not hasattr(creator, 'Individual'):
            creator.create('Individual', list, fitness=creator.FitnessMulti)
        pop = []
        for i in range(len(F)):
            ind = creator.Individual([])
            ind.fitness.values = tuple(F[i])
            pop.append(ind)
        elite = tools.selNSGA2(pop, k=k)
        elite_F = np.array([ind.fitness.values for ind in elite])
        return elite_F
    PF_NSGA100 = []
    for j in range(10):
        PF_NSGA100.append(load_npy(os.path.join(root_dir, 'NSGA100\\Results\\PF-NSGA100-WFG3-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_NSGA100 = np.concatenate(PF_NSGA100, axis=0)
    PF_MOBO100 = []
    for i in [0, 1, 3, 4, 5, 6, 7, 9]:
        PF_MOBO100.append(load_npy(os.path.join(root_dir, 'MOBO100\\Results\\PF-MOBO100-WFG3-repetition-' + str(i) + '.npy'), root_dir))
    all_PF_MOBO100 = np.concatenate(PF_MOBO100, axis=0)
    PF_NSGA4 = []
    for j in range(10):
        PF_NSGA4.append(load_npy(os.path.join(root_dir, 'NSGA4\\Results\\PF-NSGA4-WFG3-repetition-' + str(j) + '.npy'), root_dir))
    all_PF_NSGA4 = np.concatenate(PF_NSGA4, axis=0)
    PF_MOBO4 = []
    for i in range(10):
        PF_MOBO4.append(load_npy('MOBO4\\Results\\PF-MOBO4-WFG3-repetition-' + str(i) + '.npy', root_dir))
    all_PF_MOBO4 = np.concatenate(PF_MOBO4, axis=0)
    PF_XLO4 = []
    for i in range(10):
        PF_XLO4.append(load_npy('XLO\\Results\\PF-XLO-WFG3-repetition-' + str(i) + '.npy', root_dir))
    all_PF_XLO4 = np.concatenate(PF_XLO4, axis=0)
    all_PF_NSGA100 = np.unique(all_PF_NSGA100, axis=0)
    all_PF_NSGA4 = np.unique(all_PF_NSGA4, axis=0)
    all_PF_MOBO100 = np.unique(all_PF_MOBO100, axis=0)
    all_PF_MOBO4 = np.unique(all_PF_MOBO4, axis=0)
    all_PF_XLO4 = np.unique(all_PF_XLO4, axis=0)
    all_PF_MOBO100 = nsga2_elite_selection(all_PF_MOBO100, 100)
    all_PF_NSGA100 = nsga2_elite_selection(all_PF_NSGA100, 100)
    all_PF_MOBO4 = nsga2_elite_selection(all_PF_MOBO4, 100)
    all_PF_XLO4 = nsga2_elite_selection(all_PF_XLO4, 100)
    fig = plt.figure(figsize=(12, 10))
    fig.subplots_adjust(right=0.8)
    ax = fig.add_subplot(111, projection='3d')
    norm = plt.Normalize(vmin=min(min(all_PF_NSGA100[:, -1]), min(all_PF_NSGA4[:, -1]), min(all_PF_MOBO4[:, -1]), min(all_PF_XLO4[:, -1])), vmax=max(max(all_PF_NSGA100[:, -1]), max(all_PF_NSGA4[:, -1]), max(all_PF_MOBO4[:, -1]), max(all_PF_XLO4[:, -1])))
    color_list = ['#FFDD8E', '#70CDBE', '#8FB4DC', '#AC99D2']
    cmap = mcolors.LinearSegmentedColormap.from_list('custom_gradient', color_list, N=256)
    all_sizes = np.hstack((all_PF_NSGA100[:, 4], all_PF_NSGA4[:, 4], all_PF_MOBO100[:, 4], all_PF_MOBO4[:, 4], all_PF_XLO4[:, 4]))
    size_scale = 75
    sc1 = ax.scatter(all_PF_NSGA100[:, 0], all_PF_NSGA100[:, 1], all_PF_NSGA100[:, 2], c=all_PF_NSGA100[:, 3], cmap=cmap, marker='^', s=size_scale * all_PF_NSGA100[:, 4], edgecolor='k', alpha=1, linewidths=0.5, label='NSGA-II (100)', zorder=1)
    sc2 = ax.scatter(all_PF_MOBO100[:, 0], all_PF_MOBO100[:, 1], all_PF_MOBO100[:, 2], c=all_PF_MOBO100[:, 3], cmap=cmap, marker='o', s=size_scale * all_PF_MOBO100[:, 4], edgecolor='k', alpha=1, linewidths=0.5, label='MOBO (100)', zorder=2)
    sc3 = ax.scatter(all_PF_NSGA4[:, 0], all_PF_NSGA4[:, 1], all_PF_NSGA4[:, 2], c=all_PF_NSGA4[:, 3], cmap=cmap, marker='v', s=size_scale * all_PF_NSGA4[:, 4], edgecolor='k', alpha=1, linewidths=0.5, label='NSGA-II (4)', zorder=3)
    sc4 = ax.scatter(all_PF_MOBO4[:, 0], all_PF_MOBO4[:, 1], all_PF_MOBO4[:, 2], c=all_PF_MOBO4[:, 3], cmap=cmap, marker='s', s=size_scale * all_PF_MOBO4[:, 4], edgecolor='k', alpha=1, linewidths=0.5, label='MOBO (4)', zorder=4)
    sc5 = ax.scatter(all_PF_XLO4[:, 0], all_PF_XLO4[:, 1], all_PF_XLO4[:, 2], c=all_PF_XLO4[:, 3], cmap=cmap, marker='*', s=size_scale * all_PF_XLO4[:, 4], edgecolor='k', alpha=1, linewidths=0.5, label='XLO (4)', zorder=5)
    ax.view_init(elev=20, azim=300)
    ax.set_xlabel('Objective 1', labelpad=12, fontsize=23, fontname='Arial')
    ax.set_ylabel('Objective 2', labelpad=12, fontsize=23, fontname='Arial')
    ax.text2D(-0.018, 0.47, 'Objective 3', transform=ax.transAxes, fontsize=23, fontname='Arial', rotation=91, va='center', ha='center')
    ax.zaxis._axinfo['juggled'] = (1, 2, 0)
    axis3d.Axis._AXINFO['z']['tickdir'] = 1
    ax.tick_params(axis='both', labelsize=18, length=6, width=2.5)
    ax.tick_params(axis='x', pad=0)
    ax.tick_params(axis='y', pad=0)
    ax.tick_params(axis='z', pad=3)
    font_prop = FontProperties(family='Arial', size=23, weight='normal')
    legend_items = [Line2D([0], [0], marker='^', color='black', linestyle='None', markersize=15, label='NSGA-II (100)'), Line2D([0], [0], marker='o', color='black', linestyle='None', markersize=15, label='MOBO (100)'), Line2D([0], [0], marker='v', color='black', linestyle='None', markersize=15, label='NSGA-II (4)'), Line2D([0], [0], marker='s', color='black', linestyle='None', markersize=15, label='MOBO (4)'), Line2D([0], [0], marker='*', color='black', linestyle='None', markersize=20, label='XLO (4)')]
    legend = ax.legend(handles=legend_items, bbox_to_anchor=(1.47, 0.85), frameon=True, edgecolor='black', prop=font_prop, handletextpad=0.3, borderaxespad=0.3, labelspacing=0.3, markerscale=1.1)
    legend.get_frame().set_linewidth(2.5)
    ax.add_artist(legend)
    cbar = plt.colorbar(sc1, ax=ax, shrink=0.5, aspect=8, pad=0.02)
    cbar.ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
    cbar.outline.set_linewidth(1)
    cb_tick_font = FontProperties(family='Arial', size=18, weight='normal')
    cb_label_font = FontProperties(family='Arial', size=23, weight='normal')
    cbar.ax.tick_params(width=2, length=10)
    for tick in cbar.ax.get_yticklabels():
        tick.set_fontproperties(cb_tick_font)
    cbar.ax.set_ylabel('Objective\n4', fontproperties=cb_label_font, rotation=0, labelpad=-50)
    cbar.ax.yaxis.set_label_coords(0.75, -0.05)
    cbar.ax.set_position([0.73, 0.24, 0.4, 0.25])
    legend_ax = fig.add_axes([0.75, 0.24, 0.2, 0.24])
    legend_ax.axis('off')
    all_sizes = np.sort(all_sizes)
    selected_sizes = all_sizes[[-1, 388, 296, 204, 112, 20]]
    font_size = 18
    legend_ax.scatter(0.3, 1, s=size_scale * selected_sizes[0], marker='*', color='black', edgecolor='k', clip_on=False)
    legend_ax.text(0.305, 1, f'{selected_sizes[0]:.1f}', va='center', fontsize=font_size)
    legend_ax.scatter(0.3, 0.9, s=size_scale * selected_sizes[1], marker='*', color='black', edgecolor='k')
    legend_ax.text(0.305, 0.9, f'{selected_sizes[1]:.1f}', va='center', fontsize=font_size)
    legend_ax.scatter(0.3, 0.8, s=size_scale * selected_sizes[2], marker='*', color='black', edgecolor='k')
    legend_ax.text(0.305, 0.8, f'{selected_sizes[2]:.1f}', va='center', fontsize=font_size)
    legend_ax.scatter(0.3, 0.7, s=size_scale * selected_sizes[3], marker='*', color='black', edgecolor='k')
    legend_ax.text(0.305, 0.7, f'{selected_sizes[3]:.1f}', va='center', fontsize=font_size)
    legend_ax.scatter(0.3, 0.6, s=size_scale * selected_sizes[4], marker='*', color='black', edgecolor='k')
    legend_ax.text(0.305, 0.6, f'{selected_sizes[4]:.1f}', va='center', fontsize=font_size)
    legend_ax.scatter(0.3, 0.5, s=size_scale * selected_sizes[5], marker='*', color='black', edgecolor='k')
    legend_ax.text(0.305, 0.5, f'{selected_sizes[5]:.1f}', va='center', fontsize=font_size)
    legend_ax.text(0.305, 0.314, 'Objective \n 5', fontsize=23, ha='center', fontname='Arial')
    ax.grid(True, linestyle='--', linewidth=0.5, alpha=0.7)
    return fig, locals()

SOURCE_PROVENANCE = [{'panel': 'a1', 'path': 'Malaria/Optimization/Algorithm convergence curve.py', 'sha256': '2b142c11ec5433fb8817a4b75347508bb6b9309e71f1efda804df896475fa759'}, {'panel': 'a2', 'path': 'Malaria/Optimization/Pareto front.py', 'sha256': '42dc479e7be2040877ce1465fbe3f1f71663b8d2fb83f79dddcf63a804b90dd8'}, {'panel': 'b1', 'path': 'Junction/Optimization/Algorithm convergence curve.py', 'sha256': '998653b04604bd3330d3f88907a4b1fb9cc3d4844e3f856a18d3da2551a30ca3'}, {'panel': 'b2', 'path': 'Junction/Optimization/Pareto front.py', 'sha256': '98738ea7f7fe87a74bb0ffcbf0c0d44c281130ce2d415f25b030b92945287508'}, {'panel': 'c1', 'path': 'Reactor/Optimization/Algorithm convergence curve.py', 'sha256': 'a8acbf0db10a2691b7356a789ec690e8b3c35a5982720a3bad0e6e87d4333021'}, {'panel': 'c2', 'path': 'Reactor/Optimization/Pareto front.py', 'sha256': '2b159132c1094558fd9f90dfaa13ffc425675c813ca13565dc83ae9ec0424523'}, {'panel': 'd1', 'path': 'Aircraft/Optimization/Algorithm convergence curve.py', 'sha256': 'e8397294b3174744a6e791a260925c0abd14d6d45067ff65b9061ca68bf52dad'}, {'panel': 'd2', 'path': 'Aircraft/Optimization/Pareto front.py', 'sha256': '03a28232e26318190aabba39cc67c23883ace222c8121b0d6b7188d4c95c484f'}, {'panel': 'e1', 'path': 'Corridor/Optimization/Algorithm convergence curve.py', 'sha256': 'cea34a0e05be3919d5f028565aeac1b528c5f993612c6bf470654a57c703113d'}, {'panel': 'e2', 'path': 'Corridor/Optimization/Pareto front.py', 'sha256': '4874e5175456669934362226d5bfd9f7c8451808fcff6e516544283496963716'}, {'panel': 'f1', 'path': 'WFG3/Optimization/Algorithm convergence curve.py', 'sha256': 'a57a51f4696a82e35113ac7fca8708d99a7822eba208f0a0edec6d30506c0808'}, {'panel': 'f2', 'path': 'WFG3/Optimization/Pareto front.py', 'sha256': '758dca65f8da97ca140f75d3a7bee40fcda52313ff2fd3259fb4d8a60bf14197'}]


def load_npy(path, root_dir):
    path = Path(str(path).replace('\\', '/'))
    if not path.is_absolute():
        path = Path(root_dir) / path
    path = path.resolve()
    a = np.load(path, allow_pickle=False)
    if not np.isfinite(a).all():
        raise ValueError(f'Nonfinite data: {path}')
    INPUT_FILES[str(path)] = dict(shape=list(a.shape),
        sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    return a


def font_setup(output):
    """Register local Office fonts if present; no font is copied into the code."""
    from matplotlib import font_manager
    from fontTools.ttLib import TTCollection
    collection = Path('/Applications/Microsoft PowerPoint.app/Contents/Resources/DFonts/Cambria.ttc')
    if collection.is_file():
        for font in TTCollection(str(collection)).fonts:
            names = [n.toUnicode() for n in font['name'].names if n.nameID in (1, 4, 6)]
            if any('Math' in n for n in names):
                dest = output / 'font_cache' / 'CambriaMath.ttf'
                dest.parent.mkdir(exist_ok=True)
                font.save(str(dest))
                font_manager.fontManager.addfont(str(dest))
    matplotlib.rcdefaults()
    plt.rcParams.update({'svg.fonttype': 'path', 'pdf.fonttype': 42,
                         'savefig.facecolor': 'white'})


def prepare_vectors(fig, panel):
    # Numeric axes bounds measured from the two 14x8-in panels in the PPT.
    # Their saved tight-layout result is retained across font-metric changes.
    if panel in ('a2', 'c2'):
        x0, y0, x1, y1 = ((98.036,10.8,997.2,493.3) if panel == 'a2'
                          else (94.94,10.8,997.2,495.46))
        fig.axes[0].set_position([x0/1008,1-y1/576,(x1-x0)/1008,(y1-y0)/576])
    # Gradients are native vector quadrilaterals, not rasterized colorbar images.
    for ax in fig.axes:
        for c in ax.collections:
            c.set_rasterized(False)
    fig.canvas.draw()


def emphasize_xlo(ax, legend):
    """Give XLO a foreground outline while retaining the color and size data."""
    clouds = list(ax.collections)
    xlo, = (cloud for cloud in clouds if cloud.get_label().startswith('XLO ('))
    if ax.name == '3d':
        # The initial draw assigned depth-based zorders. Preserve those orders
        # for the comparison series and raise only the XLO collection.
        ax.computed_zorder = False
    xlo.set_zorder(max(cloud.get_zorder() for cloud in clouds)+1)
    xlo.set_edgecolor(XLO_OUTLINE)
    xlo.set_linewidth(XLO_OUTLINE_WIDTH_PT)
    xlo.set_gid('pareto_xlo')
    for index, cloud in enumerate(clouds):
        if cloud is not xlo:
            cloud.set_alpha(COMPARISON_MARKER_ALPHA)
            cloud.set_gid(f'pareto_comparison_{index}')

    legend.set_zorder(max(legend.get_zorder(), xlo.get_zorder()+1))
    for label, handle in zip(legend.get_texts(), legend.legend_handles):
        if label.get_text().startswith('XLO ('):
            label.set_color('black')
            label.set_weight('bold')
            if isinstance(handle, Line2D):
                handle.set_markeredgecolor(XLO_OUTLINE)
                handle.set_markeredgewidth(XLO_OUTLINE_WIDTH_PT)
                if xlo.get_array() is not None:
                    handle.set_markerfacecolor('white')
            else:
                handle.set_edgecolor(XLO_OUTLINE)
                handle.set_linewidth(XLO_OUTLINE_WIDTH_PT)
        else:
            handle.set_alpha(COMPARISON_MARKER_ALPHA)


def star_edge_distance(path, direction, size):
    """Return the distance to the star boundary along a display-space ray."""
    vertices = path.vertices[:-1]*np.sqrt(size)
    edges = np.roll(vertices, -1, axis=0) - vertices
    denominator = np.cross(direction, edges)
    usable = np.abs(denominator) > 1e-10
    ray_distance = np.cross(vertices[usable], edges[usable])/denominator[usable]
    along_edge = np.cross(vertices[usable], direction)/denominator[usable]
    return ray_distance[(ray_distance > 0) & (along_edge >= 0) & (along_edge <= 1)].min()


def add_lower_bounds_guide(panel, namespace, xy, visible):
    """Draw from a nearby visible XLO star with room for the arrowhead."""
    from mpl_toolkits.mplot3d import proj3d

    ax = namespace['ax']
    _, _, reduced_dimension = SYSTEMS[ord(panel[0])-97]
    objectives = namespace[f'all_PF_XLO{reduced_dimension}']
    if ax.name == '3d':
        columns = {'b2': (0, 1, 2), 'd2': (0, 2, 1), 'e2': (1, 2, 3),
                   'f2': (0, 1, 2)}[panel]
        x, y, _ = proj3d.proj_transform(*objectives[:, columns].T, ax.get_proj())
        projected = np.column_stack((x, y))
    else:
        projected = objectives[:, :2]

    scale = 72/ax.figure.dpi
    starts = ax.transData.transform(projected)*scale
    target = ax.transData.transform(xy)*scale
    delta = target - starts
    distance = np.linalg.norm(delta, axis=1)
    star, = (cloud for cloud in ax.collections if cloud.get_gid() == 'pareto_xlo')
    sizes = np.broadcast_to(namespace['size_scale']*objectives[:, 4]
                            if panel == 'f2' else star.get_sizes()[0], distance.shape)
    start_gap = 0.52*np.sqrt(sizes) + 7.5
    diamond_radius = AXIS_MINIMA_MARKER_SIZE_PT/np.sqrt(2)
    # The visible radius of the diamond depends on the direction of approach.
    diamond_edge = diamond_radius * np.divide(distance, np.abs(delta).sum(axis=1),
                                               out=np.ones_like(distance), where=distance > 0)
    end_gap = diamond_edge + 8.5
    sx, sy = starts[:, 0], ax.figure.get_figheight()*72 - starts[:, 1]
    if panel in ('e2', 'f2'):
        indices = np.flatnonzero((sx >= visible[0]) & (sx <= visible[2])
                                 & (sy >= visible[1]) & (sy <= visible[3]) & (distance > 0))
        index = indices[np.argmin(distance[indices])]
        direction = delta[index]/distance[index]
        star_edge = star_edge_distance(star.get_paths()[0], direction, sizes[index])
        star_edge += XLO_OUTLINE_WIDTH_PT/2
        diamond_outer_edge = diamond_edge[index] + 3.2/2
        open_space = distance[index] - star_edge - diamond_outer_edge
        end_padding = min(3.5, 0.20*open_space)
        shaft_room = open_space - 2*end_padding
        shrink_a = star_edge + end_padding
        shrink_b = diamond_outer_edge + end_padding
        line_width = min(2.65, 0.20*open_space)
        arrowhead = min(20, 1.45*shaft_room)
    else:
        candidates = ((sx >= visible[0]+start_gap) & (sx <= visible[2]-start_gap)
                      & (sy >= visible[1]+start_gap) & (sy <= visible[3]-start_gap)
                      & (distance > start_gap + end_gap + 16))
        indices = np.flatnonzero(candidates)
        index = indices[np.argmin(distance[indices])]
        shrink_a, shrink_b = start_gap[index], end_gap[index]
        line_width, arrowhead = 2.65, 20
    arrow = FancyArrowPatch(projected[index], xy, arrowstyle='-|>',
                            shrinkA=shrink_a, shrinkB=shrink_b,
                            mutation_scale=arrowhead,
                            linewidth=line_width, color='black',
                            transform=ax.transData, zorder=999, clip_on=False,
                            path_effects=[patheffects.withStroke(linewidth=line_width+1.9,
                                                                foreground='white')])
    arrow.set_gid('xlo_lower_bounds_guide_'+panel)
    # The endpoints have already been projected onto the panel.
    ax.figure.add_artist(arrow)
    return objectives[index].tolist(), [float(shrink_a), float(shrink_b)]


def annotate_axis_minima(fig, panel, namespace):
    """Label the lower corner of the displayed axes with a vector marker."""
    from mpl_toolkits.mplot3d import proj3d

    ax = namespace['ax']
    is_3d = ax.name == '3d'
    bounds = [ax.get_xbound(), ax.get_ybound()]
    if is_3d:
        bounds.append(ax.get_zbound())
    coordinates = [lower for lower, _ in bounds]
    if is_3d:
        px, py, _ = proj3d.proj_transform(*coordinates, ax.get_proj())
        xy = (float(px), float(py))
    else:
        xy = tuple(map(float, coordinates))

    fw, fh = fig.get_figwidth()*72, fig.get_figheight()*72
    crop = next(spec['crop'] for spec in LAYOUT['pictures'] if spec['panel']==panel)
    visible = [crop.get('l',0)*fw, crop.get('t',0)*fh,
               (1-crop.get('r',0))*fw, (1-crop.get('b',0))*fh]
    arrow_source, arrow_gaps = add_lower_bounds_guide(panel, namespace, xy, visible)

    # Use a 2D artist at the projected coordinates to preserve the depth ordering
    # of existing scatter artists.
    point = Line2D([xy[0]], [xy[1]], linestyle='none', marker='D',
                   markersize=AXIS_MINIMA_MARKER_SIZE_PT, markerfacecolor='white',
                   markeredgecolor='black', markeredgewidth=3.2, transform=ax.transData,
                   zorder=1000, clip_on=False)
    point.set_gid('axis_minima_'+panel)
    ax.add_artist(point)

    # The panels have different tick angles and crop margins. These offsets
    # position each label beneath its diamond, in the space left by the ticks.
    label_fontsize = (AXIS_MINIMA_LABEL_FONTSIZE_PT if is_3d
                      else AXIS_MINIMA_2D_LABEL_FONTSIZE_PT)
    offset = AXIS_MINIMA_LABEL_OFFSETS_PT[panel]
    label = ax.annotate(AXIS_MINIMA_LABEL, xy=xy, xycoords='data', xytext=offset,
                        textcoords='offset points', fontsize=label_fontsize,
                        fontfamily='Arial', fontweight='bold', color='black', ha='right', va='top',
                        zorder=1001,
                        annotation_clip=False)
    label.set_gid('axis_minima_label_'+panel)
    fig.canvas.draw()

    scale = 72/fig.dpi
    renderer = fig.canvas.get_renderer()
    bbox = label.get_window_extent(renderer)
    # The bold glyphs can extend slightly beyond the original left crop.
    if bbox.x0*scale < visible[0]+3:
        offset = (offset[0] + visible[0]+3-bbox.x0*scale, offset[1])
        label.set_position(offset)
        bbox = label.get_window_extent(renderer)
    box_svg = [bbox.x0*scale, fh-bbox.y1*scale, bbox.x1*scale, fh-bbox.y0*scale]
    center = ax.transData.transform(xy)*scale
    center[1] = fh-center[1]
    assert (visible[0] <= box_svg[0] and visible[1] <= box_svg[1]
            and box_svg[2] <= visible[2] and box_svg[3] <= visible[3]), (
                f'{panel}: label falls outside the crop: {box_svg}, {visible}')
    assert (box_svg[0]+box_svg[2])/2 < center[0] and box_svg[1] > center[1], (
        f'{panel}: label is not below and to the left of the marker')

    system = SYSTEMS[ord(panel[0])-97][0]
    record = dict(panel=panel, system=system,
                  definition='Lower bound of each displayed coordinate axis',
                  display_axis_bounds=[list(pair) for pair in bounds],
                  display_coordinates=coordinates, projected_xy=list(xy),
                  marker_center_source_svg_points=center.tolist(),
                  label=AXIS_MINIMA_LABEL, display_label=AXIS_MINIMA_LABEL, label_offset_points=list(offset),
                  label_fontsize_pt=label_fontsize, label_weight='bold',
                  marker_size_pt=AXIS_MINIMA_MARKER_SIZE_PT, guide_source_objectives=arrow_source,
                  guide_endpoint_shrink_pt=arrow_gaps,
                  label_bounds_source_svg_points=box_svg, visible_ppt_crop_source_svg_points=visible)
    AXIS_MINIMA_RECORDS.append(record)
    return record


def audit_panel(panel, fig, namespace):
    index, metric = ord(panel[0])-97, int(panel[1])
    system, d, k = SYSTEMS[index]
    methods = [f'NSGA{d}', f'MOBO{d}', f'NSGA{k}', f'MOBO{k}', 'XLO']
    if metric == 1:
        names = {
            'Malaria': ['NSGA23','MOBO23','NSGA5','MOBO5','XLO5'],
            'Junction': ['NSGA29','MOBO29','NSGA5','MOBO5','XLO5'],
            'Reactor': ['NSGA50','MOBO50','NSGA2','TSO2','XLO2'],
            'Aircraft': ['NSGA55','MOBO55','NSGA5','TSO5','UniMOBO5'],
            'Corridor': ['NSGA60','MOBO60','NSGA9','TSO9','UniMOBO9'],
            'WFG3': ['NSGA100','EIM100','NSGA4','NB4','XLO4']}[system]
        lines = namespace['bax'].axs[1].lines[:5]
        mean_linewidths = [line.get_linewidth() for line in lines]
        for method, name, line in zip(methods, names, lines):
            a = namespace['RHD_'+name]
            key = f'{system}/{method}'
            PLOTTED[key+'/x'] = np.asarray(line.get_xdata())
            PLOTTED[key+'/mean'] = np.asarray(line.get_ydata())
            PLOTTED[key+'/sd'] = np.std(a, axis=0)
    else:
        for method in methods:
            name = method if method != 'XLO' else f'XLO{k}'
            PLOTTED[f'{system}/{method}/pf'] = namespace['all_PF_'+name]
    axes = []
    for ax in fig.axes:
        axes.append(dict(position=list(ax.get_position().bounds),
                         xlim=list(ax.get_xlim()), ylim=list(ax.get_ylim()),
                         xticks=[t.get_text() for t in ax.get_xticklabels()],
                         yticks=[t.get_text() for t in ax.get_yticklabels()]))
    result = dict(panel=panel, system=system, source_figure_inches=list(fig.get_size_inches()), axes=axes)
    if metric == 1:
        result['mean_linewidths_source_pt'] = mean_linewidths
    return result


def shift_lower_row(layout):
    canvas = layout['canvas']
    emu_shift = LOWER_ROW_SHIFT_CANVAS/canvas['emu_scale']
    emu_divider = (LOWER_ROW_ANCHOR_DIVIDER-canvas['translate'][1])/canvas['emu_scale']

    for item in layout['pictures'] + layout['texts']:
        if item['box'][1] > emu_divider:
            item['box'][1] += emu_shift
    for item in layout['measured_text_baselines']:
        if item['y'] > LOWER_ROW_ANCHOR_DIVIDER:
            item['y'] += LOWER_ROW_SHIFT_CANVAS
    for item in layout['lines']:
        if item['p0'][1] > emu_divider:
            item['p0'][1] += emu_shift
            item['p1'][1] += emu_shift

    canvas['height'] += CANVAS_BOTTOM_EXTENSION
    layout['lower_row_shift_canvas'] = LOWER_ROW_SHIFT_CANVAS


def canvas_point(x, y):
    c = LAYOUT['canvas']
    return (x*c['emu_scale']+c['translate'][0], y*c['emu_scale']+c['translate'][1])


def picture_rect(spec):
    x, y, w, h = spec['box']
    px, py = canvas_point(x, y)
    s = LAYOUT['canvas']['emu_scale']
    return px, py, w*s, h*s


def native_overlay():
    """Keep PPT stage annotations; draw the Fig4 left/center/right header hierarchy."""
    from matplotlib import font_manager
    c = LAYOUT['canvas']
    w, h = c['width'], c['height']
    pt_per_px = 1440/w
    ppt_font_scale = 12700*c['emu_scale']*pt_per_px
    fig = plt.figure(figsize=(20, 20*h/w), facecolor='none')
    for item in LAYOUT['measured_text_baselines']:
        if item['text'].strip() in 'abcdef' or re.fullmatch(r'[a-f][12]', item['text']):
            continue
        fig.text(item['x']/w, 1-item['y']/h, item['text'],
                 fontsize=item['font_px']*pt_per_px, family='Arial',
                 fontweight='bold' if item['bold'] else 'normal',
                 va='baseline', ha='left')
    try:
        font_manager.findfont(FontProperties(family='Cambria Math'), fallback_to_default=False)
        math_family = 'Cambria Math'
    except ValueError:
        math_family = 'STIXGeneral'
    system_size = SYSTEM_FONT_PPT_PT*ppt_font_scale
    subpanel_size = SUBPANEL_FONT_PPT_PT*ppt_font_scale
    annotation_records = []
    for index, (system, dimension, _) in enumerate(SYSTEMS):
        letter = chr(97+index)
        ref = next(t for t in LAYOUT['measured_text_baselines'] if t['text'].strip() == letter)
        second = next(t for t in LAYOUT['measured_text_baselines'] if t['text'] == letter+'2')
        picture = next(p for p in LAYOUT['pictures'] if p['panel'] == letter+'1')
        x, y, pw, ph = picture_rect(picture)
        header_top = ref['y']-.84*ref['font_px']
        letter_artist = fig.text(ref['x']/w, 1-header_top/h, letter, family='Arial',
                    fontsize=system_size, fontweight='bold', ha='left', va='top')
        name_box = TextArea(system, textprops={'fontproperties':
                    FontProperties(family='Arial', weight='bold', size=system_size)})
        dimension_text = f'(𝑑 = {dimension})'
        dimension_box = TextArea(dimension_text, textprops={'fontproperties':
                    FontProperties(family=math_family, size=system_size)})
        # Same baseline-aligned name/math combination as the referenced Fig4.
        title = HPacker(children=[name_box, dimension_box], align='baseline', pad=0,
                        sep=12*system_size/57.19650407330279)
        title_artist = AnchoredOffsetbox(loc='upper center', child=title, frameon=False,
                    bbox_to_anchor=((x+pw/2)/w, 1-header_top/h),
                    bbox_transform=fig.transFigure, pad=0, borderpad=0)
        fig.add_artist(title_artist)
        right = x+.9625*pw
        sub1_top = header_top+(.38*72/57.19650407330279)*system_size/pt_per_px
        sub1_top -= FIRST_SUBPANEL_LABEL_RISE_CANVAS
        sub1 = fig.text(right/w, 1-sub1_top/h, letter+'1', family='Arial',
                    fontsize=subpanel_size, fontweight='bold', ha='right', va='top')
        sub2 = fig.text(right/w, 1-second['y']/h, letter+'2', family='Arial',
                    fontsize=subpanel_size, fontweight='bold', ha='right', va='baseline')
        annotation_records.append(dict(system=system, system_letter=letter,
                    title=system+' '+dimension_text, system_font_pt=system_size,
                    subpanel_font_pt=subpanel_size, title_center_canvas_x=x+pw/2,
                    column_bounds_canvas=[x,x+pw],
                    artists=[letter_artist,title_artist,sub1,sub2]))

    def poly(points):
        fig.add_artist(Polygon([(x/w, 1-y/h) for x,y in points], transform=fig.transFigure,
                               facecolor='black', edgecolor='none', clip_on=False))

    for item in LAYOUT['lines']:
        p0, p1 = np.array(canvas_point(*item['p0'])), np.array(canvas_point(*item['p1']))
        width = item['width_emu']*c['emu_scale']
        fig.add_artist(Line2D([p0[0]/w, p1[0]/w], [1-p0[1]/h, 1-p1[1]/h],
                             transform=fig.transFigure, color='black',
                             linewidth=width*pt_per_px, solid_capstyle='butt'))
        length = np.linalg.norm(p1-p0)
        if length == 0:
            continue
        direction = (p1-p0)/length
        normal = np.array([-direction[1], direction[0]])
        for which, tip, inward in [('head',p0,direction), ('tail',p1,-direction)]:
            spec = item[which]
            if spec.get('type', 'none') == 'none':
                continue
            # Office's large/medium stealth tip: 10 pt long, 6 pt wide
            # for the supplied 1.15 pt connector. The notch is 60% in.
            arrow_len = (10/1.15)*width
            half = (3/1.15)*width
            poly([tip, tip+inward*arrow_len+normal*half,
                  tip+inward*arrow_len*0.60, tip+inward*arrow_len-normal*half])
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for record in annotation_records:
        record['bounds_canvas'] = []
        for artist in record.pop('artists'):
            box = artist.get_window_extent(renderer)
            sx = w/fig.bbox.width
            sy = h/fig.bbox.height
            record['bounds_canvas'].append([box.x0*sx, h-box.y1*sy, box.x1*sx, h-box.y0*sy])
        left_box,title_box,right_box,second_box = record['bounds_canvas']
        assert left_box[2] < title_box[0] and title_box[2] < right_box[0], 'Header text overlaps'
        assert min(b[1] for b in record['bounds_canvas']) >= 0, 'Header clipped at top'
    fig.fig5_header_records = annotation_records
    return fig


SVG_NS = 'http://www.w3.org/2000/svg'
XLINK_NS = 'http://www.w3.org/1999/xlink'
ET.register_namespace('', SVG_NS)
ET.register_namespace('xlink', XLINK_NS)


def renamed_svg(path, prefix):
    """Namespace the freshly generated SVG artists to avoid clip/glyph clashes."""
    root = ET.parse(path).getroot()
    ids = {e.attrib['id']:prefix+'_'+e.attrib['id'] for e in root.iter() if 'id' in e.attrib}
    for e in root.iter():
        for key, value in list(e.attrib.items()):
            if key == 'id':
                e.set(key, ids[value])
            elif key.endswith('href') and value.startswith('#') and value[1:] in ids:
                e.set(key, '#'+ids[value[1:]])
            elif 'url(#' in value:
                e.set(key, re.sub(r'url\(#([^)]*)\)',lambda m:'url(#'+ids.get(m[1],m[1])+')',value))
    assert not root.findall('.//{'+SVG_NS+'}image'), 'Unexpected rasterized artist'
    return root


def compose(output):
    """Compose only NEW vector artists, using PPT rectangle and crop numbers."""
    c = LAYOUT['canvas']
    width, height = c['width'], c['height']
    point_scale = 1440/width
    root = ET.Element('{'+SVG_NS+'}svg', dict(width='1440pt', height=f'{height*point_scale}pt',
                     viewBox=f'0 0 {width} {height}', version='1.1'))
    ET.SubElement(root,'{'+SVG_NS+'}rect',dict(width=str(width),height=str(height),fill='white'))
    document = fitz.open()
    page = document.new_page(width=1440, height=height*point_scale)
    for spec in LAYOUT['pictures']:
        panel = spec['panel']
        native = renamed_svg(output/'panels'/f'{panel}.svg', panel)
        sx, sy, sw, sh = map(float, native.attrib['viewBox'].split())
        crop = spec['crop']
        l,t,r,b = [crop.get(k,0) for k in ['l','t','r','b']]
        vx,vy,vw,vh = sx+l*sw, sy+t*sh, sw*(1-l-r), sh*(1-t-b)
        x,y,w,h = picture_rect(spec)
        nested = ET.SubElement(root,'{'+SVG_NS+'}svg',dict(id='panel_'+panel,
                    x=str(x),y=str(y),width=str(w),height=str(h),
                    viewBox=f'{vx} {vy} {vw} {vh}',preserveAspectRatio='none',overflow='hidden'))
        for child in native:
            if child.tag.rsplit('}',1)[-1] != 'metadata':
                nested.append(child)
        pdf = fitz.open(output/'panels'/f'{panel}.pdf')
        src = pdf[0].rect
        clipping = fitz.Rect(src.x0+l*src.width,src.y0+t*src.height,
                             src.x1-r*src.width,src.y1-b*src.height)
        page.show_pdf_page(fitz.Rect(x*point_scale,y*point_scale,(x+w)*point_scale,(y+h)*point_scale),
                           pdf,0,clip=clipping,keep_proportion=False)
        pdf.close()
    overlay = native_overlay()
    (output/'style_audit.json').write_text(json.dumps(dict(
        base_version='Fig5_ppt_v028',layout_reference='Fig5_ppt_v021',
        mean_linewidth_source_pt=MEAN_LINEWIDTH,
        previous_mean_linewidth_source_pt=5.0,header_style_reference=HEADER_STYLE_REFERENCE,
        axis_minima_marker='White-filled black diamond centered at the lower axis corner',
        pareto_emphasis=dict(xlo_outline=XLO_OUTLINE,xlo_outline_width_pt=XLO_OUTLINE_WIDTH_PT,
                            comparison_marker_alpha=COMPARISON_MARKER_ALPHA,xlo_in_foreground=True,
                            xlo_legend_text_color='black',xlo_legend_text_weight='bold'),
        header_style='Left bold system letter; centered bold name with Cambria Math dimension; right bold subpanel IDs',
        headers=overlay.fig5_header_records),indent=2,ensure_ascii=False)+'\n')
    svg_bytes,pdf_bytes = io.BytesIO(),io.BytesIO()
    overlay.savefig(svg_bytes,format='svg',transparent=True)
    overlay.savefig(pdf_bytes,format='pdf',transparent=True)
    plt.close(overlay)
    (output/'panels'/'overlay.svg').write_bytes(svg_bytes.getvalue())
    over = renamed_svg(output/'panels'/'overlay.svg','overlay')
    nested = ET.SubElement(root,'{'+SVG_NS+'}svg',dict(id='ppt_labels_and_arrows',
                 x='0',y='0',width=str(width),height=str(height),
                 viewBox=over.attrib['viewBox'],preserveAspectRatio='none'))
    for child in over:
        if child.tag.rsplit('}',1)[-1] != 'metadata': nested.append(child)
    overpdf = fitz.open(stream=pdf_bytes.getvalue(),filetype='pdf')
    page.show_pdf_page(page.rect,overpdf,0)
    ET.ElementTree(root).write(output/'Fig5.svg',encoding='utf-8',xml_declaration=True)
    document.save(output/'Fig5.pdf',garbage=4,deflate=True)
    return document


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root',type=Path,default=HERE.parent)
    parser.add_argument('--output-dir',type=Path,default=HERE/'output/Fig5')
    parser.add_argument('--dpi',type=int,default=300)
    parser.add_argument('--compose-only',action='store_true',
                        help='Reassemble this script\'s existing regenerated panels after layout edits')
    args = parser.parse_args()
    shift_lower_row(LAYOUT)
    output = args.output_dir.resolve()
    (output/'panels').mkdir(parents=True,exist_ok=True)
    font_setup(output)
    panels = []
    if not args.compose_only:
        for letter in 'abcdef':
            for number in [1,2]:
                panel = f'{letter}{number}'
                print(f'Redrawing {panel} from numerical results',flush=True)
                fig, namespace = globals()['draw_'+panel](args.data_root.resolve())
                prepare_vectors(fig,panel)
                if number==2:
                    emphasize_xlo(namespace['ax'],namespace['legend'])
                    annotate_axis_minima(fig,panel,namespace)
                panels.append(audit_panel(panel,fig,namespace))
                fig.savefig(output/'panels'/f'{panel}.svg',dpi=300)
                fig.savefig(output/'panels'/f'{panel}.pdf',dpi=300)
                plt.close(fig)
        np.savez_compressed(output/'plotted_arrays.npz',**PLOTTED)
        (output/'axis_minima.json').write_text(json.dumps(dict(
            label=AXIS_MINIMA_LABEL,
            definition='The corner of the displayed coordinate box defined by the lower bounds of its axes.',
            systems=AXIS_MINIMA_RECORDS),indent=2)+'\n')
        (output/'data_audit.json').write_text(json.dumps(dict(
            generated_at_utc=datetime.now(timezone.utc).isoformat(),
            source_provenance=SOURCE_PROVENANCE,inputs=INPUT_FILES,panels=panels,
            versions=dict(numpy=np.__version__,matplotlib=matplotlib.__version__),
            notes=['Original per-method color normalization is retained.',
                   'Mean +/- population SD; exact original sample counts, shifts, PF pooling and DEAP selection.',
                   'Lower bound labels sit below and to the left of the diamonds.',
                   'No source SVG, bitmap or PPT is read or embedded at runtime.']),indent=2)+'\n')
    (output/'layout_audit.json').write_text(json.dumps(LAYOUT,indent=2,ensure_ascii=False)+'\n')
    doc = compose(output)
    doc[0].get_pixmap(dpi=args.dpi,alpha=False).save(output/'Fig5.png')
    doc[0].get_pixmap(matrix=fitz.Matrix(2000/1440,2000/1440),alpha=False).save(output/'Fig5_preview.png')
    doc.close()
    svg = ET.parse(output/'Fig5.svg').getroot()
    verification = dict(panels=12,ppt_slide=LAYOUT['slide'],
        version='Fig5_ppt_v029',
        plot_script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        svg_embedded_images=len(svg.findall('.//{'+SVG_NS+'}image')),
        svg_panel_groups=[e.attrib['id'] for e in svg if e.attrib.get('id','').startswith('panel_')],
        layout_source='Fig5_ppt_v021',
        original_svg_read_at_runtime=False,original_ppt_read_at_runtime=False)
    assert verification['svg_embedded_images'] == 0
    verification['axis_minima_markers'] = sum(
        bool(re.fullmatch(r'[a-f]2_axis_minima_[a-f]2',e.attrib.get('id',''))) for e in svg.iter())
    assert verification['axis_minima_markers'] == 6
    (output/'render_verification.json').write_text(json.dumps(verification,indent=2)+'\n')
    print(f'Saved {output}/Fig5.svg, Fig5.pdf, Fig5.png',flush=True)


if __name__ == '__main__':
    main()
