# Author: Sakshi Patel
"""Packet-level discrete event simulation. All times are milliseconds."""
from collections import deque
from dataclasses import dataclass
import heapq
import math
import numpy as np

BASE = (0, 3, 2, 4, 5, 3, 1, 4)
NAMES = ('', 'Ingress', 'Inspection', 'Balancer', 'CPU', 'GPU', 'Quarantine', 'Database')
PROFILES = {'mild': (.42, .78), 'nominal': (.50, .98), 'heavy': (.58, 1.12)}
DESIGNS = {'original': (), 'ingress_quarantine': (1, 6), 'double_ingress': (1, 1),
           'ingress_gpu': (1, 5), 'double_quarantine': (6, 6)}

# Backpressure stress test (sensitivity study, not a capacity option): two of the four
# Node 3 threads are out of service while ingress has +2 interfaces, so more clean
# traffic reaches a weaker balancer and the K=15 buffer actually fills.
STRESS = {'balancer_degraded': (0, 5, 2, 2, 5, 3, 1, 4)}

def capacities(design):
    """Return the baseline worker counts plus the two workers in a named upgrade."""
    if design in STRESS:
        return list(STRESS[design])
    servers = list(BASE)
    additions = (1, 2) if design == 'ingress_inspection' else DESIGNS[design]
    for node in additions:
        servers[node] += 1
    return servers

@dataclass
class Inputs:
    """Packet-indexed arrival times, service demands and branch decisions."""
    arrivals: list
    service: list
    next_inspection: list
    next_balancer: list

def _segment(streams, stages, t0):
    """Sample one block of packets: NHPP arrivals over the stages, then per-packet service and routing."""
    arrivals, t = [], t0
    for length, rate in stages:
        # Piecewise-constant NHPP: exact Poisson count, then ordered uniform epochs.
        count = streams[0].poisson(rate * length)
        arrivals.extend(np.sort(streams[0].uniform(t, t+length, count)).tolist())
        t += length
    n = len(arrivals)
    # Interpret dimensional lognormal parameters as arithmetic mean and SD.
    varlog = math.log1p((1.2/4.)**2)
    service = [None, streams[1].lognormal(math.log(4.)-varlog/2, math.sqrt(varlog), n),
               streams[2].exponential(2., n), streams[3].triangular(1., 2., 4., n),
               6.*streams[4].weibull(1.5, n), streams[5].gamma(3., 8./3, n),
               streams[6].gamma(2., 5., n), streams[7].uniform(2., 5., n)]
    return (arrivals, [a.tolist() if a is not None else None for a in service],
            np.where(streams[8].random(n)<.9,3,6).tolist(), np.where(streams[9].random(n)<.6,4,5).tolist())

def make_inputs(seed, warm, duration, rates, constant=False, tail=0.):
    """Packet inputs for one replication.

    Three independent blocks of random streams are spawned from the seed:
      * warm-up packets (arriving in [0, warm)),
      * measurement-window packets (arriving in [warm, warm+duration)),
      * drain packets (off-peak traffic after the window, so that every window
        packet can be followed until it leaves the network).
    Because the window block has its own streams, window packets get the same
    arrival times (relative to the window start), service times and routes for
    every capacity design (CRN) and for every warm-up length.
    """
    low, high = rates
    blocks = np.random.SeedSequence(seed).spawn(3)
    warm_s, win_s, tail_s = ([np.random.default_rng(s) for s in b.spawn(10)] for b in blocks)
    if constant:
        stages = [(duration, low)]
    else:
        mid = (low + high) / 2
        stages = [(duration*f, rate) for f, rate in zip((.2, .15, .30, .15, .2), (low, mid, high, mid, low))]
    parts = [_segment(warm_s, [(warm, low)] if warm else [], 0.),
             _segment(win_s, stages, float(warm)),
             _segment(tail_s, [(tail, low)] if tail else [], float(warm + duration))]
    arrivals = [x for p in parts for x in p[0]]
    service = [None] + [[x for p in parts for x in p[1][i]] for i in range(1, 8)]
    return Inputs(arrivals, service, [x for p in parts for x in p[2]], [x for p in parts for x in p[3]])

