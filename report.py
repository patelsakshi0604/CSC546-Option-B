# Authors: Sakshi Patel and Dharnesh Somasundaram
"""Build the two-column CSC 546 paper from the archived experiment files."""
import csv
import math
from statistics import mean
from study import estimate, t_pvalue
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import black
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, Table, TableStyle

ROOT = Path(__file__).resolve().parent
def read(name):
    with (ROOT/'data'/name).open() as f:
        return list(csv.DictReader(f))
runs = read('runs.csv')
nodes = read('nodes.csv')
checks = read('warmup_check.csv')
tests = read('paired_tests.csv')
summary = {(r['profile'],r['design'],int(r['node']),r['metric']):r for r in read('intervals.csv')}
inspection = read('inspection_check.csv')
inspection_mean = mean(float(row['inspection_ms']) for row in inspection)
inspection_gap = estimate([float(row['difference_ms']) for row in inspection])
inspection_p = t_pvalue(inspection_gap['mean'] / inspection_gap['se'])
profiles = ('mild','nominal','heavy')
original = 'original'
split = 'ingress_quarantine'
stress = 'balancer_degraded'
labels = {original:'Original',split:'Ingress + quarantine','double_ingress':'Two ingress',
          'ingress_gpu':'Ingress + GPU','double_quarantine':'Two quarantine',stress:'Degraded balancer'}
stations = ['Ingress','Inspection','Balancer','CPU','GPU','Quarantine','Database']
members = [line.split('|',1) for line in (ROOT/'contributors.txt').read_text().splitlines()
           if line.strip() and not line.startswith('#')]
def stat(m,d=original,p='nominal',i=0): return summary[p,d,i,m]
def fmt(v,k=1): return f'{float(v):,.{k}f}'
def ci(m,d=original,p='nominal',i=0,k=1):
    v=stat(m,d,p,i)
    return f"{fmt(v['mean'],k)} [{fmt(v['lo'],k)}, {fmt(v['hi'],k)}]"

c=Canvas(str(ROOT/'Report.pdf'),pagesize=(612,792))
c.setTitle('Performance Modeling and Bottleneck Optimization of a Distributed Cloud Edge-to-Core Network Pipeline')
c.setAuthor(' and '.join(m[0].split('(')[0].strip() for m in members[:2]))
X, WIDTH, GAP=43,526,18
COL=(WIDTH-GAP)/2
page=0
def begin():
    global page
    if page:c.showPage()
    page+=1
    c.setFont('Times-Roman',9); c.drawCentredString(306,24,str(page))
    return 753 if page>1 else 742

def text(x,y,w,s,size=10.2,font='Times-Roman',align=TA_JUSTIFY,gap=6,leading=None):
    ob=Paragraph(s,ParagraphStyle('paper',fontName=font,fontSize=size,leading=leading or size*1.18,
                                  alignment=align,textColor=black))
    _,h=ob.wrap(w,900); y-=h
    if y<36: raise ValueError(f'Page {page} overflow at {y:.1f}: {s[:60]}')
    ob.drawOn(c,x,y);return y-gap
def sec(s):return ('section',s)
def sub(s):return ('sub',s)
def block(x,y,w,items):
    for item in items:
        if isinstance(item,tuple):
            kind,s=item
            if kind=='section': y=text(x,y-3,w,s,11,'Times-Roman',TA_CENTER,6)
            else: y=text(x,y-3,w,s,10.3,'Times-Italic',TA_LEFT,4)
        else:y=text(x,y,w,item)
    return y
def columns(y,left,right):
    return min(block(X,y,COL,left),block(X+COL+GAP,y,COL,right))
