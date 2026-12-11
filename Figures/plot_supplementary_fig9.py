#!/usr/bin/env python3
"""Draw Supplementary Figure 9 from numeric predictions.

All ten saved fits and original test rows are retained. Bands show population
SD, not confidence intervals. No SVG is read and no model is trained.
"""
from pathlib import Path
import argparse,ast,base64,csv,hashlib,io,json
import xml.etree.ElementTree as ET
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
from matplotlib.offsetbox import AnnotationBbox,HPacker,TextArea
from matplotlib.transforms import Bbox
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
from audit_panel_alignment import require_matplotlib_panel_alignment
OUT=Path(__file__).resolve().parent/'output/Supplementary_Figure_9'
STEM='Supplementary_Figure_9'
SCALE=.24
FIGURE_MM=(183.,116.)
PANEL_MM=(45.,39.)
COLUMN_LEFTS_MM=(12.25,73.25,134.25)
ROW_TOPS_MM=(13.,67.)
HEADER_CLEARANCE_MM=2.5
LEGEND_TOP_MM=2.
SYSTEMS=[('Malaria',20,23),('Junction',30,29),('Reactor',50,50),
         ('Aircraft',60,55),('Corridor',60,60),('WFG3',100,100)]
METHODS=[('MSG_CatBoost','Data-het CatBoost','#70CDBE',5,1),
         ('MSG','Data-het XGBoost','#AC99D2',8,4),
         ('MSG_Model','Model-het','#F8B072',6,2),
         ('MSG_Model_Data','Fully-het','#4F99C9',7,3)]


def save_json(path,value):
    path.write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n')


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


from plot_fig3 import italic_dimension_font as dimension_font


def embed_svg_d(path):
    """Embed the native italic d as editable SVG text."""
    from fontTools import subset
    ns='http://www.w3.org/2000/svg';ET.register_namespace('',ns)
    tree=ET.parse(path);root=tree.getroot()
    nodes=[node for node in root.iter('{'+ns+'}text')
           if 'font-family:Cambria Math;' in node.get('style','') and (node.text or '').startswith('d =')]
    if not nodes:return
    font=subset.load_font(dimension_font().get_file(),subset.Options())
    selection=subset.Subsetter();selection.populate(text='d');selection.subset(font)
    buffer=io.BytesIO();font.save(buffer)
    defs=root.find('{'+ns+'}defs')
    if defs is None:defs=ET.SubElement(root,'{'+ns+'}defs')
    css=ET.SubElement(defs,'{'+ns+'}style',{'type':'text/css'})
    css.text="@font-face {font-family:'Cambria Math Italic d';src:url(data:font/ttf;base64,"+base64.b64encode(buffer.getvalue()).decode()+") format('truetype');}"
    for node in nodes:
        value=node.text;node.text=None
        span=ET.SubElement(node,'{'+ns+'}tspan',{'style':"font-family:'Cambria Math Italic d';"})
        span.text='d';span.tail=value[1:]
    tree.write(path,encoding='utf-8',xml_declaration=True)


def wmape(pred,truth):
    assert pred.shape==(10,*truth.shape) and np.isfinite(pred).all()
    denom=np.sum(np.abs(truth));assert denom>0 and np.isfinite(denom)
    return np.array([np.sum(np.abs(truth-row))/denom for row in pred])


def original_summaries(path,folder):
    """Run only original numeric statements before figure creation, for QA."""
    tree=ast.parse(path.read_text());nodes=[]
    for node in tree.body:
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='fig' for t in node.targets):break
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Tuple) and any(isinstance(v,ast.Name) and v.id=='fig' for v in t.elts) for t in node.targets):break
        if not isinstance(node,(ast.Import,ast.ImportFrom)):nodes.append(node)
    class FolderNP:
        def __getattr__(self,key):return getattr(np,key)
        def load(self,name):return np.load(folder/name,allow_pickle=False)
    class FolderPD:
        def read_excel(self,name,**kwargs):return pd.read_excel(folder/name,**kwargs)
    namespace={'np':FolderNP(),'pd':FolderPD()}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),namespace)
    result={}
    for node in nodes:
        if not isinstance(node,ast.Assign) or not isinstance(node.value,ast.Call):continue
        if not isinstance(node.value.func,ast.Name) or node.value.func.id!='mean_std_per_dim':continue
        key=node.value.args[0].id
        method=('MSG_Model_Data' if 'Model_Data' in key else 'MSG_Model' if 'Model' in key
                else 'MSG_CatBoost' if 'CatBoost' in key else 'MSG')
        names=node.targets[0].elts
        result[method]=(namespace[names[0].id],namespace[names[1].id])
    assert len(result)==4
    return result


