# Operating Systems - CPU Scheduling and Deadlocks

## Processes and threads
A process is a program in execution with its own address space and a Process Control Block (PCB). Threads of a process share memory but have their own stack and registers; switching threads is cheaper than switching processes.

## States
New, Ready, Running, Waiting, Terminated. A context switch saves one process's state and loads another; it is pure overhead.

## Criteria
Turnaround time = completion - arrival. Waiting time = turnaround - burst. Response time = first run - arrival.

## Algorithms
FCFS: simple, non-preemptive, suffers the convoy effect. SJF: minimum average waiting time but needs burst times and can starve long jobs; its preemptive form is SRTF. Priority: can starve low-priority jobs, fixed by aging. Round Robin: fixed time quantum; too large behaves like FCFS, too small causes many context switches. Multilevel feedback queue: processes move between queues based on behaviour.

## Worked example
P1, P2, P3 arrive at 0 with bursts 24, 3, 3 ms. FCFS waiting times 0, 24, 27 (average 17 ms). SJF order P2, P3, P1 gives 0, 3, 6 (average 3 ms).

## Deadlocks
Four Coffman conditions: mutual exclusion, hold and wait, no preemption, circular wait. Handle by prevention, avoidance (Banker's algorithm), detection and recovery, or ignoring it (ostrich algorithm).