class Station:
    """FIFO station with service, blocked-worker and time-integral accounting."""
    def __init__(self, servers):
        self.servers = servers
        self.queue = deque()
        self.active = self.held = self.count = 0
        self.last = 0.
        self.area = self.queue_area = self.busy_area = self.held_area = 0.
        self.exits = 0
        self.total_time = 0.
        self.entry = {}

    def update(self, t):
        """Integrate the pre-event state up to t, before mutating this station."""
        dt = t - self.last
        self.area += dt*self.count
        self.queue_area += dt*len(self.queue)
        self.busy_area += dt*self.active
        self.held_area += dt*self.held
        self.last = t

    def snapshot(self,t):
        """Read cumulative rewards plus resident count and total age at time t."""
        self.update(t)
        return (self.area,self.queue_area,self.busy_area,self.held_area,
                self.exits,self.total_time,self.count,sum(t-v for v in self.entry.values()))

class Simulation:
    """Event calendar for a single network replication; the exit has no queue."""
    def __init__(self, inputs, servers, k=15):
        self.inputs = inputs
        self.k = k
        self.nodes = [Station(v) for v in servers]
        self.blocked = deque()
        self.attempts = self.blocks = 0
        self.events = []
        self.latencies = []
        self.arrived = self.finished = 0
        self.t = 0.
        self.sink_time = {}       # packet id -> time it reached the sink
        self.peak3 = 0            # highest Node 3 occupancy since the last reset_peak()

    def fill(self, i):
        """Start waiting packets in FIFO order until every free worker is occupied."""
        s = self.nodes[i]
        while s.queue and s.active+s.held < s.servers:
            p = s.queue.popleft()
            s.active += 1
            heapq.heappush(self.events,(self.t+self.inputs.service[i][p],i,p))

    def enter(self,i,p):
        """Admit a packet and retain its arrival timestamp until successful transfer."""
        s = self.nodes[i]
        s.update(self.t)
        s.count += 1
        s.entry[p] = self.t
        s.queue.append(p)
        if i == 3 and s.count > self.peak3:
            self.peak3 = s.count
        self.fill(i)

    def leave(self,i,p):
        """Record a departure after service and any downstream blocking."""
        s = self.nodes[i]
        s.count -= 1
        s.exits += 1
        s.total_time += self.t-s.entry.pop(p)

    def complete(self,i,p):
        """Route a service completion, retaining the upstream worker if Node 3 is full."""
        s = self.nodes[i]
        s.update(self.t)
        s.active -= 1
        dest = (self.inputs.next_inspection[p] if i==2 else
                self.inputs.next_balancer[p] if i==3 else {1:2,4:7,5:7,6:7,7:8}[i])
        if dest==3:
            self.attempts += 1
            if self.nodes[3].count >= self.k:
                s.held += 1
                self.blocks += 1
                self.blocked.append((i,p))
                return
        self.leave(i,p)
        if dest==8:
            self.finished += 1
            self.latencies.append(self.t-self.inputs.arrivals[p])
            self.sink_time[p] = self.t
        else:
            self.enter(dest,p)
        if i==3 and self.blocked:
            origin,waiting = self.blocked.popleft()
            upstream = self.nodes[origin]
            upstream.update(self.t)
            upstream.held -= 1
            self.leave(origin,waiting)
            self.enter(3,waiting)
            self.fill(origin)
        self.fill(i)

    def reset_peak(self):
        """Start a new observation period for the Node 3 peak occupancy."""
        self.peak3 = self.nodes[3].count

    def advance(self,end):
        """Process events strictly before end. Service completions win arrival ties."""
        arrivals = self.inputs.arrivals
        while True:
            arrival = arrivals[self.arrived] if self.arrived<len(arrivals) else math.inf
            finish = self.events[0][0] if self.events else math.inf
            if min(arrival,finish)>=end:
                break
            if finish<=arrival:
                self.t,i,p = heapq.heappop(self.events)
                self.complete(i,p)
            else:
                self.t = arrival
                self.enter(1,self.arrived)
                self.arrived += 1
        self.t = end
        assert self.arrived-self.finished==sum(s.count for s in self.nodes)
        assert self.nodes[3].count<=self.k
        for s in self.nodes:
            assert s.count==len(s.queue)+s.active+s.held==len(s.entry)
            assert 0<=s.active+s.held<=s.servers

    def snapshot(self):
        """Return per-station cumulative rewards at the current observation boundary."""
        return np.array([s.snapshot(self.t) for s in self.nodes[1:]])
