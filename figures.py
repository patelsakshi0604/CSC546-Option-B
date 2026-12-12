# Author: Dharnesh Somasundaram
"""Draw the report figures from the saved CSV results. Run after study.py, before report.py."""
import csv
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, LogLocator
PLAIN = FuncFormatter(lambda v,_: f'{v:,.0f}')
from matplotlib.patches import FancyBboxPatch
from model import PROFILES, DESIGNS, NAMES

ROOT = Path(__file__).resolve().parent
DATA, FIG = ROOT/'data', ROOT/'figures'
# Fixed categorical order: one colour per design, never re-ordered between figures.
COL = dict(zip(['original','ingress_quarantine','double_ingress','ingress_gpu','double_quarantine'],
               ['#257de0','#f47230','#00b894','#f2a600','#ee7fac']))
LAB = dict(zip(COL,['Original','Ingress + quarantine (proposed)','Two ingress','Ingress + GPU','Two quarantine']))
INK, MUTED = '#191919', '#666666'
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.edgecolor':MUTED,
    'axes.labelcolor':INK,'xtick.color':MUTED,'ytick.color':MUTED,'axes.spines.top':False,
    'axes.spines.right':False,'axes.grid':True,'grid.color':'#e6e6e6','grid.linewidth':.6,
    'axes.axisbelow':True,'legend.frameon':False,'savefig.dpi':220})

def load(name):
    with (DATA/name).open() as f:
        return list(csv.DictReader(f))

def topology():
    fig, ax = plt.subplots(figsize=(6.6,3.6)); ax.axis('off'); ax.set_xlim(0,10); ax.set_ylim(0,6)
    box = {1:(4,5.2,'Node 1  Ingress\nG/G/3'),2:(4,4.1,'Node 2  DPI\nM/M/2'),
           6:(7.6,4.1,'Node 6  Quarantine\nM/G/1'),3:(4,3.0,'Node 3  Balancer\nG/G/4/K=15'),
           4:(1.6,1.9,'Node 4  Cluster A\nG/G/5'),5:(6.4,1.9,'Node 5  Cluster B\nG/G/3'),
           7:(4,0.8,'Node 7  Database\nG/G/4'),8:(8.2,0.8,'Node 8  Sink')}
    for x,y,t in box.values():
        ax.add_patch(FancyBboxPatch((x-1.05,y-.36),2.1,.72,boxstyle='round,pad=.02',fc='#eef4fc',ec='#257de0',lw=1))
        ax.text(x,y,t,ha='center',va='center',fontsize=7.6,color=INK)
    def arrow(a,b,label='',dx=0,dy=0):
        (x1,y1,_),(x2,y2,_) = box[a],box[b]
        ax.annotate('',xy=(x2,y2+.37 if y2<y1 else y2),xytext=(x1,y1-.37 if y2<y1 else y1),
                    arrowprops=dict(arrowstyle='-|>',color=MUTED,lw=1))
        if label: ax.text((x1+x2)/2+dx,(y1+y2)/2+dy,label,fontsize=7.5,color=INK)
    arrow(1,2); arrow(2,3,'90% clean',.1,-.05); arrow(3,4,'60%',-.6); arrow(3,5,'40%',.3)
    arrow(4,7); arrow(5,7); arrow(6,7)
    ax.annotate('',xy=(6.55,4.1),xytext=(5.05,4.1),arrowprops=dict(arrowstyle='-|>',color=MUTED,lw=1))
    ax.text(5.5,4.2,'10% suspect',fontsize=7.5)
    ax.annotate('',xy=(7.15,.8),xytext=(5.05,.8),arrowprops=dict(arrowstyle='-|>',color=MUTED,lw=1))
    ax.text(.1,3.45,'Backpressure: if Node 3 holds\nK=15 packets, the Node 2 core\nkeeps its packet (blocked)',fontsize=7,color='#ec4647')
    fig.tight_layout(); fig.savefig(FIG/'topology.png'); plt.close(fig)

def arrivals():
    fig, ax = plt.subplots(figsize=(6.6,2.5))
    frac = np.cumsum([0,.2,.15,.30,.15,.2])*48
    for (p,(lo,hi)),c in zip(PROFILES.items(),['#257de0','#f47230','#00b894']):
        mid = (lo+hi)/2; rates = [lo,mid,hi,mid,lo]
        ax.step(np.r_[frac[:-1],frac[-1]],rates+[lo],where='post',color=c,lw=2,label=p.title())
    ax.axhline(.75,color=INK,lw=1,ls='--'); ax.text(48.3,.75,'Node 1 capacity\n0.75 pkt/ms',va='center',fontsize=7.5)
    ax.set_xlim(0,48); ax.set_xlabel('Time after warm-up (s)'); ax.set_ylabel('Arrival rate λ(t) (packets/ms)')
    ax.set_ylim(.35,1.2); ax.legend(ncol=3,loc='lower center',bbox_to_anchor=(.5,1.0)); fig.tight_layout(); fig.savefig(FIG/'arrivals.png'); plt.close(fig)

