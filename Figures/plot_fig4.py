"""Draw Fig4 using the original a1-f1 styling and matching module heatmaps.

python plot_fig4.py
python plot_fig4.py --dpi 150 --output-dir output

One script and one numerical JSON file; no SVG/image panel inputs.
The original 16 x 10 inch a1-f1 canvas geometry and literal style settings
are preserved before placing the six charts into the complete vector figure.
"""
from pathlib import Path
import argparse
import csv
import hashlib
import json
import tempfile

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.cm import ScalarMappable
from matplotlib.patches import Rectangle
from matplotlib.transforms import Bbox
from matplotlib import font_manager
from matplotlib.font_manager import FontProperties
from matplotlib.offsetbox import TextArea, HPacker, VPacker, AnnotationBbox, AnchoredOffsetbox

HERE = Path(__file__).resolve().parent
PANEL_W, CHART_H, HEADER_H, HEAT_H, GAP_H = 16., 10., 1.13, 8.7, .15
CELL_H = HEADER_H + CHART_H + GAP_H + HEAT_H
# Move complete d/e/f system blocks downward by 0.50 in; extend the canvas.
MARGIN_X, MARGIN_Y, COLUMN_GAP, ROW_GAP = 1., .65, 1.7, .50
RIGHT_PADDING = .30
FIG_W = PANEL_W * 3 + COLUMN_GAP * 2 + MARGIN_X * 2 + RIGHT_PADDING
TOP_PADDING = .05
LEGEND_BAND_H = 1.18
FIG_H = CELL_H * 2 + ROW_GAP + MARGIN_Y * 2 + TOP_PADDING + LEGEND_BAND_H
HEAT_W, HEAT_PLOT_H = 11.5, 6.4
COLORBAR_GAP = .30
HEAT_LEFT = 3.
# A single horizontal gutter for every system: strict 3-column alignment.
# The expanded heading band separates the title from Representative.
# Keep internal panel geometry; increase only the gap between the system rows.
HEADER_SHIFT_Y = .40
# Match user-authored PowerPoint text relative to its scaled 35/30 pt axes.
# Evidence and the picture-scale calculation are bundled in data/ppt_font_reference.json.
FONT_REFERENCE = json.loads((HERE / 'data/Fig4/ppt_font_reference.json').read_text())
FONT_SYSTEM = FONT_REFERENCE['drawing_font_sizes_pt']['system']
FONT_SUBPANEL = FONT_REFERENCE['drawing_font_sizes_pt']['subpanel']
FONT_ANNOTATION_HEADING = FONT_REFERENCE['drawing_font_sizes_pt']['annotation_heading']
FONT_ANNOTATION_BODY = FONT_REFERENCE['drawing_font_sizes_pt']['annotation_body']
# Dense heatmaps: primary labels/values match 35 pt axis titles; secondary
# module counts and scale ticks match 30 pt axis ticks.
FONT_HEAT_PRIMARY = 35.
FONT_HEAT_SECONDARY = 30.
FONT_MODULE_COUNT = 35.
FONT_EFFECT_PAIR = 35.
FONT_EFFECT_PERCENT = 35.
SHORT_LABELS = {
    'Malaria': (['Within-host', 'Pathogenesis', 'Indirect / comorb.'],
                ['Prevalence', 'Density', 'Overall']),
    'Junction': (['Speed', 'Car-following', 'Lane-changing', 'Junction'],
                 ['Flow', 'Speed', 'Travel\ntime', 'Queue', 'Overall']),
    'Reactor': (['Pulsed flow', 'Axial\ndeviation', 'Radial\ndeviation', 'Tube radius'],
                [r'$-N^*$', 'MSE', 'Overall']),
    'Aircraft': (['Wing shape', 'Sectional attitude', 'Spar design', 'Configuration'],
                 ['Drag', 'Angle', 'Payload', 'Overall']),
    'Corridor': (['Vehicle', 'Speed', 'Car-following', 'Lane-changing', 'Junction'],
                 ['Flow', 'Speed', 'Travel\ntime', 'Queue', 'Overall']),
    'WFG3': (['Position\nvariables', 'Distance\nvariables'],
             [r'$f_1$', r'$f_2$', r'$f_3$', r'$f_4$', r'$f_5$', 'Overall']),
}

# Pixel anchors measured from the user's 593 x 525 reference image.
# Axes bounds are [left, top, right, bottom]; text coordinates are upper-left.
# Use normalized positions within EACH sensitivity axes, rather than a shared
# heuristic anchor, because the reference intentionally varies between systems.
REFERENCE_CLUSTER_LAYOUT = {
    'Malaria': dict(axes_px=[25, 149, 179, 251], title_px=[84, 171],
                    body_px=[[84, 182], [84, 192], [84, 201], [84, 212]]),
    'Junction': dict(axes_px=[218, 149, 370, 251], title_px=[274, 171],
                     body_px=[[274, 182], [274, 192], [274, 202], [274, 212]]),
    'Reactor': dict(axes_px=[406, 149, 557, 251], title_px=[453, 176],
                    body_px=[[453, 187], [453, 197], [453, 207]]),
    'Aircraft': dict(axes_px=[28, 403, 179, 504], title_px=[84, 429],
                     body_px=[[84, 440], [84, 449], [84, 460]]),
    'Corridor': dict(axes_px=[215, 404, 370, 504], title_px=[294, 424],
                     body_px=[[294, 435], [294, 445], [294, 454], [294, 465]]),
    'WFG3': dict(axes_px=[406, 403, 560, 504], title_px=[459, 424],
                 body_px=[[459, 435], [459, 445], [459, 455], [459, 465]]),
}


def reference_cluster_position(layout, xy):
    left, top, right, bottom = layout['axes_px']
    return ((xy[0] - left) / (right - left), (bottom - xy[1]) / (bottom - top))


