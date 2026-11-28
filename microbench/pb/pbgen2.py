#!/usr/bin/env python3
"""pbgen2.py OUT.json: second probe batch of round 12: which address forms take the extra load cycle."""
import json, sys
P = []; D = ["dec rcx", "jnz .L"]
def add(n, *b): P.append(dict(name=n, set="adr", body=list(b) + D, pre=[], pad=0))
add("u_i1", "mov rax, qword ptr [rdi+rax]"); add("u_i2", "mov rax, qword ptr [rdi+rax*2]"); add("u_i4", "mov rax, qword ptr [rdi+rax*4]"); add("u_i8", "mov rax, qword ptr [rdi+rax*8]")
add("u_b", "add rax, rdi", "mov rax, qword ptr [rax]"); add("u_bd", "add rax, rdi", "mov rax, qword ptr [rax+8]"); add("u_bd32", "add rax, rdi", "mov rax, qword ptr [rax+0x1000]")
add("u_b_fi8", "add rax, rdi", "mov rax, qword ptr [rax+r13*8]"); add("u_b_fi1", "add rax, rdi", "mov rax, qword ptr [rax+r13]"); add("u_b_fi1d", "add rax, rdi", "mov rax, qword ptr [rax+r13+8]")
add("u_i1d", "mov rax, qword ptr [rdi+rax+8]"); add("u_i1d32", "mov rax, qword ptr [rdi+rax+0x1000]"); add("u_i2d", "mov rax, qword ptr [rdi+rax*2+8]")
add("u_sxd_i1", "movsxd rax, dword ptr [rdi+rax]"); add("u_sxd_i4", "movsxd rax, dword ptr [rdi+rax*4]"); add("u_sx8_i1", "movsx eax, byte ptr [rdi+rax]"); add("u_sx8_i1d", "movsx eax, byte ptr [rdi+rax+5]")
add("u_zx16_i1", "movzx eax, word ptr [rdi+rax]"); add("u_zx16_i2", "movzx eax, word ptr [rdi+rax*2]"); add("u_m32_i1", "mov eax, dword ptr [rdi+rax]"); add("u_m32_i4", "mov eax, dword ptr [rdi+rax*4]")
add("u_vq_i1", "vmovq xmm0, qword ptr [rdi+rax]", "vmovq rax, xmm0"); add("u_vq_i8", "vmovq xmm0, qword ptr [rdi+rax*8]", "vmovq rax, xmm0"); add("u_vq_i1d", "vmovq xmm0, qword ptr [rdi+rax+8]", "vmovq rax, xmm0")
add("u_vx_i1", "vmovdqu xmm0, xmmword ptr [rdi+rax]", "vmovq rax, xmm0"); add("u_vx_i8", "vmovdqu xmm0, xmmword ptr [rdi+rax*8]", "vmovq rax, xmm0")
add("u_vy_i1", "vmovdqu ymm0, ymmword ptr [rdi+rax]", "vmovq rax, xmm0"); add("u_vy_i8", "vmovdqu ymm0, ymmword ptr [rdi+rax*8]", "vmovq rax, xmm0")
add("u_vop_i1", "vpaddq xmm0, xmm12, xmmword ptr [rdi+rax]", "vmovq rax, xmm0"); add("u_vop_i8", "vpaddq xmm0, xmm12, xmmword ptr [rdi+rax*8]", "vmovq rax, xmm0")
for p in P[-2:]: p["pre"] = ["vpxor xmm12, xmm12, xmm12"]
add("u_pop_i1", "popcnt rax, qword ptr [rdi+rax]"); add("u_pop_i8", "popcnt rax, qword ptr [rdi+rax*8]"); add("u_imul_i1", "imul rax, qword ptr [rdi+rax]"); add("u_imul_i8", "imul rax, qword ptr [rdi+rax*8]")
add("u_rmw_i8", "add rax, r13", "add qword ptr [rsi+rax*8], r14"); add("u_st_ld_i8", "mov qword ptr [rsi+rax*8], rax", "mov rax, qword ptr [rsi+rax*8]"); add("u_st_ld_i1", "mov qword ptr [rsi+rax], rax", "mov rax, qword ptr [rsi+rax]")
add("u_st_ld_b", "mov qword ptr [rsi], rax", "mov rax, qword ptr [rsi]"); add("u_st_ld_fi8", "mov qword ptr [rsi+r13*8], rax", "mov rax, qword ptr [rsi+r13*8]"); add("u_st_ld_fi1d", "mov qword ptr [rsi+r13+8], rax", "mov rax, qword ptr [rsi+r13+8]")
add("u_st_add_ld_fi8", "mov qword ptr [rsi+r13*8], rax", "add rax, qword ptr [rsi+r13*8]"); add("u_st_add_ld_b", "mov qword ptr [rsi], rax", "add rax, qword ptr [rsi]")
json.dump(P, open(sys.argv[1], "w"), indent=0); print(len(P))
