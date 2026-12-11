"""Replot all six original Monte Carlo convergence curves in one figure.
Run: python plot_monte_carlo.py
Reads numerical NPY inputs only. No saved SVG/image panels are opened.
Original ball highlights are recreated with vector circles.
"""
from pathlib import Path
import argparse
import csv
import hashlib
import json
import tempfile
import xml.etree.ElementTree as ET

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Circle, FancyBboxPatch
from matplotlib.lines import Line2D
from matplotlib.offsetbox import DrawingArea, AnnotationBbox, TextArea, HPacker, AnchoredOffsetbox

HERE=Path(__file__).resolve().parent
PANEL_W, PANEL_H, HEADER_H = 12., 7., 1.0
MARGIN_X, MARGIN_Y, COLUMN_GAP, ROW_GAP = .40, .35, .45, .65
FIG_W=2*MARGIN_X + 3*PANEL_W + 2*COLUMN_GAP
FIG_H=2*MARGIN_Y + 2*(PANEL_H+HEADER_H) + ROW_GAP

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


def ball_artist(ax, xy, color, diameter=16., coords='data', zorder=3):
    """Original 40 px × zoom 0.4 ball and 40 px × zoom 0.5 legend ball.

    Vector recreation: colored disc plus the original white (100/255 alpha)
    highlight at the upper-left, occupying 15%-55% of the source image.
    """
    box=DrawingArea(diameter,diameter,0,0)
    box.add_artist(Circle((diameter/2,diameter/2),diameter/2,
                          facecolor=color,edgecolor='none'))
    box.add_artist(Circle((.35*diameter,.65*diameter),.20*diameter,
                          facecolor=(1,1,1,100/255),edgecolor='none'))
    artist=AnnotationBbox(box,xy,frameon=False,pad=0.,xycoords=coords,
                         box_alignment=(.5,.5),zorder=zorder)
    ax.add_artist(artist)
    return artist


def convergence_values(cfg, data_dir):
    data=np.load((data_dir/cfg['data_file']).resolve(),allow_pickle=False)
    assert data.shape==(20,cfg['d']) and np.isfinite(data).all()
    assert hashlib.sha256(((data_dir/cfg['data_file']).resolve()).read_bytes()).hexdigest()==cfg['data_sha256']
    values=np.zeros(20)
    if cfg['metric']=='WMAPE':
        real=np.load(data_dir/cfg['reference_file'],allow_pickle=False)
        assert real.shape==(cfg['d'],) and np.abs(real).sum()>0
        for i in range(20):
            values[i]=np.sum(np.abs(real-data[i,:]))/np.sum(np.abs(real))
    else:
        for i in range(20):
            values[i]=np.sum(data[i,:])
    start=cfg['start_index']
    x=np.arange(start,20)
    y=values[start:]
    best_x=cfg['chosen_exponent']-1
    best_y=values[best_x]
    # The numerical oracle was obtained by executing the numeric prefix of
    # each original author-supplied plotting script, not this implementation.
    oracle=cfg['expected_from_original_code']
    np.testing.assert_array_equal(x,oracle['x_zero_based'])
    np.testing.assert_array_equal(y,oracle['y'])
    assert best_y==oracle['chosen_y']
    return x,y,best_x,best_y