def centered(y,title): return text(X,y,WIDTH,title,11.5,'Times-Roman',TA_CENTER,7)
def table(y,number,title,rows,widths,size=9,x=X,space=9,cellheight=2.2):
    w=sum(widths)
    y=text(x,y,w,number,8.5,'Times-Roman',TA_CENTER,2)
    y=text(x,y,w,title,9,'Times-Roman',TA_CENTER,4)
    t=Table(rows,colWidths=widths)
    t.setStyle(TableStyle([('FONTNAME',(0,0),(-1,-1),'Times-Roman'),
        ('FONTNAME',(0,0),(-1,0),'Times-Bold'),('FONTSIZE',(0,0),(-1,-1),size),
        ('LEADING',(0,0),(-1,-1),size+1.2),('ALIGN',(1,0),(-1,-1),'RIGHT'),
        ('LINEABOVE',(0,0),(-1,0),.8,black),('LINEBELOW',(0,0),(-1,0),.45,black),
        ('LINEBELOW',(0,-1),(-1,-1),.8,black),('LEFTPADDING',(0,0),(-1,-1),3),
        ('RIGHTPADDING',(0,0),(-1,-1),3),('TOPPADDING',(0,0),(-1,-1),cellheight),
        ('BOTTOMPADDING',(0,0),(-1,-1),cellheight)]))
    _,h=t.wrap(w,1000);y-=h
    if y<36:raise ValueError(f'Table overflow {page}: {number}, {y}')
    t.drawOn(c,x,y);return y-space
def image_fig(x,y,w,file,caption,height):
    im=ImageReader(str(ROOT/'figures'/file));iw,ih=im.getSize()
    scale=min(w/iw,height/ih); a,b=iw*scale,ih*scale
    c.drawImage(im,x+(w-a)/2,y-b,a,b)
    return text(x,y-b-4,w,caption,8.6,'Times-Roman',TA_LEFT,9)

y=begin()
y=text(X,y,WIDTH,'Performance Modeling and Bottleneck Optimization of a Distributed Cloud Edge-to-Core Network Pipeline',21,'Times-Roman',TA_CENTER,14)
for idx,(member,_) in enumerate(members[:2]):
    name,identifier=member.strip().split(' (')
    ax=X+idx*(COL+GAP)
    text(ax,y,COL,f'<b>{escape(name)}</b><br/>Student ID: {escape(identifier.rstrip(")"))}<br/>CSC 546, University of Victoria',10.1,'Times-Roman',TA_CENTER)
y-=55
y=columns(y,[
    '<b><i>Abstract—</i>We simulate a seven-node packet network to decide where two extra workers most reduce the 99th-percentile end-to-end latency. Eight independent replications per scenario model a 48-second peak hour. At nominal demand, splitting the workers between ingress and quarantine lowers the mean run-level 99th percentile from 4,518 to 155 ms. Paired comparisons favor this design over the three primary alternatives at mild and nominal demand. Two comparisons remain inconclusive at heavy demand after adjustment for multiple tests.</b>',
    '<b><i>Index Terms—</i></b>Discrete event simulation, queueing networks, backpressure, capacity planning.',
    sec('I. INTRODUCTION'),
    'A packet can spend most of its journey waiting at one resource, even if downstream workers are idle. The project models this effect in a cloud pipeline that inspects, processes and stores traffic [1].'
],[
    sub('A. Performance question'),
    'With a fixed budget of two workers, which allocation reduces the time taken by the slowest packets? We use the 99th percentile (p99), the delay within which 99% of arriving packets complete. Throughput, utilization and queue lengths help explain the mechanism behind a change in p99.',
    sub('B. Experimental comparison'),
    'We first measure the original network, then compare four allocations using the same random traffic for each design. To expose how backpressure affects upstream workers, we also test a separate case with fewer load-balancer threads. The appendix records individual runs.',
    sec('II. SIMULATION MODEL'),
    'All arrivals enter through the router and firewall. Clean packets take one of two compute paths. Suspect packets enter quarantine. The paths rejoin at the database before the packet exits. Each station has a FIFO queue shared by its workers.'
])
# Wide vector topology: arrows are drawn behind labels and stop at box edges.
def topology(y):
    boxes={1:(78,y-47,'1  Ingress'),2:(159,y-47,'2  Inspection'),3:(253,y-47,'3  Balancer'),
           4:(355,y-24,'4  CPU'),5:(355,y-72,'5  GPU'),6:(290,y-124,'6  Quarantine'),
           7:(458,y-47,'7  Database'),8:(542,y-47,'8  Sink')}
    def edge(a,b,label='',dx=0,dy=0):
        x,h,_=boxes[a]; z,k,_=boxes[b]; vx,vy=z-x,k-h
        fac=min(33/abs(vx) if vx else 999,10/abs(vy) if vy else 999)
        u,v=x+vx*fac,h+vy*fac; t,w=z-vx*fac,k-vy*fac
        c.setLineWidth(.7);c.line(u,v,t,w)
        phi=math.atan2(vy,vx)
        for off in (-.46,.46): c.line(t,w,t-5*math.cos(phi+off),w-5*math.sin(phi+off))
        if label:
            c.setFont('Times-Roman',8);c.drawCentredString((u+t)/2+dx,(v+w)/2+dy,label)
    for args in [(1,2),(2,3,'90%',0,6),(3,4,'60%',0,5),(3,5,'40%',0,-10),
                 (2,6,'10%',0,-11),(4,7),(5,7),(6,7),(7,8)]:edge(*args)
    for x,h,name in boxes.values():
        c.setLineWidth(.65);c.roundRect(x-33,h-10,66,20,2)
        c.setFont('Times-Roman',9.5);c.drawCentredString(x,h-3,name)
    return text(X,y-143,WIDTH,'Fig. 1. Packet routing. The numbered sink records departures. The finite buffer is at Node 3.',9,'Times-Roman',TA_LEFT)
