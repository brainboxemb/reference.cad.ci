# Lightweight reference development

Owner decision: both reference repositories use ordinary issue-to-main PR development rather than requiring DEV promotion. Reference-local CI triggers only for main PRs/pushes and manual dispatch. The integrated consumer workflow template and branch policy remain unchanged. Preserve existing dev/exp refs. This replaces the earlier bootstrap/promotion sequence without weakening qualification or owner authorization. Main becomes the default reference branch for independent acceptance.

Retargeting a pull request does not trigger the default pull_request activity set. Qualify the exact candidate after retargeting by a source synchronization event; never reuse an earlier qualification for a changed head.
