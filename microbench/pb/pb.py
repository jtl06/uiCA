#!/usr/bin/env python3
"""pb.py build SPEC.json DIR: probe benchmark (DIR/pb, static) and DIR/hex.json {loop: {hex, pad}} (stdlib only; needs as, objcopy, gcc).
DIR/pb CPU [NAME...]: one JSON line per loop: slope per iteration (n = 256 -> 512, median of 31 trials of 100 calls) of user-mode
cycles, instructions, retired macro-ops (PMCx0C1) and up to two raw events of PB_EV=0x..,0x.. ; MXCSR FTZ+DAZ.
Each loop is a function f(IN, OUT, n): rdi = IN, rsi = OUT (64 KiB each, written zeros, OUT 2 KiB mod 4 KiB away from IN, as in the
real-loop harness), rcx = n, rax rdx rbx rbp r8-r15 = 0, ymm0-15 = constants. The body carries its own loop control and runs n times.
Derived from the diagnosis's ib.py (same measuring loop), with pre-loop instructions, padding before the loop label and the buffers'
page offsets."""
import json, os, subprocess, sys

HARNESS = r'''#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>
#include <sched.h>
#include <xmmintrin.h>
#include <sys/syscall.h>
#include <linux/perf_event.h>
typedef void (*fn)(void *, void *, long);
%s
static struct { const char *name; fn f; } loops[] = { %s };
static int gfd;
static int nev = 3;
static void rd(uint64_t v[5]) { uint64_t b[6]; if (read(gfd, b, sizeof b) < (ssize_t)(8 * (nev + 1)) || (int)b[0] != nev) exit(2); for (int j = 0; j < nev; j++) v[j] = b[j + 1]; }
static int cmp(const void *a, const void *b) { double x = *(double *)a, y = *(double *)b; return x < y ? -1 : x > y; }
static unsigned char ARENA[2 * 65536 + 16384] __attribute__((aligned(4096)));
static void run(fn f, long n, double out[5]) {
  double t[5][31];
  unsigned char *A = ARENA, *O = ARENA + 65536 + 8192 + 2048;
  for (int w = 0; w < 30; w++) f(A, O, n);
  for (int tr = 0; tr < 31; tr++) { uint64_t a[5], b[5]; rd(a); for (int r = 0; r < 100; r++) f(A, O, n); rd(b);
    for (int j = 0; j < nev; j++) t[j][tr] = (double)(b[j] - a[j]) / 100; }
  for (int j = 0; j < nev; j++) { qsort(t[j], 31, sizeof(double), cmp); out[j] = t[j][15]; }
}
int main(int argc, char **argv) {
  cpu_set_t s; CPU_ZERO(&s); CPU_SET(atoi(argv[1]), &s); if (sched_setaffinity(0, sizeof s, &s)) { perror("affinity"); return 1; }
  _mm_setcsr(_mm_getcsr() | 0x8040);
  for (size_t i = 0; i < sizeof ARENA; i++) ((volatile unsigned char *)ARENA)[i] = 0; /* real pages, not the shared zero page */
  unsigned long long cfg[5][2] = {{PERF_TYPE_HARDWARE, PERF_COUNT_HW_CPU_CYCLES}, {PERF_TYPE_HARDWARE, PERF_COUNT_HW_INSTRUCTIONS}, {PERF_TYPE_RAW, 0xc1}, {PERF_TYPE_RAW, 0}, {PERF_TYPE_RAW, 0}};
  const char *pn = getenv("PB_N"); long N1 = pn && *pn ? atol(pn) : 256; /* slope from n = N1 to 2 * N1 */
  const char *ev = getenv("PB_EV");
  if (ev && *ev) { char *e; cfg[3][1] = strtoull(ev, &e, 16); nev = 4; if (*e == ',') { cfg[4][1] = strtoull(e + 1, 0, 16); nev = 5; } }
  for (int i = 0; i < nev; i++) { struct perf_event_attr pe; memset(&pe, 0, sizeof pe); pe.type = cfg[i][0]; pe.size = sizeof pe; pe.config = cfg[i][1];
    pe.exclude_kernel = 1; pe.exclude_hv = 1; pe.read_format = PERF_FORMAT_GROUP;
    int fd = syscall(__NR_perf_event_open, &pe, 0, -1, i ? gfd : -1, 0); if (fd < 0) { perror("perf_event_open"); return 1; } if (!i) gfd = fd; }
  for (unsigned i = 0; i < sizeof loops / sizeof loops[0]; i++) {
    if (argc > 2) { int found = 0; for (int a = 2; a < argc; a++) if (!strncmp(argv[a], loops[i].name, strlen(argv[a]))) found = 1; if (!found) continue; }
    double a[5], b[5]; run(loops[i].f, N1, a); run(loops[i].f, 2 * N1, b);
    printf("{\"name\":\"%%s\",\"cyc\":%%.4f,\"ins\":%%.4f,\"ops\":%%.4f", loops[i].name, (b[0] - a[0]) / N1, (b[1] - a[1]) / N1, (b[2] - a[2]) / N1);
    for (int j = 3; j < nev; j++) printf(",\"ev%%d\":%%.4f", j - 2, (b[j] - a[j]) / N1);
    printf("}\n");
    fflush(stdout);
  }
  return 0;
}
'''


