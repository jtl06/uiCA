#!/usr/bin/env python3
"""Tests for MicroArchConfig.canonicalAddresses: which store each load reads in the steady state, for loops that write one address in different
ways, their twins with different addresses, and negative cases. The matches are read from the renamer, not from the throughput (on CPUs with
memory renaming a renamed load and an independent one can take the same time). Needs 'as' and 'objcopy'.
usage (in the uiCA folder): microbench/test_addresses.py"""
import contextlib, io, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import uiCA, xed
from microArchConfigs import MicroArchConfigs

# (name, code, {load: expected store}, {load: store found by the operand-by-operand comparison}); a load or store is the number of its instruction, a
# store (number, iterations before the load); None: no store
CHAIN = 'mov [%s], rax; mov rax, [%s]; add rax, 1; '
T = [
   ('same expression',            CHAIN % ('rsi+8', 'rsi+8'),                                             {1: (0, 0)}, {1: (0, 0)}),
   ('different displacement',     CHAIN % ('rsi+8', 'rsi+16'),                                            {1: None}, {1: None}),
   ('frame: sub/add rsp',         'mov [rsp+8], rax; sub rsp, 32; mov rax, [rsp+40]; add rax, 1; add rsp, 32',      {2: (0, 0)}, {2: None}),
   ('frame: twin',                'mov [rsp+8], rax; sub rsp, 32; mov rax, [rsp+48]; add rax, 1; add rsp, 32',      {2: None}, {2: None}),
   ('frame: old view is wrong',   'mov [rsp+8], rax; sub rsp, 32; mov rax, [rsp+8]; add rax, 1; add rsp, 32',       {2: None}, {2: None}),
   ('push/pop',                   'mov [rsp-8], rax; push rbx; mov rax, [rsp]; add rax, 1; pop rcx',                {2: (1, 0), 4: (1, 0)}, None),
   ('push/pop: two slots',        'push rax; push rbx; pop rcx; pop rax',                                           {2: (1, 0), 3: (0, 0)}, {2: (1, 0), 3: (1, 0)}),
   ('push below a store',         'mov [rsp+8], rax; push rbx; mov rax, [rsp+16]; pop rcx',                         {2: (0, 0), 3: (1, 0)}, None),
   ('moving: store [p+8]',        'mov rax, [rdi]; add rax, 1; mov [rdi+8], rax; add rdi, 8',                       {0: (2, 1)}, {0: None}),
   ('moving: two back',           'mov rax, [rdi]; add rax, 1; mov [rdi+16], rax; add rdi, 8',                      {0: (2, 2)}, {0: None}),
   ('moving: away',               'mov rax, [rdi+8]; add rax, 1; mov [rdi], rax; add rdi, 8',                       {0: None}, {0: None}),
   ('moving: inc index',          'mov rax, [rdi+rcx*8]; add rax, 1; mov [rdi+rcx*8+8], rax; inc rcx',              {0: (2, 1)}, {0: None}),
   ('moving: 32-bit index',       'mov rax, [rdi+rcx*8]; add rax, 1; mov [rdi+rcx*8+8], rax; add ecx, 1',           {0: (2, 1)}, {0: None}),
   ('moving: movsxd index',       'movsxd rdx, ecx; mov rax, [rdi+rdx*8]; add rax, 1; mov [rdi+rdx*8+8], rax; add ecx, 1', {1: (3, 1)}, {1: None}),
   ('moving: down',               'mov rax, [rdi]; add rax, 1; mov [rdi-8], rax; sub rdi, 8',                       {0: (2, 1)}, {0: None}),
   ('moving: lea step',           'mov rax, [rdi]; add rax, 1; mov [rdi+8], rax; lea rdi, [rdi+8]',                 {0: (2, 1)}, {0: None}),
   ('moving: register step',      'mov rax, [rdi]; add rax, 1; mov [rdi+rdx], rax; add rdi, rdx',                   {0: (2, 1)}, {0: None}),
   ('lea base+disp',              'lea rdi, [rsi+8]; mov [rsi+8], rax; mov rax, [rdi]; add rax, 1',                 {2: (1, 0)}, {2: None}),
   ('lea base+disp: twin',        'lea rdi, [rsi+16]; mov [rsi+8], rax; mov rax, [rdi]; add rax, 1',                {2: None}, {2: None}),
   ('lea base+index',             'lea rdi, [rsi+rcx*8]; mov [rsi+rcx*8+8], rax; mov rax, [rdi+8]; add rax, 1',     {2: (1, 0)}, {2: None}),
   ('two equal leas',             'lea rdi, [rsi+rcx*8]; lea rdx, [rsi+rcx*8]; mov [rdi], rax; mov rax, [rdx]; add rax, 1', {3: (2, 0)}, {3: None}),
   ('two different leas',         'lea rdi, [rsi+rcx*8]; lea rdx, [rsi+rcx*4]; mov [rdi], rax; mov rax, [rdx]; add rax, 1', {3: None}, {3: None}),
   ('two different leas (base)',  'lea rdi, [rsi+8]; lea rdx, [rbx+8]; mov [rdi], rax; mov rax, [rdx]; add rax, 1', {3: None}, {3: None}),
   ('lea = mov + add',            'lea rdi, [rsi+rcx]; mov rdx, rsi; add rdx, rcx; mov [rdi], rax; mov rax, [rdx]; add rax, 1', {4: (3, 0)}, {4: None}),
   ('lea rip twice',              'lea rdi, [rip+0]; lea rdx, [rip+0]; mov [rdi], rax; mov rax, [rdx]; add rax, 1', {3: None}, {3: None}),
   ('rip: resolved',              'mov [rip+0x1000], rax; mov rax, [rip+0xff9]; add rax, 1',                        {1: (0, 0)}, {1: None}),
   ('rip: same displacement',     'mov [rip+0x1000], rax; nop; mov rax, [rip+0x1000]; add rax, 1',                  {2: None}, {2: (0, 0)}),
   ('rip: not relocated',         'mov [rip+0], rax; mov rax, [rip+0]; add rax, 1',                                 {1: (0, 0)}, {1: (0, 0)}),
   ('rip: lea',                   'lea rdi, [rip+0x1007]; mov [rip+0x1000], rax; mov rax, [rdi]; add rax, 1',       {2: (1, 0)}, {2: None}),
   ('base + index swapped',       CHAIN % ('rsi+rcx', 'rcx+rsi'),                                         {1: (0, 0)}, {1: None}),
   ('base + index*2',             CHAIN % ('rsi+rcx*2', 'rcx+rsi*2'),                                     {1: None}, {1: None}),
   ('register changed between',   'mov [rsi], rax; mov rsi, [rbx]; mov rax, [rsi]; add rax, 1; mov rsi, rdx',       {1: None, 2: None}, None),
   ('imul between',               'mov [rsi+rcx], rax; imul rcx, rdx; mov rax, [rsi+rcx]; add rax, 1',              {2: None}, {2: None}),
   ('other pointer',              CHAIN % ('rsi', 'rdi'),                                                 {1: None}, {1: None}),
   ('adc is not add',             'mov [rsi+8], rax; adc rsi, 8; mov rax, [rsi]',                                   {2: None}, {2: None}),
   ('sbb is not sub',             'mov [rsi], rax; sbb rsi, 8; mov rax, [rsi+8]',                                   {2: None}, {2: None}),
   ('xadd is not add',            'mov [rsi], rax; xadd rsi, rdx; mov rax, [rsi]',                                  {2: None}, {2: None}),
   ('movzx is not mov',           'movzx edx, cl; mov [rsi+rcx], rax; mov rax, [rsi+rdx]; add rax, 1',              {2: None}, {2: (1, 0)}),
   ('same movzx twice',           'movzx edx, cl; movzx ebx, cl; mov [rsi+rbx], rax; mov rax, [rsi+rdx]; add rax, 1', {3: (2, 0)}, {3: (2, 0)}),
   ('movzx of a counter',         'movzx edx, cl; mov rax, [rsi+rdx*8]; add rax, 1; mov [rsi+rdx*8+8], rax; add ecx, 1', {1: None}, {1: None}),
   ('mov r32 is not mov r64',     'mov edx, ecx; mov [rsi+rcx], rax; mov rax, [rsi+rdx]; add rax, 1',               {2: None}, {2: (1, 0)}),
   ('add cl is not add rcx',      'mov [rsi+rcx+1], rax; add cl, 1; mov rax, [rsi+rcx]; add rax, 1',                {2: None}, {2: None}),
   ('add ecx is not add rcx',     'mov [rsi+rcx+1], rax; mov rdx, rcx; add edx, 1; mov rax, [rsi+rdx]; add rcx, rbx', {3: None}, {3: None}),
   # 8- and 16-bit writes of an immediate
   ('mov cl, imm: every iteration', 'mov cl, 3; mov rax, [rsi+rcx*8]; add rax, 1; mov [rsi+rcx*8], rax',            {1: (3, 1)}, {1: (3, 1)}),
   ('mov r8b, imm: every iteration', 'mov r8b, 0xa; mov rax, [rsi+r8*8]; add rax, 1; mov [rsi+r8*8], rax',          {1: (3, 1)}, {1: (3, 1)}),
   ('mov cx, imm: every iteration', 'mov cx, 0x1234; mov rax, [rsi+rcx*8]; add rax, 1; mov [rsi+rcx*8], rax',       {1: (3, 1)}, {1: (3, 1)}),
   ('mov ch, imm: every iteration', 'mov ch, 3; mov rax, [rsi+rcx*8]; add rax, 1; mov [rsi+rcx*8], rax',            {1: (3, 1)}, None),
   ('mov cl and ch: every iteration', 'mov cl, 3; mov ch, 4; mov rax, [rsi+rcx*8]; add rax, 1; mov [rsi+rcx*8], rax', {2: (4, 1)}, None),
   ('mov cl, imm twice',          'mov cl, 3; mov [rsi+rcx], rax; mov cl, 3; mov rax, [rsi+rcx]; add rax, 1',       {3: (1, 0)}, {3: (1, 0)}),
   ('mov cl, other constant',     'mov cl, 3; mov [rsi+rcx], rax; mov cl, 4; mov rax, [rsi+rcx]; add rax, 1',       {3: None}, {3: (1, 0)}),
   ('mov cl and back',            'mov cl, 3; mov [rsi+rcx], rax; mov cl, 4; mov rbx, [rsi+rcx]; mov cl, 3; mov rax, [rsi+rcx]; add rax, 1', {3: None, 5: (1, 0)}, None),
   ('mov ch is not mov cl',       'mov cl, 3; mov [rsi+rcx], rax; mov rcx, rbx; mov ch, 3; mov rax, [rsi+rcx]; mov rcx, rbx', {4: None}, None),
   ('mov cx = mov cl + mov ch',   'mov rcx, rbx; mov cx, 0x403; mov [rsi+rcx], rax; mov rcx, rbx; mov cl, 3; mov ch, 4; mov rax, [rsi+rcx]', {6: (2, 0)}, None),
   ('mov cl, imm: other value below', 'mov cl, 3; mov [rsi+rcx], rax; mov rcx, rbx; mov cl, 3; mov rax, [rsi+rcx]; imul rbx, rbx', {4: None}, {4: None}),
   ('mov cl, imm: changed between', 'mov cl, 3; mov [rsi+rcx], rax; add rcx, 256; mov cl, 3; mov rax, [rsi+rcx]',   {4: None}, {4: None}),
   ('mov cl, dl is unknown',      'mov [rsi+rcx], rax; mov cl, dl; mov rax, [rsi+rcx]; add rax, 1',                 {2: None}, {2: (0, 0)}),
   ('tensorflow_s1_2385',         'mov rdx, [r13+rcx*8+0x18]; add qword ptr [rdx], 1; mov [rax+rcx*8+0x18], rdx; mov cl, 3; cmp rcx, r12', {0: None, 1: (1, 1)}, {0: None, 1: (1, 1)}),
   ('tensorflow_s3_2306',         'mov r11, [rdi+r8*8]; add qword ptr [r11], 1; mov [rsi+r8*8], r11; mov r8b, 0xa; mov rdx, [rbp+0x10]; cmp rdx, 0xa',
                                  {0: None, 1: (1, 1), 4: None}, {0: None, 1: (1, 1), 4: None}),
   ('lea r32',                    'lea edx, [rcx+1]; mov [rsi+rcx+1], rax; mov rax, [rsi+rdx]; add rcx, rbx',       {2: None}, {2: None}),
   ('lea r32, both 32-bit',       'mov ecx, ebx; lea edx, [rcx+1]; mov [rsi+rcx+1], rax; mov rax, [rsi+rdx]; add rbx, rbp', {3: (2, 0)}, {3: None}),
   ('zero idiom',                 'mov [rsi+rcx], rax; xor ecx, ecx; mov rax, [rsi+rcx]; mov rcx, [rbx]',           {2: None, 3: None}, None),
   ('zero index',                 'xor ecx, ecx; mov [rsi+rcx*8+8], rax; mov rax, [rsi+8]; add rax, 1',             {2: (1, 0)}, {2: None}),
   ('push m (no displacement)',   'push qword ptr [rsi]; pop rax; push qword ptr [rsi]; pop rbx',                   {0: None, 1: (0, 0), 2: None, 3: (2, 0)}, None),
   ('inside a wider store',       'movups [rsi], xmm0; lea rdi, [rsi+8]; mov eax, [rdi]',                           {2: (0, 0)}, {2: None}),
   ('wider store across [rsp]',   'movups [rsp-8], xmm0; mov eax, [rsp]',                                           {1: (0, 0)}, {1: (0, 0)}),
   ('vector chain, moving',       'movups xmm0, [rdi]; paddd xmm0, xmm1; movups [rdi+16], xmm0; add rdi, 16',       {0: (2, 1)}, {0: None}),
   ('read-modify-write, moving',  'add [rdi], rax; add rax, [rdi-8]; add rdi, 8',                                   {0: None, 1: (0, 1)}, {0: None, 1: None}),
]

