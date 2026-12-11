#!/usr/bin/env python3
"""Draw Supplementary Figure 8 from the saved MSG test predictions.

All outputs, first 1000 test rows, ten fits, ten budgets, original colours,
line widths and central99/full x limits are retained. No training or SVG input.
"""
from pathlib import Path
import argparse
import base64,io,json,hashlib
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap,Normalize
from matplotlib.lines import Line2D
from matplotlib.font_manager import FontProperties
from matplotlib.offsetbox import AnnotationBbox,HPacker,TextArea
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
SOURCE=Path(__file__).resolve().parent/'data/MSG_error_ecdf.json'
OUT=Path(__file__).resolve().parent/'output/Supplementary_Figure_8'
from audit_panel_alignment import require_matplotlib_panel_alignment


def math_font():
    """Match the reference figure: native italic d, upright numbers/operators."""
    from plot_supplementary_fig9 import dimension_font
    return dimension_font()


def embed_font(path):
    from fontTools import subset
    ns='http://www.w3.org/2000/svg';ET.register_namespace('',ns)
    tree=ET.parse(path);root=tree.getroot();font=subset.load_font(math_font().get_file(),subset.Options())
    selection=subset.Subsetter();selection.populate(text='d');selection.subset(font)
    buffer=io.BytesIO();font.save(buffer)
    defs=root.find('{'+ns+'}defs')
    if defs is None:defs=ET.SubElement(root,'{'+ns+'}defs')
    css=ET.SubElement(defs,'{'+ns+'}style',{'type':'text/css'})
    css.text="@font-face {font-family:'Cambria Math Native Italic d';src:url(data:font/ttf;base64,"+base64.b64encode(buffer.getvalue()).decode()+") format('truetype');}"
    for node in root.iter('{'+ns+'}text'):
        value=node.text or ''
        if 'font-family:Cambria Math;' not in node.get('style','') or 'd' not in value:continue
        before,after=value.split('d',1);node.text=before or None
        span=ET.SubElement(node,'{'+ns+'}tspan',{'style':"font-family:'Cambria Math Native Italic d';"})
        span.text='d';span.tail=after
    tree.write(path,encoding='utf-8',xml_declaration=True)


