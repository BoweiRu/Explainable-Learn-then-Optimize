#!/usr/bin/env python3
"""Redraw all twelve Fig3 panels directly from saved numeric data.

Learning panels preserve WMAPE for single.py: pooled-output WMAPE, all original
test rows, ten repetitions, population SD, original palette/order/axes. A single
shared legend above the composite replaces the six internal legends.
Permutation panels use the completed Dell run, equal-weight output R2, and the
same typography, spine/tick dimensions and MSG colour. No SVG is imported.
"""
from pathlib import Path
import argparse,ast,csv,hashlib,json,os
from functools import lru_cache
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib import font_manager
from matplotlib.offsetbox import AnnotationBbox,HPacker,TextArea
from matplotlib.transforms import Affine2D
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd
from scipy.stats import gaussian_kde

ROOT=Path(__file__).resolve().parents[1]
SCORES=Path(__file__).resolve().parent/'data/MSG_permutation'
DEFAULT_OUT=Path(__file__).resolve().parent/'output/Fig3'
FIGURE_STEM='Fig3'
from audit_panel_alignment import require_matplotlib_panel_alignment

SYSTEMS=[('Malaria','Rural malaria transmission',20,40),
         ('Junction','Isolated urban junction',30,60),
         ('Reactor','Coiled-tube reactor',50,150),
         ('Aircraft','Human-powered aircraft',60,180),
         ('Corridor','Urban arterial corridor',60,180),
         ('WFG3','WFG3 benchmark',100,400)]
# Actual input column counts, independently verified against Training_set.xlsx.
# These are distinct from the user-selected rounded training-budget units.
INPUT_DIMENSIONS=dict(Malaria=23,Junction=29,Reactor=50,Aircraft=55,Corridor=60,WFG3=100)
# Creation order, labels, colours and z-order from the author's plotting code.
METHODS=[('GP','GP','#F9B3AD',8,1),('SVR','SVR','#CCD376',9,2),
         ('RF','RF','#F5AA61',11,4),('LGB','LightGBM','#EB7E60',10,3),
         ('CatBoost','CatBoost','#70CDBE',13,6),('XGB','XGBoost','#8FB4DC',12,5),
         ('MSG','MSG','#AC99D2',14,7)]
SCALE=.24
MSG_COLOUR='#AC99D2'
PERMUTATION_FILL='#C9D7E2'
PERMUTATION_DENSITY='#829AAD'


@lru_cache(maxsize=1)
def annotation_font():
    """Load actual Cambria Math, including its face in Office's TTC on macOS."""
    try:
        path=font_manager.findfont('Cambria Math',fallback_to_default=False)
    except ValueError:
        from fontTools.ttLib import TTCollection
        candidates=[Path('/Applications')/f'Microsoft {app}.app/Contents/Resources/DFonts/Cambria.ttc'
                    for app in ['PowerPoint','Word']]
        candidates.append(Path('C:/Windows/Fonts/cambria.ttc'))
        configured = os.environ.get('XLO_CAMBRIA_MATH')
        if configured:
            candidates.insert(0, Path(configured))
        path=Path(matplotlib.get_cachedir())/'xlo_fonts/CambriaMath.ttf'
        if not path.exists():
            for candidate in candidates:
                if not candidate.exists():continue
                if candidate.suffix.lower() == '.ttf':
                    path = candidate
                    break
                with TTCollection(str(candidate)) as collection:
                    face = next((f for f in collection.fonts if f['name'].getDebugName(1) == 'Cambria Math'), None)
                    if face is not None:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        face.save(str(path))
                        break
            else:raise RuntimeError('Cambria Math is required for the R²/P annotations.')
        font_manager.fontManager.addfont(str(path))
    return FontProperties(fname=str(path))


