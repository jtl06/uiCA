# Changes in this fork

Base: [andreas-abel/uiCA](https://github.com/andreas-abel/uiCA) `master` at `6ebeeab` (2024-01-14, "Fixes k0 register dependencies #23").
Commit hashes refer to [jtl06/uiCA](https://github.com/jtl06/uiCA); each commit message has the details and measurements.

## 1. Fixes that also apply to the original uiCA (upstream candidates)

These change or fix behavior of the stock Intel models, or of uiCA in general, and are independent of the new models.

| Fix | Commit | Effect |
|---|---|---|
| **Division/square root with a memory operand.** uops.info gives only `min_cycles_*` latencies for instructions with value-dependent latency; `convertXML.py` ignored them, so the memory latency defaulted to 1 and `computeUopProperties` gave the register input that latency too (e.g. `divpd xmm5, [rax]` predicted at 4 cycles/iteration instead of 13). | `aa9f2c7` | 14 instruction forms on SKL, 52 on ICL/RKL. Random loops with div/sqrt on Ice Lake-SP (stock ICL): mean error 7.0% → 3.3%. |
| **Iform names of newer uops.info data.** Newer `instructions.xml` files use iform names of newer XED versions; 113 differ from those of the bundled XED (e.g. `ANDN_GPR64q_GPR64q_GPR64q` vs. `ANDN_VGPR64q_VGPR64q_VGPR64q`, `MOVZX_GPR64_MEMw` vs. `MOVZX_GPRv_MEMw`). All BMI1/BMI2/TBM instructions and `movzx`/`movsx r32/r64, m16` got no data on any microarchitecture. `genIformMap.py` generates `xedIformMap.py`, which `convertXML.py` uses. | `9a2007c` | These instructions get data again; the tables change only by the renames. |
| **Nondeterministic results.** `Scheduler.processPendingUops` iterated over a `set` of uops, whose order depends on memory addresses (and so on `PYTHONHASHSEED` and allocation history); the order in which dependent uops became ready could differ between runs of the same input. Now iterates in program order. | `9b69d9d` | Same output for every run. Observed only with the ZEN3 model (13 of 329 test files, port-usage columns; throughput changed for 5 of about 4900 measured loops, accuracy unchanged); the stock Intel models gave identical output on the same files, but the code is shared. |
| **`getRegSize`**: `['AX', 'BX', 'CX', 'DX', 'SP', 'BP' 'SI', 'DI']` was missing a comma, so `BP` and `SI` were reported as 64-bit registers. | `a100889` | No output changed on the test files. |
| **`-TPonly`** was declared with `nargs='?', const='graph.html'` (copied from `-graph`), so in `uiCA.py -TPonly file.o` the file name was taken as its value. Now a flag. | `ddc22da` | — |
| **Install prerequisites.** Building the XED module needs the Python headers and setuptools (not bundled with Python ≥ 3.12); the README did not list them, and `setup.sh` failed in the middle of the build. README updated; `setup.sh` checks first and prints the package names. | `b765ee2` | — |
| **Speed.** The cyclic garbage collector is paused during a simulation; `__slots__` for the uop and instruction-instance classes; per-instruction precomputation of rename keys and uop grouping; memoized helpers. `runSimulation` also starts from a fresh state (random seed, uop counter), so library use gives the same results as the CLI. | `49c6b2a` | Same output. CLI, 1000 instructions: 386 → 291 ms; 3000: 1265 → 866 ms; small blocks: 102 → 91 ms (mostly Python startup). Many simulations in one process: 1.6× faster. |
| **Generalized port parameters.** The simulator's hard-coded Intel port numbers (load, store-address, store-data, micro-fusion and divider ports, load latency) are `MicroArchConfig` parameters, with the previous values as defaults. | `c0e0acd` | Refactor; output unchanged. Needed for non-Intel models. |
| **Crash: load uop without an address.** Some instructions without a memory input operand have a load port in their port data (PCMPESTRI/VPCMPESTRM with register operands on SNB/IVB, OUT, INS); `Renamer.cycle` failed with `AttributeError: 'NoneType' object has no attribute 'get'`. Such a load uop now reads no store and gets no fast pointer chasing. | `ebc6e47` | These inputs get a result; other output unchanged. |
| **Crash: DSB-to-MITE switch.** The front end checked whether the next instruction is in the DSB only when the DSB delivered the last uop of an instruction, so it stayed on the DSB after a microcoded instruction, an instruction without uops or a macro-fused pair whose successor is not in the DSB; it then delivered the next round's block too early and failed with `IndexError: deque index out of range` in `DSB.cycle`. The check now uses the last DSB entry read in the cycle and skips a fused branch. | `19ba4f3`, `e9b7a70` | These inputs get a result; other output unchanged. |
| **Crash: paired stores without a displacement.** `dispatchUops` computed `None - None` for two stores without a displacement (e.g. two `push qword ptr [rax]`) at the heads of the port-4 and port-9 queues (ICL, TGL, RKL). A missing displacement is now 0. | `1a3e7bf` | These inputs get a result; other output unchanged. |
| **`InputError`.** With `-minIterations` < 1 the simulation could stop before the first iteration was complete, and the throughput computation failed with `IndexError`. `runSimulation` now raises `InputError` (a new exception class for inputs that cannot be analyzed) with a message that says why. | `8360f1b` | — |

Cleanup: `86de104` removes unused helpers from `x64_lib.py` (`regTo32/16/8`, `regToSize`, `getRegForMemPrefix`, `getSizeOfMemPrefix`, `getMemAddr`, `Low8Regs`, `STATUSFLAGS*`).

## 2. New experimental models

Not included in `-arch all`; selected with `-arch ZEN3`, `-arch ADL-P`, `-arch ICX`, `-arch ADL-E`. Validated with `perf` on a Ryzen 7 7735U (Zen 3+), Core i7-12650H (P-cores and E-cores) and Xeon 6314U (Ice Lake-SP).

**AMD Zen 3** (`ZEN3`): `c0e0acd` back end (uops synthesized from operands, uops.info FP data and a port table following LLVM's `X86ScheduleZnver3.td`; least-loaded port assignment; dispatch width in macro-ops), `172e729` gaps found by checking every instruction, `8aa1dec` memory renaming, `b039cbd` same-register moves, `895e5a8` two stores per cycle only to the same cache line, `8119314` no renaming for load-op instructions, narrow-store penalty, `4a1aef9` op-cache delivery, `fb049dc` immediate/displacement fields per op-cache entry, `4e17992` store-forwarding delays, `eb53410` vector stores, GPR↔vector move latency, `9a2007c` decode with XED chip `ALL` (the bundled XED's AMD chips lack BMI1); round 18: op-cache entries are filled across 64-byte lines, one line is addressed per cycle, and an issue group has at most two lines and two branches.

**Alder Lake P-cores** (`ADL-P`): `81fee10` model, `86ce3ad` loop stream detector and loop-branch port, `8aa1dec` memory renaming, `b039cbd` zero-extending moves, `62cb662` renaming of loads into GPRs, `0c59225` cache-line limit for loads, LSD unrolling, `4e17992` store-forwarding delays, `26b48f6` measured throughput as a limit for microcoded instructions, `ea69a4a` write-back conflicts on port 1 (round 15); round 17: `b92b243` POPCNT, LZCNT and TZCNT do not read their destination (also `ADL-E`), `41ccf96` AES bypass delay, `c61a1bf` delay after fast FP adds, `ad4bf2b` shifts of renamer-computed values, `7336e67` unlaminated uops, `42cb679` budget of 256-bit operations and memory accesses (replaced in round 18), `d16ac81` second loop branch per cycle, `98aff42` store pairs, `a8fa5b5` uop-cache capacity and 32-byte decoder path; round 18: `activityWindow`, the power limiter of the core, replaces the two fitted budgets `vecMemBudget` and `vecStoreBudget`.

**Ice Lake server** (`ICX`): `34769e5` model, `34c9bdd` store-forwarding delay, read-modify-write, `26b48f6` measured throughput for microcoded instructions, `c421e94` three scheduler queues, `6f4722f` AES and SHA1RNDS4 bypass delays, `aced137` uop cache per set (round 14); round 18: `activityUnits` and `accessWeights`, the limiter of the core (the rule of `ADL-P` with a window of 128 cycles), replace the two fitted accounts `fmaUnitBudget` and `accessBudget`.

**Alder Lake E-cores** (`ADL-E`, Gracemont; round 15): `27366e1` back end from throughput probes, `6de47d2` vector queue, scheduler, register file, ymm FP split and domain crossing delays, `80cf4ea` FP logic ops without the domain delay and GPR-vector crossing latencies, `9f26f27` flags renamed as one unit and vector zero idioms without a port, `66e9311` round forms read their destination and FMA / non-FMA results conflict on ports A and B, `084ced3` permute and scalar-move dependencies, scalar moves in the integer domain, three write-back classes.

**All three** (`a5ef6c2`): memory-renaming width rules, wider-load forwarding failure, value numbering through memory, shift-by-CL flags.

New `MicroArchConfig` parameters (defaults keep the stock models unchanged): `isAMD`, `experimental`, `portNames`, `portAssignment`, `loadPorts`, `storeAddrPorts`, `storeDataPorts`, `fusiblePorts`, `dividerPort`, `loadLatency`, `takenBranchPort`, `loadLineSlots`, `memoryRenaming`, `memRenamingWidths`, `memRenamingFoldedCheck`, `memRenamingSimpleAddress`, `loadValueNumbering`, `storeForwardDelay`, `simpleRMWForwardDelay`, `sameRegMoveEliminated`, `renameImmediateFolding`, `opCacheEntryOps`, `opCacheEntryFields`, `dataFrom`; round 18: `opCacheLinesAhead`, `linesPerGroup`.

Fork-only fixes: `917878c` crash (KeyError) with `renameImmediateFolding` and move elimination; `4351920` crash (TypeError) while
writing the `-json` output for an instruction with a fractional throughput limit (the `executed` event goes to the cycle in which it
lies).

The crash fixes were found with the fixtures and the fuzzer of [wuica](https://github.com/jtl06/wuica) (a port of this fork); its
`docs/DEVIATIONS.md` lists every difference from upstream that changes a result or an error. With these fixes, every fixture case
that did not fail before is byte-identical.

### Accuracy (share of loops predicted within 10% of measured; data not used for tuning)

| | Random loops (holdout3) | Real code (BHive blocks, held half) | Reference |
|---|---|---|---|
| ZEN3 | 80.8% | 87.4% | llvm-mca znver3: 54.0% / 70.8% |
| ADL-P | 87.6% | 90.3% | stock uiCA RKL: 44.4% / 69.0% |
| ICX | 83.4% | 88.6% | stock uiCA ICL: 79.2% / 84.6% |

L1-resident data only; no cache misses or branch mispredictions.

### Round 11: ZEN3 against real hot loops (`improve-r11`)

Development data: the development split of a benchmark of real hot loops (961 loops from 112 libraries measured in
situ on the Ryzen 7 7735U; the held-out split was not used). Mechanisms come from AMD's Software Optimization Guide
for family 19h (SOG) and from microbenchmarks that isolate them; the development split is a check, not a fitting
target. Every new behavior is a `MicroArchConfig` parameter whose default keeps the previous behavior: with the
defaults, the fixture export of all other configurations is byte-identical to `improve-r10`'s.

| Step (ZEN3) | Commit | Source | Dev ≤10 % (per library) | per loop | MAPE |
|---|---|---|---:|---:|---:|
| round 10 | `7301b04` | | 58.5 % | 55.3 % | 12.3 % |
| vector register file: 144 in flight, reusable 10 cycles after retirement | `c382a3a` | window probes | 68.6 % | 66.3 % | 10.0 % |
| store forwarding at an offset, into vector registers (+2/+3), failures 19 cycles apart | `9d5b07e` | 27 forwarding probes, failed-forwarding probes | 69.5 % | 67.1 % | 9.7 % |
| branches on ALU0 and the branch unit; fused register-writing pairs on ALU0 | `18affdd` | SOG 2.10.2, loop benchmarks r9b/r9c | | | |
| branch fusion of memory forms | `b08fbe8` | SOG 2.8.5, retired macro-ops | 70.9 % | 68.4 % | 8.8 % |
| MUL/MULX throughput, VCVTSD2SS/SS2SD merge latency, lane-crossing latencies | `b723d05`, `3929854`, `6c0f612` | single-instruction loops | 70.9 % | 68.8 % | 8.7 % |

Guards, within 10 % (round 10 -> round 11): dev13 84.3 -> 84.8, dev11 83.0 -> 83.9, holdout5 83.5 -> 83.9, bhive1
(dev half) 89.0 -> 89.5, bhive3 88.9 -> 89.2; the accuracy table of wuica's gate: holdout7 84.6 -> 85.5, holdout8
85.7 -> 86.3, bhive5 87.7 -> 88.3, bhive6 88.8 -> 89.1, dogfood loops 57.1 -> 81.0.

Too-fast error by hardware stall class (the diagnosis's dispatch-stall counters; share of round 10's too-fast mass):
FP register file 26.9 -> 6.1 %, store-reload interlocks 35.1 -> 19.9 %, execution-bound 20.5 -> 18.1 %, integer
scheduler 13.3 -> 13.9 %. The too-slow mass falls from 2.97 to 1.70 (per-library weights).

New generic parameters (all off by default): `vecRegFileSize`, `gprRegFileSize`, `vecRegFreeDelay`,
`gprRegFreeDelay`, `storeForwardOverlap`, `vectorStoreForwardDelay`, `storeForwardFailInterval`, `branchPorts`,
`fusedALUBranchPorts`, `amdBranchFusionRules`. The table corrections are entries of `INSTR_CORRECTIONS` in
`convertXML.py`.

Tried and not kept: the integer register file at the SOG's size (192 - 38 = 154; dev -0.3, holdout7 -0.4; the probe
onset is gradual, not a step); zeroing idioms without an execution port (SOG 2.9.2, measured 0.18-0.22 cycles each;
dev -0.9, some loops became twice as slow, a side effect not understood). Not changed: the macro-op count of `mul
m64` / `mulx r64, r64, m64` (measured 3, model 2; 3 would make them microcoded under the op-cache rule).

**ICX in round 11** (1,029 development loops measured on the Xeon Gold 6314U; values from probes on that machine):

| Step (ICX) | Commit | Source | Dev ≤10 % (per library) | per loop | MAPE |
|---|---|---|---:|---:|---:|
| round 10 | | | 65.2 % | 64.0 % | 10.3 % |
| vector register file 176, free delay 10 (alone) | `1a89172` | window probes (onset 160 fillers; documented 224 registers is an upper bound) | 71.6 % | 70.7 % | 8.9 % |
| store forwarding: overlap, ymm +1, failures 18 apart (alone) | `79ab878` | forwarding probes | 65.2 % | 63.9 % | 10.2 % |
| moves in the 4th rename slot execute (alone) | `863df35` | 26 + 25 move-elimination probes | 69.1 % | 68.3 % | 9.7 % |
| loops delivered one 64-byte line per cycle (alone) | `ba35f27` | offset probes, front-end probes | 67.0 % | 65.9 % | 9.7 % |
| all four | | | 76.9 % | 76.4 % | 7.6 % |
| + tables (SHA, blends, zmm loads/stores, merge latencies, double sqrt, zmm on p0/p5, VEX ones idiom) | `75a83b1`..`80b4254` | single-form loops, probes | 77.1 % | 76.8 % | 7.5 % |

Guards (ICX, round 10 -> round 11): dev13 86.9 -> 86.8, dev11 87.5 -> 87.8, holdout5 86.6 -> 87.3, bhive1 89.0 -> 89.1, bhive3 88.4 -> 88.1;
gate holdout7 85.8 -> 85.9, holdout8 85.6 -> 86.0, bhive5 89.7 -> 89.8, bhive6 88.2 -> 88.6.

**ADL-P in round 11** (874 development loops measured on the Core i7-12650H P-core):

| Step (ADL-P) | Commit | Source | Dev ≤10 % (per library) | per loop | MAPE |
|---|---|---|---:|---:|---:|
| round 10 | | | 78.7 % | 79.3 % | 7.0 % |
| scheduler queues math 110 / loads 70 / stores 50 (alone) | `17a4590` | window probes (onsets 88-96 / 72 / 64) | 86.1 % | 86.6 % | 5.7 % |
| fast add/sub +1 to other consumers (alone) | `91da3b6` | 14 probe pairs | 79.9 % | 80.5 % | 6.8 % |
| store forwarding: overlap, failures 17 apart (alone) | `c56ee25` | forwarding probes | 78.7 % | 79.3 % | 6.9 % |
| vector register file 264, free delay 10 (alone) | `bba7b99` | window probe | 80.2 % | 80.7 % | 6.6 % |
| integer register file 232 (alone) | `e229a68` | window probe | 78.7 % | 79.3 % | 6.9 % |
| VEX ones idiom; GPR -> vector moves 1 cycle (alone) | `b077dd3`, `c3bb556` | probes, round trips | 78.7 / 79.0 % | 79.3 / 79.6 % | 6.6 / 6.9 % |
| all | | | 86.9 % | 87.4 % | 5.0 % |

Guards (ADL-P, round 10 -> round 11): dev13 90.8 -> 90.9, dev11 90.4 -> 90.5, holdout5 91.8 (=), bhive1 91.8 (=), bhive3 91.9 -> 92.0;
gate holdout7 90.9 (=), holdout8 90.7 -> 90.8, bhive5 92.6 -> 93.4 (MAPE 3.18 -> 3.90), bhive6 91.5 -> 92.1.

All other configurations (the 12 Intel models and their variants) are byte-identical to round 10 in the fixture export; each CPU's
round-11 changes leave the other two CPUs' frozen predictions identical. The VEX compare-equal ones idiom is dependency-breaking on all
three machines (probes: ZEN3 2.45, ICX 3.2, ADL-P 3.0 cycles against 9.0 dependent); it is corrected for ICX and ADL-P, not for the frozen
ZEN3.

New generic parameters added after the ZEN3 part (off by default): `moveElimBlockedSlots`, `lsdLineDelivery`, `schedulerQueues`,
`fastAddBypassDelay`; `INSTR_CORRECTIONS` also accepts `lat_SR` and `divC`.

### Round 12: ZEN3, three mechanisms measured with probes (`improve-r12`)

Development data as in round 11 (961 development loops of the real-loop benchmark, measured on the Ryzen 7 7735U). A diagnosis of the
round-11 misses grouped them by suspected mechanism; each mechanism was then measured with hand-written probes
(`microbench/pb`: `pbgen.py`, `pbgen2.py` write the loops, `pb.py` builds and measures them, `pp.py` predicts them; 393 + 42 loops,
measurements with the per-queue dispatch-stall counters in `microbench/measurements/pb/`), and kept only if it reproduced its probes,
was a net gain on the development loops and left the guard sets where they were. Every new behavior is a parameter whose default
keeps the previous behavior; with the three parameters off, the tree gives round 11's result on all 17,569 development, guard and gate
loops.

| Step (ZEN3) | Commit | Source | Dev ≤10 % (per library) | per loop | MAPE |
|---|---|---|---:|---:|---:|
| round 11 | `5429430` | | 70.9 % | 68.8 % | 8.6 % |
| loads with a scaled index, or with base, index and displacement: one cycle more (alone) | `f900acd` | 76 address-chain probes | 73.7 % | 72.5 % | 8.2 % |
| four integer scheduler queues of 26 (alone) | `34f5a2c` | 69 window probes; SOG 2.10.1 | 73.3 % | 70.7 % | 8.2 % |
| lane-crossing and ymm-widening instructions share one throughput limit (alone) | `377cf6a` | 58 probes of pairs and mixes | 71.4 % | 69.4 % | 8.4 % |
| all three | | | 76.1 % | 74.6 % | 7.6 % |

Guards, within 10 % (round 11 -> round 12): dev13 84.8 -> 85.0, dev11 83.9 -> 83.8, holdout5 83.9 (=), bhive1 (dev half) 89.5 (=),
bhive3 89.2 (=); the accuracy table of wuica's gate: holdout7 85.5 -> 85.6, holdout8 86.3 -> 86.4, bhive5 88.3 -> 88.5, bhive6
89.1 -> 89.4, dogfood loops 81.0 (=). Probes within 5 %: address chains 14 -> 34 of 34 (first batch) and 17 -> 31 of 42 (second batch; most of the rest are round trips through a vector register: 9 cycles measured, 11 predicted before and after), windows 40 -> 57 of 69,
lane-crossing 30 -> 42 of 58. Too-fast error by hardware stall class (share of round 11's too-fast mass): integer scheduler
20.8 -> 12.6 %, execution-bound 27.2 -> 21.7 %, store-reload interlocks 29.9 -> 26.6 %, FP register file 9.4 -> 7.2 %.

New generic parameters (off by default): `complexAddressLoadDelay`, `sharedThroughputKeys`. ZEN3 also gets `schedulerQueues` (a
parameter of round 11).

Measured and not kept:
- **Fusion by operand form.** Retired macro-ops of the probes (`e_*`) and of the real loops agree: `cmp m, imm`, `test m, imm` and
  `cmp m, r` are not fused with a following Jcc (`cmp r, m`, `test m, r`, the register forms and `add r, m` are), and a Jcc that starts
  a 64-byte line is fused like any other. As a rule it costs 0.9 points on the development loops (1 in, 10 out): nine one-cycle loops of
  the strlen / memchr / memcmp shape become 1.3 to 1.5 cycles in the model, while the hardware keeps them at 1.00 with the extra
  macro-op. The rule is right; it exposes the model's known error on small loops (below).
- **Fused register-writing pairs on two units.** Five `inc` + `jz` pairs per iteration take 2.50 cycles, four `add` + `jnz` 4.00 (the
  chain): two per cycle, on scheduler 0 (ALU0) or scheduler 3 (ALU3 with the branch unit), not ALU0 only. As a port set (ALU0 or ALU3)
  the model then runs five branches in two cycles (measured 2.50); development -0.1. It needs a uop that occupies two units.
- **How an operation gets its scheduler.** SOG 2.10.1: the schedulers receive up to six macro-ops per cycle, at most two per scheduler,
  and each scheduler serves one ALU and one AGU or the branch unit. The model assigns each uop to the least-loaded port. Probes that
  this does not reproduce: ALU mixes with a restricted instruction (1 `imul` + 4 `add`: 1.75, model 1.25; 4 `imul` + 4 `rorx` + 4
  `add`: 6.50, model 4.00, though 4 + 4 without the adds is 4.00); 12 `imul` fillers before or after 48 `lea` fill the queue of ALU1
  (a run of any-ALU operations is split evenly, also into a full queue), but spread among 72 `lea` they do not; memory operations run
  at 2.4 per cycle where the model has 3 when four loads come before two stores (2.50 against 2.00; load-load-store order reaches 3.0;
  the real loops `defilter_up` and `xorbuf2` / `xorbuf3` are reproduced by the probes); a second never-taken fused branch beside five
  adds costs a full cycle. No rule was found in this round; the probe sets `a_*`, `m_*` and `w_*` are the data for one.
- Not followed up: `vpermd` beside other lane-crossing instructions (1.34 each; no throughput limit in the data); `vpmovzx*` and `vpermq`
  ymm take 1.0 cycle each, not 1.27, when other vector work lies between them; fillers that are loads slow the window from 48 (load-queue
  stalls); the front-end probes (`f_*`) used a NOP with a displacement, which the op-cache field rule counts, and say nothing.

### Round 13: ZEN3, three corrections measured with probes (`improve-r13`)

Development data as in rounds 11 and 12 (961 development loops of the real-loop benchmark, Ryzen 7 7735U). Each correction was measured
with hand-written probe loops (a carried chain of the instruction and one other, `dec`/`jnz`) and kept because it reproduces its probes;
the commit messages have the measurements. None adds a parameter. No configuration other than ZEN3 changes: `vectorDomain` is read only
where `domainBypassDelay` is not 0, which is ZEN3 alone, and the generated instruction data of the other CPUs are byte-identical.

| Step (ZEN3) | Commit | Source | Dev ≤10 % (per library) | loops ≤10 % | loops ≤5 % | MAPE |
|---|---|---|---:|---:|---:|---:|
| round 12 | `aee92a7` | | 76.09 % | 717 | 538 | 7.55 % |
| a prefetch is a load without an ALU uop (alone) | `d30a604` | 25 probes | 76.09 % | 719 | 542 | 7.48 % |
| `movq xmm, xmm` is an integer-domain operation (alone) | `9ce2ba9` | 16 probes, all four encodings | 76.24 % | 719 | 544 | 7.48 % |
| shuffles of floating-point vectors are integer-domain operations, scalar moves between vector registers floating-point ones (with the `movq` line) | `a28292c` | 233 probes | 76.05 % | 717 | 548 | 7.46 % |
| all three | | | 76.05 % | 719 | 552 | 7.38 % |

The share within 10 % does not move (89 predictions change, 10 loops in, 8 out; 51 of the 89 move toward the measurement and their mean
error falls from 7.6 to 5.7 %): the corrections remove one-cycle delays that the hardware does not have from integer code that shuffles
with `shufps` (random123 philox, blake3 sse2) and an ALU uop from loops with a prefetch (abseil lowlevelhash), and these loops were
predicted too fast already. They are kept because the probes say the model was wrong, not for the development score. Probes within 5 %:
prefetch 10 -> 25 of 25, `movq` 8 -> 16 of 16, shuffles and scalar moves 122 -> 223 of 233.

Guards, within 10 % (round 12 -> round 13; 19 of 16,608 predictions change): dev13 85.0 (=), dev11 83.8 (=), holdout5 83.9 (=), bhive1
(dev half) 89.5 (=), bhive3 89.2 (=); the accuracy table of wuica's gate: holdout7 85.6 (=), holdout8 86.4 (=), bhive5 88.5 -> 88.6,
bhive6 89.4 -> 89.6, dogfood loops 81.0 (=). The held-out part of the real-loop benchmark was not scored again.

The shuffles are listed by mnemonic in `INT_DOMAIN_FP_SHUFFLES` (`uiCA.py`): `shufps`, `shufpd`, `unpcklps`, `unpckhps`, `unpcklpd`,
`unpckhpd`, `blendps`, `movlhps`, `movhlps`, `movshdup`, `movsldup`, `movddup`, `insertps`, in their xmm, ymm and memory-source forms,
legacy and VEX. `blendpd` and the variable blends measure as floating-point operations and stay so.

Measured and not changed:
- Legacy `movss xmm, xmm` and `movsd xmm, xmm` have no dependency on the destination register in the data (two in a row: 2.00 cycles
  measured, 1.00 predicted). The entry is the same in every configuration and in upstream uiCA.
- `vmovss xmm, xmm, xmm` has latency 0 from its first source in the data (measured 1).
- `mul` and `mulx` with an indexed memory operand have a third macro-op (two per iteration: 4.00 cycles against 2.00); 5 development
  loops, all predicted too fast.
- One multiply beside other ALU work costs more than the least-loaded port choice gives (one `mul` beside `cmov` or `imul`: +1.00 cycle);
  no rule reproduced the probes and the real loops together. As in round 12, how an operation gets its scheduler is the open question.

### Round 14: ICX, three mechanisms measured with probes (`improve-r14`)

Development data as in round 11 (1,029 development loops of the real-loop benchmark, measured on the Xeon Gold 6314U). Round 11 left
239 of them outside 10 %, 207 predicted too fast. Each mechanism below was measured with probe loops on that machine and kept because it
reproduces them; the commit messages have the measurements. Every new parameter is off by default, and no configuration other than ICX
changes: the predictions of ZEN3 (17,569) and ADL-P (17,091) on their development, guard and gate loops are those of round 13.

| Step (ICX, cumulative) | Commit | Source | Dev ≤10 % (per library) | loops ≤10 % | loops ≤5 % | MAPE |
|---|---|---|---:|---:|---:|---:|
| round 13 (= round 11 for ICX) | `ba47b19` | | 77.10 % | 790 | 579 | 7.54 % |
| three scheduler queues: ALU and vector uops 84, loads and store-address uops 46, store-data uops 38 (`schedulerQueues`) | `c421e94` | 717 window probes | 80.95 % | 837 | 633 | 6.59 % |
| an AES round next to another vector operation takes one cycle more in each direction (`aesBypassDelay` 1); `sha1rnds4` has latency 6 from both register inputs (`regLatencyOverrides`) and 2 cycles more on its second source (`shaSrcBypassDelay` 2) | `6f4722f` | 82 chain probes | 82.76 % | 850 | 641 | 6.42 % |
| the uop cache holds a loop body per set: 64 sets of 6 entries, an overfilled set keeps 4 (`DSBSets`, `DSBSetWays`, `DSBSetRetain`) | `aced137` | 123 + 26 + 60 bodies | 84.29 % | 859 | 652 | 6.25 % |

Against round 13: +7.19 points per library (95 % interval of the difference +3.8 to +11.2; 34 libraries better, 10 worse), 91 loops
in, 22 out. Probes within 5 %: waiting uops in the window 184 -> 446 of 507; AES and SHA chains 23 -> 52 of 56; bodies larger than the
uop cache, a batch predicted before it was measured, 11 -> 52 of 54.

- **Scheduler queues.** Two independent multiply chains separated by N uops that wait for the first: the slowdown starts at 64 waiting
  ALU or vector uops, 48 loads, 48 store-address uops and 36 store-data uops, and the kinds do not share one pool (the model had one of
  160). The sizes are those of a sweep of the model against the probes. Side effect: 191 development predictions get faster (the model
  picks other ports at issue when issue stops earlier), 136 of them away from the measurement.
- **AES and SHA chains.** Transplanting the carried chains of the missed core-bound loops into probes puts the error of 14 loops in the
  chain, all with AES rounds or `sha1rnds4`. The AES forms' own latencies are right; the error is a pair effect with any other vector
  operation.
- **Uop cache.** Straight-line bodies with the uop-cache and legacy-decoder uop counters. Blocks of 3 entries placed 4 KiB apart: two run
  from the uop cache, three and more do not, the same blocks 4,160 bytes apart do. The model had no limit and was 8 to 48 % too fast on
  larger bodies (SHA-256, Keccak, chacha20 in the development loops). The rule missed the line written in advance for one group of the
  final batch by one loop (bodies of 360 to 439 entries: 9 of 11 within 5 %, two at -5.2 and -5.5 %; 440 entries and more: 35 of 35).

Guards, within 10 % (round 13 -> round 14; 2,182 of 16,069 predictions change): dev13 86.8 -> 87.0, dev11 87.8 -> 88.0, holdout5 87.3 ->
86.7, bhive1 (dev half) 89.1 -> 89.4, bhive3 88.1 -> 88.4; the accuracy table of wuica's gate: holdout7 85.9 -> 85.8, holdout8 86.0 (=),
bhive5 89.8 -> 89.5, bhive6 88.6 -> 88.3. The held-out part of the real-loop benchmark was not scored again (ICX: once, after round 11).

Measured and not changed:
- Stores: data-waiting and address-waiting stores that alternate slow each other at 24 + 24. A limit per store port reproduces the
  store-address side (onset 48 measured, 52 modeled) and not the store-data side (onset 56 to 60 measured; 52 with a limit of 30, 68
  without).
- An integer vector operation that reads a register last written by a zero idiom (`pxor x, x`) takes about 4 cycles on its other
  input, however long ago the idiom ran (shuffles 2.5 on average). A rule reproduces 103 of 115 such probes; its three gained
  development loops are on paths the probes do not cover, so it is not in.
- A block with more than 18 uops in a 32-byte half is not in the uop cache; bodies of 7-byte NOPs run 9 % slower from the uop cache
  than predicted (7-byte `mov` bodies do not).
- Microcoded SHA instructions (`sha256msg1`, `sha256msg2`, `sha1msg2`) are 5 to 33 % too fast in the model; one isolated costs a cycle
  more. `DSB_MS_Stall` 3 or 4 reproduces 15 or 9 of 33 probes (today 7).
- Taken branches alternating between ports 6 and 0 fail the guard sets; 4K aliasing explains none of the 27 loops the diagnosis put in
  that class, and it is not predictable from the code.
- ADL-P: the hardware runs two taken loop branches per cycle when no chain holds the loop (a 3-uop loop 0.56 cycles, model 1.00). A
  candidate with the branch on the less-used of ports 0 and 6 gives +0.28 points on ADL-P's development loops (interval -0.8 to +1.3);
  not in.

### Round 15: ADL-E, a new model; ADL-P write-back conflicts (`improve-r15`)

Development data: the development split of the real-loop benchmark measured on the Core i7-12650H, on an E-core (the 829
development loops whose two passes agree within 3 %, 111 libraries; 137 of them, 45 libraries, are at most 32 bytes) and on a
P-core (874 loops). The held-out split was not scored. Each mechanism was measured with probe loops on that machine and checked on
a batch of random loops generated after the candidate was frozen; the commit messages have the measurements. From `084ced3` on,
every candidate and baseline is scored with `-minCycles 3000`: with write-back conflicts the default window of 500 cycles can end
inside a transient. **The default of `-minCycles` stays 500.** No configuration other than ADL-E and ADL-P changes: every other
instruction table is byte-identical to round 14's, and the ZEN3 (961) and ICX (1,029) development predictions are round 14's.

**ADL-E** is a new configuration (`-arch ADL-E`): a deep copy of ADL-P with Gracemont's back end. uops.info's ADL-E data has
uop counts, throughputs and latencies but no ports; `convertXML.py` (`getGMPerfData`, only for configurations that set
`gmPortTable`) synthesizes them from the operands and the rules of `gm_ports.json`, read from throughput probes. 15 ports
(`0`-`9`, `A`-`E`): ALU `0 1 5 6`, loads `2 3`, vector `A B C`, taken branches `D`. Issue width 5, ROB 256, scheduler queues of 44
(ALU), 44 (loads) and 91 (vector), vector register file 189, least-loaded port assignment.

| Step (ADL-E, cumulative) | Commit | Dev ≤10 % (per library) | per loop | MAPE | loops ≤32 bytes, per library |
|---|---|---:|---:|---:|---:|
| the ADL-P configuration as is | | 17.78 % | 15.9 % | 29.7 % | 12.95 % |
| back end from throughput probes (`portAssignment` `'leastLoaded'`) | `27366e1` | 58.74 % | 56.8 % | 12.2 % | 77.33 % |
| vector queue, scheduler, register file, ymm FP split, crossing delays per direction (`domainBypassDelayMap`) | `6de47d2` | 67.55 % | 66.5 % | 8.5 % | 77.33 % |
| FP logic ops without the crossing delay; GPR-vector crossing latencies (`gprVecLatencyOverrides`) | `80cf4ea` | 67.26 % | 67.3 % | 8.2 % | 76.88 % |
| flags renamed as one unit (`gmFlagMerge`); vector zero idioms take no port (`gmZeroIdiomNoPort`) | `9f26f27` | 69.86 % | 69.1 % | 7.9 % | 80.44 % |
| round forms read their destination (`gmDestFalseDep`); FMA and non-FMA results conflict on ports A and B (`wbConflictPorts`, `wbFmaOnly`) | `66e9311` | 70.86 % | 70.3 % | 7.8 % | 80.44 % |
| the same, scored with `-minCycles 3000` | `66e9311` | 71.91 % | 70.9 % | 7.7 % | 84.90 % |
| register-source `vpermq` / `vpermpd` read their destination; legacy `movss` / `movsd` merge (`movssMergeLatency`); scalar moves are integer-domain (`scalarMoveIntDomain`); FMA / multi-cycle / 1-cycle write-back classes (`wbLatClasses`); scored at 3000 | `084ced3` | 75.98 % | 74.9 % | 7.1 % | 86.01 % |

`084ced3` carries two steps whose fresh-batch lines were missed (the `vpermq` / `vpermpd` batch by one probe, the scalar-move
batch by two); the batch for the whole commit met its lines. Its loss check on the step-1 probe sets at 3000 cycles: 5 lost, 27
gained against the tree before the scalar-move step (limit 5).

**ADL-P** (`ea69a4a`): write-back conflicts on port 1 for uops with a general-purpose register result (`wbConflictPorts` `'1'`,
`wbGprOnly`): such a uop is not dispatched on port 1 in a cycle in which its register result would arrive in the same cycle as
that of an earlier uop of the port; the oldest conflict-free ready uop goes instead. The result cycle comes from the register
outputs only (with the flags, 1-cycle `and` / `xor` / `or` claimed false conflicts). On a fresh batch of 240 random GPR loops, of
the 35 readable loops where the two versions differ by 5 % or more the register-only rule is within 5 % on 31 (with the flags: 6).

| ADL-P development, 874 loops, `-minCycles 3000` | Commit | Dev ≤10 % (per library) | loops ≤10 % | loops ≤5 % | MAPE |
|---|---|---:|---:|---:|---:|
| round 14 model | `66e9311` | 86.85 % | 766 | 636 | 4.98 % |
| port-1 write-back conflicts | `ea69a4a` | 88.31 % | 776 | 653 | 4.71 % |

+1.46 points per library (95 % interval +0.00 to +3.41); 59 loops change, 11 in and 1 out (phmap `hash_pair`: three `imul` and
a `mul` keep port 1 at its bound). Existing ADL-P probe sets within 5 % at 3000: 1,904 -> 1,953 of 2,359 (3 lost, 52 gained).
wuica's accuracy gate (random loops, default window of 500 cycles), ADL-P within 10 %: holdout7 90.9 -> 91.1 %, bhive5 93.4 ->
93.5 %, holdout8 90.8 -> 90.9 %, bhive6 92.1 % (unchanged).

New generic parameters (off by default): `domainBypassDelayMap`, `gprVecLatencyOverrides`, `gmFlagMerge`, `gmZeroIdiomNoPort`,
`gmDestFalseDep`, `movssMergeLatency`, `scalarMoveIntDomain`, `wbConflictPorts`, `wbFmaOnly`, `wbLatClasses`, `wbGprOnly`; the
value `'leastLoaded'` of `portAssignment`; for `convertXML.py` only, `gmPortTable` and `gmSplitWideAB`.

Known limits:
- ADL-E: lane-crossing permutes beside flexible fillers run 8-21 % slower on the chip (it binds flexible uops worse than
  least-loaded assignment); xmm FP-headed FMA chains are about 13 % fast; in saturated independent mixes the class rule binds some
  1-cycle uops to A/B (8 `vaddps` + 4 `vpaddd`: 5.07 cycles, chip 4.00); short microcoded forms (`phaddd`, `vblendvps` xmm,
  `vhaddps`) cost 3 cycles each plus 0.5 per iteration on the chip, not modeled; `mulss` / `mulsd` feed integer ops with a delay
  of 2, the map gives 3; too-fast development loops are enriched in byte/word vector-integer code.
- ADL-P: the rule is about 0.3 cycles short with two 3-cycle uops beside a chain, and too slow when 3-cycle uops already saturate
  port 1.

### Loads find their store by address, not by how it is written (`addr-match`)

A load was matched to an earlier store only if base, index, scale and displacement agreed one by one (each register as an abstract value).
`mov rax, [rdi]; add rax, 1; mov [rdi+8], rax; add rdi, 8` therefore had no chain through memory: predicted 1.4 cycles per iteration
on ICX, measured 6.6; with four adds 2.0 against 9.0. `canonicalAddresses` (`119c286`, off by default; `CanonicalAddresses` in `utils.py`)
writes an address as a sum of symbols with coefficients plus an offset, and two operands with the same sum have the same address:

- displacements and constants added to a register are one offset: pointers and indexes that advance, `sub rsp, 32` between store and load,
  push, pop, call and ret; `base + index*1` is symmetric;
- LEA, ADD, SUB, INC, DEC, MOV, zero idioms, 32-bit results, `movsxd`, `cdqe`, `movzx`, `movsx` by exact mnemonic; the same operation on the
  same value gives the same symbol. MOV of an immediate to an 8- or 16-bit register gives a symbol for the value below the write and the
  constant, so `mov cl, 3` leaves the same value in each iteration;
- RIP-relative operands are resolved with the position of the instruction;
- the static dependency graph (`facile.py`) uses the same addresses, except for loads that the simulator renames.

It is on for ICX, ZEN3, ADL-P and ADL-E (`aafa9da`). When a load found this way can be memory-renamed (0 cycles instead of forwarding) comes
from 457 probe loops on the four CPUs (`mayBeMemRenamed`):

| CPU | A load that only the canonical address matches is renamed if | Parameters |
|---|---|---|
| ICX | never (no memory renaming); forwarded | |
| ZEN3 | the store is the latest execution of its instruction and at most 15 stores are in between; **these conditions apply to every load** | `memRenamingLatestStore`, `memRenamingMaxStores` 15, `memRenamingRulesForAll` |
| ADL-P | the store is the latest execution of its instruction, and both addresses are base + displacement (no index, not RIP-relative) | `memRenamingLatestStore`, `memRenamingAddressForms` `'baseDisp'` |
| ADL-E | the store is the latest execution of its instruction; not for a read-modify-write instruction with an index | `memRenamingLatestStore`, `memRenamingAddressForms` `'noIndexedRMW'` |

Scores at `-minCycles 1000` (not comparable with the numbers at 3000 of round 15); the rule was written before any score, two variants were
scored (the conditions on added matches only, or on all loads), and a third pass followed a bug fix (8- and 16-bit immediates):

| | Loops | Dev ≤10 % (per library), before -> after | 95 % interval of the difference | in / out | development predictions changed | guard sets |
|---|---:|---:|---:|---:|---:|---|
| ICX | 1,029 | 84.41 -> 84.48 % | +0.00 to +0.23 | 1 / 0 | 1 | +0.0 to +0.1 |
| ZEN3 | 961 | 77.35 -> 77.35 % | 0 | 0 / 0 | 12 | +0.0 to +0.1 |
| ADL-P | 874 | 88.91 -> 89.00 % | +0.00 to +0.25 | 1 / 0 | 1 | +0.0 to +0.1 |
| ADL-E | 829 | 75.64 -> 75.72 % | +0.00 to +0.25 | 1 / 0 | 1 | no measurements |

Real loops rarely need it: 4 or 5 development loops per CPU have a load with a new match, all through a moving pointer, and one prediction
changes on every CPU (spng `defilter_sub2`, GCC -O2: measured 2.96 / 3.11 / 3.72 / 3.50 on ICX / ZEN3 / ADL-P / ADL-E, before 1.44 / 1.27 /
1.00 / 1.46, now 3.00 / 4.50 / 3.50 / 3.50). The other 11 on ZEN3 come from the limit of 15 stores: 7 move toward the measurement and 4
away (at `-minCycles 10000` 9 and 2). Of the guard loops, 3 (ICX), 5 (ZEN3) and 1 (ADL-P) change, all toward the measurement. Probe loops for
moving pointers, stack frames and widths (148 per CPU) within 10 %: ICX 32 -> 73, ZEN3 57 -> 101, ADL-P 65 -> 106, ADL-E 41 -> 62. The
output of the 12 original Intel configurations is byte-identical on 1,980 loops. The held-out split was not scored.
Cost: 17 to 20 % more simulation time on 100 development loops at 1,000 cycles, 15 to 18 % on five loops at 10,000.
Tests: `microbench/test_addresses.py`.

Not modeled:
- pointers set up outside the loop (`lea rdi, [rsi+8]` before it) or loaded from memory, and strides in a register that is set outside the
  loop: the addresses are treated as different, as before;
- other partial register writes (`mov cl, dl`, `add cl, 1`) give an unknown value;
- ADL-P: a store and a load with the same indexed or RIP-relative operand are still renamed (`mov [rsi+rcx*8], rax` and its reload with four
  adds: measured 9.0, predicted 4.0), ADL-E: indexed read-modify-write (measured 7.0, predicted 1.0 to 2.0). `memRenamingRulesForAll` fixes
  both, but no development loop changes with it, so the rule left it off;
- ICX: short chains through memory take about 1.5 cycles more than forwarding explains (one add: 7.5, predicted 6.0);
- pairing of stores on ports 4 and 9 still compares the operands one by one;
- a matched store never expires, and the tables grow by one entry per executed store, as the old one did.

### Loops that do not fit in the ZEN3 op cache (`zen3-opcache`)

ZEN3 treated every loop as if it fit in the op cache. Rules from about 1,500 generated straight-line bodies of up to 30 KB (perf, Ryzen 7
7735U, op-cache miss event 0x28F umask 4), written down before the first prediction of a real loop (corrected once after it, from probes:
a 64-bit immediate takes one slot, not two; Keccak went from 1378.3 to 1367.0):

- 64 sets of 8 entries; an entry belongs to the set of the 64-byte line of its first byte; least recently used entries are replaced. In long
  straight-line code entries continue across lines. An entry holds at most 8 slots, and each two 32-bit fields beyond 4 cost one slot.
- An iteration runs from the op cache up to the first entry that misses. Everything after it, up to the taken loop branch, is decoded, cached
  or not: one overfull set of 64 is enough. Only the first 127 entries after the miss are written, so the point of the miss moves in a pattern
  of 2 to 10 iterations.
- Decoders: 4 instructions (cmp + jcc: two) and 16 bytes per cycle; an instruction longer than 8 bytes only as the first one of a cycle.
  Switching is free as far as measured: one more switch per iteration (a taken `jmp` in the body) takes 4 to 9 cycles less than the sum of
  the two rates.

`opCacheMissPoints` in `uiCA.py` computes the pattern once per loop (`opCacheSets`, `opCacheWays`, `opCacheFillEntries`); `decodeOpCacheMiss`
delivers what misses (`decodeInstrs`, `decodeBytes`, `decodeLongInstrBytes`). Off for all other CPUs. The simulation runs at least two
patterns, and the throughput is taken over whole patterns.

| Development loop | Lines that miss per iteration, measured / predicted | Cycles, measured | Before | After |
|---|---:|---:|---:|---:|
| xkcp clang -O2 `keccakf1600_absorb168` | 265 / 257 | 1394.8 | 1007.5 (-28 %) | 1367.0 (-2 %) |
| boosthash2 clang -O2 `sha256` | 102 / 102 | 762.3 | 622.5 (-18 %) | 754.0 (-1 %) |

Of the 1,180 development loops these two (of 961 with a ZEN3 measurement) and six without one change; the detailed output of all others is
identical. Four of the six, measured afterwards: pqclean `sha256_blocks` 761 (749.7), bitcoin `sha256` 727 (720.0), xkcp `absorb136` 1356
(1378.3), xkcp -O3 -v3 `absorb168` 1152 (1150.3).

Not modeled: return to the op cache at a taken jump inside the body, the L1 instruction cache, a busy SMT sibling. `shld` with an immediate
takes one slot, not two. A loop that fits still misses each time it is entered by falling through from the code before it: the first
iteration is packed into different entries (probes: about 400 lines per entry of a loop of 176 lines, 2 to 20 if it is entered by a jump).
This is the likely cause of the few misses of hacl `chacha20` (14 lines per iteration at 65 iterations per call) and the SHA-256 loops that
fit (5 lines).

### Round 17: ZEN3, stores, multiplies and table corrections (`r17-zen3`)

Causes found in the misses of two sets of development loops (new: 793 loops of 71 libraries, old: 961 loops of 112 libraries) and measured
with about 7,600 generated loops (perf, Ryzen 7 7735U). Off or absent for all other CPUs: their tables are the same by value, and the output
for 77 loops on 21 configurations is identical.

- `storeCommitRule = (32, 4, 5, 4)`: stores leave the store queue in program order, one run of consecutive stores to an aligned 32-byte block
  per cycle; a run that writes a part of a 4-byte unit written in the cycles before waits (4 cycles). `storeCommitCycles` in `utils.py`
  computes the cycles per iteration once per loop. It replaces `storeLineRestrictedPorts` and `narrowStorePenalty` for ZEN3 and, unlike them,
  does not delay retirement.
- MUL, MULX and one-operand IMUL (32 and 64 bits) take five ALU slots, two of them on ALU0/3; with an indexed memory operand they are
  microcoded (2 cycles). A move from a vector register next to one loses no slots of its own.
- IMUL with two or three operands, CRC32, PDEP and PEXT take a second slot on any ALU, unless ALU1 is the bottleneck.
- MOVSX and MOVSXD from memory, and loads into 8- and 16-bit registers, take an ALU slot.
- TZCNT: both macro-ops on any ALU. POPCNT, LZCNT and TZCNT (32 and 64 bits) do not read their destination. The merged source of
  VCVTSI2SS/SD has a latency of 3.

| Step | Probes within 5 % (IMUL: 10 %) | New, per library | Old, per library |
|---|---|---:|---:|
| before | | 72.9 | 78.3 |
| POPCNT, LZCNT, TZCNT, conversions | 5 of 5 (0) | 73.0 | 78.3 |
| store queue | 341 of 394 (186) | 73.9 | 78.4 |
| widening multiplies | 84 of 120 (34) | 75.5 | 78.4 |
| TZCNT ports | 4 TZCNT + 14 SHLX 7.00 (9.00), measured 7.00 | 75.5 | 78.4 |
| narrow loads | 164 of 240 (104) | 75.6 | 78.7 |
| IMUL, CRC32, PDEP, PEXT | 209 of 220 (153) | 76.0 | 79.4 |

Measured, but not adopted because the development loops do not improve: `xor r, r` without an ALU, ports of the moves between
general-purpose and vector registers, VPERMD on the lane-crossing unit.

### Fewer rules

41 parameters are gone. A parameter was taken out if at least two of these three hold:

1. no document and no probe shows the behavior;
2. it hardly helps: without it alone, the mean error of the real loops and of the BHive blocks (development parts) rises by less than
   0.1 points, and the share within 10 % falls by less than 0.3 points;
3. it is for one CPU, or for one kind of code that is rare.

| Part | Parameters |
|---|---|
| not used, or with next to no effect on code | `storeForwardFailInterval`, `storeForwardFailDelay`, `storeLineRestrictedPorts`, `narrowStorePenalty`, `gprRegFileSize`, `gprRegFreeDelay`, `shaSrcBypassDelay`, `rmwForwardDelayOverride`, `rotateCarryRMWForwardDelay`, `loadOpForwardDelay`, `vectorStoreDataPorts` |
| the renamer, memory renaming | `renamerImmediateLimit`, `foldedDelayInstrs`, `foldedStoreDataDelay`, `foldedFlagDelay`, `foldedNarrowMoveExecutes`, `idiomWritesFlags`, `memRenamingExcluded`, `memRenamingMaxStores`, `memRenamingRulesForAll`, `memRenamingAddressForms`, `memRenamingNotFromVector`, `memRenamingFoldedOnlyMov`, `canonicalMatchRenamed` |
| stores and loads | `storeForwardEarly`, `storeForwardHiddenStores`, `storeForwardFailLoads`, `firstStoreWrittenAlone`, `wideStoreForwardDelay`, `storeDataFinish` |
| the rest | `aluSlotMicrocodeCovers`, `microcodeAfterOddCycles`, `gprToVecOnePerCycle`, `branchesPerGroup`, `divCarriedRemainder`, `intDividerPortCycles`, `intDividerPortCyclesBySize`, `zmmPortsKeepOrder`, `zeroLiveInOperands`, `lsdStackAndHigh8`, `DSBSetWays` (now 6 everywhere) |

One new parameter keeps what probes show clearly: with `memRenamingSimpleAddress` (ADL-P), a load whose address has an index register
or is relative to RIP is not renamed. It fits the 65 loops that it changes better than the four `memRenaming*` parameters before it
(measured 7.3 cycles, predicted 7; 6 before).

`storeForwardHiddenStores` is gone as a parameter, but not as a behavior: a load finds a store that has its bytes although a younger,
narrower store to the same address hides it. ZEN3 did that without a parameter; now every CPU with `storeForwardFailCommit` does. The
E-core does it, too (8 new probe loops: the younger store changes nothing).

`ADL-E` had the P-core's `storeForwardFailDelay` and `storeForwardFailInterval`, which nobody had checked there. It now has the shared rule
`storeForwardFailCommit` with values from 72 probe loops on the E-core: 11 cycles from the store, and loads that fail to forward do not
overlap. The five development loops with such a load were 11 to 38 % off and are now 5 to 9 % off.

Without `memRenamingSimpleAddress`, and with `storeForwardHiddenStores` off, the simplified simulator gives the same prediction as the old one with the removed parameters switched off, for all
of 94,523 blocks on the four CPUs (compared when `wbNoLoopBranch` was out as well; it is back: without it `ucomiss; dec; jnz` is predicted
at 1.67 cycles instead of the measured 1.00). What they were worth, on development data (real loops: share within 10 %, averaged per library; the others: mean error):

| | ZEN3 | ADL-P | ICX | ADL-E |
|---|---:|---:|---:|---:|
| real loops, before | 88.7 % | 96.9 % | 94.1 % | 75.7 % |
| real loops, after | 88.5 % | 96.8 % | 94.1 % | 76.0 % |
| BHive blocks, change of the mean error | +0.04 | +0.01 | 0.00 | |
| random loops | 0.00 | +0.09 | 0.00 | |
| probe loops | +0.57 | +0.21 | -0.25 | 0.00 |

The probe loops lose most because many were written to show one of these rules. The original Intel models are unchanged. Older sections
of this file still name the removed parameters.

## 3. Validation harness (`microbench/`)

- `microbench/fuzz/`: random-loop generator, perf measurement, scoring (`fuzz_report.py`), held-out sets.
- `microbench/real/`: loops from BHive basic blocks (`bhive_gen.py`, `real_measure.py`).
- Microbenchmarks for individual rules (`renaming_test.sh`, `zero_idiom_test.sh`, ...), measurements in `microbench/measurements/`.
- `intel_regression.sh`: checks that the stock Intel models are unchanged.
- `microbench/pb/`: probe loops of round 12 with padding, pre-loop code and extra counters (`pb.py`, `pbgen.py`, `pbgen2.py`, `pp.py`).
- `71b229b` removed three one-off experiment scripts.

## 4. How to check that a change does not alter predictions

The speed changes were checked by comparing the complete detailed output, the JSON output and the HTML trace of the old and new code on 329 files (random loops, BHive blocks, all microbench microbenchmarks) × all 21 configurations, and by checking that results are the same for different `PYTHONHASHSEED` values. `-graph` and `-depGraph` were not compared (they need plotly and pydot).