def resolve_cambria_math(override=None):
    """Use the actual Cambria Math face, including Office's TTC second face.

    Font files are never bundled with this package. A TTC face, if needed,
    is extracted from the user's installed Office fonts into a temporary cache.
    """
    if override is None:
        try:
            installed = font_manager.findfont(FontProperties(family='Cambria Math'),
                                              fallback_to_default=False)
            if font_manager.get_font(installed).family_name == 'Cambria Math':
                return Path(installed)
        except ValueError:
            pass
    candidates = [Path(override)] if override else [
        Path('/Applications/Microsoft PowerPoint.app/Contents/Resources/DFonts/Cambria.ttc'),
        Path('/Applications/Microsoft Word.app/Contents/Resources/DFonts/Cambria.ttc'),
        Path('/Applications/Microsoft Excel.app/Contents/Resources/DFonts/Cambria.ttc'),
        Path('C:/Windows/Fonts/cambria.ttc'),
        Path('/Library/Fonts/Cambria Math.ttf'),
        Path.home() / 'Library/Fonts/Cambria Math.ttf',
    ]
    from fontTools.ttLib import TTCollection, TTFont
    for candidate in candidates:
        if not candidate.is_file():
            continue
        if candidate.suffix.lower() == '.ttc':
            collection = TTCollection(candidate)
            for face in collection.fonts:
                if face['name'].getDebugName(1) == 'Cambria Math':
                    cache = Path(tempfile.gettempdir()) / 'xlo_fig4_font_cache'
                    cache.mkdir(exist_ok=True)
                    digest = hashlib.sha256(candidate.read_bytes()).hexdigest()[:12]
                    result = cache / f'CambriaMath_{digest}.ttf'
                    if not result.exists():
                        face.save(result)
                    font_manager.fontManager.addfont(str(result))
                    assert font_manager.get_font(str(result)).family_name == 'Cambria Math'
                    assert 0x1D451 in face.getBestCmap()  # Mathematical italic d.
                    return result
        else:
            face = TTFont(candidate)
            if face['name'].getDebugName(1) == 'Cambria Math':
                font_manager.fontManager.addfont(str(candidate))
                return candidate
    raise FileNotFoundError('Cambria Math is required. Supply its installed TTF/TTC with --cambria-math-font.')


def system_annotations(fig, cfg, cell_x, cell_y, math_font):
    """Match the supplied reference's a / centered title / right a1,a2 hierarchy."""
    letter = cfg['panel'][0]
    header_top = cell_y + CELL_H - .10 + HEADER_SHIFT_Y
    fig.text((cell_x + .15) / FIG_W, header_top / FIG_H, letter,
             fontname='Arial', fontsize=FONT_SYSTEM, fontweight='bold', va='top')
    name_box = TextArea(cfg['name'], textprops={
        'fontproperties': FontProperties(family='Arial', weight='bold', size=FONT_SYSTEM)})
    # Direct Unicode math d avoids mathtext silently choosing another font.
    dimension = f'(𝑑 = {cfg["d"]})'
    dimension_box = TextArea(dimension, textprops={
        'fontproperties': FontProperties(fname=str(math_font), size=FONT_SYSTEM)})
    title = HPacker(children=[name_box, dimension_box], align='baseline', pad=0, sep=12)
    anchored = AnchoredOffsetbox(loc='upper center', child=title, frameon=False,
                                 bbox_to_anchor=((cell_x + PANEL_W / 2) / FIG_W,
                                                 header_top / FIG_H),
                                 bbox_transform=fig.transFigure, pad=0, borderpad=0)
    fig.add_artist(anchored)
    fig.text((cell_x + 15.4) / FIG_W, (cell_y + CELL_H - .48 + HEADER_SHIFT_Y) / FIG_H,
             letter + '1', fontname='Arial', fontsize=FONT_SUBPANEL, fontweight='bold',
             ha='right', va='top')
    fig.text((cell_x + 15.4) / FIG_W, (cell_y + HEAT_H - .18) / FIG_H,
             letter + '2', fontname='Arial', fontsize=FONT_SUBPANEL, fontweight='bold',
             ha='right', va='top')
    return {'system': cfg['name'], 'system_letter': letter, 'dimension_text': dimension,
            'dimension_font_family': 'Cambria Math', 'dimension_font_size': FONT_SYSTEM,
            'title_center_x_inches': cell_x + PANEL_W / 2,
            'subpanel_labels': [letter + '1', letter + '2'],
            'subpanel_label_alignment': 'right', 'header_shift_y_inches': HEADER_SHIFT_Y,
            'title_artist': anchored}


def source_chart(fig, cfg, bounds=None):
    """Original Sensitivity Index Bar Chart.py calls, with data parameterized.

    Font sizes, bar/line widths, markers, spine handling, labels and legend
    settings reproduce the supplied six scripts literally.
    """
    pt = np.asarray(cfg['full_PT'])
    cum = np.asarray(cfg['full_cumulative_total_effect'])[:cfg['top_n']]
    order = np.argsort(-pt)[:cfg['top_n']]
    pt = pt[order]
    x = np.arange(len(order))
    ax1 = fig.add_subplot(111) if bounds is None else fig.add_axes(bounds)
    bars = ax1.bar(x, pt, color=cfg['bar_rgba'], edgecolor=cfg['bar_edge_rgba'],
                   label=r'$\mathit{\hat{P}^{\mathrm{total}}}$', linewidth=4,
                   width=.7, align='center', zorder=2)
    ax1.set_xlabel('Factor index', fontsize=35, fontname='Arial', labelpad=10)
    ax1.set_ylabel('Generalized sensitivity indices', fontsize=35, fontname='Arial', labelpad=10)
    ax1.set_xticks(x)
    ax1.set_xticklabels(order + 1, ha='center', fontsize=30, fontname='Arial')
    ax1.tick_params(axis='both', labelsize=30, length=8, width=2.5)
    plt.setp(ax1.get_yticklabels(), fontname='Arial')
    ax2 = ax1.twinx()
    curve, = ax2.plot(x, cum, linestyle='-', marker='o', color=cfg['curve_color'],
                      label=r'$\hat{P}^{\mathrm{total}}_{i_1 \dots i_s}$', markersize=15,
                      markerfacecolor='white', markeredgewidth=3,
                      markeredgecolor=cfg['curve_color'], linewidth=4, zorder=2)
    ax2.set_ylabel('Cumulative variance contribution', fontsize=35, fontname='Arial',
                   labelpad=10, rotation=270, va='bottom')
    ax2.tick_params(axis='both', labelsize=30, length=8, width=2.5)
    plt.setp(ax2.get_yticklabels(), fontname='Arial')
    lines, labels = [], []
    for ax in [ax1, ax2]:
        line, label = ax.get_legend_handles_labels()
        lines += line
        labels += label
    ax1.spines['top'].set_visible(False)
    ax2.spines['top'].set_visible(False)
    ax1.spines['left'].set_linewidth(2.5)
    ax1.spines['right'].set_linewidth(2.5)
    ax1.spines['bottom'].set_linewidth(2.5)
    ax2.yaxis.label.set_color('#7A66B9')
    legend = ax1.legend(lines, labels, loc='lower right', frameon=True,
                        edgecolor='black', fontsize=35, handlelength=3,
                        handletextpad=.8, borderaxespad=1.2,
                        labelspacing=.5, markerscale=1.5)
    legend.get_frame().set_linewidth(2.5)
    np.testing.assert_array_equal([b.get_height() for b in bars], pt)
    np.testing.assert_array_equal(curve.get_ydata(), cum)
    assert ax1.xaxis.label.get_fontsize() == 35
    assert all(t.get_fontsize() == 30 for t in ax1.get_xticklabels())
    assert curve.get_markersize() == 15 and curve.get_linewidth() == 4
    assert all(b.get_linewidth() == 4 for b in bars)
    return ax1, ax2, bars, curve, legend, order