def cmd_build(spec_json, out):
    spec = json.load(open(spec_json))
    os.makedirs(out, exist_ok=True)
    asm = ['.intel_syntax noprefix', '.section .rodata', '.balign 64', 'pbconsts: .float 1.5, 0.75, 1.25, 1.0, 1.5, 0.75, 1.25, 1.0', '.text']
    hexes, bad = {}, []
    for L in spec:
        name, body, pad = L['name'], L['body'], L.get('pad', 0)
        src = os.path.join(out, 'one.s')
        open(src, 'w').write('.intel_syntax noprefix\n.text\n.L:\n' + '\n'.join(body) + '\n')
        r = subprocess.run(['as', '-o', os.path.join(out, 'one.o'), src], stderr=subprocess.PIPE, universal_newlines=True)
        if r.returncode:
            bad.append((name, r.stderr.strip().splitlines()[-1][:160])); continue
        subprocess.run(['objcopy', '-O', 'binary', '-j', '.text', os.path.join(out, 'one.o'), os.path.join(out, 'one.bin')], check=True)
        hexes[name] = dict(hex=open(os.path.join(out, 'one.bin'), 'rb').read().hex(), pad=pad)
        vex = any(b.split()[0].startswith('v') for b in body)
        asm += ['.globl pb_%s' % name, 'pb_%s:' % name, 'push rbx', 'push rbp', 'push r12', 'push r13', 'push r14', 'push r15',
                'mov rcx, rdx'] + ['xor %s, %s' % (g, g) for g in ['eax', 'edx', 'ebx', 'ebp', 'r8d', 'r9d', 'r10d', 'r11d', 'r12d', 'r13d', 'r14d', 'r15d']]
        asm += ['vmovups ymm%d, [rip+pbconsts]' % i for i in range(16)]
        if not vex:
            asm.append('vzeroupper')
        asm += L.get('pre', [])
        asm += ['.p2align 6'] + (['.fill %d, 1, 0x90' % pad] if pad else []) + ['.L%s:' % name]
        asm += [b.replace('.L', '.L' + name) if b.split()[0].startswith('j') else b for b in body]
        asm += ['vzeroupper', 'pop r15', 'pop r14', 'pop r13', 'pop r12', 'pop rbp', 'pop rbx', 'ret']
    open(os.path.join(out, 'loops.s'), 'w').write('\n'.join(asm) + '\n')
    names = [L['name'] for L in spec if L['name'] in hexes]
    c = HARNESS % ('\n'.join('void pb_%s(void *, void *, long);' % n for n in names), ', '.join('{"%s", pb_%s}' % (n, n) for n in names))
    open(os.path.join(out, 'main.c'), 'w').write(c)
    subprocess.run(['gcc', '-O2', '-static', '-o', os.path.join(out, 'pb'), os.path.join(out, 'main.c'), os.path.join(out, 'loops.s')], check=True)
    json.dump(hexes, open(os.path.join(out, 'hex.json'), 'w'))
    print(len(names), 'loops built;', len(bad), 'did not assemble')
    for b in bad:
        print('  ', *b)


if __name__ == '__main__':
    if sys.argv[1] == 'build':
        cmd_build(sys.argv[2], sys.argv[3])
