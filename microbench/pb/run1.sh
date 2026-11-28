#!/bin/bash
# one measuring batch of the round-12 probes (exclusive lease; CPU 2)
cd /data/projects/zen3-r12
r() { [ -s res/$1.jsonl ] || { PB_EV=$2 ./pb1/pb 2 ${@:3} > res/$1.tmp && mv res/$1.tmp res/$1.jsonl; }; }
r a1 ""
r a2 ""
r q01 0x1af,0x2af a_ w_ c_ m_ t_      # int scheduler 0 and 1 token stalls
r q23 0x4af,0x8af a_ w_ c_ m_ t_      # int scheduler 2 and 3
r agsq 0x10af,0x20af a_ w_ c_ m_      # AGSQ tokens, retire tokens
r lqsq 0x2ae,0x4ae w_ m_              # load queue, store queue
r stli 0x224,0x129 m_ x_ t_          # ls_bad_status2.stli_other, ls_dispatch.ld_dispatch
wc -l res/*.jsonl
