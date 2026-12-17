"""
Performance Benchmark for Text Processing Pipeline.

Purpose:
    Verifies that unwrap_pdf, normalize, and detect_headings scale linearly O(N)
    without catastrophic polynomial bottlenecks (guarding against regressions like BUG-012).
"""

from __future__ import annotations

import time
from readgoblin.text.pipeline import get_default_pipeline
from readgoblin.text.normalize import split_paragraphs


SAMPLE_PAGE = """
1. Introduction

The interaction between radiation fields and artificial atoms in superconducting
circuits provides an ideal platform for exploring quantum electrodynamics in the
ultra-strong coupling regime. Recent advances in circuit fabrication have enabled
experimental parameters where the vacuum Rabi frequency approaches the cavity resonance.

$$\\hat{H} = \\hbar \\omega_r \\hat{a}^\\dagger \\hat{a} + \\frac{\\hbar \\omega_q}{2} \\hat{\\sigma}_z + \\hbar g (\\hat{a}^\\dagger + \\hat{a})(\\hat{\\sigma}_+ + \\hat{\\sigma}_-)$$

In this work, we present high-precision numerical simulations of the parity-conserving
transitions and demonstrate that non-demolition measurements can be achieved even in the
presence of moderate photon dissipation [1, 2].

2. Methodology

The Hamiltonian was diagonalized in a truncated Fock space with $N = 50$ photons.
All dissipative processes were modeled using the standard Lindblad master equation:
$$\\dot{\\rho} = -\\frac{i}{\\hbar}[\\hat{H}, \\rho] + \\kappa \\mathcal{D}[\\hat{a}]\\rho + \\gamma \\mathcal{D}[\\hat{\\sigma}_-]\\rho$$
The convergence of the steady-state Wigner function was verified across varying drive powers.
"""


def run_benchmark():
    pipeline = get_default_pipeline()
    page_counts = [10, 50, 150, 300]
    results = []

    print("Running Text Processing Pipeline Scaling Benchmark...")
    print(f"{'Pages':<10} | {'Chars':<12} | {'Unwrap (s)':<12} | {'Norm (s)':<12} | {'Headings (s)':<12} | {'Total (s)':<12} | {'Chars/s':<12}")
    print("-" * 88)

    for pages in page_counts:
        doc = "\n\n".join(SAMPLE_PAGE for _ in range(pages))
        char_count = len(doc)

        t0 = time.perf_counter()
        unwrapped = pipeline.unwrap_pdf(doc)
        t_unwrap = time.perf_counter() - t0

        t0 = time.perf_counter()
        normalized, _ = pipeline.normalize(unwrapped)
        t_norm = time.perf_counter() - t0

        paras = split_paragraphs(normalized)
        t0 = time.perf_counter()
        headings = pipeline.detect_headings(paras)
        t_heads = time.perf_counter() - t0

        t_total = t_unwrap + t_norm + t_heads
        throughput = char_count / max(t_total, 0.0001)

        print(f"{pages:<10} | {char_count:<12} | {t_unwrap:<12.4f} | {t_norm:<12.4f} | {t_heads:<12.4f} | {t_total:<12.4f} | {throughput:<12.1f}")
        results.append((pages, char_count, t_total))

    # Linearity check: throughput should not collapse as size scales by 30x
    base_rate = results[0][1] / results[0][2]
    large_rate = results[-1][1] / results[-1][2]
    ratio = large_rate / base_rate
    print("-" * 88)
    print(f"Throughput scaling retention: {ratio:.1%} (Linear if >= 30%)")
    assert ratio >= 0.30, f"Catastrophic scaling degradation detected: throughput dropped to {ratio:.1%}"
    print("Benchmark PASSED: Linear O(N) scaling confirmed!")


if __name__ == "__main__":
    run_benchmark()