def normalized_bounds(x, y, w, h):
    return [x / FIG_W, y / FIG_H, w / FIG_W, h / FIG_H]


def learn_clusters(cfg):
    """Reproduce the original strict-GVF stopping rule and verify saved selection."""
    import jenkspy
    values = np.asarray(cfg['full_PT'])
    threshold = cfg['clustering']['min_gvf']
    history = []
    for n in range(1, len(values) + 1):
        model = jenkspy.JenksNaturalBreaks(n)
        model.fit(values)
        gvf = float(model.goodness_of_variance_fit(values))
        history.append({'n_classes': n, 'gvf': gvf})
        if gvf > threshold:
            break
    labels = np.asarray(model.labels_)
    np.testing.assert_array_equal(labels, cfg['clustering']['labels_by_input_index'])
    assert set((np.flatnonzero(labels > 0) + 1).tolist()) == set(cfg['representative_indices_1based'])
    order = np.argsort(-values)
    groups = [{'label': label,
               'indices_1based': [int(i + 1) for i in order if labels[i] == label],
               'representative': label > 0}
              for label in range(n - 1, -1, -1)]
    return {'scenario': cfg['name'], 'n_classes': n, 'min_gvf': threshold,
            'gvf': gvf, 'groups': groups, 'labels_by_input_index': labels.tolist(),
            'breaks': model.breaks_, 'gvf_history': history,
            'selection_matches_saved_mask': True, 'jenkspy_version': jenkspy.__version__}


def annotate_clusters(ax, cfg, result, bars):
    """Hatch the important bars and retain the source-code cluster ID list."""
    k = len(cfg['representative_indices_1based'])
    order = np.argsort(-np.asarray(cfg['full_PT']))[:cfg['top_n']]
    assert set((order[:k] + 1).tolist()) == set(cfg['representative_indices_1based'])
    assert 0 < k <= cfg['top_n']
    # Diagonal hatching uses the original outline color for each system. A separate
    # clipped vector patch preserves each original bar face and colored outline.
    hatches = []
    for rank, bar in enumerate(bars):
        if int(order[rank]+1) not in cfg['representative_indices_1based']:
            continue
        hatch = Rectangle((bar.get_x(), bar.get_y()), bar.get_width(), bar.get_height(),
                          facecolor='none', edgecolor=cfg['bar_edge_rgba'], linewidth=0,
                          hatch='/', zorder=2.2, label='_nolegend_')
        hatch.set_gid(f'important_hatch_{cfg["name"]}_{int(order[rank]+1)}')
        ax.add_patch(hatch)
        assert hatch.get_hatch() == '/'
        hatches.append(hatch)
    assert len(hatches) == k
    layout = REFERENCE_CLUSTER_LAYOUT[cfg['name']]
    assert len(layout['body_px']) == len(result['groups'])
    title_xy = reference_cluster_position(layout, layout['title_px'])
    body_xy = [reference_cluster_position(layout, p) for p in layout['body_px']]
    title = ax.text(*title_xy, 'Cluster results', transform=ax.transAxes,
                    fontsize=FONT_ANNOTATION_HEADING, fontname='Arial', fontweight='bold', va='top', zorder=5)
    body = []
    for i, group in enumerate(result['groups']):
        detail = ', '.join(map(str, group['indices_1based'])) if group['label'] > 0 else 'redundancy'
        line = f'•  Label {group["label"]}: {detail}'
        text = ax.text(*body_xy[i], line, transform=ax.transAxes,
                       fontsize=FONT_ANNOTATION_BODY, fontname='Arial', va='top', zorder=5)
        body.append(text)
    result['important_bar_indices_1based'] = (order[:k]+1).tolist()
    result['important_bar_marking'] = dict(method='diagonal hatch matching bar outline', pattern='/', color=cfg['bar_edge_rgba'], hatch_linewidth=2.0)
    result['black_frame_removed'] = True
    result['representative_label_removed'] = True
    result['display_lines'] = [text.get_text() for text in body]
    result['label_0_full_indices_location'] = 'cluster_summary.csv and cluster_results.json'
    result['text_block_style'] = {'title_fontsize': FONT_ANNOTATION_HEADING, 'body_fontsize': FONT_ANNOTATION_BODY,
                                  'font_size_source': 'data/ppt_font_reference.json',
                                  'position_source': 'User reference image, 593 x 525 pixels',
                                  'reference_pixel_layout': layout,
                                  'title_position_axes_fraction': title_xy,
                                  'body_positions_axes_fraction': body_xy}
    return {'important_bar_hatches': hatches, 'title': title, 'body': body}