def prepare():
    manifest = json.loads(SOURCE.read_text())
    datasets = []
    hashes = {}
    for spec in manifest:
        truth_path = ROOT / spec['system'] / 'MSG/y_Testing_set.xlsx'
        truth = pd.read_excel(truth_path, header=None, nrows=1000).to_numpy(dtype=float)
        scales = np.mean(np.abs(truth), axis=0)
        np.testing.assert_allclose(scales, spec['normalization_scales'], rtol=1e-12)
        curves = []
        for record in spec['records']:
            relative = record['prediction_source']
            path = ROOT / relative
            hashes[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
            if hashes[relative] != record['prediction_sha256']:
                raise ValueError(f'Prediction input differs from the archived results: {relative}')
            pred = np.load(path, allow_pickle=False)[:, :len(truth), :]
            assert pred.shape == (10, *truth.shape) and np.isfinite(pred).all()
            errors = (100 * np.abs(pred - truth[None, :, :]) / scales).mean(axis=2)
            thresholds = np.unique(np.r_[0., errors.ravel()])
            cdf = np.vstack([
                np.searchsorted(np.sort(fit), thresholds, side='right') / len(truth)
                for fit in errors
            ])
            mean = cdf.mean(axis=0)
            np.testing.assert_allclose(
                thresholds[np.searchsorted(mean, .99)],
                record['threshold_at_99_percent_attainment'], rtol=1e-12,
            )
            curves.append(dict(budget=record['budget'], ratio=record['budget'] / spec['d'],
                               selected=record['selected'], thresholds=thresholds, mean=mean))
        datasets.append(dict(spec=spec, curves=curves))
    (OUT/'source_SHA256.json').write_text(json.dumps(hashes, indent=2) + '\n')
    return datasets


def draw(datasets,mode):
    colors=LinearSegmentedColormap.from_list('budget_blues',plt.get_cmap('Blues')(np.linspace(.28,.93,128)))
    norm=Normalize(1,10,clip=False);selected_color='#7A66B9'
    width,height=183.,109.;plot_width=183*.885/3.7;plot_height=151*.51/2.9
    lefts=[183*.09+i*plot_width*1.35 for i in range(3)]
    fig=plt.figure(figsize=(width/25.4,height/25.4));axes=[];ids=[];letters=[]
    math=math_font();comparisons=[]
    for i,data in enumerate(datasets):
        s=data['spec'];top=[14.,56.][i//3]
        ax=fig.add_axes([lefts[i%3]/width,(height-top-plot_height)/height,plot_width/width,plot_height/height])
        axes.append(ax);pid=chr(97+i);ids.append(pid)
        xmax,step=s['full_limit' if mode=='full' else 'central99_limit']
        for curve in sorted(data['curves'],key=lambda c:c['selected']):
            grid=np.unique(np.r_[curve['thresholds'][curve['thresholds']<=xmax],xmax])
            idx=np.searchsorted(curve['thresholds'],grid,side='right')-1
            line,=ax.step(grid,curve['mean'][idx]*100,where='post',
                color=selected_color if curve['selected'] else colors(norm(curve['ratio'])),
                linewidth=1.65 if curve['selected'] else .65,zorder=5 if curve['selected'] else 2)
            assert np.array_equal(line.get_xdata(),grid)
            assert np.array_equal(line.get_ydata(),curve['mean'][idx]*100)
            comparisons.append(dict(system=s['system'],budget=curve['budget'],exact_v005_curve=True))
        ax.set_xlim(0,xmax);ax.set_ylim(0,102)
        ax.set_xticks(np.arange(0,xmax+.01*step,step));ax.set_yticks([0,20,40,60,80,100])
        ax.set_xlabel('Error threshold (%)',fontsize=7,labelpad=4)
        if i%3==0:ax.set_ylabel('Test configurations (%)',fontsize=7,labelpad=4)
        ax.tick_params(length=2.5,width=.6,labelsize=6.5)
        ax.grid(axis='y',color='#e7eaf0',lw=.4);ax.set_axisbelow(True)
        fig.canvas.draw()
        panel_left=ax.get_tightbbox(fig.canvas.get_renderer()).x0
        label_x=ax.transAxes.inverted().transform((panel_left,0))[0]
        title=HPacker(children=[TextArea(s['system'],textprops=dict(fontname='Arial',fontsize=8,fontweight='bold')),
            TextArea('(',textprops=dict(fontname='Arial',fontsize=8)),
            TextArea(f"d = {s['d']}",textprops=dict(fontproperties=math,fontsize=8)),
            TextArea(')',textprops=dict(fontname='Arial',fontsize=8))],align='baseline',pad=0,sep=0)
        # A real space separates the system name and Arial parentheses.
        title.get_children()[0]._text.set_text(s['system']+' ')
        ax.add_artist(AnnotationBbox(title,(.5,1+2.5/plot_height),xycoords=ax.transAxes,
            box_alignment=(.5,0),frameon=False,pad=0,annotation_clip=False))
        letters.append(ax.text(label_x,1+2.5/plot_height,pid,transform=ax.transAxes,
            ha='left',va='bottom',fontsize=8,fontweight='bold',clip_on=False))
    handles=[Line2D([],[],color=colors(.6),lw=.65,label='All other available budgets'),
             Line2D([],[],color=selected_color,lw=1.65,label='Selected budget')]
    fig.legend(handles=handles,loc='center',bbox_to_anchor=(.55,1-3/height),ncol=2,frameon=False,
        fontsize=7.5,handlelength=2.5,columnspacing=2,handletextpad=.6)
    cax=fig.add_axes([.32,(height-96)/height,.43,2/height])
    cb=fig.colorbar(plt.cm.ScalarMappable(norm=norm,cmap=colors),cax=cax,orientation='horizontal')
    cb.set_ticks(range(1,11));cb.set_ticklabels([f'{k}d' for k in range(1,11)])
    for label in cb.ax.get_xticklabels():label.set_fontproperties(math);label.set_fontsize(6.5)
    cb.ax.tick_params(length=2);cb.set_label('Training budget (multiples of the reference d)',fontsize=7,labelpad=3)
    cb.outline.set_linewidth(.5)
    fig.canvas.draw();stem=f'Supplementary_Figure_8_{mode}'
    # Align to final PDF text bounds; raster and PDF font metrics differ slightly.
    import fitz
    proof=io.BytesIO();fig.savefig(proof,format='pdf');doc=fitz.open(stream=proof.getvalue(),filetype='pdf')
    spans=[s for b in doc[0].get_text('dict')['blocks'] if 'lines' in b for l in b['lines'] for s in l['spans']]
    for ax,letter in zip(axes,letters):
        bb=ax.get_position();x=bb.x0*fig.get_figwidth()*72
        top=(1-bb.y1)*fig.get_figheight()*72;bottom=(1-bb.y0)*fig.get_figheight()*72
        candidates=[s['bbox'][0] for s in spans
            if s['text'] in ['Test configurations (%)','0','20','40','60','80','100']
            and x-50<s['bbox'][0]<x and s['bbox'][2]<=x+.5
            and top-2<.5*(s['bbox'][1]+s['bbox'][3])<bottom+2]
        left=min(candidates);pos=letter.get_position()
        letter.set_position((ax.transAxes.inverted().transform((left*fig.dpi/72,0))[0],pos[1]))
    fig.canvas.draw()
    require_matplotlib_panel_alignment(fig,panel_ids=ids,axes=axes,
        row_groups=[ids[:3],ids[3:]],column_groups=[[ids[i],ids[i+3]] for i in range(3)],
        require_panel_labels=False,strict=True,json_out=OUT/f'{stem}.alignment.json',overlay_svg=OUT/f'{stem}.alignment.svg')
    fig.savefig(OUT/f'{stem}.png',dpi=600);fig.savefig(OUT/f'{stem}.pdf',dpi=600)
    fig.savefig(OUT/f'{stem}.svg',dpi=600);embed_font(OUT/f'{stem}.svg')
    # Word-compatible vector copy: glyph outlines do not require font loading.
    # Retain the original editable SVG and PDF alongside this additional export.
    with plt.rc_context({'svg.fonttype':'path'}):
        fig.savefig(OUT/f'{stem}_Word.svg',dpi=600)
    plt.close(fig)
    (OUT/f'{mode}_curve_verification.json').write_text(json.dumps(comparisons,indent=2)+'\n')


def main():
    global OUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=OUT)
    args = parser.parse_args()
    OUT = args.output_dir
    OUT.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['Arial','Helvetica','DejaVu Sans'],
        'font.size':7.5,'axes.linewidth':.6,'axes.spines.top':False,'axes.spines.right':False,
        'svg.fonttype':'none','pdf.fonttype':42,'savefig.facecolor':'white'})
    datasets=prepare()
    for mode in ['central99','full']:draw(datasets,mode)
    (OUT/'plot_metadata.json').write_text(json.dumps(dict(parent='v005',dimensions_mm=[183,109],
        first_test_rows=1000,fits=10,budgets_per_system=10,curves_changed=False,
        removed='Overall title, subtitle, footer notes, redundant per-panel budget subtitles',
        titles='Short system names, Arial bold; parentheses Arial upright; reference d in Cambria Math italic',
        reference_d={d['spec']['system']:d['spec']['d'] for d in datasets},
        math_font='Same font as MSG comparison v003: Cambria Math native italic d; upright operators/numerals; no synthetic oblique outlines',
        panel_letters='Full subplot left boundary including visible y-axis title/tick labels',
        no_new_training=True,no_SVG_input=True),indent=2)+'\n')
    print(OUT,flush=True)


if __name__=='__main__':main()
