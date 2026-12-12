# Author: Sakshi Patel
"""Focused physics and statistics checks. Run after study.py."""
import csv
from math import isclose
from model import BASE, Inputs, Simulation, make_inputs, PROFILES, DESIGNS, STRESS
from study import DATA, t_pvalue, T95

def checks():
    # A burst with zero interarrival gaps, a slow balancer and all clean packets
    # forces real upstream blocking at K=15; all packets must eventually leave.
    n = 80
    service = [None]+[[.1]*n for _ in range(7)]
    service[3] = [25.]*n
    sim = Simulation(Inputs([0.]*n,service,[3]*n,[4]*n),BASE)
    sim.advance(20.)
    assert sim.nodes[3].count==15 and sim.nodes[2].held==2
    sim.advance(1000.)
    assert sim.blocks>0 and sim.finished==n and not sim.blocked
    assert sim.nodes[2].held_area>0
    # One packet on each branch with deterministic service and no queuing.
    route = Simulation(Inputs([0.,100.,200.],[None]+[[1.]*3 for _ in range(7)],
                              [3,3,6],[4,5,4]),BASE)
    route.advance(210.)
    assert route.latencies==[5.,5.,4.]
    assert [s.exits for s in route.nodes[1:]]==[3,3,2,1,1,1,3]
    assert isclose(t_pvalue(T95),.05,abs_tol=1e-9)
    runs = list(csv.DictReader((DATA/'runs.csv').open()))
    assert len(runs)==(len(PROFILES)*len(DESIGNS)+2*len(STRESS))*8
    # The stress test must actually exercise backpressure, and Little's Law must
    # still hold at Node 2 when blocked time is included in W.
    stress = [r for r in runs if r['design'] in STRESS]
    assert all(float(r['block_prob'])>0 for r in stress)
    nodes = list(csv.DictReader((DATA/'nodes.csv').open()))
    assert max(abs(float(r['residual'])) for r in nodes if r['node']=='2')<1e-6
    # Every packet that arrived in the window was followed to the sink (no censored delays).
    within = list(csv.DictReader((DATA/'within_runs.csv').open()))
    for r in runs:
        key = (r['profile'],r['design'],r['seed'])
        arrivals = sum(int(b['arrivals']) for b in within if (b['profile'],b['design'],b['seed'])==key)
        assert int(r['cohort'])==arrivals>0
    # Node 3 occupancy never exceeds K, and the stress test really fills the buffer.
    assert all(0<=int(r['peak3'])<=15 for r in runs)
    assert all(int(r['peak3'])==15 for r in stress)
    # The longer warm-up gives the same p99 (paired, identical window packets).
    check = list(csv.DictReader((DATA/'warmup_check.csv').open()))
    assert len(check)==3*len(DESIGNS)
    assert all(abs(float(r['max_abs_diff']))<1e-6 for r in check if r['metric']=='p99_ms')
    for p in PROFILES:
        for d in DESIGNS:
            assert {int(r['seed']) for r in runs if r['profile']==p and r['design']==d}==set(range(3001,3009))
    print('Branch timing, K=15 blocking/release, stress-test backpressure, Little\'s Law at Node 2, complete latency cohorts, Node 3 peak, warm-up check, t-tail and study coverage passed.')
if __name__=='__main__':
    checks()
