# Author: Dharnesh Somasundaram
"""Run pilot, experiments and paired inference. Execute from any working directory."""
import csv
import math
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import argparse
import bisect
import numpy as np
from model import Simulation, capacities, make_inputs, NAMES, DESIGNS, PROFILES, STRESS

DATA = Path(__file__).resolve().parent / 'data'
DURATION = 48000
TAIL = 120000      # off-peak drain traffic after the window, used only to finish window packets
WARM_CHECK = 2400  # longer warm-up used to test the chosen warm-up (3x)
T95 = 2.3646242516  # two-sided 95%, seven degrees of freedom

def save(name, rows):
    with (DATA/name).open('w',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

def pilot(task):
    """Estimate warm-up for a constant modest arrival rate with a Welch-style occupancy diagnostic."""
    profile,design = task
    samples = []
    for seed in range(9100,9116):
        inputs = make_inputs(seed,0,6000,PROFILES[profile],constant=True)
        sim = Simulation(inputs,capacities(design))
        occupancy = []
        last_area = 0.
        for end in range(50,6001,50):
            sim.advance(end)
            area = sim.snapshot()[:,0].sum()
            occupancy.append((area-last_area)/50)
            last_area = area
        samples.append(occupancy)
    mean = np.mean(samples,axis=0)
    smooth = np.convolve(mean,np.ones(9)/9,mode='valid')
    reference = float(mean[-40:].mean())
    good = abs(smooth-reference)<=.12*reference
    for index in range(len(good)-7):
        if all(good[index:index+8]):
            # Include every bin used by the final smoothed estimate.
            cutoff = (index+8+8)*50
            break
    else:
        raise ValueError('Pilot did not stabilize; extend pilot.')
    return [dict(profile=profile,design=design,bin_end_ms=(i+1)*50,
                 ensemble_occupancy=v,centered_smooth=smooth[i-4] if 4<=i<len(mean)-4 else '',
                 tail_reference=reference,cutoff_ms=cutoff) for i,v in enumerate(mean)]

def experiment(task):
    """Run one seed and return window totals, node statistics and one-second observations.

    Latency is measured for the arrival cohort: every packet that arrives during the
    48 s window is followed until it reaches the sink, even if that happens after the
    window ends (the simulation keeps running with off-peak traffic). No packet is
    left out, so the p99 is not biased by packets still queued at the window end.
    Throughput, utilization, queue lengths, blocking and Little's Law use the window only.
    """
    profile,design,seed,warm = task
    inputs = make_inputs(seed,warm,DURATION,PROFILES[profile],tail=TAIL)
    sim = Simulation(inputs,capacities(design))
    end = warm+DURATION
    first = bisect.bisect_left(inputs.arrivals,warm)
    last = bisect.bisect_left(inputs.arrivals,end)
    sim.advance(warm)
    sim.reset_peak()
    start = prev = sim.snapshot()
    done_before = len(sim.latencies)
    initial_attempts,initial_blocks = sim.attempts,sim.blocks
    attempts,blocks,completed = sim.attempts,sim.blocks,done_before
    bins = []
    keys = dict(profile=profile,design=design,seed=seed)
    for second in range(1,49):
        sim.advance(warm+1000*second)
        snap = sim.snapshot()
        d = snap-prev
        times = sim.latencies[completed:]
        record = dict(**keys,second=second,completions=len(times),attempts3=sim.attempts-attempts,
                      blocks3=sim.blocks-blocks,peak3=sim.peak3,
                      done_mean_ms=float(np.mean(times)) if times else '',
                      done_p99_ms=float(np.percentile(times,99)) if times else '')
        for i,s in enumerate(sim.nodes[1:]):
            for key,val in [('L',d[i,0]/1000),('Lq',d[i,1]/1000),
                            ('busy',d[i,2]/(1000*s.servers)),('held',d[i,3]/(1000*s.servers)),
                            ('exits',int(d[i,4])),('sojourn_sum_ms',d[i,5])]:
                record[f'{key}{i+1}'] = val
        bins.append(record)
        attempts,blocks,completed = sim.attempts,sim.blocks,len(sim.latencies)
        prev = snap
    # State at the end of the window (before draining).
    done_window = sim.latencies[done_before:]
    peak3 = sim.peak3
    unfinished = sim.arrived-sim.finished
    unfinished_node1 = sim.nodes[1].count
    window_attempts,window_blocks = sim.attempts,sim.blocks
    # Drain: keep simulating (off-peak arrivals continue) until every window packet has left.
    t = end
    while any(p not in sim.sink_time for p in range(first,last)):
        t += 1000
        if t > end+TAIL:
            raise RuntimeError('Drain period too short; increase TAIL.')
        sim.advance(t)
    cohort = np.array([sim.sink_time[p]-inputs.arrivals[p] for p in range(first,last)])
    arrive_sec = (np.array(inputs.arrivals[first:last])-warm)//1000
    for b in bins:
        lat = cohort[arrive_sec==b['second']-1]
        b['arrivals'] = len(lat)
        b['cohort_p99_ms'] = float(np.percentile(lat,99)) if len(lat) else ''
    d = snap-start
    network = dict(**keys,throughput=len(done_window)/DURATION,mean_ms=float(cohort.mean()),
                   p99_ms=float(np.percentile(cohort,99)),queue3=d[2,1]/DURATION,
                   block_prob=(window_blocks-initial_blocks)/(window_attempts-initial_attempts),
                   peak3=peak3,unfinished=unfinished,unfinished_node1=unfinished_node1,
                   drain_ms=t-end,cohort=len(cohort),
                   done_mean_ms=float(np.mean(done_window)),done_p99_ms=float(np.percentile(done_window,99)))
    nodes = []
    utils = []
    for i,s in enumerate(sim.nodes[1:]):
        area,q,busy,held,exits,total,_,age_change = d[i]
        rate = exits/DURATION
        L = area/DURATION
        W = total/exits
        adjustment = age_change/DURATION
        assert abs(L-rate*W-adjustment)<1e-7
        utils.append(busy/(DURATION*s.servers))
        nodes.append(dict(**keys,node=i+1,util=busy/(DURATION*s.servers),
                          held=held/(DURATION*s.servers),L=L,Lq=q/DURATION,
                          rate=rate,W_ms=W,lambda_W=rate*W,boundary=adjustment,
                          residual=L-rate*W-adjustment))
    # Part 2 item 3: one summary number, the simple average of the 7 node utilizations.
    network['avg_util'] = float(np.mean(utils))
    return network,nodes,bins

def t_pvalue(t):
    # With df=7, substitute t=sqrt(7)*tan(theta) in the two-sided tail integral.
    a = math.atan(abs(t)/math.sqrt(7))
    x = np.linspace(a,math.pi/2,513)
    y = np.cos(x)**6
    integral = (x[-1]-x[0])/1536*(y[0]+y[-1]+4*y[1:-1:2].sum()+2*y[2:-1:2].sum())
    return min(1.,float(integral/(5*math.pi/32)))

def estimate(values):
    """Summarize eight independent replication estimates using Student t with seven df."""
    v = np.asarray(values)
    avg,se = float(v.mean()),float(v.std(ddof=1)/math.sqrt(len(v)))
    return dict(mean=avg,se=se,lo=avg-T95*se,hi=avg+T95*se)

def main(workers):
    """Use the largest pilot cutoff for every production run, then compare matched designs."""
    DATA.mkdir(exist_ok=True)
    scenarios = [(p,d) for p in PROFILES for d in DESIGNS]
    stress = [(p,d) for p in ('nominal','heavy') for d in STRESS]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        pilots = [r for batch in pool.map(pilot,scenarios+stress) for r in batch]
        save('warmup.csv',pilots)
        warm = max(r['cutoff_ms'] for r in pilots)
        print('Global warm-up (ms)',warm,flush=True)
        jobs = [(p,d,seed,warm) for p,d in scenarios+stress for seed in range(3001,3009)]
        results = list(pool.map(experiment,jobs))
        # Warm-up check: rerun the nominal designs with a 3x longer warm-up. The window
        # packets are identical (separate random streams), so the runs are paired.
        check = list(pool.map(experiment,[('nominal',d,seed,WARM_CHECK) for d in DESIGNS for seed in range(3001,3009)]))
    network = [x[0] for x in results]
    nodes = [r for x in results for r in x[1]]
    save('runs.csv',network)
    save('nodes.csv',nodes)
    save('within_runs.csv',[r for x in results for r in x[2]])
    summaries,tests = [],[]
    for p,d in scenarios+stress:
        runs = [r for r in network if r['profile']==p and r['design']==d]
        for node in range(8):
            records = ([r for r in nodes if r['profile']==p and r['design']==d and r['node']==node]
                       if node else runs)
            for metric in list(records[0])[4 if node else 3:]:
                summaries.append(dict(profile=p,design=d,node=node,metric=metric,
                                      **estimate([r[metric] for r in records])))
        if d in ('original','ingress_quarantine') or d in STRESS:
            continue
        proposed = {r['seed']:r['p99_ms'] for r in network if r['profile']==p
                    and r['design']=='ingress_quarantine'}
        e = estimate([proposed[r['seed']]-r['p99_ms'] for r in runs])
        t = e['mean']/e['se']
        tests.append(dict(profile=p,alternative=d,**e,t=t,df=7,p=t_pvalue(t)))
    rows = []
    for d in DESIGNS:
        base = {r['seed']:r for r in network if r['profile']=='nominal' and r['design']==d}
        for metric in ('p99_ms','mean_ms','throughput'):
            diffs = [c[0][metric]-base[c[0]['seed']][metric] for c in check if c[0]['design']==d]
            e = estimate(diffs)
            rows.append(dict(design=d,metric=metric,warm_chosen_ms=warm,warm_check_ms=WARM_CHECK,
                             mean_chosen=float(np.mean([base[s][metric] for s in base])),
                             mean_check=float(np.mean([c[0][metric] for c in check if c[0]['design']==d])),
                             mean_diff=e['mean'],lo=e['lo'],hi=e['hi'],max_abs_diff=float(np.max(np.abs(diffs)))))
    save('warmup_check.csv',rows)
    save('intervals.csv',summaries)
    save('paired_tests.csv',tests)
    print('Experiments complete',flush=True)

def inspection_check():
    """Compare the supplemental ingress + inspection design on the eight nominal seeds."""
    with (DATA/'runs.csv').open() as source:
        proposal = {int(r['seed']): float(r['p99_ms']) for r in csv.DictReader(source)
                    if r['profile'] == 'nominal' and r['design'] == 'ingress_quarantine'}
    with (DATA/'warmup.csv').open() as source:
        warm = max(float(r['cutoff_ms']) for r in csv.DictReader(source))
    rows = []
    for seed, proposed in sorted(proposal.items()):
        alternate = experiment(('nominal', 'ingress_inspection', seed, warm))[0]['p99_ms']
        rows.append(dict(seed=seed, proposed_ms=proposed, inspection_ms=alternate,
                         difference_ms=proposed-alternate))
    save('inspection_check.csv', rows)
    e = estimate([r['difference_ms'] for r in rows])
    print('Nominal ingress + inspection p99:', np.mean([r['inspection_ms'] for r in rows]),
          'milliseconds. Unadjusted paired p:', t_pvalue(e['mean']/e['se']))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--workers',type=int,default=4)
    parser.add_argument('--inspection-check', action='store_true', help='Run the supplemental nominal comparison using saved primary results.')
    args = parser.parse_args()
    if args.inspection_check:
        inspection_check()
    else:
        main(args.workers)
        inspection_check()
