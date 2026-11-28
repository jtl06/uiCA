#!/usr/bin/env python3
"""pbgen.py OUT.json: probe loops of ZEN3 round 12. Each entry: name, set, body (with its own loop control), optional pre
(instructions before the loop label) and pad (bytes of nop between the 64-byte boundary and the loop label).
Conventions of pb.py: rdi = load buffer, rsi = store buffer (2 KiB mod 4 KiB away), rcx = n, rax rdx rbx rbp r8-r15 = 0,
ymm0-15 = constants. Fixed sources r13 r14 r15 / ymm13-15."""
import json, sys
P = []
D = ['dec rcx', 'jnz .L']
C = ['cmp rcx, rax', 'jne .L']          # needs one 'add rax, 1' in the body
GP = ['rax', 'rdx', 'rbx', 'rbp', 'r8', 'r9', 'r10', 'r11', 'r12']
def add(name, st, body, pre=None, pad=0):
    assert all(p['name'] != name for p in P), name
    P.append(dict(name=name, set=st, body=list(body), pre=list(pre or []), pad=pad))
def adds(m, skip=0): return ['add %s, 1' % GP[(i + skip) % 9] for i in range(m)]
def imuls(k): return ['imul %s, r13, 3' % ['r14', 'r15', 'r12', 'r11'][i % 4] for i in range(k)]
def mix(a, b):
    o = []
    for i in range(max(len(a), len(b))): o += a[i:i + 1] + b[i:i + 1]
    return o
def rorxs(r): return ['rorx %s, r13, 5' % ['r14', 'r15', 'r12', 'r11', 'r10', 'r9'][i % 6] for i in range(r)]

# ---------------- set A: which ALU queue ----------------
for m in (2, 3, 4, 5, 6, 7, 8):
    add('a_m%dc' % m, 'alu', adds(m) + C)
    add('a_m%dd' % m, 'alu', adds(m, 1) + D)
for k in (1, 2, 4):
    for m in (0, 2, 4, 6, 8):
        if k == 4 and m == 0: add('a_i4', 'alu', imuls(4) + D)
        elif m == 0: add('a_i%d' % k, 'alu', imuls(k) + D)
        else: add('a_i%dm%dc' % (k, m), 'alu', mix(imuls(k), adds(m)) + C)
for r in (2, 4, 6):
    for m in (0, 4):
        add('a_r%dm%d' % (r, m), 'alu', rorxs(r) + adds(m, 1) + D)
for k, r in ((2, 2), (2, 4), (4, 4), (4, 2)):
    add('a_i%dr%d' % (k, r), 'alu', mix(imuls(k), rorxs(r)) + D)
    add('a_i%dr%dm4' % (k, r), 'alu', mix(imuls(k), rorxs(r)) + adds(4, 1) + D)
# chains as in the hash loops: imul (3) + rol (1) per register, four registers
add('a_ch4', 'alu', [x for g in ('r8', 'r9', 'r10', 'r11') for x in ('imul %s, r13' % g, 'rol %s, 29' % g)] + D)
add('a_ch4a', 'alu', [x for g in ('r8', 'r9', 'r10', 'r11') for x in ('imul %s, r13' % g, 'rol %s, 29' % g, 'add %s, r14' % g)] + D)
add('a_ch2a', 'alu', [x for g in ('r8', 'r9') for x in ('imul %s, r13' % g, 'rol %s, 29' % g, 'add %s, r14' % g, 'xor %s, r15' % g)] + D)
# never-taken fused branches beside the adds (branch unit against ALU0)
for b in (1, 2, 3):
    for m in (3, 5):
        add('a_b%dm%dc' % (b, m), 'alu', adds(m) + [x for i in range(b) for x in ('cmp r13, r14', 'jne 1f', '1:')] + C)