y=topology(y)
y=columns(y,[sub('C. Blocking after service'),
    'Node 3 holds up to 15 packets in total, including those in service. A clean packet that finds all 15 places occupied retains its inspection worker. When a place opens, the oldest blocked transfer proceeds.'],
    [sub('D. Quarantine routing'),
     'The brief names quarantine in the buffer description and directs its output to the database in the Node 6 rule. We follow that explicit route, so inspection is the only upstream station subject to Node 3 blocking.'])

y=begin()
y=centered(y,'III. SIMULATION PARAMETERS')
y=table(y,'TABLE I','BASELINE RESOURCES AND SERVICE-TIME DISTRIBUTIONS',[
['Node','Workers','Service law per worker (ms)','Mean (ms)','Destination'],
['1  Ingress','3','Lognormal, arithmetic mean 4, SD 1.2','4.00','2'],
['2  Inspection','2','Exponential, rate 0.5 per ms','2.00','3 or 6'],
['3  Balancer','4','Triangular (min 1, mode 2, max 4)','2.33','4 or 5'],
['4  CPU cluster','5','Weibull (shape 1.5, scale 6)','5.42','7'],
['5  GPU cluster','3','Erlang (shape 3, total mean 8)','8.00','7'],
['6  Quarantine','1','Gamma (shape 2, scale 5)','10.00','7'],
['7  Database','4','Uniform (2, 5)','3.50','8']],[112,49,224,66,75])
y=columns(y,[sub('A. Service assumptions'),
    'The lognormal parameters carry units of milliseconds. We treat them as the arithmetic mean and standard deviation, then convert them to log-space before sampling. The Erlang service time is the sum of three exponential phases with mean 8/3 ms each. All queues other than the balancer have unlimited waiting space.',
    sub('B. Peak-hour arrivals'),
    'The 48-second window represents a compressed peak hour [3]. An exact piecewise-constant non-homogeneous Poisson process generates arrivals. Stage lengths are 9.6, 7.2, 14.4, 7.2 and 9.6 seconds. Intensities increase from modest through intermediate to peak, then return through the same levels.'
],[
    sub('C. Arrival intensities and capacity'),
    'The modest, intermediate and peak rates are 0.42, 0.60 and 0.78 packets/ms for mild demand, 0.50, 0.74 and 0.98 for nominal demand, and 0.58, 0.85 and 1.12 for heavy demand. Three ingress workers with mean service time 4 ms give a capacity of 0.75 packets/ms. Each profile crosses this rate for part of the cycle.',
    sub('D. Capacity hypothesis'),
    'A fourth ingress worker raises capacity to 1.00 packet/ms. If nominal peak traffic clears ingress, the expected quarantine arrival rate approaches 0.098 packets/ms against a single worker’s capacity of 0.10. This motivates splitting the two-worker budget between ingress and quarantine.']
)
y=image_fig(X,y,WIDTH,'arrivals.png','Fig. 2. Arrival intensity over the 48-second window. The horizontal reference gives the original ingress capacity.',166)
y=centered(y,'IV. METHODOLOGY')
y=columns(y,[sub('A. Event processing'),
    'The Python simulator compares the next external arrival with the earliest scheduled completion. A heap stores completion events. Each event updates time integrals before changing queue lengths or worker states. A service completion wins a tie with an external arrival.',
    'Within each arrival stage, sample a Poisson count and sort that many uniform arrival times. Generate service demands and routing decisions once per packet.'],
    [sub('B. Replication design'),
    'Each of the 15 main scenarios and two stress scenarios uses seeds 3001–3008. The result is 136 production runs. Three separate random-stream blocks generate warm-up, observation and drain traffic. Each block has a stream for arrivals, seven for service, and two for routing.',
    'A seed supplies matched inputs to all capacity designs. This common-random-numbers design lets a paired comparison remove some of the variation caused by the traffic sample.'])