def draw_curve(fig,cfg,values,bounds=None):
    """Literal original 12×7 curve style, parameterized across six systems."""
    x,y,best_x,best_y=values
    ax=fig.add_subplot(111) if bounds is None else fig.add_axes(bounds)
    line,=ax.plot(x,y,linestyle='-',color=cfg['color'],linewidth=5,zorder=1)
    for xi,yi in zip(x,y):
        ball_artist(ax,(xi,yi),cfg['color'])
    star,=ax.plot(best_x,best_y,marker='*',markersize=40,
                 markerfacecolor='none',markeredgecolor='#7A66B9',
                 markeredgewidth=2,linestyle='',zorder=4)
    ax.set_xlabel('Monte Carlo sample size',fontsize=27,fontname='Arial',labelpad=10)
    ax.set_ylabel('WMAPE' if cfg['metric']=='WMAPE' else 'Convergence curve',
                  fontsize=27,fontname='Arial',labelpad=10)
    ax.set_xticks(x)
    ax.set_xticklabels(x+1,ha='center',fontsize=24,fontname='Arial')
    ax.tick_params(axis='both',labelsize=24,length=8,width=2.5)
    ax.text(1,-.02,r'$2^x$',transform=ax.transAxes,fontsize=24,va='top',ha='center')
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.spines['left'].set_linewidth(2.5)
    ax.spines['bottom'].set_linewidth(2.5)
    legend_x,legend_y=.725,.8
    wfg=cfg['metric']=='WMAPE'
    box=FancyBboxPatch((legend_x-.07,legend_y-(.045 if wfg else .074)),
                       .24 if wfg else .272,.09 if wfg else .12,
                       transform=ax.transAxes,
                       boxstyle='round,pad=0.02,rounding_size=0.015',
                       linewidth=2.5,edgecolor='black',facecolor='white',zorder=4)
    ax.add_patch(box)
    ax.add_line(Line2D([legend_x-.07,legend_x+.07],[legend_y,legend_y],
                       transform=ax.transAxes,color=cfg['color'],
                       linewidth=4 if cfg['name']=='Reactor' else 5,zorder=6))
    ball_artist(ax,(legend_x,legend_y),cfg['color'],diameter=20.,coords='axes fraction',zorder=6)
    legend_text=ax.text(legend_x+(.089 if wfg else .085),legend_y-(0 if wfg else .02),
                        r'$\mathit{\hat{P}_{i}^{\mathrm{total}}}$' if wfg else
                        r'$\sum_{i} \mathit{\hat{P}_{i}^{\mathrm{total}}}$',
                        transform=ax.transAxes,fontsize=27,va='center',ha='left',zorder=7)
    fig.canvas.draw()
    y0,y1=ax.get_ylim()
    ax.axvline(best_x,ymin=0,ymax=(best_y-y0)/(y1-y0),ls='--',color='gray',lw=2.5)
    np.testing.assert_array_equal(line.get_xdata(),x)
    np.testing.assert_array_equal(line.get_ydata(),y)
    assert star.get_xdata()[0]==best_x and star.get_ydata()[0]==best_y
    return ax,legend_text


