# 7. Deployment View

> The runtime infrastructure and what runs where. This section carries the
> mandatory target-architecture statement from the technical report, so make it
> concrete: nodes, processes, and what crosses a network boundary.

## 7.1 Target architecture (mandatory)

> State which of the three the project is deployable in, and argue it:
>
> - **a) On-premise** — on the organisation's own infrastructure and
>   administration.
> - **b) Air-gapped** — no external network connection at runtime.
> - **c) Sovereign Swiss cloud** — operated in Switzerland, under Swiss
>   jurisdiction, with Swiss data residency.

**TODO** — chosen target: `a | b | c`, because `...`

## 7.2 Infrastructure

> *Diagram:* add the deployment view as `../diagrams/07-deployment.png` and
> embed it here with `![Deployment view](../diagrams/07-deployment.png)`.

| Node | Runs | Requirements | Notes |
| --- | --- | --- | --- |
| **TODO** | | GPU / RAM / disk | |

## 7.3 Dependencies: build time vs. runtime

> Separate these explicitly — it is what makes the air-gapped claim checkable.
> Anything that must be reachable at runtime is a constraint on deployment;
> anything needed only to build can be vendored beforehand.

| Dependency | Build time | Runtime | Self-hostable | Licence |
| --- | --- | --- | --- | --- |
| Apertus v1.5 weights / endpoint | | ✅ | ✅ | **TODO** |
| ASR model | | | | **TODO** |
| Source corpus / index | | | | **TODO** |
| **TODO** | | | | |

---

[← 6. Runtime View](06-runtime-view.md) · [Overview](README.md) · [8. Cross-cutting Concepts →](08-crosscutting-concepts.md)