y=begin()
y=columns(y,[sub('C. Warm-up selection'),
    'For each scenario, 16 pilots (seeds 9100–9115) start empty at the modest arrival rate and run for six seconds. We average network occupancy across pilots in 50 ms bins. A centered nine-bin moving average smooths the resulting series. Its reference level is the mean of the last two seconds.',
    'We take the end of the data supporting the first eight consecutive smoothed observations within 12% of that reference. The largest selected cutoff across all scenarios is 800 ms. We retain the state at this point and begin measuring the peak hour.'],
    [sub('D. Checking sensitivity to initialization'),
     'The cutoff is the earliest the rule can return. We therefore repeat all five nominal designs using a 2,400 ms warm-up, with the same eight seeds and identical inputs during the observation window. All 40 paired p99 values agree to numerical precision. This supports the 800 ms choice for nominal tail latency.',
     sub('E. Implementation checks'),
     'A deterministic trace sends one packet along each path with 1 ms service times. Completion takes 5, 5 and 4 ms on the CPU, GPU and quarantine paths. A separate 80-packet burst fills the balancer and holds both inspection cores. All 80 packets subsequently depart.'])
y=image_fig(X,y,WIDTH,'welch.png','Fig. 3. Welch diagnostic for nominal demand in the original network. The common cutoff is 800 ms.',179)
y=columns(y,[sub('F. Time window and latency cohort'),
    'Throughput counts sink departures per millisecond inside the 48-second window. Occupancy and utilization use time integrals over that same interval. For latency, track every packet arriving during the window until its sink departure. Modest traffic continues after the window while the remaining observed packets complete.',
    'Compute the mean and empirical 99th percentile of individual end-to-end times within each run. Average the eight run estimates with equal weight. The stored one-second observations also support latency comparisons by arrival time.'],
    [sub('G. Statistical analysis'),
     'Following the course guidelines [2], the 95% confidence interval is the eight-run mean plus or minus 2.3646 times the run-level standard error. Node utilization is the fraction of worker time spent processing. Inspection-worker time spent holding a blocked packet is measured separately.',
     'For each seed, subtract an alternative design’s p99 from the proposed design’s p99. A negative paired difference favors the proposal. Use a two-sided paired t-test with seven degrees of freedom. Within each load profile, compare each of three p-values with 0.05/3 to control the familywise error rate.'])