def add_title(fig,cfg,letter,cx,cy,math_font):
    top=cy+PANEL_H+HEADER_H-.08
    panel=fig.text((cx+.04)/FIG_W,top/FIG_H,letter,fontname='Arial',
                   fontsize=34,fontweight='bold',va='top')
    title=HPacker(children=[
        TextArea(cfg['name'],textprops={'fontproperties':FontProperties(family='Arial',weight='bold',size=34)}),
        TextArea(f'(𝑑 = {cfg["d"]})',textprops={'fontproperties':FontProperties(fname=str(math_font),size=34)})],
        align='baseline',pad=0,sep=9)
    artist=AnchoredOffsetbox(loc='upper center',child=title,frameon=False,
                             bbox_to_anchor=((cx+PANEL_W/2)/FIG_W,top/FIG_H),
                             bbox_transform=fig.transFigure,pad=0,borderpad=0)
    fig.add_artist(artist)
    return panel,artist


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=HERE/'data/Monte_Carlo/config.json')
    parser.add_argument('--output-dir',type=Path,default=HERE/'output/Supplementary_Figure_10')
    parser.add_argument('--dpi',type=int,default=160)
    parser.add_argument('--cambria-math-font',type=Path)
    parser.add_argument('--svg-fonttype',choices=['path','none'],default='path')
    args=parser.parse_args()
    systems=json.loads(args.data.read_text())['systems']
    assert [c['name'] for c in systems]==['Malaria','Junction','Reactor','Aircraft','Corridor','WFG3']
    args.output_dir.mkdir(parents=True,exist_ok=True)
    plt.rcdefaults()
    plt.rcParams.update({'svg.fonttype':args.svg_fonttype,'pdf.fonttype':42})
    math_font=resolve_cambria_math(args.cambria_math_font)
    refs=[]
    all_values=[]
    for cfg in systems:
        values=convergence_values(cfg,args.data.parent)
        all_values.append(values)
        prototype=plt.figure(figsize=(12,7))
        ax,_=draw_curve(prototype,cfg,values)
        prototype.tight_layout()
        refs.append({'axes_box':list(ax.get_position().bounds),
                     'ylim':list(ax.get_ylim()),'yticks':ax.get_yticks().tolist()})
        plt.close(prototype)
    fig=plt.figure(figsize=(FIG_W,FIG_H),facecolor='white')
    axes=[];titles=[];legend_texts=[];table=[];checks=[];best_size_labels=[]
    for i,(cfg,values,ref) in enumerate(zip(systems,all_values,refs)):
        cx=MARGIN_X+(i%3)*(PANEL_W+COLUMN_GAP)
        cy=MARGIN_Y+(1-i//3)*(PANEL_H+HEADER_H+ROW_GAP)
        bx,by,bw,bh=ref['axes_box']
        bounds=[(cx+bx*PANEL_W)/FIG_W,(cy+by*PANEL_H)/FIG_H,
                bw*PANEL_W/FIG_W,bh*PANEL_H/FIG_H]
        ax,text=draw_curve(fig,cfg,values,bounds)
        ax.set_yticks(ref['yticks']); ax.set_ylim(ref['ylim'])
        # Add after freezing the original axes so labels do not change layout.
        style=cfg['best_size_annotation']
        label=ax.annotate(style['text'],(values[2],values[3]),
                          xytext=style['offset_points'],textcoords='offset points',
                          fontname=style['font_family'],fontsize=style['font_size_pt'],
                          fontweight=style['font_weight'],ha='left',va='baseline',
                          annotation_clip=False,zorder=8)
        label.set_gid('best_size_'+cfg['name'])
        best_size_labels.append(label)
        axes.append(ax);legend_texts.append(text)
        titles.append(add_title(fig,cfg,chr(ord('a')+i),cx,cy,math_font))
        x,y,best_x,best_y=values
        for xi,yi in zip(x,y):
            table.append([cfg['name'],cfg['metric'],int(xi+1),int(2**(xi+1)),
                          float(yi),bool(xi==best_x)])
        checks.append({'system':cfg['name'],'n_points':len(x),'metric':cfg['metric'],
                       'chosen_exponent':int(best_x+1),'chosen_sample_count':int(2**(best_x+1)),
                       'chosen_y':float(best_y),'original_numeric_prefix_exact_match':True,
                       'source_sha256':cfg['source_sha256'],'data_sha256':cfg['data_sha256'],
                       'original_12x7_axes_geometry':ref,
                       'axes_bounds_inches':[v*s for v,s in zip(bounds,[FIG_W,FIG_H,FIG_W,FIG_H])],
                       'curve_color':cfg['color'],'line_width':5,'axis_title_fontsize':27,
                       'tick_fontsize':24,'star_size':40,'best_size_annotation':style})
    fig.canvas.draw(); renderer=fig.canvas.get_renderer()
    # Original source labels/ticks are preserved; titles must not touch axes.
    title_gaps=[]
    for label,ax,cfg in zip(best_size_labels,axes,systems):
        b=label.get_window_extent(renderer); a=ax.get_window_extent(renderer)
        assert b.x0>=a.x0 and b.x1<=a.x1,('Best-size label outside axes',cfg['name'])
        assert b.y0>a.y0 and b.y1<a.y1
        assert label.get_fontfamily()==['Arial'] and label.get_fontsize()==34
        checks[systems.index(cfg)]['best_size_label_bbox_inches']=[b.x0/fig.dpi,b.y0/fig.dpi,b.x1/fig.dpi,b.y1/fig.dpi]
    for ax,pair in zip(axes,titles):
        title_bottom=min(t.get_window_extent(renderer).y0 for t in pair)
        axis_top=ax.get_tightbbox(renderer).y1
        gap=(title_bottom-axis_top)/fig.dpi
        assert gap>.10,('Title too close to plot',gap)
        title_gaps.append(gap)
    for i in range(3):
        top=axes[i].get_tightbbox(renderer)
        bottom=axes[i+3].get_tightbbox(renderer)
        lower_title=max(t.get_window_extent(renderer).y1 for t in titles[i+3])
        assert top.y0>lower_title+fig.dpi*.10
    stem='Supplementary_Figure_10'
    fig.savefig(args.output_dir/f'{stem}.svg',facecolor='white')
    fig.savefig(args.output_dir/f'{stem}.png',dpi=args.dpi,facecolor='white')
    tree=ET.parse(args.output_dir/f'{stem}.svg')
    assert not tree.findall('.//{http://www.w3.org/2000/svg}image')
    with (args.output_dir/'plotted_values.csv').open('w',newline='') as f:
        writer=csv.writer(f);writer.writerow(['system','metric','exponent','Monte_Carlo_samples','value','chosen_by_original_code']);writer.writerows(table)
    report={'status':'PASS','one_plotting_script':True,'saved_svg_inputs_used':False,
            'all_markers_and_text_native_vector':True,'original_numeric_results_exact_match':True,
            'layout':'2 rows x 3 columns','figure_inches':[FIG_W,FIG_H],
            'title_clearances_inches':title_gaps,'dimension_font_family':'Cambria Math',
            'metric_note':'First five: sum of total indices. WFG3: sum(abs(real-estimate))/sum(abs(real)), dimensionless ratio.',
            'best_size_labels':'Six Arial bold 34 pt labels, source-relative offsets in data/config.json; measured from supplied Fig4.svg.',
            'selection_note':'Chosen exponents are copied from each source; no new convergence selection criterion is inferred.',
            'marker_note':'Original procedurally generated ball PNGs recreated as vector circles with the same colored disc and white highlight.',
            'checks':checks,'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    (args.output_dir/'verification.json').write_text(json.dumps(report,indent=2)+'\n')
    plt.close(fig)
    print(f'PASS: {len(table)} points, six source-code numeric oracles, vector-only SVG.')
    print(args.output_dir/f'{stem}.svg')


if __name__=='__main__':
    main()
