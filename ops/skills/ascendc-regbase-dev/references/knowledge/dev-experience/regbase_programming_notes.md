# Regbase Programming Notes

This note distills the project’s common programming-model reminders for `ascend950 / regbase`. It is meant to stabilize design judgment, especially when code starts drifting toward membase habits.

## 1. Think In SPMD First

Regbase kernel work still runs in the Ascend C SPMD model:

- one kernel body executes on many cores
- each core identifies its slice by `GetBlockIdx()`
- host-side tiling and block routing decide what each core sees

If the design cannot explain the block split clearly, it is not ready for detailed API selection.

## 2. Regbase Is A Register-Centric Compute Style

The center of gravity in regbase is:

- `__VEC_SCOPE__`
- `RegTensor<T>`
- `MaskReg`
- `LoadDist` / `StoreDist`
- MicroAPI chains such as `Cast`, `Add`, `Mul`, `Abs`, `Div`

Use regbase when the design is naturally expressed as a tight local compute chain over register-shaped state.

## 3. Know The Boundary Against Membase

When the design starts depending on:

- `TPipe`
- `TQue`
- `LocalTensor` as the main compute state
- `DataCopyPad` as the central execution model

the implementation is moving toward membase habits. That does not automatically make the design wrong, but it does mean the branch assumption should be re-checked instead of silently mixed.

## 4. Half Precision Usually Implies A Wider Compute Stage

For fp16 or bf16 heavy paths, the practical rule is:

- load or unpack the narrow type
- promote into a wider compute representation when the math is sensitive
- keep summaries local in fp32 when the post-process depends on them
- only cast back once the stable result is ready

This is a design choice, not a cosmetic optimization.

## 5. TilingData And TilingKey Are Part Of The Programming Model

Treat tiling structures as a first-class contract:

- host computes the tiling packet
- kernel reads it explicitly
- `TILING_KEY_IS()` selects the route

Do not leave dtype route, branch route, or reduction strategy implicit if they can be expressed in `TilingKey` and a stable tiling struct.

## Related Documents

- [[process_memory_cards]]
- [[requirements_analysis_patterns]]
- [[../patterns/regbase_operator_patterns]]
- [[../patterns/kernel_design_patterns]]
- [[../api/regbase_api_reference]]
- [[../pitfalls/regbase_vs_membase_confusions]]