warm_pairs={(r['design'],r['metric']):r for r in checks}
y=table(y,'TABLE II','MEAN RUN P99 AT NOMINAL DEMAND (MS)',
    [['Design','800 ms warm-up','2,400 ms warm-up','Largest paired change (ms)']]+[
    [labels[d],fmt(warm_pairs[d,'p99_ms']['mean_chosen'],2),
     fmt(warm_pairs[d,'p99_ms']['mean_check'],2),
     f"{float(warm_pairs[d,'p99_ms']['max_abs_diff']):.1e}"] for d in list(labels)[:5]],
    [143,100,130,153],8.8)
y=begin()
y=centered(y,'V. PERFORMANCE ANALYSIS')
y=table(y,'TABLE III','BASELINE PERFORMANCE BY DEMAND PROFILE (EIGHT-RUN MEAN AND 95% CI)',
    [['Metric','Mild','Nominal','Heavy']]+[
    [name]+[ci(m,p=p,k=k) for p in profiles] for m,name,k in [
     ('throughput','Throughput (packets/ms)',4),('mean_ms','Mean end-to-end delay (ms)',1),
     ('p99_ms','End-to-end p99 (ms)',1),('avg_util','Mean node utilization',3),
     ('queue3','Mean waiting at Node 3',4),('block_prob','Blocking probability',4),
     ('unfinished','Packets present at 48 s',1)]],[136,122,134,134],8.6)
y=columns(y,[sub('A. Ingress limits the original network'),
    f"At nominal load, ingress utilization averaged {float(stat('util',i=1)['mean']):.1%}. Packets spent {fmt(stat('W_ms',i=1)['mean'],0)} ms at ingress on average, and mean network latency was {fmt(stat('mean_ms')['mean'],0)} ms. Ingress had the longest queue. During the nominal peak, its offered load was 0.98/0.75 = 1.31 times its capacity.",
    'When demand falls, the backlog begins to drain. Between 639 and 1,077 packets were still at ingress at the end of the nominal baseline runs. Measuring the full arrival cohort includes their eventual delays.'],
    [sub('B. A full buffer and a blocked transfer'),
     'Node 3 reached all 15 places in three heavy-load runs. No incoming transfer encountered the full buffer in any of the 120 main runs. All eight observed blocking fractions in a main scenario are zero, so the replication interval also has zero width. Rare blocking remains possible.',
     'To exercise blocking under stochastic traffic, a stress configuration increases ingress to five workers and reduces the balancer to two. All other resources keep their original capacities. Table IV measures the effect on the upstream inspection station.'])
y=table(y,'TABLE IV','BACKPRESSURE IN THE DEGRADED-BALANCER SCENARIO (MEAN AND 95% CI)',
    [['Metric','Nominal','Heavy']]+[[s,ci(m,stress,'nominal',i,k),ci(m,stress,'heavy',i,k)]
    for s,m,i,k in [('Node 3 blocking probability','block_prob',0,4),('Node 3 mean waiting population','queue3',0,2),
    ('Node 2 fraction of worker time held','held',2,4),('Node 2 mean residence time (ms)','W_ms',2,1)]],
    [220,153,153],9)
y1=image_fig(X,y,COL,'utilization.png','Fig. 4. Node utilization at nominal demand. Bars compare original and proposed capacities.',144)
y2=image_fig(X+COL+GAP,y,COL,'over_time.png','Fig. 5. Mean run p99 by arrival second under nominal demand. The latency axis is logarithmic.',144)
y=columns(min(y1,y2),[sub('C. Interpreting queue measurements'),
    'A worker whose service is complete can still hold a packet. Its blocked time contributes to residence time at inspection until the transfer succeeds. The simulator counts this time separately from service when measuring utilization.'],
    [sub('D. Time dependence'),
     'The rise in delay during the peak persists into the declining arrival-rate stages. Throughput over 48 seconds can be lower than average offered load because some packets remain at the boundary. The following occupancy check accounts for these packets.'])