def welch():
    rows = [r for r in load('warmup.csv') if r['profile']=='nominal' and r['design']=='original']
    t = np.array([float(r['bin_end_ms']) for r in rows])
    raw = np.array([float(r['ensemble_occupancy']) for r in rows])
    sm = np.array([float(r['centered_smooth']) if r['centered_smooth'] else np.nan for r in rows])
    cut = float(rows[0]['cutoff_ms'])
    allcut = max(float(r['cutoff_ms']) for r in load('warmup.csv'))
    fig, ax = plt.subplots(figsize=(6.6,2.6))
    ax.plot(t,raw,color='#9fc5f0',lw=1,label='Ensemble mean of 16 pilot runs (50 ms bins)')
    ax.plot(t,sm,color='#257de0',lw=2,label='Welch moving average (window 9)')
    ax.axhline(float(rows[0]['tail_reference']),color=MUTED,lw=1,ls=':',label='Steady-state reference')
    ax.axvline(allcut,color='#ec4647',lw=1.5,label=f'Warm-up cutoff used ({allcut:.0f} ms)')
    ax.set_xlabel('Simulated time (ms)'); ax.set_ylabel('Packets in network')
    ax.set_xlim(0,3000); ax.legend(loc='lower right',fontsize=7.5)
    fig.tight_layout(); fig.savefig(FIG/'welch.png'); plt.close(fig)

def over_time():
    rows = load('within_runs.csv')
    fig, ax = plt.subplots(figsize=(4.5,2.25))
    for d in ['original','double_ingress','ingress_quarantine']:
        sel = [r for r in rows if r['profile']=='nominal' and r['design']==d]
        sec = np.arange(1,49)
        p99 = [np.mean([float(r['cohort_p99_ms']) for r in sel if int(r['second'])==s]) for s in sec]
        ax.plot(sec,p99,color=COL[d],lw=2,label=LAB[d])
    ax.set_yscale('log'); ax.set_xlim(1,48); ax.yaxis.set_major_locator(LogLocator(subs=(1,2,5)))
    ax.yaxis.set_major_formatter(PLAIN); ax.yaxis.set_minor_formatter(FuncFormatter(lambda v,_: ''))
    ax.set_xlabel('Arrival time in window (s)', fontsize=12)
    ax.set_ylabel('p99 latency (ms)', fontsize=12)
    ax.tick_params(labelsize=10)
    ax.set_yticks([100, 500, 2000, 5000], labels=['100','500','2,000','5,000'])
    ax.legend(['Original', 'Two ingress', 'Ingress + quarantine'], loc='upper left',fontsize=8); fig.tight_layout(); fig.savefig(FIG/'over_time.png'); plt.close(fig)

def p99_ci():
    iv = {(r['profile'],r['design']):r for r in load('intervals.csv') if r['node']=='0' and r['metric']=='p99_ms'}
    fig, axes = plt.subplots(1,3,figsize=(6.8,2.9),sharey=False)
    for ax,p in zip(axes,PROFILES):
        for k,d in enumerate(COL):
            r = iv[p,d]; m,lo,hi = float(r['mean']),float(r['lo']),float(r['hi'])
            ax.bar(k,m,width=.7,color=COL[d],edgecolor='white',lw=2)
            ax.errorbar(k,m,yerr=[[m-lo],[hi-m]],color=INK,capsize=3,lw=1)
        ax.set_yscale('log'); ax.yaxis.set_major_locator(LogLocator(subs=(1,2,5)))
        ax.yaxis.set_major_formatter(PLAIN); ax.yaxis.set_minor_formatter(FuncFormatter(lambda v,_: ''))
        ax.set_xticks([]); ax.set_title(f'{p.title()} demand',fontsize=9,color=INK)
    axes[0].set_ylabel('Mean p99 latency (ms, log)\nwith 95% CI')
    handles = [plt.Rectangle((0,0),1,1,color=COL[d]) for d in COL]
    fig.legend(handles,[LAB[d] for d in COL],ncol=3,loc='lower center',fontsize=7.5)
    fig.tight_layout(rect=(0,.13,1,1)); fig.savefig(FIG/'p99_ci.png'); plt.close(fig)

def utilization():
    iv = {(r['design'],int(r['node'])):r for r in load('intervals.csv') if r['profile']=='nominal' and r['metric']=='util'}
    fig, ax = plt.subplots(figsize=(4.5,2.25)); x = np.arange(1,8); w = .38
    for off,d in [(-w/2,'original'),(w/2,'ingress_quarantine')]:
        m = np.array([float(iv[d,i]['mean']) for i in x])
        lo = np.array([float(iv[d,i]['lo']) for i in x]); hi = np.array([float(iv[d,i]['hi']) for i in x])
        ax.bar(x+off,m,w,color=COL[d],edgecolor='white',lw=1.5,label=LAB[d])
        ax.errorbar(x+off,m,yerr=[m-lo,hi-m],fmt='none',color=INK,capsize=2,lw=.8)
    ax.set_xticks(x,['Ingress','Inspection','Balancer','CPU','GPU','Quarantine','Database'], fontsize=9, rotation=28, ha='right')
    ax.tick_params(axis='y', labelsize=10)
    ax.set_ylim(0,1.05)
    ax.set_ylabel('Worker utilization', fontsize=12)
    handles, _ = ax.get_legend_handles_labels()
    ax.legend(handles, ['Original', 'Ingress + quarantine'], loc='upper right', fontsize=8)
    fig.tight_layout(); fig.savefig(FIG/'utilization.png'); plt.close(fig)

if __name__ == '__main__':
    FIG.mkdir(exist_ok=True)
    for f in (topology,arrivals,welch,over_time,p99_ci,utilization):
        f()
    print('Figures written to', FIG)