@lru_cache(maxsize=1)
def italic_statistic_font():
    """Use Cambria Math's actual italic R/P, keeping numbers upright.

    Matplotlib 3.4's Type42 PDF writer cannot encode non-BMP math letters.
    Map only ASCII R/P to the font's native mathematical italic glyphs in a
    private local font face, avoiding missing PDF glyphs or a substitute font.
    """
    from fontTools.ttLib import TTFont
    path=Path(matplotlib.get_cachedir())/'xlo_fonts/CambriaMath_ItalicRP.ttf'
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        font=TTFont(annotation_font().get_file());cmap=font.getBestCmap()
        replacements={ord('R'):cmap[0x1D445],ord('P'):cmap[0x1D443]}
        for table in font['cmap'].tables:
            if table.isUnicode():table.cmap.update(replacements)
        for record in font['name'].names:
            if record.nameID in (4,6):
                value='Cambria Math Italic RP' if record.nameID==4 else 'CambriaMathItalicRP'
                record.string=value.encode(record.getEncoding())
        font.save(str(path))
    return FontProperties(fname=str(path))


@lru_cache(maxsize=1)
def italic_dimension_font():
    """Match Fig4's native math italic d with upright operators and numerals.

    ASCII mapping preserves that exact glyph in the older PDF backend, which
    cannot encode Fig4's direct non-BMP Unicode mathematical italic d.
    """
    from fontTools.ttLib import TTFont
    path=Path(matplotlib.get_cachedir())/'xlo_fonts/CambriaMath_ItalicD.ttf'
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        font=TTFont(annotation_font().get_file());glyph=font.getBestCmap()[0x1D451]
        for table in font['cmap'].tables:
            if table.isUnicode():table.cmap[ord('d')]=glyph
        for record in font['name'].names:
            if record.nameID in (4,6):
                value='Cambria Math Italic d' if record.nameID==4 else 'CambriaMathItalicD'
                record.string=value.encode(record.getEncoding())
        font.save(str(path))
    return FontProperties(fname=str(path))


def embed_italic_svg_glyphs(path):
    """Embed native Cambria Math italic R/P/d, retaining editable SVG text."""
    import base64,io,xml.etree.ElementTree as ET
    from fontTools import subset
    ns='http://www.w3.org/2000/svg';ET.register_namespace('',ns)
    tree=ET.parse(path);root=tree.getroot();matched=[];dimensions=[]
    for node in root.iter('{'+ns+'}text'):
        value=node.text or ''
        if 'font-family:Cambria Math;' in node.get('style','') and value.startswith(('R²','P <','P =','ΔR² =')):
            matched.append((node,value))
        elif 'font-family:Cambria Math;' in node.get('style','') and value.startswith('d ='):
            dimensions.append((node,value))
    if not matched and not dimensions:return
    defs=root.find('{'+ns+'}defs')
    if defs is None:defs=ET.SubElement(root,'{'+ns+'}defs')
    for nodes,family,prop,letters in [
            (matched,'Cambria Math Italic RP',italic_statistic_font(),'RP'),
            (dimensions,'Cambria Math Italic d',italic_dimension_font(),'d')]:
        if not nodes:continue
        font=subset.load_font(prop.get_file(),subset.Options())
        selection=subset.Subsetter();selection.populate(text=letters);selection.subset(font)
        buffer=io.BytesIO();font.save(buffer)
        css=ET.SubElement(defs,'{'+ns+'}style',{'type':'text/css'})
        css.text="@font-face {font-family:'"+family+"';src:url(data:font/ttf;base64,"+base64.b64encode(buffer.getvalue()).decode()+") format('truetype');}"
        for node,value in nodes:
            index=1 if value.startswith(('Δ','(')) else 0
            node.text=value[:index] or None
            span=ET.SubElement(node,'{'+ns+'}tspan',{'style':"font-family:'"+family+"';"})
            span.text=value[index];span.tail=value[index+1:]
    tree.write(path,encoding='utf-8',xml_declaration=True)


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def save_json(path,value):path.write_text(json.dumps(value,indent=2)+'\n')