y=begin()
y=centered(y,'V. PERFORMANCE ANALYSIS (CONTINUED)')
y=columns(y,[sub('E. Checking Little’s Law'),
    'For each station, let L be time-average occupancy, λ the departure rate, and W the mean residence time of departing packets. In a finite window, resident packets at either endpoint can make L differ from λW.'],
    ['Define B as the change in the sum of the ages of resident packets, divided by the 48,000 ms window length. With this accounting, L = λW + B. We accumulate occupancy and departing residence times independently. Table V uses within-run products before averaging.'])
y=table(y,'TABLE V','FINITE-WINDOW OCCUPANCY CHECK AT NOMINAL LOAD',
    [['Baseline node','L (packets)','λ (packets/ms)','W (ms)','λW','B','Residual']]+[
    [stations[i-1]]+[fmt(stat(m,i=i)['mean'],4) for m in ('L','rate','W_ms','lambda_W','boundary')]+
    [f"{float(stat('residual',i=i)['mean']):.1e}"] for i in range(1,8)],
    [95,75,96,75,73,62,50],8.8)
maxres=max(abs(float(r['residual'])) for r in nodes)
y=columns(y,[
    'Before endpoint correction, ingress L was 1,413.90 packets versus 1,398.35 for λW, a 1.10% difference relative to L. The other six nodes agreed within about 0.1% (maximum 0.117% at quarantine).'],[
    f'The largest corrected residual across 952 node/run checks was {maxres:.1e} packets. This measures consistency of the accounting identity. The uncorrected differences show the size of the finite-window effect.'])
y=centered(y,'VI. TWO-CORE DESIGN COMPARISON')
y=table(y,'TABLE VI','RUN-LEVEL 99TH-PERCENTILE END-TO-END LATENCY IN MS (MEAN AND 95% CI)',
    [['Allocation','Mild','Nominal','Heavy']]+[[labels[d]]+
    [ci('p99_ms',d,p,k=1) for p in profiles] for d in list(labels)[:5]],
    [107,130,140,149],8.7)
y=image_fig(X,y,WIDTH,'p99_ci.png','Fig. 6. Mean run p99 and 95% intervals by design and demand. Each upgrade uses exactly two extra workers.',148)
y=columns(y,[sub('A. Interpreting the improvement'),
    'Adding two quarantine workers leaves the original ingress bottleneck in place. Giving one worker to ingress raises capacity to 1 packet/ms. The second worker at quarantine can then reduce delays on that branch under nominal peak demand.'],
    ['The nominal upgrade lowers mean run p99 by 96.6%, from 4,518 to 155 ms. Allocating both workers to ingress and splitting them between ingress and GPU also improve on the original. The paired differences on the next page quantify the additional benefit of the proposed split.'])

y=begin()
y=table(y,'TABLE VII','PAIRED DIFFERENCES IN P99 (PROPOSAL MINUS ALTERNATIVE)',
    [['Demand','Alternative','Difference (ms)','95% CI (ms)','t (df = 7)','Two-sided p']]+[
    [r['profile'].title(),labels[r['alternative']],fmt(r['mean']),f"[{fmt(r['lo'])}, {fmt(r['hi'])}]",
     fmt(r['t'],2),f"{float(r['p']):.3g}"] for r in tests],[65,130,89,118,54,70],8.9)