# controls with recorded values (lb r10a: 1.00, 1.34, 1.09, 1.00)
add('c_ps', 'ctl', ['add edx, dword ptr [rdi+rax*4]', 'mov dword ptr [rsi+rax*4], edx', 'inc rax'] + C)
add('c_ps_nop', 'ctl', ['add edx, dword ptr [rdi+rax*4]', 'mov dword ptr [rsi+rax*4], edx', 'nop', 'inc rax'] + C)
add('c_s', 'ctl', ['add edx, dword ptr [rdi+rax*4]', 'inc rax'] + C)
add('c_s2', 'ctl', ['add edx, dword ptr [rdi+rax*4]', 'add r10d, dword ptr [rdi+rax*4+1024]', 'inc rax'] + C)

# window probes: 60-cycle FP chain A, transfer to rbx, N fillers that depend on rbx, 60-cycle FP chain B
CA = ['vmulsd xmm0, xmm0, xmm15'] * 20 + ['vmovq rbx, xmm0', 'and rbx, r13']   # rbx = 0, dependent on chain A
CB = ['vmulsd xmm1, xmm1, xmm15'] * 20
def fi(i): return 'imul %s, rbx, 3' % ['r8', 'r9', 'r10', 'r11', 'r12'][i % 5]
def fa(i): return 'lea %s, [rbx+1]' % ['r8', 'r9', 'r10', 'r11', 'r12'][i % 5]
def fr(i): return 'rorx %s, rbx, 5' % ['r8', 'r9', 'r10', 'r11', 'r12'][i % 5]
def fl(i): return 'mov %s, qword ptr [rdi+rbx+%d]' % (['r8', 'r9', 'r10', 'r11', 'r12'][i % 5], 8 * (i % 64))
def fn(i): return 'lea %s, [r13+1]' % ['r8', 'r9', 'r10', 'r11', 'r12'][i % 5]   # independent of the chain
add('w_0', 'win', CA + CB + D)
for n in (8, 16, 20, 24, 28, 32, 40, 48, 64): add('w_i%03d' % n, 'win', CA + [fi(i) for i in range(n)] + CB + D)
for n in (32, 48, 64, 72, 80, 88, 96, 104, 112, 128): add('w_a%03d' % n, 'win', CA + [fa(i) for i in range(n)] + CB + D)
for n in (16, 32, 40, 48, 56, 64, 80): add('w_r%03d' % n, 'win', CA + [fr(i) for i in range(n)] + CB + D)
for n in (16, 24, 32, 40, 48, 64, 72, 80, 96): add('w_l%03d' % n, 'win', CA + [fl(i) for i in range(n)] + CB + D)
for n in (64, 96, 112, 128): add('w_n%03d' % n, 'win', CA + [fn(i) for i in range(n)] + CB + D)
for ki in (6, 12, 18):   # ki imul fillers spread evenly among n any-ALU fillers
    for n in (16, 24, 36, 48, 60, 72, 84):
        f = [fa(i) for i in range(n)]
        for j in range(ki): f.insert((j * (n + ki)) // ki, fi(j))
        add('w_x%02d_%03d' % (ki, n), 'win', CA + f + CB + D)
for n in (24, 36, 48, 60):   # 12 imul fillers first, then n any-ALU fillers; and the other order
    add('w_if12_%03d' % n, 'win', CA + [fi(i) for i in range(12)] + [fa(i) for i in range(n)] + CB + D)
    add('w_il12_%03d' % n, 'win', CA + [fa(i) for i in range(n)] + [fi(i) for i in range(12)] + CB + D)

# ---------------- set B: table-lookup chains ----------------
T = [('t_ld_i1', ['mov rax, qword ptr [rdi+rax]']), ('t_ld_i8', ['mov rax, qword ptr [rdi+rax*8]']),
     ('t_ld_b', ['mov rax, qword ptr [rax+rdi]']), ('t_ld_i8d', ['mov rax, qword ptr [rdi+rax*8+0x40]']),
     ('t_zx_i1', ['movzx eax, byte ptr [rdi+rax]']), ('t_zx_i1d', ['movzx eax, byte ptr [rdi+rax+5]']),
     ('t_add_ld_i1', ['add rax, r13', 'mov rax, qword ptr [rdi+rax]']), ('t_add_ld_i8', ['add rax, r13', 'mov rax, qword ptr [rdi+rax*8]']),
     ('t_add2_ld_i8', ['add rax, r13', 'add rax, r14', 'mov rax, qword ptr [rdi+rax*8]']),
     ('t_add_ld_b', ['add rax, rdi', 'mov rax, qword ptr [rax]']),
     ('t_mz_ld_i8', ['movzx eax, al', 'mov rax, qword ptr [rdi+rax*8]']), ('t_mz_ld_i1', ['movzx eax, al', 'mov rax, qword ptr [rdi+rax]']),
     ('t_mz32_ld_i8', ['mov eax, eax', 'mov rax, qword ptr [rdi+rax*8]']),
     ('t_and_ld_i8', ['and eax, 255', 'mov rax, qword ptr [rdi+rax*8]']),
     ('t_mz_zx_i1', ['movzx eax, al', 'movzx eax, byte ptr [rdi+rax]']),
     ('t_mz_mz', ['movzx eax, al', 'movzx eax, al', 'movzx eax, al', 'movzx eax, al']),
     ('t_mzd_mz', ['movzx edx, al', 'movzx eax, dl', 'movzx edx, al', 'movzx eax, dl']),
     ('t_xb_mz', ['xor al, r13b', 'movzx eax, al', 'xor al, r13b', 'movzx eax, al']),
     ('t_xb_xb', ['xor al, r13b', 'xor al, r14b', 'xor al, r13b', 'xor al, r14b']),
     ('t_lop_i8', ['xor rax, qword ptr [rdi+rax*8]']), ('t_lop_i1', ['xor rax, qword ptr [rdi+rax]']), ('t_lop_b', ['xor rax, qword ptr [rax+rdi]']),
     ('t_mz_lop_i8', ['movzx edx, al', 'xor rax, qword ptr [rdi+rdx*8]']),
     ('t_mz_lop_i4s', ['movzx edx, al', 'shr eax, 8', 'xor eax, dword ptr [rdi+rdx*4]']),
     ('t_mz_ld_op', ['movzx edx, al', 'mov rdx, qword ptr [rdi+rdx*8]', 'xor rax, rdx']),
     ('t_crc_clang', ['movzx ebx, al', 'shr eax, 8', 'movzx r8d, byte ptr [rsi+r9]', 'xor r8d, ebx', 'xor eax, dword ptr [rdi+4*r8]']),
     ('t_crc_gcc', ['mov edx, eax', 'xor al, byte ptr [rsi+r9]', 'shr edx, 8', 'movzx eax, al', 'xor edx, dword ptr [rdi+4*rax]', 'mov eax, edx']),
     ('t_crc8', ['xor dl, byte ptr [rsi+r9]', 'movzx edx, dl', 'movzx edx, byte ptr [rdi+rdx+5]']),
     ('t_xbm_mz', ['xor al, byte ptr [rsi+r9]', 'movzx eax, al', 'xor al, byte ptr [rsi+r9]', 'movzx eax, al']),
     ('t_xbm_ld', ['xor al, byte ptr [rsi+r9]', 'mov rax, qword ptr [rdi+rax*8]']),
     ('t_xm_ld', ['xor eax, dword ptr [rsi+r9]', 'mov rax, qword ptr [rdi+rax*8]']),
     ('t_x_ld', ['xor eax, r13d', 'mov rax, qword ptr [rdi+rax*8]']),
     ('t_shr_ld', ['shr rax, 8', 'mov rax, qword ptr [rdi+rax*8]']),
     ('t_lea_ld', ['lea rax, [rax+r13]', 'mov rax, qword ptr [rdi+rax*8]'])]
for n, b in T: add(n, 'tbl', b + D)

# ---------------- set C: memory ports ----------------
def mem(nm, L, S, kind, stride, idx=True, inplace=False, alias=False, lop=False):
    b = []
    sz = {'q': 8, 'x': 16, 'y': 32}[kind]
    for i in range(L):
        base = 'rsi' if inplace and i < S else 'rdi'
        a = '[%s+rax+%d]' % (base, sz * i) if idx else '[%s+%d]' % (base, sz * i)
        if kind == 'q': b.append(('add %s, qword ptr %s' if lop else 'mov %s, qword ptr %s') % (['rbx', 'rbp', 'r8', 'r9', 'r10', 'r11', 'r12', 'rdx'][i % 8], a))
        elif lop: b.append('vpaddb %smm%d, %smm13, %smmword ptr %s' % (kind, i % 12, kind, kind, a))
        else: b.append('vmovdqu %smm%d, %smmword ptr %s' % (kind, i % 12, kind, a))
    for j in range(S):
        off = sz * j + (0 if inplace else (0x800 if alias else 0))   # the buffers are 2 KiB mod 4 KiB apart: +0x800 makes them alias
        a = '[rsi+rax+%d]' % off if idx else '[rsi+%d]' % off
        b.append('mov qword ptr %s, r13' % a if kind == 'q' else 'vmovdqu %smmword ptr %s, %smm%d' % (kind, a, kind, 13 if not inplace else j % 12))
    if inplace: b += ['add rax, %d' % (sz * S), 'and eax, 0xfff']   # no forwarding between iterations; 4 KiB footprint
    else: b += ['add rax, %d' % stride] if idx else ['add rdi, %d' % stride, 'add rsi, %d' % stride]
    add(nm, 'mem', b + D)
for kind, st in (('q', 16), ('x', 16), ('y', 16)):
    for L, S in ((2, 1), (4, 2), (6, 3), (8, 4), (3, 0), (6, 0), (9, 0), (12, 0), (4, 0), (8, 0), (2, 2), (4, 4), (1, 2), (0, 4), (6, 2), (8, 2)):
        if kind == 'y' and L + S > 9: continue
        mem('m_%s_l%ds%d' % (kind, L, S), L, S, kind, st)
for kind, st in (('q', 16), ('x', 16)):
    for L, S in ((2, 1), (4, 2), (8, 4), (6, 0), (12, 0)):
        mem('m_%s_l%ds%d_b' % (kind, L, S), L, S, kind, st, idx=False)          # base only
    for L, S in ((4, 2), (8, 4)):
        mem('m_%s_l%ds%d_ip' % (kind, L, S), L, S, kind, st, inplace=True)     # S of the loads read what the stores write
        mem('m_%s_l%ds%d_al' % (kind, L, S), L, S, kind, st, alias=True)       # 4K alias between loads and stores
    for L, S in ((4, 2), (8, 4), (6, 0), (12, 0)):
        mem('m_%s_l%ds%d_op' % (kind, L, S), L, S, kind, st, lop=True)         # load-ops
# the two near-twins of the corpus (cryptopp xorbuf, clang): in place and three streams
add('m_xorbuf2', 'mem', ['movups xmm0, xmmword ptr [rdi+rax]', 'movups xmm1, xmmword ptr [rsi+rax]', 'xorps xmm1, xmm0', 'movups xmm0, xmmword ptr [rsi+rax+0x10]',
    'movups xmm2, xmmword ptr [rsi+rax+0x20]', 'movups xmm3, xmmword ptr [rsi+rax+0x30]', 'movups xmmword ptr [rsi+rax], xmm1', 'movups xmm1, xmmword ptr [rdi+rax+0x10]',
    'xorps xmm1, xmm0', 'movups xmmword ptr [rsi+rax+0x10], xmm1', 'movups xmm0, xmmword ptr [rdi+rax+0x20]', 'xorps xmm0, xmm2', 'movups xmmword ptr [rsi+rax+0x20], xmm0',
    'movups xmm0, xmmword ptr [rdi+rax+0x30]', 'xorps xmm0, xmm3', 'movups xmmword ptr [rsi+rax+0x30], xmm0', 'add rax, 0x40', 'and eax, 0xfff'] + D)
add('m_xorbuf3', 'mem', [x for o in (0, 0x10, 0x20, 0x30) for x in ('movups xmm0, xmmword ptr [rdi+rax+%d]' % o, 'movups xmm1, xmmword ptr [rdi+rax+%d]' % (o + 0x2000),
    'xorps xmm1, xmm0', 'movups xmmword ptr [rsi+rax+%d], xmm1' % o)] + ['add rax, 0x40', 'and eax, 0xfff'] + D)
add('m_up2', 'mem', ['movdqu xmm0, xmmword ptr [rdi+rax]', 'movdqu xmm1, xmmword ptr [rdi+rax+16]', 'movdqu xmm2, xmmword ptr [rsi+rax]', 'paddb xmm2, xmm0',
    'movdqu xmm0, xmmword ptr [rsi+rax+16]', 'paddb xmm0, xmm1', 'movdqu xmmword ptr [rsi+rax], xmm2', 'movdqu xmmword ptr [rsi+rax+16], xmm0', 'add rax, 32', 'and eax, 0xfff'] + D)
add('m_up1', 'mem', ['movdqu xmm0, xmmword ptr [rdi+rax]', 'movdqu xmm2, xmmword ptr [rsi+rax]', 'paddb xmm2, xmm0', 'movdqu xmmword ptr [rsi+rax], xmm2', 'add rax, 16'] + D)

# ---------------- set D: op-cache delivery by alignment ----------------
N4 = 'nop dword ptr [rax]'
for n in (7, 10, 13, 16):
    for pad in range(0, 64, 8):
        add('f_n%02d_p%02d' % (n, pad), 'fe', [N4] * n + D, pad=pad)
for pad in range(0, 64, 8):
    add('f_b1_p%02d' % pad, 'fe', [N4] * 5 + ['cmp r13, r14', 'jne 1f', '1:'] + [N4] * 5 + D, pad=pad)
    add('f_b2_p%02d' % pad, 'fe', [N4] * 3 + ['cmp r13, r14', 'jne 1f', '1:'] + [N4] * 3 + ['cmp r13, r14', 'jne 2f', '2:'] + [N4] * 3 + D, pad=pad)
    add('f_mix_p%02d' % pad, 'fe', ['add r8, 1', N4, 'add r9, 1', N4, 'add r10, 1', N4, N4, 'add r11, 1', N4, N4, N4] + D, pad=pad)

# ---------------- set E: branch fusion (retired macro-ops) ----------------
F = [('e_cmp_m8_i', 'cmp byte ptr [rdi+8], 5', 'je'), ('e_cmp_m32_i8', 'cmp dword ptr [rdi+8], 5', 'je'), ('e_cmp_m32_i32', 'cmp dword ptr [rdi+8], 0x12345', 'je'),
     ('e_cmp_m64_i8', 'cmp qword ptr [rdi+8], 5', 'je'), ('e_cmp_m8_i_d32', 'cmp byte ptr [rdi+0x1000], 5', 'je'), ('e_cmp_m32_i32_d32', 'cmp dword ptr [rdi+0x1000], 0x12345', 'je'),
     ('e_cmp_m8_i_idx', 'cmp byte ptr [rdi+rax+8], 5', 'je'), ('e_cmp_m_r', 'cmp qword ptr [rdi+8], r14', 'jne'), ('e_cmp_m_r_idx', 'cmp qword ptr [rdi+rax*8], r14', 'jne'),
     ('e_cmp_r_m', 'cmp r14, qword ptr [rdi+8]', 'jne'), ('e_cmp_r_m_idx', 'cmp r14, qword ptr [rdi+rax*8]', 'jne'), ('e_cmp_m8_r', 'cmp byte ptr [rdi+8], r14b', 'jne'),
     ('e_test_m8_i', 'test byte ptr [rdi+8], 1', 'jnz'), ('e_test_m32_i', 'test dword ptr [rdi+8], 0x100', 'jnz'), ('e_test_m_r', 'test qword ptr [rdi+8], r14', 'jnz'),
     ('e_cmp_r_r', 'cmp r13, r14', 'jne'), ('e_cmp_r_i', 'cmp r13, 5', 'je'), ('e_test_r_r', 'test r13, r13', 'jnz'),
     ('e_add_r_r', 'add r8, r13', 'jnz'), ('e_sub_r_i', 'sub r8, 0', 'jnz'), ('e_and_r_r', 'and r8, r13', 'jnz'), ('e_inc_r', 'inc r8', 'jz'), ('e_add_r_m', 'add r8, qword ptr [rdi+8]', 'jnz'),
     ('e_cmp_rip', 'cmp dword ptr [rip+0x40], 0x7fffffff', 'je')]
for n, ins, jcc in F:
    if n == 'e_inc_r': b = [x for i in range(4) for x in ('mov r8d, 1', ins, '%s %df' % (jcc, i + 1), '%d:' % (i + 1))]
    else: b = [x for i in range(4) for x in (ins, '%s %df' % (jcc, i + 1), '%d:' % (i + 1))]
    add(n, 'fus', b + D)
# a jcc that starts a 64-byte line: cmp r8, r13 is 3 bytes; with pad 61 the jne starts at byte 64
for pad in (57, 61, 62):
    add('e_line_rr_p%d' % pad, 'fus', ['cmp r8, r13', 'jne 1f', '1:'] + [N4] * 3 + D, pad=pad)
# cmp byte ptr [rdi+8], 5 is 4 bytes; with pad 60 the je starts at byte 64
for pad in (56, 60, 62):
    add('e_line_mi_p%d' % pad, 'fus', ['cmp byte ptr [rdi+8], 5', 'je 1f', '1:'] + [N4] * 3 + D, pad=pad)
# the loop's own dec/jnz at a line start: 3 nops (12 bytes) + dec (3 bytes): pad 49 puts jnz at byte 64
for pad in (45, 49, 50):
    add('e_line_dec_p%d' % pad, 'fus', [N4] * 3 + D, pad=pad)

# ---------------- set F: lane-crossing and ymm-widening mixes ----------------
LC = {'ext': lambda i: 'vextracti128 xmm%d, ymm13, 1' % i, 'ins': lambda i: 'vinserti128 ymm%d, ymm13, xmm14, 1' % i, 'pq': lambda i: 'vpermq ymm%d, ymm13, 0xd8' % i,
      'p2': lambda i: 'vperm2i128 ymm%d, ymm13, ymm14, 0x31' % i, 'zx': lambda i: 'vpmovzxbw ymm%d, xmm13' % i, 'bc': lambda i: 'vpbroadcastd ymm%d, xmm13' % i,
      'pd': lambda i: 'vpermd ymm%d, ymm14, ymm13' % i, 'sh': lambda i: 'vpshufb ymm%d, ymm13, ymm14' % i, 'ad': lambda i: 'vpaddw ymm%d, ymm13, ymm14' % i,
      'un': lambda i: 'vpunpcklbw ymm%d, ymm13, ymm14' % i, 'sl': lambda i: 'vpsrlw ymm%d, ymm13, 3' % i, 'mu': lambda i: 'vpmullw ymm%d, ymm13, ymm14' % i,
      'pk': lambda i: 'vpackuswb ymm%d, ymm13, ymm14' % i, 'fa': lambda i: 'vaddps ymm%d, ymm13, ymm14' % i, 'zxd': lambda i: 'vpmovzxwd ymm%d, xmm13' % i}
def lc(nm, *spec):
    b = []; i = 0
    for k, n in spec:
        for _ in range(n): b.append(LC[k](i % 12)); i += 1
    add(nm, 'lane', b + D)
for k in ('ext', 'ins', 'pq', 'p2', 'zx', 'bc', 'pd', 'sh', 'un', 'pk'):
    lc('l_%s2' % k, (k, 2)); lc('l_%s4' % k, (k, 4))
for a, b in (('ext', 'ins'), ('ext', 'zx'), ('ext', 'pq'), ('ins', 'pq'), ('zx', 'pq'), ('zx', 'ins'), ('p2', 'zx'), ('p2', 'pq'), ('bc', 'zx'), ('pd', 'pq'), ('pd', 'zx')):
    lc('l_%s2_%s2' % (a, b), (a, 2), (b, 2))
lc('l_ext2_ins2_zx2', ('ext', 2), ('ins', 2), ('zx', 2)); lc('l_ext2_zx2_pq2', ('ext', 2), ('zx', 2), ('pq', 2))
for k in ('zx', 'ext', 'pq', 'p2'):
    lc('l_%s2_sh4' % k, (k, 2), ('sh', 4)); lc('l_%s2_ad4' % k, (k, 2), ('ad', 4)); lc('l_%s2_fa4' % k, (k, 2), ('fa', 4)); lc('l_%s4_ad8' % k, (k, 4), ('ad', 8))
lc('l_zx2_sh2_ad4', ('zx', 2), ('sh', 2), ('ad', 4)); lc('l_sh4_ad4', ('sh', 4), ('ad', 4)); lc('l_sh4_un4', ('sh', 4), ('un', 4)); lc('l_sh6_pk2', ('sh', 6), ('pk', 2))
lc('l_mu4_sl4', ('mu', 4), ('sl', 4)); lc('l_zx4_mu4_sl4', ('zx', 4), ('mu', 4), ('sl', 4)); lc('l_zx4_ext4_ad8', ('zx', 4), ('ext', 4), ('ad', 8))
# the widening idiom of gcc: zero-extend both halves of a byte vector, add, shift, pack, permute (dependent, per 32 input bytes)
def widen(a, b, off):
    return ['vmovdqu ymm%d, ymmword ptr [rdi+rax+%d]' % (a, off), 'vpmovzxbw ymm%d, xmm%d' % (b, a), 'vextracti128 xmm%d, ymm%d, 1' % (a, a), 'vpmovzxbw ymm%d, xmm%d' % (a, a),
            'vpaddw ymm%d, ymm%d, ymm13' % (b, b), 'vpaddw ymm%d, ymm%d, ymm13' % (a, a), 'vpsrlw ymm%d, ymm%d, 1' % (b, b), 'vpsrlw ymm%d, ymm%d, 1' % (a, a),
            'vpackuswb ymm%d, ymm%d, ymm%d' % (a, b, a), 'vpermq ymm%d, ymm%d, 0xd8' % (a, a), 'vmovdqu ymmword ptr [rsi+rax+%d], ymm%d' % (off, a)]
add('l_widen', 'lane', widen(0, 1, 0) + ['add rax, 32', 'and eax, 0xfff'] + D)
add('l_widen2', 'lane', widen(0, 1, 0) + widen(2, 3, 32) + ['add rax, 64', 'and eax, 0xfff'] + D)

# ---------------- set G: xoshiro256++ (state at [rsi], output to [rdi+r9*8]) ----------------
XV = ['mov rdx, qword ptr [rsi+0x18]', 'mov rbx, qword ptr [rsi]', 'add r9, 1', 'mov rax, qword ptr [rsi+0x8]', 'mov r10, qword ptr [rsi+0x10]', 'mov rbp, rdx', 'mov r11, rbx',
      'add rdx, rbx', 'xor rbp, rax', 'xor r10, rbx', 'rorx rdx, rdx, 0x29', 'xor r11, rbp', 'rorx rbp, rbp, 0x13', 'add rdx, rbx', 'vmovq xmm1, r11', 'mov r11, rax', 'shl rax, 0x11',
      'xor rax, r10', 'xor r11, r10', 'vmovq xmm2, rax', 'vpinsrq xmm1, xmm1, r11, 0x1', 'vpinsrq xmm0, xmm2, rbp, 0x1', 'vinserti128 ymm0, ymm1, xmm0, 0x1',
      'vmovdqa ymmword ptr [rsi], ymm0', 'mov qword ptr [rdi+r9*8-0x8], rdx']
add('x_256pp_v', 'xo', XV + D)
XS = XV[:14] + ['mov r8, r11', 'mov r11, rax', 'shl rax, 0x11', 'xor rax, r10', 'xor r11, r10', 'mov qword ptr [rsi], r8', 'mov qword ptr [rsi+0x8], r11', 'mov qword ptr [rsi+0x10], rax',
                'mov qword ptr [rsi+0x18], rbp', 'mov qword ptr [rdi+r9*8-0x8], rdx']
add('x_256pp_s', 'xo', XS + D)                                    # the same update with four scalar stores
add('x_256pp_v2x', 'xo', XV[:22] + ['vmovdqa xmmword ptr [rsi], xmm1', 'vmovdqa xmmword ptr [rsi+0x10], xmm0', 'mov qword ptr [rdi+r9*8-0x8], rdx'] + D)   # two xmm stores
add('x_256pp_reg', 'xo', ['mov rbp, rdx', 'mov r11, rbx', 'add rdx, rbx', 'xor rbp, rax', 'xor r10, rbx', 'rorx rdx, rdx, 0x29', 'xor r11, rbp', 'rorx rbp, rbp, 0x13', 'add rdx, rbx',
    'add r9, 1', 'mov qword ptr [rdi+r9*8-0x8], rdx', 'mov rbx, r11', 'mov r11, rax', 'shl rax, 0x11', 'xor rax, r10', 'xor r11, r10', 'mov r10, rax', 'mov rax, r11', 'mov rdx, rbp'] + D)
# round trips through one piece each
add('x_rt_q_y', 'xo', ['vmovq xmm1, rax', 'vinserti128 ymm0, ymm1, xmm1, 1', 'vmovdqa ymmword ptr [rsi], ymm0', 'mov rax, qword ptr [rsi]'] + D)
add('x_rt_q_y18', 'xo', ['vmovq xmm1, rax', 'vpinsrq xmm1, xmm1, rax, 1', 'vinserti128 ymm0, ymm1, xmm1, 1', 'vmovdqa ymmword ptr [rsi], ymm0', 'mov rax, qword ptr [rsi+0x18]'] + D)
add('x_rt_q_x8', 'xo', ['vmovq xmm1, rax', 'vpinsrq xmm1, xmm1, rax, 1', 'vmovdqa xmmword ptr [rsi], xmm1', 'mov rax, qword ptr [rsi+0x8]'] + D)
add('x_rt_q_x0', 'xo', ['vmovq xmm1, rax', 'vmovdqa xmmword ptr [rsi], xmm1', 'mov rax, qword ptr [rsi]'] + D)
add('x_rt_s', 'xo', ['mov qword ptr [rsi], rax', 'mov rax, qword ptr [rsi]'] + D)
add('x_rt_s4', 'xo', ['mov qword ptr [rsi], rax', 'mov qword ptr [rsi+8], rax', 'mov qword ptr [rsi+16], rax', 'mov qword ptr [rsi+24], rax', 'mov rax, qword ptr [rsi+0x18]', 'add rax, qword ptr [rsi]',
    'add rax, qword ptr [rsi+8]', 'add rax, qword ptr [rsi+16]'] + D)
add('x_pins', 'xo', ['vmovq xmm1, rax', 'vpinsrq xmm1, xmm1, rax, 1', 'vmovq rax, xmm1'] + D)
add('x_pins_hi', 'xo', ['vmovq xmm1, r13', 'vpinsrq xmm1, xmm1, rax, 1', 'vpextrq rax, xmm1, 1'] + D)

json.dump(P, open(sys.argv[1], 'w'), indent=0)
import collections
print(len(P), 'loops', dict(collections.Counter(p['set'] for p in P)))