def load_data(out):
    inputs={};summaries=[];repetitions=[];checks=[];data=[]
    for name,unit,dimension in SYSTEMS:
        folder=ROOT/name/'MSG';path=folder/'y_Testing_set.xlsx'
        truth=pd.read_excel(path,header=None).values;assert np.isfinite(truth).all()
        inputs[str(path.relative_to(ROOT))]=digest(path)
        code=folder/'WMAPE for MSG.py'
        reference=original_summaries(code,folder) if code.exists() else None
        if code.exists():inputs[str(code.relative_to(ROOT))]=digest(code)
        curves=[]
        for method,label,colour,zline,zband in METHODS:
            values=[]
            for level in range(1,11):
                n=unit*level;path=folder/f'PRED-{method}-{n}.npy'
                pred=np.load(path,allow_pickle=False);v=wmape(pred,truth);values.append(v)
                inputs[str(path.relative_to(ROOT))]=digest(path)
                for run,value in enumerate(v):repetitions.append(dict(system=name,method=label,N=n,
                    budget_level=level,repeat=run,WMAPE=float(value),n_test=len(truth)))
            mean=np.array([v.mean() for v in values]);sd=np.array([v.std(ddof=0) for v in values])
            if reference is not None:
                assert np.array_equal(mean,reference[method][0]) and np.array_equal(sd,reference[method][1]),(name,method)
            for i,(m,s) in enumerate(zip(mean,sd)):
                summaries.append(dict(system=name,method=label,N=unit*(i+1),budget_level=i+1,
                    mean_WMAPE=float(m),SD_WMAPE=float(s),n_test=len(truth),n_repetitions=10))
            curves.append(dict(method=method,label=label,colour=colour,z_line=zline,z_band=zband,mean=mean,sd=sd))
        checks.append(dict(system=name,original_script_exists=code.exists(),
            exact_original_numeric_match=reference is not None,
            missing_script_note='Reactor: common pooled WMAPE definition applied to saved predictions.' if reference is None else None,
            all_10_budgets=True,all_10_repetitions=True,test_rows=len(truth),outputs=truth.shape[1]))
        data.append(dict(name=name,unit=unit,dimension=dimension,curves=curves))
        print(f'{name}: 4 methods × 10 budgets × 10 fits; {len(truth)} test rows; source match={reference is not None}',flush=True)
    for filename,rows in [('curve_summary.csv',summaries),('curve_repetitions.csv',repetitions)]:
        with (out/filename).open('w',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    save_json(out/'input_SHA256.json',inputs);save_json(out/'source_verification.json',checks)
    return data


def panel(ax,data,scale):
    x=np.arange(1,11)
    for curve in data['curves']:
        ax.plot(x,curve['mean'],color=curve['colour'],linewidth=5*scale,label=curve['label'],zorder=curve['z_line'])
        ax.fill_between(x,curve['mean']-curve['sd'],curve['mean']+curve['sd'],
            color=curve['colour'],alpha=.2,zorder=curve['z_band'])
        ax.scatter(x,curve['mean'],s=(12.5*scale)**2,facecolors=curve['colour'],
            edgecolors='white',linewidths=2.5*scale,zorder=curve['z_line']+.1,label='_nolegend_')
    ax.set_xlabel('Training sample size',fontsize=28*scale,fontname='Arial',labelpad=10*scale)
    ax.set_ylabel(r'$\mathrm{WMAPE}$',fontsize=28*scale,fontname='Arial',labelpad=10*scale)
    ticks=np.arange(1,11,2);ax.set_xticks(ticks)
    ax.set_xticklabels([rf'$\mathit{{{i}d}}$' for i in ticks],ha='center',fontname='Arial')
    ax.tick_params(axis='both',labelsize=23*scale,length=10*scale,width=2.5*scale,pad=3.5*scale)
    plt.setp(ax.get_yticklabels(),fontname='Arial')
    for side in ['top','right']:ax.spines[side].set_visible(False)
    for side in ['left','bottom']:ax.spines[side].set_linewidth(2.5*scale)
    if data['name']=='WFG3':
        ax.set_ylim(.015,.08)  # Explicit original-script window.
        clip_viewport_geometry(ax)
    ax.grid(False)


def clip_viewport_geometry(ax):
    """Store only visible path geometry for the original WFG3 display window.

    PDF geometry readers may otherwise ignore the viewport clipping operator
    and misreport invisible off-axis paths as crossing titles. Statistics and
    saved source data remain complete; boundary intersections are exact linear
    interpolations of the original rendered line segments.
    """
    lo,hi=ax.get_ylim();box=Bbox.from_extents(*[ax.get_xlim()[0],lo,ax.get_xlim()[1],hi])
    for line in ax.lines:
        x,y=line.get_data();vertices=[]
        for x0,y0,x1,y1 in zip(x[:-1],y[:-1],x[1:],y[1:]):
            start,end=0.,1.;delta=y1-y0
            if delta==0:
                if not lo<=y0<=hi:continue
            else:
                enter,leave=sorted(((lo-y0)/delta,(hi-y0)/delta))
                start=max(start,enter);end=min(end,leave)
                if start>end:continue
            vertices.extend([(x0+start*(x1-x0),y0+start*delta),
                             (x0+end*(x1-x0),y0+end*delta),(np.nan,np.nan)])
        points=np.asarray(vertices);line.set_data(points[:,0],points[:,1])
    for collection in ax.collections:
        if isinstance(collection,matplotlib.collections.PolyCollection):
            collection.set_verts([path.clip_to_bbox(box).vertices for path in collection.get_paths()])
        elif isinstance(collection,matplotlib.collections.PathCollection):
            offsets=collection.get_offsets();collection.set_offsets(offsets[(offsets[:,1]>=lo)&(offsets[:,1]<=hi)])


def header(fig,ax,data,panel_id):
    fig.canvas.draw();renderer=fig.canvas.get_renderer()
    left=ax.transAxes.inverted().transform((ax.yaxis.label.get_window_extent(renderer).x0,0))[0]
    dimension=HPacker(children=[TextArea('(',textprops=dict(fontname='Arial',fontsize=8)),
        TextArea(f"d = {data['dimension']}",textprops=dict(fontproperties=dimension_font(),fontsize=8)),
        TextArea(')',textprops=dict(fontname='Arial',fontsize=8))],align='baseline',pad=0,sep=0)
    title=HPacker(children=[TextArea(data['name'],textprops=dict(fontname='Arial',fontsize=8,fontweight='bold')),
        dimension],align='baseline',pad=0,sep=2)
    header_y=1+HEADER_CLEARANCE_MM/PANEL_MM[1]
    ax.add_artist(AnnotationBbox(title,((left+1)/2,header_y),xycoords=ax.transAxes,
        box_alignment=(.5,0),frameon=False,pad=0,annotation_clip=False))
    ax.text(left,header_y,panel_id,transform=ax.transAxes,ha='left',va='bottom',
        fontsize=8,fontweight='bold',fontname='Arial')


def render(data,out):
    width,height=FIGURE_MM;plot_width,plot_height=PANEL_MM
    fig=plt.figure(figsize=(width/25.4,height/25.4))
    axes=[];ids=[]
    for i,row in enumerate(data):
        left=COLUMN_LEFTS_MM[i%3];top=ROW_TOPS_MM[i//3]
        ax=fig.add_axes([left/width,(height-top-plot_height)/height,plot_width/width,plot_height/height])
        panel(ax,row,SCALE);pid=chr(97+i);header(fig,ax,row,pid);axes.append(ax);ids.append(pid)
    handles=[Line2D([],[],color=c,linewidth=5*SCALE,marker='o',markersize=12.5*SCALE,
        markerfacecolor=c,markeredgecolor='white',markeredgewidth=2.5*SCALE) for _,_,c,_,_ in METHODS]
    fig.legend(handles,[m[1] for m in METHODS],ncol=4,loc='upper center',bbox_to_anchor=(.5,1-LEGEND_TOP_MM/height),
        frameon=False,borderaxespad=0,prop=FontProperties(family='Arial',size=28*SCALE),
        handlelength=2.5,handletextpad=.6,columnspacing=1.5,numpoints=1)
    fig.canvas.draw()
    require_matplotlib_panel_alignment(fig,panel_ids=ids,axes=axes,
        row_groups=[ids[:3],ids[3:]],column_groups=[[ids[i],ids[i+3]] for i in range(3)],
        require_panel_labels=False,strict=True,json_out=out/'alignment.json',overlay_svg=out/'alignment.svg')
    fig.savefig(out/f'{STEM}.png',dpi=600)
    fig.savefig(out/f'{STEM}.pdf',dpi=600)
    fig.savefig(out/f'{STEM}.svg',dpi=600)
    embed_svg_d(out/f'{STEM}.svg')
    # Additional Word copy avoids SVG font substitution while retaining vectors.
    with plt.rc_context({'svg.fonttype':'path'}):
        fig.savefig(out/f'{STEM}_Word.svg',dpi=600)
    plt.close(fig)
    folder=out/'individual_panels';folder.mkdir(exist_ok=True)
    for row,pid in zip(data,ids):
        fig,ax=plt.subplots(figsize=(45/25.4,39/25.4));panel(ax,row,SCALE)
        fig.tight_layout(pad=.4)
        for ext in ['svg','pdf']:fig.savefig(folder/f'{pid}_{row["name"]}.{ext}')
        plt.close(fig)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output-dir',type=Path,default=OUT)
    args=parser.parse_args();out=args.output_dir.resolve();out.mkdir(parents=True,exist_ok=True)
    plt.rcdefaults();plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['Arial','Helvetica','DejaVu Sans'],
        'font.size':7,'svg.fonttype':'none','pdf.fonttype':42,'savefig.facecolor':'white'})
    save_json(out/'figure_contract.json',dict(backend='Python',archetype='quantitative grid',
        question='How does held-out prediction error change with training budget for four MSG heterogeneity designs across six systems?',
        evidence='Saved predictions; each panel compares four designs within one system. This descriptive comparison alone does not establish statistical significance.',
        dimensions_mm=FIGURE_MM,plot_dimensions_mm=PANEL_MM,glyph_floor_pt=5,
        layout=dict(column_lefts_mm=COLUMN_LEFTS_MM,row_tops_mm=ROW_TOPS_MM,
            row_plot_gap_mm=ROW_TOPS_MM[1]-ROW_TOPS_MM[0]-PANEL_MM[1],
            header_clearance_mm=HEADER_CLEARANCE_MM,legend_top_mm=LEGEND_TOP_MM,
            panel_letters='Full subplot left edge including y-axis title',
            title_alignment='Unchanged centre of full subplot width'),
        statistic='sum(abs(y-pred))/sum(abs(y)) pooled across all outputs and all original test rows',
        summary='mean ± population SD (ddof=0) across all ten saved fits',
        test_rows={'Malaria':1000,'Junction':1000,'Reactor':1000,'Aircraft':1000,'Corridor':1000,'WFG3':10000},
        WFG3_window=[.015,.08],WFG3_test_rule='Full original curve test set, as explicitly used in the supplied WMAPE script; the first-1000 rule belongs to the separate permutation experiment.',
        SVG_inputs_used_for_drawing=False,new_training=False,new_system_evaluations=0))
    data=load_data(out);render(data,out)
    print(out/f'{STEM}.png',flush=True)


if __name__=='__main__':main()