def compute_total_wmape_from_preds(preds,y_true):
    """Exact author definition: pool all outputs, not a mean of normalised errors."""
    reps,n_test,k=preds.shape
    assert y_true.shape==(n_test,k)
    denom=np.sum(np.abs(y_true));assert denom>0 and np.isfinite(denom)
    wmape=np.zeros(reps)
    for r in range(reps):
        abs_err=np.abs(y_true-preds[r])
        wmape[r]=np.sum(abs_err)/denom
    return wmape


def source_functions(path):
    tree=ast.parse(path.read_text())
    nodes=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name in
           ['compute_total_wmape_from_preds','mean_std_per_dim']]
    namespace={'np':np}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),namespace)
    return namespace


def load_data(out, scores_dir=SCORES):
    all_data=[];inputs={};numeric_rows=[];source_checks=[]
    fallback=ROOT/'Malaria/MSG/WMAPE for single.py'
    for name,title,unit,selected in SYSTEMS:
        folder=ROOT/name/'MSG'
        code=folder/'WMAPE for single.py';source_exists=code.exists()
        functions=source_functions(code if source_exists else fallback)
        inputs[str((code if source_exists else fallback).relative_to(ROOT))]=digest(code if source_exists else fallback)
        # Corridor's old noisy-sheet and GPSG names are aliases, verified against
        # the six unchanged method curves in the author reference (documented QA).
        truth_path=folder/'y_Testing_set.xlsx'
        truth=pd.read_excel(truth_path,header=None).values
        assert np.isfinite(truth).all()
        inputs[str(truth_path.relative_to(ROOT))]=digest(truth_path)
        curves=[]
        for method,label,colour,z_line,z_band in METHODS:
            repetitions=[]
            for level in range(1,11):
                n=unit*level;path=folder/f'PRED-{method}-{n}.npy'
                pred=np.load(path,allow_pickle=False)
                assert pred.shape==(10,*truth.shape) and np.isfinite(pred).all(),str(path)
                values=compute_total_wmape_from_preds(pred,truth)
                reference=functions['compute_total_wmape_from_preds'](pred,truth)
                assert np.array_equal(values,reference),(name,method,n)
                repetitions.append(values)
                inputs[str(path.relative_to(ROOT))]=digest(path)
                for run,value in enumerate(values):numeric_rows.append(dict(system=name,method=label,N=n,
                     budget_level=level,repeat=run,WMAPE=float(value),n_test=truth.shape[0]))
            mean=np.array([np.mean(w) for w in repetitions]);sd=np.array([np.std(w) for w in repetitions])
            expected_mean,expected_sd=functions['mean_std_per_dim'](repetitions)
            assert np.array_equal(mean,expected_mean) and np.array_equal(sd,expected_sd)
            curves.append(dict(method=method,label=label,colour=colour,z_line=z_line,z_band=z_band,
                               mean=mean,sd=sd,repetitions=np.array(repetitions)))
        path = scores_dir / f'{name}_scores.npz'
        key = str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
        inputs[key] = digest(path)
        with np.load(path,allow_pickle=False) as saved:
            null=saved['macro_r2'].copy();observed=float(saved['observed_macro_r2'])
            per_output=saved['r2_per_output'].copy();obs_per_output=saved['observed_r2_per_output'].copy()
        assert null.shape==(1000,) and per_output.shape==(1000,truth.shape[1])
        assert np.allclose(null,per_output.mean(axis=1),rtol=1e-14,atol=1e-14)
        assert np.isclose(observed,obs_per_output.mean(),rtol=1e-14,atol=1e-14)
        count=int(np.count_nonzero(null>=observed));p=(count+1)/1001
        row=dict(name=name,title=title,unit=unit,selected=selected,learning_n_test=truth.shape[0],
                 outputs=truth.shape[1],curves=curves,null=null,observed=observed,exceedances=count,p_MC=p)
        all_data.append(row)
        source_checks.append(dict(system=name,source_plot_code=str(code.relative_to(ROOT)) if source_exists else None,
            fallback_computation_and_style=str(fallback.relative_to(ROOT)) if not source_exists else None,
            original_code_numeric_match=True if source_exists else None,
            fallback_formula_numeric_match=True if not source_exists else None,
            all_seven_methods=True,all_ten_budgets=True,
            all_ten_repetitions=True,learning_test_rows=truth.shape[0],permutation_test_rows=1000,
            population_SD_ddof=0,source_aliases=({'y_Testing_set_60input_noisy.xlsx':'y_Testing_set.xlsx',
               'PRED-GPSG_XGBoost-{N}.npy':'PRED-MSG-{N}.npy'} if name=='Corridor' else {})))
        print(f'{name}: learning n_test={len(truth)}, 70 mean/SD points; permutation 1000 fits on 1000 test rows',flush=True)
    with (out/'learning_curve_repetitions.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(numeric_rows[0]));writer.writeheader();writer.writerows(numeric_rows)
    rows=[]
    for data in all_data:
        for curve in data['curves']:
            for j,(mean,sd) in enumerate(zip(curve['mean'],curve['sd'])):
                rows.append(dict(system=data['name'],method=curve['label'],N=(j+1)*data['unit'],
                    budget_level=j+1,mean_WMAPE=float(mean),SD_WMAPE=float(sd),n_test=data['learning_n_test']))
    with (out/'learning_curve_summary.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    save_json(out/'input_SHA256.json',inputs);save_json(out/'source_consistency.json',source_checks)
    return all_data


def axes_style(ax,scale):
    ax.tick_params(axis='both',labelsize=23*scale,length=10*scale,width=2.5*scale,pad=3.5*scale)
    for side in ['top','right']:ax.spines[side].set_visible(False)
    for side in ['left','bottom']:ax.spines[side].set_linewidth(2.5*scale)
    plt.setp(ax.get_yticklabels(),fontname='Arial');plt.setp(ax.get_xticklabels(),fontname='Arial')
    ax.grid(False)


def learning_panel(ax,data,scale,show_legend=True):
    x=np.arange(1,11)
    for curve in data['curves']:
        ax.plot(x,curve['mean'],linestyle='-',color=curve['colour'],label=curve['label'],
                linewidth=5*scale,zorder=curve['z_line'])
        ax.fill_between(x,curve['mean']-curve['sd'],curve['mean']+curve['sd'],
                        color=curve['colour'],alpha=.2,zorder=curve['z_band'])
        ax.scatter(x,curve['mean'],s=(12.5*scale)**2,marker='o',
                   facecolors=curve['colour'],edgecolors='white',linewidths=2.5*scale,
                   zorder=curve['z_line']+.1,label='_nolegend_')
    ax.set_xlabel('Training sample size',fontsize=28*scale,fontname='Arial',labelpad=10*scale)
    ax.set_ylabel(r'$\mathrm{WMAPE}$',fontsize=28*scale,fontname='Arial',labelpad=10*scale)
    positions=np.arange(1,11,2);ax.set_xticks(positions)
    ax.set_xticklabels([rf'$\mathit{{{i}d}}$' for i in positions],ha='center',fontsize=23*scale,fontname='Arial')
    axes_style(ax,scale)
    if show_legend:
        legend=ax.legend(loc='upper right',frameon=True,edgecolor='black',
            prop=FontProperties(family='Arial',size=28*scale,weight='normal'),handlelength=3,
            handletextpad=.8,borderaxespad=.3,labelspacing=.3,markerscale=1.3,facecolor='none')
        legend.get_frame().set_linewidth(2.5*scale)


def reference_axes(data):
    """Recreate standalone source geometry to retain its automatic limits/ticks."""
    with plt.rc_context({'font.size':10}):
        figure,ax=plt.subplots(figsize=(9,8));learning_panel(ax,data,1)
        figure.tight_layout();figure.canvas.draw()
        values=dict(xlim=ax.get_xlim(),ylim=ax.get_ylim(),yticks=ax.get_yticks(),
                    original_axes_bounds=ax.get_position().bounds)
        plt.close(figure)
    return values


def predictive_xlabel(ax,scale):
    """Mix Arial prose/parentheses and native Cambria Math italic R².

    Retain the normal axis-label anchor and physical labelpad. The callable
    transform follows final renderer DPI and standalone tight-layout updates.
    """
    size=28*scale
    ax.set_xlabel('Predictive performance (R²)',fontsize=size,fontname='Arial',labelpad=10*scale)
    ax.xaxis.label.set_visible(False)
    label=HPacker(children=[
        TextArea('Predictive performance (',textprops=dict(fontname='Arial',fontsize=size)),
        TextArea('R²',textprops=dict(fontproperties=italic_statistic_font(),fontsize=size)),
        TextArea(')',textprops=dict(fontname='Arial',fontsize=size))
        ],align='baseline',pad=0,sep=0)
    def anchor(renderer):
        ax.xaxis._update_label_position(renderer)
        x,y=ax.xaxis.label.get_transform().transform(ax.xaxis.label.get_position())
        return Affine2D().translate(x,y)
    ax.add_artist(AnnotationBbox(label,(0,0),xycoords=anchor,box_alignment=(.5,1),
        frameon=False,pad=0,annotation_clip=False))


def permutation_panel(ax,data,scale):
    values=data['null'];edges=np.linspace(values.min(),values.max(),31)
    counts,_,_=ax.hist(values,bins=edges,color=PERMUTATION_FILL,edgecolor='white',linewidth=.35,zorder=2)
    grid=np.linspace(values.min(),values.max(),500)
    density=gaussian_kde(values)(grid)*1000*(edges[1]-edges[0])
    ax.plot(grid,density,color=PERMUTATION_DENSITY,linewidth=5*scale,zorder=3)
    observed=data['observed'];lo=min(values.min(),observed);hi=max(values.max(),observed)
    pad=max(.04,(hi-lo)*.06);ax.set_xlim(lo-pad,hi+pad)
    # Keep the original compact frequency range; the comparison arrow may
    # overlay the upper part of the null histogram rather than compress it.
    ax.set_ylim(0,max(counts.max(),density.max())*1.2)
    ax.axvline(observed,color=MSG_COLOUR,linestyle='--',linewidth=5*scale,zorder=4)
    p_label = 'P < 0.001' if data['p_MC'] < .001 else f"P = {data['p_MC']:.3f}"
    ax.text(.04,.98,'Permuted MSG',transform=ax.transAxes,
            ha='left',va='top',color=PERMUTATION_DENSITY,fontsize=28*scale,fontname='Arial')
    ax.annotate('Observed MSG',xy=(observed,.98),xycoords=ax.get_xaxis_transform(),
            xytext=(-36*scale,0),textcoords='offset points',
            ha='right',va='top',color=MSG_COLOUR,fontsize=28*scale,fontname='Arial')
    ax.annotate(f"R² = {observed:.3f}\n{p_label}",
            xy=(observed,.83),xycoords=ax.get_xaxis_transform(),
            xytext=(-36*scale,0),textcoords='offset points',
            ha='right',va='top',color=MSG_COLOUR,fontsize=28*scale,
            fontproperties=italic_statistic_font(),linespacing=1.3)
    null_mean=float(np.mean(values));delta=observed-null_mean
    ax.annotate('',xy=(observed,.41),xytext=(null_mean,.41),
            xycoords=ax.get_xaxis_transform(),textcoords=ax.get_xaxis_transform(),
            arrowprops=dict(arrowstyle='<->',color='#000000',lw=2*scale,
                            mutation_scale=16*scale,shrinkA=0,shrinkB=0),zorder=5)
    ax.text((null_mean+observed)/2,1/3,f'ΔR² = {delta:.3f}',
            transform=ax.get_xaxis_transform(),ha='center',va='center',
            fontsize=25*scale,color='#000000',fontproperties=italic_statistic_font(),
            zorder=6)
    predictive_xlabel(ax,scale)
    ax.set_ylabel('Frequency',fontsize=28*scale,fontname='Arial',labelpad=10*scale)
    ax.locator_params(axis='x',nbins=5);ax.locator_params(axis='y',nbins=5)
    axes_style(ax,scale)
    assert counts.sum()==1000
    return dict(system=data['name'],counts=counts.astype(int).tolist(),edges=edges.tolist(),
                observed=observed,p_MC=data['p_MC'],histogram_total=int(counts.sum()),
                null_mean=null_mean,delta_R2=delta,
                delta_definition='Observed macro test R2 minus mean of 1000 permuted macro test R2 values')


def render(all_data,out,export_panels):
    # Same four-by-three reading order as manuscript Fig3: ABC learning,
    # ABC permutation, DEF learning, DEF permutation. Dimensions are millimetres.
    width,height=183.,200.
    figure=plt.figure(figsize=(width/25.4,height/25.4))
    plot_width=45.;plot_heights={1:39.,2:28.}
    lefts=[12.25,73.25,134.25];tops=[15.,67.,110.,162.]
    axes=[];ids=[];panel_metadata=[];source_limits={}
    for index,data in enumerate(all_data):
        column=index%3;group=index//3
        for kind in [1,2]:
            row=2*group+kind-1
            plot_height=plot_heights[kind]
            header_y=1+3/plot_height
            ax=figure.add_axes([lefts[column]/width,(height-tops[row]-plot_height)/height,
                                plot_width/width,plot_height/height])
            panel_id=f'{chr(97+index)}{kind}';ids.append(panel_id);axes.append(ax)
            if kind==1:
                limits=reference_axes(data);learning_panel(ax,data,SCALE,show_legend=False)
                ax.set_yticks(limits['yticks']);ax.set_xlim(limits['xlim']);ax.set_ylim(limits['ylim'])
                source_limits[data['name']]={k:np.asarray(v).tolist() for k,v in limits.items()}
                # Include the y-axis title in the full subplot left boundary.
                figure.canvas.draw()
                renderer=figure.canvas.get_renderer()
                panel_left=ax.yaxis.label.get_window_extent(renderer).x0
                left_anchor=ax.transAxes.inverted().transform((panel_left,0))[0]
                group_xy=figure.transFigure.inverted().transform(
                    ax.transAxes.transform((left_anchor,header_y)))
                # This is a system-group label for two axes, not an axes ID.
                figure.text(*group_xy,chr(97+index),transform=figure.transFigure,
                            ha='left',va='bottom',fontsize=8,fontweight='bold',fontname='Arial')
                dimension=HPacker(children=[
                    TextArea('(',textprops=dict(fontname='Arial',fontsize=8)),
                    TextArea(f"d = {INPUT_DIMENSIONS[data['name']]}",
                        textprops=dict(fontproperties=italic_dimension_font(),fontsize=8)),
                    TextArea(')',textprops=dict(fontname='Arial',fontsize=8))
                    ],align='baseline',pad=0,sep=0)
                header=HPacker(children=[
                    TextArea(data['name'],textprops=dict(fontname='Arial',fontsize=8,fontweight='bold')),
                    dimension
                    ],align='baseline',pad=0,sep=2)
                ax.add_artist(AnnotationBbox(header,((left_anchor+1)/2,header_y),
                    xycoords=ax.transAxes,box_alignment=(.5,0),frameon=False,pad=0,annotation_clip=False))
            else:
                panel_metadata.append(permutation_panel(ax,data,SCALE))
            ax.text(1,header_y,panel_id,transform=ax.transAxes,ha='right',va='bottom',
                    fontsize=8,fontweight='bold',fontname='Arial')
    handles,labels=axes[0].get_legend_handles_labels()
    assert labels==[method[1] for method in METHODS]
    labels=['SVM' if label=='SVR' else label for label in labels]
    handles=[Line2D([],[],color=handle.get_color(),linewidth=handle.get_linewidth(),
        linestyle=handle.get_linestyle(),marker='o',markersize=12.5*SCALE,
        markerfacecolor=handle.get_color(),markeredgecolor='white',markeredgewidth=2.5*SCALE)
        for handle in handles]
    figure.legend(handles,labels,ncol=7,loc='upper center',
        bbox_to_anchor=(.5,1-1.5/height),frameon=False,borderaxespad=0,
        prop=FontProperties(family='Arial',size=28*SCALE),
        handlelength=2.5,handletextpad=.6,columnspacing=1.5,numpoints=1)
    figure.canvas.draw()
    # Confirm no combination/layout operation altered the author-source curves.
    for i,data in enumerate(all_data):
        ax=axes[2*i]
        for line,curve in zip(ax.lines,data['curves']):
            assert np.array_equal(line.get_xdata(),np.arange(1,11))
            assert np.array_equal(line.get_ydata(),curve['mean'])
            assert line.get_color().upper()==curve['colour']
        assert np.allclose(ax.get_ylim(),source_limits[data['name']]['ylim'],rtol=0,atol=0)
    stem=FIGURE_STEM
    row_groups=[['a1','b1','c1'],['a2','b2','c2'],['d1','e1','f1'],['d2','e2','f2']]
    column_groups=[['a1','a2','d1','d2'],['b1','b2','e1','e2'],['c1','c2','f1','f2']]
    assert [tops[i+1]-tops[i]-plot_heights[1 if i%2==0 else 2] for i in range(3)]==[13.,15.,13.]
    require_matplotlib_panel_alignment(figure,panel_ids=ids,axes=axes,row_groups=row_groups,
        column_groups=column_groups,require_panel_labels=False,strict=True,
        exemptions=[dict(panels=ids,checks=['vertical-gutter'],
            reason='Author requested the entire d/e/f group to move down 2 mm. Exact row gaps 13/15/13 mm are asserted; column edges and widths remain checked.')],
        json_out=out/f'{stem}.alignment.json',overlay_svg=out/f'{stem}.alignment.svg')
    figure.savefig(out/f'{stem}.png',dpi=600)
    figure.savefig(out/f'{stem}.svg',dpi=600)
    embed_italic_svg_glyphs(out/f'{stem}.svg')
    figure.savefig(out/f'{stem}.pdf',dpi=600)
    with plt.rc_context({'svg.fonttype':'path'}):
        figure.savefig(out/f'{stem}_Word.svg',dpi=600)
    plt.close(figure)
    save_json(out/'original_axes_limits.json',source_limits)
    save_json(out/'permutation_plot_data.json',panel_metadata)
    if export_panels:
        panels=out/'individual_panels';panels.mkdir(exist_ok=True)
        for index,data in enumerate(all_data):
            for kind in [1,2]:
                with plt.rc_context({'font.size':10}):
                    fig,ax=plt.subplots(figsize=(9,8 if kind==1 else 8*28/39))
                    if kind==1:learning_panel(ax,data,1,show_legend=False)
                    else:permutation_panel(ax,data,1)
                    fig.tight_layout();name=f'{chr(97+index)}{kind}_{data["name"]}'
                    fig.savefig(panels/f'{name}.svg',dpi=600);embed_italic_svg_glyphs(panels/f'{name}.svg')
                    fig.savefig(panels/f'{name}.pdf',dpi=600)
                    plt.close(fig)
    return stem


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,default=DEFAULT_OUT)
    parser.add_argument('--export-panels',action='store_true')
    parser.add_argument('--scores-dir',type=Path,default=SCORES)
    args=parser.parse_args();out=args.output_dir.resolve();out.mkdir(parents=True,exist_ok=True)
    plt.rcdefaults()
    plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['Arial','Helvetica','DejaVu Sans'],
        'font.size':7,'svg.fonttype':'none','pdf.fonttype':42,'savefig.facecolor':'white'})
    data=load_data(out,args.scores_dir.resolve());stem=render(data,out,args.export_panels)
    save_json(out/'figure_metadata.json',dict(backend='Python / Matplotlib',dimensions_mm=[183,200],
        row_top_mm=[15,67,110,162],column_left_mm=[12.25,73.25,134.25],
        row_gutter_mm=[13,15,13],header_clearance_mm=3,
        learning_legend='Single shared seven-method legend above the composite, with matching white-edged circular markers; no internal legends.',
        learning_legend_display_labels=['SVM' if m[1]=='SVR' else m[1] for m in METHODS],
        lower_group_downward_shift_mm=2,
        lower_group_shift_scope='All d/e/f titles, group letters, d1-f1 learning panels, and d2-f2 permutation panels. Group letters restored to the common header baseline.',
        learning_markers=dict(shape='circle',size_pt=12.5*SCALE,
            facecolour='matching curve',edgecolour='white',edgewidth_pt=2.5*SCALE),
        top_legend_reserved_band_mm=6,
        plot_dimensions_mm={'learning':[45,39],'permutation':[45,28]},
        permutation_xlabel='Predictive performance (R²)',
        permutation_xlabel_fonts={'prose_and_parentheses':'Arial upright','R²':'Cambria Math native mathematical italic R with superscript 2'},
        permutation_annotation='Direct Permuted MSG / Observed MSG labels; observed R2/P right-aligned 8.64 pt left of observed line; neutral double-headed arrow from null mean to observed R2, labelled with their numerical difference.',
        permutation_budget_titles=False,
        selected_training_samples={d['name']:d['selected'] for d in data},
        system_headers={d['name']:dict(group=chr(97+i),dimension=INPUT_DIMENSIONS[d['name']],
            dimension_font='Cambria Math native mathematical italic d with upright equals/numerals, matching Fig4; parentheses Arial upright') for i,d in enumerate(data)},
        group_letter_alignment='Full subplot left boundary including y-axis title, matching selected v023.',system_title_alignment='Centre of full subplot width including y-axis title, matching selected v023.',
        selected_layout_base='fig3_learning_permutation_v023',
        subpanel_ID_alignment='Right plot boundary.',shared_permutation_legend=False,
        dimension_source='Actual input column counts verified from Training_set.xlsx; independent of rounded training-budget units.',
        permutation_annotation_font='Cambria Math; native italic R/P glyphs, upright numbers; ASCII mapping for PDF compatibility',permutation_P_display='Exact Monte Carlo values are retained in permutation_plot_data.json',
        evidence_question='Do finite observations support accurate prediction beyond randomized input-output pairings?',
        archetype='quantitative grid',panel_order=['a1','b1','c1','a2','b2','c2','d1','e1','f1','d2','e2','f2'],
        learning_statistic='Author pooled-output WMAPE: sum(abs(y-pred))/sum(abs(y)); ratio, no percentage conversion.',
        learning_variation='Mean and population SD (ddof=0) over all ten saved fits.',
        learning_test_rows={d['name']:d['learning_n_test'] for d in data},
        permutation_statistic='Equal-weight mean of per-output test R2; existing first 1000 test rows and all 1000 permutations.',
        source_style_scale=SCALE,source_style='Original palette, line/band z-orders, alpha, labels, tick format and automatic limits preserved; six internal learning legends replaced by one shared top legend; uniformly scaled typography/line dimensions.',
        permutation_style='Muted blue-grey null histogram and density line coordinate with the existing cool pastel palette; observed MSG purple and all learning panels unchanged.',
        permutation_colours=dict(histogram=PERMUTATION_FILL,density=PERMUTATION_DENSITY,observed=MSG_COLOUR),
        SVG_inputs_used_for_drawing=False,new_training=False,new_system_evaluations=0))
    print(str(out/f'{stem}.png'),flush=True)

if __name__=='__main__':main()
