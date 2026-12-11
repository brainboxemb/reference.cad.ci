# Independent publication lifecycle

Consumer output design; see the current plan for implementation status. See [output architecture](outputs.md) for physical paths, manifests and ownership. All MAIN/TEST/DEV/EXP scopes are supported. TEST is a generated review scope, not necessarily a source branch.

## Event paths

| Event | BUILD | DOC | PAGES | LOG |
|---|---|---|---|---|
| Draft PR | Focused or required checks, artifact only | Optional read-only verification | Read-only preview if selected | Record attempt |
| Ready PR | Required exact candidate qualification, artifact only | Read-only as applicable | Read-only as applicable | Record attempt |
| Permanent product change | Qualify or prove allowed reuse; publish matching BUILD | Refresh from explicit inputs | Refresh matching scope independently | Record each attempt |
| Permanent docs-only change | Preserve accepted BUILD | Refresh controlled source projection | Render matching DOC | Record each attempt |
| Style-only change | No product build | Reuse unchanged DOC if compatible | Render and verify | Record attempt |
| Authorized TEST review | Promote exact successful candidate artifact | Project matching review source/evidence | Render review scope | Record attempts |
| Failed/cancelled/stale run | No accepted replacement | No failed replacement | No failed replacement | Retain final outcome and available records |

These are separate operations, not a forced chain. The owner-approved policy decides when dispatch is automatic versus explicit. PR code never writes accepted refs. Trusted publication uses reviewed stable entrypoints and validated immutable inputs; a compatible renderer may be selected explicitly, never silently.

```mermaid
flowchart TD
    A[Authorized output request] --> I[Resolve exact inputs and expected target ref]
    I --> V{Validate scope, identity and required evidence}
    V -->|Reject| F[Log rejection; preserve accepted ref]
    V -->|Accept| S[Stage only requested output]
    S --> T{Verify staged files and manifest}
    T -->|Fail| F
    T -->|Pass| C{Target and required source refs still match?}
    C -->|No| R[Reject stale request or bounded safe retry]
    C -->|Yes| P[Compare-and-swap generated ref]
    P --> E[Record publication receipt]
```

No scope is substituted if absent. Concurrent writes to separate build/doc scope refs are independent. Shared gh-pages updates preserve unrelated routes and assets; validate against the observed target and retry only by rebuilding the merge of scope trees, not by rerunning CAD. LOG append does not require accepted product output and follows its own concurrency policy.

## Stale and partial data

A changed project may be rebuilt independently if qualified selection permits it. Preserve unaffected projects with their original evidence identities; scope manifest must not falsely attribute them to the new source. DOC may display latest controlled text with old build evidence marked stale, or no build with explicit unavailable state. Pages must preserve these distinctions. Failure in DOC or Pages must not invalidate an already accepted BUILD. Accepted historical snapshots remain immutable. A failed rerun never deletes earlier accepted data.

## Open decisions

TEST authorization/retention, exact publication/ref protection setup, raw log long-term retention, compatibility migration from existing build branch layout, cross-scope route/asset assembly, and automatic dispatch policy require live acceptance before deployment. This document supersedes the earlier candidate of a single build branch; reconcile dependent PRs before integration.

## Local reference Pages

Reference-local Pages builds asynchronously on MAIN documentation/style changes, independently of CI Build. PR previews never write. On MAIN, the verified documentation artifact is published to the owned gh-pages tree with a source freshness check and a normal fast-forward push; GitHub's existing native branch-based Pages workflow deploys the published gh-pages revision; no second explicit deployment is scheduled. A newer source revision or competing publisher causes a stale request to fail. The reference currently publishes MAIN only; distributed multi-scope BUILD, DOC and PAGES policies remain separate work.