y=columns(y,[sub('B. Evidence for the allocation'),
    'At nominal demand, the split lowers p99 by 260 ms versus two ingress workers, 265 ms versus ingress plus GPU, and 4,360 ms versus two quarantine workers. All three comparisons survive the within-profile Bonferroni adjustment. The same holds at mild demand.',
    'At heavy demand the proposed split has the lowest observed p99. Its comparisons with two ingress workers (p = 0.0317) and ingress plus GPU (p = 0.0172) exceed the adjusted threshold of 0.0167. Only the comparison with two quarantine workers remains significant after adjustment.',
    f'In a supplemental nominal test with the same eight seeds, ingress plus inspection averaged {inspection_mean:.0f} ms versus 155 ms for the proposal (paired p = {inspection_p:.3f}, unadjusted).',
    sec('VII. CONCLUSION'),
    'At nominal demand, baseline ingress utilization averaged 93%. Adding one worker at ingress and one at quarantine cut p99 latency from 4,518 to 155 ms (96.6%). The gain was 260 ms over two ingress workers, the best of the three primary alternatives, and 239 ms over ingress plus inspection in the supplemental test.',
    'Deploy the split for traffic resembling the nominal profile. Monitor ingress queue length and p99 through the peak and its recovery. If ingress queues persist under heavier traffic, test another ingress worker against a longer peak before committing capacity.'
],[
    sec('AUTHOR CONTRIBUTIONS'),
    *[f"<b>{escape(a.split('(')[0].strip())}.</b> {escape(b.strip())}." for a,b in members[:2]],
    sec('REFERENCES'),
    '[1] CSC 546, <i>Performance Modeling and Bottleneck Optimization of a Distributed Cloud Edge-to-Core Network Pipeline</i>, Fall 2026. <link href="https://bright.uvic.ca/d2l/le/content/509772/viewContent/4100357/View"><u>Option B assignment brief</u></link>.',
    '[2] CSC 446/546, <i>Quick Guidelines for Running Simulation and Writing the Report</i>, Fall 2026. <link href="https://bright.uvic.ca/d2l/le/content/509772/viewContent/4100356/View"><u>Course guidelines</u></link>.',
    '[3] K. Wu, <i>Q&amp;A: Project Option B</i>, Nov. 23, 2026. <link href="https://bright.uvic.ca/d2l/le/news/509772/478330/view"><u>Peak-hour traffic clarification</u></link>.'
])
scenarios=[(p,d) for p in profiles for d in list(labels)[:5]]+[(p,stress) for p in ('nominal','heavy')]
for number,(p,d) in enumerate(scenarios,1):
    y=begin()
    y=centered(y,'APPENDIX A. INDIVIDUAL REPLICATIONS')
    y=text(X,y,WIDTH,f'{p.title()} demand / {labels[d]}',15,'Times-Roman',TA_CENTER,9)
    y=text(X,y,WIDTH,'Eight independent seeds per scenario. Network latency follows the arrival cohort to the sink. Throughput, utilization, queue lengths and occupancy are measured during the 48-second window. The supporting CSV files give full precision, one-second observations and across-run confidence intervals.',10,align=TA_LEFT,gap=13)
    rr=[r for r in runs if r['profile']==p and r['design']==d]
    nn={(r['seed'],int(r['node'])):r for r in nodes if r['profile']==p and r['design']==d}
    keys=[('throughput',4),('mean_ms',1),('p99_ms',1),('avg_util',3),('queue3',4),('block_prob',4),('peak3',0),('unfinished',0)]
    y=table(y,f'TABLE A{number}.1','NETWORK PERFORMANCE',[
        ['Seed','Packets/ms','Mean (ms)','p99 (ms)','Mean util.','Node 3 Lq','P(block)','Peak N3','Left at 48 s']]+[
        [r['seed']]+[fmt(r[k],n) for k,n in keys] for r in rr]+[
        ['Mean']+[fmt(stat(k,d,p)['mean'],max(1,n)) for k,n in keys]],[39,63,60,63,57,66,58,57,63],8.6,space=9,cellheight=1.55)
    for j,(metric,title,k) in enumerate([('util','FRACTION OF WORKER TIME SPENT PROCESSING',3),
                    ('W_ms','MEAN RESIDENCE TIME PER DEPARTING PACKET (MS)',2),
                    ('boundary','FINITE-WINDOW DISPERSION BETWEEN L AND λW (PACKETS)',4)],2):
        if metric=='boundary':title='ENDPOINT CORRECTION, L MINUS RATE TIMES RESIDENCE TIME (PACKETS)'
        y=table(y,f'TABLE A{number}.{j}',title,[['Seed']+stations]+[
            [r['seed']]+[fmt(nn[r['seed'],i][metric],k) for i in range(1,8)] for r in rr],
            [43,67,71,69,63,66,79,58],8.6,space=9,cellheight=1.55)
c.save()
print(f'Report.pdf written, {page} pages.')
