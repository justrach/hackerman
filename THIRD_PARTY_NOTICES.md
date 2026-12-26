# Third-party notices

These notices cover upstream material included in Interleave. Each project’s full license is reproduced verbatim in [licenses/](licenses/).

## Fire

Copyright (c) 2026 Fire contributors

The [process support patch](bridge/fire-proc.patch) contains excerpts from [Fire at `48b8861`](https://github.com/justrach/firelang/tree/48b8861f8678e4a83241073a393de05491983d67), the version used by the [bridge build](bridge/build.sh). The patch adds checked process support for the bridge.

[Fire MIT license](licenses/Fire-MIT.txt) · [Upstream license](https://github.com/justrach/firelang/blob/48b8861f8678e4a83241073a393de05491983d67/LICENSE)

## nanoharness

Copyright (C) 2026 Standard Harness Pte. Ltd., Rach Pradhan and Yu Xi Lim, each as to the original Harness contributions it or they own.

The [nanoharness demo](projects/fetch-nanoharness.sh) starts from [`e97359b`](https://github.com/justrach/nanoharness/tree/e97359b5bcbf172b8f0666a01222a2a924689304), immediately before the upstream fix. Interleave recorded these changes on 23 December 2026.

- The 12 patches named `n1-*.patch`, `h1-*.patch` and `d4-*.patch` in [results/](results/) contain proposed changes to `crates/rpc/src/device_room.rs`. [n1-test.patch](results/n1-test.patch) also changes `crates/rpc/tests/device_room.rs`.
- The `NAIVE` patch in [calibrate_nanoharness.py](round/calibrate_nanoharness.py) includes an excerpt from the same RPC implementation and changes how it sends messages to a full queue.
- [nanoharness_hidden.rs](round/nanoharness_hidden.rs) adapts the regression test from the [upstream fix at `c60aa47`](https://github.com/justrach/nanoharness/commit/c60aa4736802399dcdc00c69ec92178fb887c077) into four checks for the judge.

The included Harness license contains additional terms for covered companies and reserved commercial and cloud rights. Both revisions carry the same license.

[Full modified Harness AGPLv3 license](licenses/nanoharness-LICENSE.txt) · [Upstream license](https://github.com/justrach/nanoharness/blob/e97359b5bcbf172b8f0666a01222a2a924689304/LICENSE) · [Upstream third-party notices](https://github.com/justrach/nanoharness/blob/e97359b5bcbf172b8f0666a01222a2a924689304/THIRD_PARTY_NOTICES.md)