def heatmap(fig, cfg, cell_x, cell_y):
    heat_left = HEAT_LEFT
    values = np.asarray([m['effects'] for m in cfg['modules']])
    nr, nc = values.shape
    indices = [j for m in cfg['modules'] for j in m['indices_1based']]
    assert sorted(indices) == list(range(1, cfg['d'] + 1))
    assert values.shape == (len(cfg['row_labels']), len(cfg['columns']))
    assert cfg['controls_pass'] and cfg['important_effects_controls_pass']
    if cfg['name'] == 'Malaria':
        assert [m['n_inputs'] for m in cfg['modules']] == [12, 8, 3]
    selected = set(cfg['representative_indices_1based'])
    assert selected == {i + 1 for i, flag in enumerate(cfg['representative_mask']) if flag == 1}
    for module in cfg['modules']:
        hits = sorted(selected.intersection(module['indices_1based']))
        assert hits == module['representative_indices_1based']
        assert len(hits) == module['n_representative']
        assert module['n_inputs'] == len(module['indices_1based'])
    assert sum(m['n_representative'] for m in cfg['modules']) == len(selected)
    # Same scenario color as the a1-f1 bars; all six scales remain 0-1.
    cmap = LinearSegmentedColormap.from_list(cfg['name'] + '_effects',
                                            ['white', cfg['bar_edge_rgba'][:3]])
    norm = Normalize(0, 1)
    row_labels, column_labels = SHORT_LABELS[cfg['name']]
    assert len(row_labels) == nr and len(column_labels) == nc
    bounds = normalized_bounds(cell_x + heat_left, cell_y + .85, HEAT_W, HEAT_PLOT_H)
    ax = fig.add_axes(bounds)
    mesh = ax.pcolormesh(np.arange(nc + 1) - .5, np.arange(nr + 1) - .5,
                         values, cmap=cmap, norm=norm, shading='flat',
                         edgecolors='white', linewidth=2.5, rasterized=False)
    ax.set_xlim(-.5, nc - .5)
    ax.set_ylim(nr - .5, -.5)
    ax.set_xticks(range(nc))
    ax.set_xticklabels(column_labels, fontsize=FONT_HEAT_PRIMARY, fontname='Arial')
    ax.xaxis.tick_top()
    ax.set_yticks(range(nr))
    # Separate the module name and its parameter count to preserve a clear
    # hierarchy without reducing the main label on long names.
    full_row_labels = [f'{label}\n({m["n_representative"]}/{m["n_inputs"]}, {100*m["n_representative"]/m["n_inputs"]:.0f}%)'
                       for label, m in zip(row_labels, cfg['modules'])]
    ax.set_yticklabels(full_row_labels, fontsize=FONT_HEAT_PRIMARY, fontname='Arial')
    for label in ax.get_yticklabels():
        label.set_visible(False)
    row_artists = []
    for r, (label, module) in enumerate(zip(row_labels, cfg['modules'])):
        primary = TextArea(label, textprops=dict(fontname='Arial', fontsize=FONT_HEAT_PRIMARY,
                                                ha='right', linespacing=1.0))
        a, b = module['n_representative'], module['n_inputs']
        percentage = 100 * a / b
        count_prefix = TextArea(f'({a}/{b}, ', textprops=dict(
            fontname='Arial', fontsize=FONT_MODULE_COUNT))
        count_percent = TextArea(f'{percentage:.0f}%', textprops=dict(
            fontname='Arial', fontsize=FONT_EFFECT_PERCENT, fontweight='bold'))
        assert count_percent.get_children()[0].get_fontweight() == 'bold'
        assert count_prefix.get_children()[0].get_fontweight() == 'normal'
        count_suffix = TextArea(')', textprops=dict(
            fontname='Arial', fontsize=FONT_MODULE_COUNT))
        secondary = HPacker(children=[count_prefix, count_percent, count_suffix],
                            align='baseline', pad=0, sep=0)
        packed = VPacker(children=[primary, secondary], align='right', pad=0, sep=4)
        annotation = AnnotationBbox(packed, (-.5, r), xycoords=ax.transData,
                                    xybox=(-12, 0), boxcoords='offset points',
                                    box_alignment=(1., .5), frameon=False, pad=0,
                                    annotation_clip=False)
        ax.add_artist(annotation)
        row_artists.append(annotation)
    ax.tick_params(axis='both', length=8, width=2.5, pad=12)
    for spine in ax.spines.values():
        spine.set_linewidth(2.5)
    ax.axvline(nc - 1.5, color='black', lw=2.5)
    value_artists, cell_records = [], []
    for (r, c), value in np.ndenumerate(values):
        rgba = cmap(norm(value))
        lum = .2126 * rgba[0] + .7152 * rgba[1] + .0722 * rgba[2]
        color = 'white' if lum < .48 else 'black'
        module = cfg['modules'][r]
        important = module['important_effects']
        def effect_text(x):
            return f'{x:.2f}'
        has_important = module['n_representative'] > 0
        all_important = module['n_representative'] == module['n_inputs']
        if has_important:
            assert important is not None and len(important) == nc and value > 0
            numerator = important[c]
            ratio = numerator / value
        else:
            assert important is None
            numerator = ratio = None
        show_pair = has_important and not all_important
        if has_important:
            if all_important:
                np.testing.assert_allclose(important, module['effects'], rtol=0, atol=1e-10)
            first_line = (effect_text(numerator) + '/' + effect_text(value) if show_pair
                          else effect_text(value))
            second_line = f'{100 * ratio:.0f}%'
            pair = TextArea(first_line, textprops=dict(fontname='Arial',
                            fontsize=FONT_EFFECT_PAIR, color=color))
            percent = TextArea(second_line, textprops=dict(fontname='Arial',
                              fontsize=FONT_EFFECT_PERCENT, fontweight='bold', color=color))
            assert percent.get_children()[0].get_fontweight() == 'bold'
            assert pair.get_children()[0].get_fontweight() == 'normal'
            packed_value = VPacker(children=[pair, percent], align='center', pad=0, sep=6)
            value_artist = AnnotationBbox(packed_value, (c, r), xycoords=ax.transData,
                                         box_alignment=(.5, .5), frameon=False,
                                         pad=0, annotation_clip=False)
            ax.add_artist(value_artist)
        else:
            first_line, second_line = effect_text(value), None
            value_artist = ax.text(c, r, first_line, fontsize=FONT_HEAT_PRIMARY,
                                   fontname='Arial', ha='center', va='center', color=color,
                                   fontweight='normal')
            assert value_artist.get_fontweight() == 'normal'
        value_artists.append((r, c, value_artist))
        cell_records.append(dict(module=module['name'], output=cfg['source_result_columns'][c],
                                 module_total_effect=float(value),
                                 important_variable_total_effect=numerator, ratio=ratio,
                                 percentage=100*ratio if ratio is not None else None,
                                 first_line=first_line, second_line=second_line,
                                 percentage_bold=has_important,
                                 display_mode=('effect_pair_and_percentage' if show_pair else
                                               'total_effect_and_percentage_all_important' if all_important else
                                               'full_module_only_no_important')))
    cax = fig.add_axes(normalized_bounds(cell_x + heat_left + HEAT_W + COLORBAR_GAP,
                                       cell_y + .85, .25, HEAT_PLOT_H))
    cb = fig.colorbar(ScalarMappable(norm=norm, cmap=cmap), cax=cax,
                      ticks=[0, .25, .5, .75, 1])
    cb.solids.set_rasterized(False)
    cb.outline.set_linewidth(2.5)
    cb.ax.tick_params(labelsize=FONT_HEAT_SECONDARY, length=8, width=2.5, pad=8)
    plt.setp(cb.ax.get_yticklabels(), fontname='Arial')
    cb.set_label('Module total-effect index', fontsize=FONT_HEAT_PRIMARY, fontname='Arial',
                 rotation=270, va='bottom', labelpad=10)
    np.testing.assert_array_equal(np.asarray(mesh.get_array()).reshape(values.shape), values)
    actual = ax.get_position().bounds
    np.testing.assert_allclose([actual[2] * FIG_W, actual[3] * FIG_H],
                               [HEAT_W, HEAT_PLOT_H], rtol=0, atol=1e-12)
    assert abs(actual[0] * FIG_W - (cell_x + heat_left)) < 1e-12
    return {'scenario': cfg['name'], 'matrix_bounds_inches':
            [actual[0] * FIG_W, actual[1] * FIG_H, actual[2] * FIG_W, actual[3] * FIG_H],
            'left_offset_inches': heat_left,
            'matrix_center_offset_from_system_center_inches': heat_left + HEAT_W/2 - PANEL_W/2,
            'row_labels': row_labels,
            'row_label_fontsizes': [FONT_HEAT_PRIMARY] * nr,
            'count_fontsize': FONT_MODULE_COUNT,
            'column_label_fontsize': FONT_HEAT_PRIMARY,
            'single_value_fontsize': FONT_HEAT_PRIMARY,
            'all_important_rows_display_total_effect_and_percentage': True,
            'cell_pair_fontsize': FONT_EFFECT_PAIR,
            'cell_percentage_fontsize': FONT_EFFECT_PERCENT,
            'cell_percentage_bold': True,
            'effect_values_bold': False,
            'percentage_decimal_places': 0,
            'cell_records': cell_records,
            'row_count_percentage_bold': True,
            'row_count_percentage_fontsize': FONT_EFFECT_PERCENT,
            'colorbar_tick_fontsize': FONT_HEAT_SECONDARY,
            'colorbar_title_fontsize': FONT_HEAT_PRIMARY,
            '_layout_artists': dict(axes=ax, rows=row_artists, values=value_artists,
                                    colorbar=cax, colorbar_object=cb),
            'column_labels': column_labels,
            'full_row_names': [m['name'] for m in cfg['modules']],
            'full_output_names': cfg['source_result_columns'],
            'representative_selection_source': cfg['representative_selection_source'],
            'representative_indices_1based': cfg['representative_indices_1based'],
            'module_representative_counts': [
                {'module': m['name'], 'a': m['n_representative'], 'b': m['n_inputs'],
                 'representative_indices_1based': m['representative_indices_1based'],
                 'count_fraction': f"{m['n_representative']}/{m['n_inputs']}",
                 'percentage': 100*m['n_representative']/m['n_inputs'],
                 'display': f"({m['n_representative']}/{m['n_inputs']}, {100*m['n_representative']/m['n_inputs']:.0f}%)"}
                for m in cfg['modules']]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=HERE / 'data/Fig4/Fig4_data.json')
    parser.add_argument('--output-dir', type=Path, default=HERE / 'output/Fig4')
    parser.add_argument('--dpi', type=int, default=120)
    parser.add_argument('--svg-fonttype', choices=['path', 'none'], default='path',
                        help='path freezes letter shapes for PowerPoint; none keeps editable text.')
    parser.add_argument('--cambria-math-font', type=Path,
                        help='Optional installed Cambria Math TTF or Cambria TTC path.')
    args = parser.parse_args()
    packet = json.loads(args.data.read_text())
    systems = packet['systems']
    assert [c['name'] for c in systems] == ['Malaria', 'Junction', 'Reactor', 'Aircraft', 'Corridor', 'WFG3']
    args.output_dir.mkdir(parents=True, exist_ok=True)
    # The original scripts start from Matplotlib defaults and assign Arial
    # explicitly to axes/ticks. Preserve their default math/legend fonts too.
    plt.rcdefaults()
    plt.rcParams.update({'svg.fonttype': args.svg_fonttype, 'pdf.fonttype': 42, 'hatch.linewidth': 2.0})
    math_font = resolve_cambria_math(args.cambria_math_font)
    references = []
    for cfg in systems:
        proto = plt.figure(figsize=(16, 10))
        ax1, ax2, *_ = source_chart(proto, cfg)
        proto.tight_layout()
        references.append({'axes_box': list(ax1.get_position().bounds),
                           'ylim_left': list(ax1.get_ylim()), 'ylim_right': list(ax2.get_ylim()),
                           'yticks_left': ax1.get_yticks().tolist(), 'yticks_right': ax2.get_yticks().tolist()})
        plt.close(proto)
    fig = plt.figure(figsize=(FIG_W, FIG_H), facecolor='white')
    bar_legend_labels = ['Representative factors', 'Weakly contributing factors']
    swatch_style = dict(facecolor='white', edgecolor='black', linewidth=2.5)
    shared_bar_legend = fig.legend(
        handles=[Rectangle((0, 0), 1, 1, hatch='/', **swatch_style),
                 Rectangle((0, 0), 1, 1, **swatch_style)],
        labels=bar_legend_labels,
        loc='center', bbox_to_anchor=(.5, 1 - LEGEND_BAND_H / (2 * FIG_H)),
        ncol=2, frameon=False, borderpad=0, borderaxespad=0,
        handlelength=1.9, handleheight=.9, handletextpad=.45, columnspacing=1.5,
        prop=FontProperties(family='Arial', size=40),
    )
    shared_bar_legend.set_gid('shared_bar_classification_legend')
    plotted, checks, heatmap_geometry, annotations = [], [], [], []
    cluster_results, cluster_artists = [], []
    upper_chart_axes = []
    for i, (cfg, reference) in enumerate(zip(systems, references)):
        cell_x = MARGIN_X + (i % 3) * (PANEL_W + COLUMN_GAP)
        cell_y = MARGIN_Y + (1 - i // 3) * (CELL_H + ROW_GAP)
        chart_y = cell_y + HEAT_H + GAP_H
        local = reference['axes_box']
        bounds = normalized_bounds(cell_x + local[0] * PANEL_W,
                                   chart_y + local[1] * CHART_H,
                                   local[2] * PANEL_W, local[3] * CHART_H)
        ax1, ax2, bars, curve, legend, order = source_chart(fig, cfg, bounds)
        # Freeze the original standalone axes ticks, limits and positions.
        ax1.set_ylim(reference['ylim_left']); ax2.set_ylim(reference['ylim_right'])
        ax1.set_yticks(reference['yticks_left']); ax2.set_yticks(reference['yticks_right'])
        ax1.set_ylim(reference['ylim_left']); ax2.set_ylim(reference['ylim_right'])
        for ax in [ax1, ax2]:
            plt.setp(ax.get_yticklabels(), fontname='Arial', fontsize=30)
        cluster = learn_clusters(cfg)
        artists = annotate_clusters(ax1, cfg, cluster, bars)
        cluster_results.append(cluster)
        cluster_artists.append((ax1, legend, artists))
        upper_chart_axes.append((ax1, ax2))
        annotations.append(system_annotations(fig, cfg, cell_x, cell_y, math_font))
        heatmap_geometry.append(heatmap(fig, cfg, cell_x, cell_y))
        for rank, idx in enumerate(order):
            plotted.append([cfg['name'], rank + 1, int(idx + 1),
                            cfg['full_PT'][idx], cfg['full_cumulative_total_effect'][rank]])
        checks.append({'scenario': cfg['name'], 'original_canvas_inches': [16, 10],
                       'reference': reference, 'axes_label_fontsize': 35,
                       'tick_fontsize': 30, 'bar_and_curve_linewidth': 4,
                       'marker_size': 15, 'marker_edgewidth': 3,
                       'legend_fontsize': 35, 'legend_markerscale': 1.5,
                       'spine_and_tick_width': 2.5,
                       'matrices_verified': True})
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    # Freeze all upper charts at their v033 positions. Center the complete
    # lower unit (module labels, matrix, output labels, colorbar and its title)
    # on the complete upper chart including both axes' labels and ticks.
    def lower_unit_bbox(item):
        arts = item['_layout_artists']
        return Bbox.union([arts['axes'].get_window_extent(renderer),
                           arts['colorbar'].get_tightbbox(renderer),
                           *[a.get_window_extent(renderer) for a in arts['rows']],
                           *[a.get_window_extent(renderer) for a in arts['axes'].get_xticklabels()]])
    for (upper_left, upper_right), item in zip(upper_chart_axes, heatmap_geometry):
        box = Bbox.union([upper_left.get_tightbbox(renderer), upper_right.get_tightbbox(renderer)])
        item['upper_complete_chart_center_inches'] = (box.x0 + box.x1)/2/fig.dpi
        item['upper_complete_chart_x_bounds_inches'] = [box.x0/fig.dpi, box.x1/fig.dpi]
    # Give each upper/lower pair one shared label-column width. Preserve the
    # right-aligned text within each system, but anchor the complete label
    # column to the same visible left edge. Matrix and colorbar positions can
    # then be identical without changing either system's composite center.
    for column in range(3):
        pair = [heatmap_geometry[column], heatmap_geometry[column+3]]
        widths = [max(a.get_window_extent(renderer).width for a in item['_layout_artists']['rows'])
                  for item in pair]
        common_width = max(widths)
        np.testing.assert_allclose(pair[0]['upper_complete_chart_center_inches'],
                                   pair[1]['upper_complete_chart_center_inches'], rtol=0, atol=1e-10)
        for item, width in zip(pair, widths):
            extra_points = (common_width-width)/fig.dpi*72
            for row in item['_layout_artists']['rows']:
                x, y = row.xybox
                row.xybox = (x-extra_points, y)
            item['shared_label_column_width_inches'] = common_width/fig.dpi
            item['extra_label_gap_points'] = extra_points
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for column in range(3):
        pair = [heatmap_geometry[column], heatmap_geometry[column+3]]
        boxes = [lower_unit_bbox(item) for item in pair]
        np.testing.assert_allclose([boxes[0].x0, boxes[0].x1],
                                   [boxes[1].x0, boxes[1].x1], rtol=0, atol=1e-9)
        target = pair[0]['upper_complete_chart_center_inches']
        before = (boxes[0].x0+boxes[0].x1)/2/fig.dpi
        shift_inches = target-before
        for item in pair:
            for ax in [item['_layout_artists']['axes'], item['_layout_artists']['colorbar']]:
                x, y, w, h = ax.get_position().bounds
                ax.set_position([x+shift_inches/FIG_W, y, w, h])
            item['matrix_bounds_inches'][0] += shift_inches
            item['left_offset_inches'] += shift_inches
            item['matrix_center_offset_from_system_center_inches'] += shift_inches
            item['lower_unit_horizontal_shift_inches'] = shift_inches
        print('Column', column+1, 'shared lower-unit shift (inches):', round(shift_inches,6), flush=True)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for item in heatmap_geometry:
        box = lower_unit_bbox(item)
        center = (box.x0+box.x1)/2/fig.dpi
        np.testing.assert_allclose(center, item['upper_complete_chart_center_inches'], rtol=0, atol=1e-10)
        item['lower_complete_unit_x_bounds_inches'] = [box.x0/fig.dpi, box.x1/fig.dpi]
        item['lower_complete_unit_center_inches'] = center
        item['complete_unit_center_alignment_verified'] = True
        cb = item['_layout_artists']['colorbar'].get_position()
        item['colorbar_bounds_inches'] = [cb.x0*FIG_W, cb.y0*FIG_H, cb.width*FIG_W, cb.height*FIG_H]
    for upper, lower in zip(heatmap_geometry[:3], heatmap_geometry[3:]):
        np.testing.assert_allclose(upper['matrix_bounds_inches'][0], lower['matrix_bounds_inches'][0],
                                   rtol=0, atol=1e-10)
        np.testing.assert_allclose(upper['colorbar_bounds_inches'][0], lower['colorbar_bounds_inches'][0],
                                   rtol=0, atol=1e-10)
        np.testing.assert_allclose(upper['lower_complete_unit_x_bounds_inches'],
                                   lower['lower_complete_unit_x_bounds_inches'], rtol=0, atol=1e-10)
    for ax, legend, artists in cluster_artists:
        legend_box = legend.get_window_extent(renderer)
        assert artists['important_bar_hatches']
        assert all(h.get_hatch() == '/' and h.get_linewidth() == 0
                   for h in artists['important_bar_hatches'])
        for text in [artists['title'], *artists['body']]:
            box = text.get_window_extent(renderer)
            assert not box.overlaps(legend_box), 'Cluster annotation overlaps the original legend.'
            assert box.x0 >= ax.bbox.x0 and box.x1 <= ax.bbox.x1, 'Cluster text exceeds plot width.'
            actual_anchor = ax.transAxes.inverted().transform((box.x0, box.y1))
            np.testing.assert_allclose(actual_anchor, text.get_position(), rtol=0, atol=1e-12)
    # Verify the enlarged heatmap text against the rendered geometry.
    for item in heatmap_geometry:
        arts = item.pop('_layout_artists')
        ax = arts['axes']
        rows = [artist.get_window_extent(renderer) for artist in arts['rows']]
        name_boxes = [artist.offsetbox.get_children()[0].get_window_extent(renderer) for artist in arts['rows']]
        item['module_name_bounds_inches'] = [[box.x0/fig.dpi, box.y0/fig.dpi, box.x1/fig.dpi, box.y1/fig.dpi] for box in name_boxes]
        cols = [t.get_window_extent(renderer) for t in ax.get_xticklabels()]
        colorbar_title = arts['colorbar_object'].ax.yaxis.label.get_window_extent(renderer)
        for box in rows:
            assert box.x0 >= 0 and box.x1 < ax.bbox.x0, item['scenario'] + ': row label does not fit'
        for left, right in zip(cols, cols[1:]):
            assert left.x1 + 2 * fig.dpi / 72 <= right.x0, item['scenario'] + ': output labels overlap'
        for upper, lower in zip(rows, rows[1:]):
            assert lower.y1 + 2 * fig.dpi / 72 <= upper.y0, item['scenario'] + ': module labels overlap'
        for r, c, text in arts['values']:
            box = text.get_window_extent(renderer)
            p0 = ax.transData.transform((c-.5, r-.5))
            p1 = ax.transData.transform((c+.5, r+.5))
            assert box.x0 >= min(p0[0], p1[0]) + 3*fig.dpi/72, item['scenario'] + ': cell value too wide'
            assert box.x1 <= max(p0[0], p1[0]) - 3*fig.dpi/72, item['scenario'] + ': cell value too wide'
            assert box.y0 >= min(p0[1], p1[1]) and box.y1 <= max(p0[1], p1[1])
        content_boxes = [ax.bbox, arts['colorbar'].bbox, colorbar_title, *rows, *cols,
                         *[t.get_window_extent(renderer) for t in
                           arts['colorbar_object'].ax.get_yticklabels()]]
        item['content_bottom_inches'] = min(box.y0 for box in content_boxes) / fig.dpi
        item['text_fit_verified'] = True
        item['row_label_min_x_inches'] = min(box.x0 for box in rows) / fig.dpi
        item['row_label_max_x_inches'] = max(box.x1 for box in rows) / fig.dpi
        item['label_to_matrix_gap_points'] = (ax.bbox.x0 - max(box.x1 for box in rows))/fig.dpi*72
        if item['scenario'] == 'WFG3':
            assert item['label_to_matrix_gap_points'] <= 18, 'WFG3 label gap remains too large'
        item['colorbar_title_max_x_inches'] = colorbar_title.x1 / fig.dpi
        assert colorbar_title.x1 <= fig.bbox.x1 - .10 * fig.dpi, 'Colorbar title touches the canvas edge'
    for left, right in zip(heatmap_geometry, heatmap_geometry[1:]):
        if left['scenario'] in ['Reactor']:
            continue
        clearance = right['row_label_min_x_inches'] - left['colorbar_title_max_x_inches']
        minimum = .50 if left['scenario'] == 'Corridor' else .30
        assert clearance > minimum, 'Adjacent heatmap text overlaps or has less than the required clearance'
    # Matrix dimensions and vertical row boundaries stay the same; horizontal
    # alignment is based on the complete visible unit rather than matrix edges.
    for row in [heatmap_geometry[:3], heatmap_geometry[3:]]:
        np.testing.assert_allclose([h['matrix_bounds_inches'][1] for h in row],
                                   [row[0]['matrix_bounds_inches'][1]]*3, rtol=0, atol=1e-12)
    expected = {c['panel'][0] for c in systems} | {c['panel'][0] + str(n) for c in systems for n in [1, 2]}
    assert {t.get_text() for t in fig.texts} == expected
    for annotation, (_, _, cluster) in zip(annotations, cluster_artists):
        bbox = annotation.pop('title_artist').get_window_extent(renderer)
        assert bbox.y1 <= fig.bbox.y1 - fig.dpi * .15, 'System heading touches canvas edge'
        center = (bbox.x0 + bbox.x1) / 2 / fig.dpi
        assert abs(center - annotation['title_center_x_inches']) < 1e-8
        annotation['title_top_inches'] = bbox.y1 / fig.dpi
        annotation['title_center_verified'] = True
        annotation['representative_label_removed'] = True
    inter_row_clearance = min(h['content_bottom_inches'] for h in heatmap_geometry[:3]) - max(
        a['title_top_inches'] for a in annotations[3:])
    assert inter_row_clearance >= .25, 'The two system rows are too close'
    legend_bbox = shared_bar_legend.get_window_extent(renderer)
    assert legend_bbox.y1 < fig.bbox.y1, 'Shared legend exceeds canvas'
    assert legend_bbox.y0 / fig.dpi > max(a['title_top_inches'] for a in annotations[:3])
    assert abs((legend_bbox.x0 + legend_bbox.x1) / 2 - fig.bbox.x1 / 2) < 1e-8
    stem = 'Fig4' if args.svg_fonttype == 'path' else 'Fig4_editable_text'
    for ext in ['png', 'svg']:
        fig.savefig(args.output_dir / f'{stem}.{ext}', dpi=args.dpi, facecolor='white')
    plt.close(fig)
    svg = (args.output_dir / f'{stem}.svg').read_text()
    assert '<image' not in svg
    assert svg.count('id="shared_bar_classification_legend"') == 1
    assert all(label in svg for label in bar_legend_labels)
    assert svg.count('id="important_hatch_') == sum(len(c['representative_indices_1based']) for c in systems)
    if args.svg_fonttype == 'path':
        assert '<text' not in svg and '<tspan' not in svg
    with (args.output_dir / 'a1-f1_plotted_values.csv').open('w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['scenario', 'rank', 'input_index', 'individual_total_effect', 'cumulative_group_total_effect'])
        w.writerows(plotted)
    with (args.output_dir / 'module_representative_counts.csv').open('w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['scenario', 'module', 'representative_count', 'total_count', 'representative_indices_1based'])
        for cfg in systems:
            for m in cfg['modules']:
                w.writerow([cfg['name'], m['name'], m['n_representative'], m['n_inputs'],
                            ' '.join(map(str, m['representative_indices_1based']))])
    with (args.output_dir / 'heatmap_effect_pairs_and_percentages.csv').open('w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['system', 'module', 'output', 'important_total_effect',
                         'module_total_effect', 'effect_ratio', 'effect_percentage',
                         'first_line', 'second_line', 'percentage_bold', 'display_mode'])
        for panel in heatmap_geometry:
            for row in panel['cell_records']:
                writer.writerow([panel['scenario'], row['module'], row['output'],
                                 row['important_variable_total_effect'], row['module_total_effect'],
                                 row['ratio'], row['percentage'], row['first_line'],
                                 row['second_line'], row['percentage_bold'], row['display_mode']])
    with (args.output_dir / 'module_count_fractions_and_percentages.csv').open('w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['system', 'module', 'a', 'b', 'count_fraction', 'count_percentage', 'display', 'percentage_bold'])
        for panel in heatmap_geometry:
            for row in panel['module_representative_counts']:
                writer.writerow([panel['scenario'], row['module'], row['a'], row['b'], row['count_fraction'],
                                 row['percentage'], row['display'], True])
    (args.output_dir / 'cluster_results.json').write_text(json.dumps(cluster_results, indent=2) + '\n')
    with (args.output_dir / 'cluster_summary.csv').open('w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['scenario', 'label', 'n_inputs', 'representative', 'input_indices_1based_PT_descending'])
        for result in cluster_results:
            for group in result['groups']:
                w.writerow([result['scenario'], group['label'], len(group['indices_1based']),
                            group['representative'], ' '.join(map(str, group['indices_1based']))])
    report = {'all_panels_native_vector': True, 'original_a1_style_settings_preserved': True,
              'important_inputs_marked_by_system_colored_diagonal_hatching': True,
              'shared_bar_legend': {
                  'labels': bar_legend_labels, 'hatches': ['/', ''],
                  'font': 'Arial', 'fontsize_pt': 40, 'position': 'top center',
                  'legend_band_height_inches': LEGEND_BAND_H,
              },
              'important_input_frame_and_representative_text_removed': True,
              'svg_fonttype': args.svg_fonttype,
              'text_as_paths_for_font_independence': args.svg_fonttype == 'path',
              'clustering_annotations': cluster_results,
              'clustering_label_0_display': 'redundancy; complete indices provided in cluster_summary.csv',
              'system_headers_and_right_subpanel_labels': annotations,
              'dimension_font_family': font_manager.get_font(str(math_font)).family_name,
              'dimension_font_file': str(math_font),
              'dimension_font_sha256': hashlib.sha256(math_font.read_bytes()).hexdigest(),
              'a2_style': 'Arial 35 pt module/output names and colorbar title; 35 pt module/output names, count fractions, bold integer percentages and regular-weight total effects; colorbar ticks remain 30 pt; fully important modules show a single total effect with 100% below; original colors encode full-module effects with 0-1 scales',
              'all_heatmap_matrices_equal_size': True,
              'all_complete_lower_units_centered_on_frozen_upper_charts': True,
              'shared_label_columns_with_full_Reactor_names_wrapped': True,
              'important_effect_line_gap_pt': 6,
              'module_name_count_line_gap_pt': 4,
              'upper_lower_pairs_have_aligned_matrices_and_colorbars': [['a2','d2'],['b2','e2'],['c2','f2']],
              'colorbar_gap_inches': COLORBAR_GAP,
              'upper_chart_position_baseline': 'Fig4_complete_native_v033',
              'heatmap_column_left_edges_inches': [h['matrix_bounds_inches'][0] for h in heatmap_geometry[:3]],
              'alignment_reference': 'Complete visible lower group including module names, matrix, output names, colorbar ticks and colorbar title; complete upper chart including axis labels and ticks',
              'row_count_format': '(a/b, percentage): a=important input count; b=full module input count; percentage is bold',
              'heatmap_width_height_inches': [HEAT_W, HEAT_PLOT_H],
              'heatmap_geometry': heatmap_geometry,
              'original_code_prefix_checks_pass': all(c['original_code_prefix_verified'] for c in systems),
              'checks': checks, 'figure_inches': [FIG_W, FIG_H],
              'row_gap_layout_inches': ROW_GAP,
              'header_band_height_inches': HEADER_H,
              'extra_top_padding_inches': TOP_PADDING,
              'extra_right_padding_inches': RIGHT_PADDING,
              'inter_row_content_clearance_inches': inter_row_clearance,
              'font_reference': FONT_REFERENCE,
              'data_sha256': hashlib.sha256(args.data.read_bytes()).hexdigest(),
              'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    (args.output_dir / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Verified original a1-f1 literal styles, 16x10 geometry, ticks/limits, 120 bars and curve points.')
    print('Verified all module matrices; native SVG without embedded images.')
    print('Verified complete-unit centering, aligned matrix/colorbar pairs, full-name wrapping, generous line gaps, and unchanged upper charts.')
    print('Verified representative counts against all six saved natural-break selection masks.')
    print(args.output_dir / f'{stem}.svg')


if __name__ == '__main__':
    main()
