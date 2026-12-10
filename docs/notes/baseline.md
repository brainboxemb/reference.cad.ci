# Initial baseline audit — 2026-12-10

| Repository | Lane | root ci.yml lines | workflows | Hugo |
|---|---|---:|---:|---|
| lib.py.solidcraft.forge | main | 40 | 6 | yes |
| 2026-011-02.cad.solidcraft | main | 30 | 4 | yes |
| template.cad.library | main | 38 | 6 | yes |
| template.cad.tool-project | main | absent | 2 | no |
| 2026-011-04.cad.cbpf.catalog | dev | 39 | 4 | yes |
| lib.py.cad.cbpf | dev | 6 | 8 | yes |
| tool.rs.cbpf.remote | dev | 155 | 2 | no |

Pinned source tree inventory:
- [SCPF](https://github.com/brainboxemb/lib.py.solidcraft.forge/tree/92a32a8d08ae7dd50579a19f72edfaf21c3ce5f9)
- [Legacy catalog](https://github.com/brainboxemb/2026-011-02.cad.solidcraft/tree/02cda9b13966053e248c0cd2316a713636918cd5)
- [Library template](https://github.com/brainboxemb/template.cad.library/tree/e701bf0a9cba61fb7f29e6d996478bb908446f21)
- [Tool template](https://github.com/brainboxemb/template.cad.tool-project/tree/1ffdc12b1f03adfd2a79476f8e663f3b6ed002fc)

SCPF and template have same module structure; merge and cleanup ownership is already separate. Legacy catalog and SCPF cleanup workflow blob b0784c4bf4faad51c76fbc2ff7ecf87faa3296d4 is identical. Catalog CSS directory equals legacy catalog. SCPF and CBPF differ. Remote has no site or independent merge/cleanup workflows; CBPF uses separate current/history/shared site. SCPF has inline shell programs in existing workflows; do not copy them blindly. SCPF cleanup service deletes by name without binding exact head; qualify fixes before enabling. These are inspection findings, not complete audits.

Shared authorities: [portfolio meta](https://github.com/brainboxemb/brainboxemb.meta), [CAD meta](https://github.com/brainboxemb/meta.cad.solidcraft). Reconcile their light/integrated model and template-first policy. User requests common behavior for three active consumers; do not modify those repositories until reference and applicable templates qualify.