def assemble(code):
   with tempfile.TemporaryDirectory() as d:
      open(d + '/a.s', 'w').write('.intel_syntax noprefix\n' + code.replace(';', '\n') + '\ndec r15\n')
      subprocess.run(['as', d + '/a.s', '-o', d + '/a.o'], check=True)
      subprocess.run(['objcopy', '-O', 'binary', '-j', '.text', d + '/a.o', d + '/a.bin'], check=True)
      return open(d + '/a.bin', 'rb').read().hex().upper()

def matches(hexCode, cfg):
   log = []; instructions = []
   storeOf = lambda sbe: sbe and (sbe.uops[0].prop.instr, sbe.uops[0].instrI.rnd)
   class LoggingRenamer(uiCA.Renamer):
      def cycle(self):
         uops = super().cycle()
         log.extend((u.prop.instr, u.instrI.rnd, storeOf(u.storeBufferEntry)) for f in uops for u in f.getUnfusedUops()
                    if u.prop.isLoadUop and u.prop.memAddr is not None)
         return uops
   original, uiCA.Renamer = uiCA.Renamer, LoggingRenamer
   getInstructions = uiCA.getInstructions
   uiCA.getInstructions = lambda *a, **k: instructions.extend(getInstructions(*a, **k)) or instructions
   try:
      with contextlib.redirect_stdout(io.StringIO()):
         uiCA.runSimulation(xed.disasHex(hexCode, chip=cfg.XEDName), cfg, 0, 'diff', False, False, False, 12, 200)
   finally:
      uiCA.Renamer, uiCA.getInstructions = original, getInstructions
   no = {id(instr): i for i, instr in enumerate(instructions)}
   return {no[id(instr)]: store and (no[id(store[0])], rnd - store[1]) for instr, rnd, store in log if rnd == 10}

def main():
   failed = n = 0
   code = {name: assemble(c) for name, c, _, _ in T}
   for cpu in ('ICX', 'ADL-P', 'ADL-E', 'ZEN3', 'SKL'):
      cfg = MicroArchConfigs[cpu]
      for canonical in (False, True):
         cfg.canonicalAddresses = canonical; cfg.memRenamingRulesForAll = False
         cfg.canonicalMatchRenamed = True
         for name, _, new, old in T:
            expected = new if canonical else old
            if (expected is None) or (cpu == 'SKL' and ('wider store' in name or name.startswith('tensorflow'))):
               # (SKL: storeForwardOverlap and loadValueNumbering are off)
               continue
            got = matches(code[name], cfg); n += 1
            if got != expected:
               failed += 1
               print('FAILED %s canonicalAddresses=%s %s: %s, expected %s' % (cpu, canonical, name, got, expected))
   print('%d checks, %d failed' % (n, failed))
   return failed

if __name__ == '__main__':
   sys.exit(1 if main() else 0)
