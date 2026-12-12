# Rebuilding fow_rust with the ADR 0069 ports

Source = rust/fow_rust at commit dff4ecd, plus docs/results/2026-12-08-opp-model-stage1/rust/score_top_k.patch,
(rust/lib.rs.diff here = dff4ecd -> ported lib.rs: score_top_k patch + retain_indices + mod risk) and rust/risk.rs here (king_hang_table).
Build (cloud VM, Python 3.14 venv with maturin 1.16 + ziglang):

    maturin build --release --zig --compatibility manylinux_2_28 --features pyo3/abi3-py311 -i python3.14

Without the two ports the same command rebuilds a library of the same size as the shipped one
(2,069,272 bytes; bytes differ only in build metadata), needing GLIBC 2.28 like the shipped one.
