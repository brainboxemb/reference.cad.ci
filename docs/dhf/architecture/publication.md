# Publication scopes

All four supported; TEST is a generated scope, not necessarily a source branch. The separate test repository is an isolated consumer, not this scope.

| Scope | Build branch path | Site route |
|---|---|---|
| MAIN | main/ | / |
| TEST | test/ | /test/ |
| DEV | dev/ | /dev/ |
| EXP | exp/ | /exp/ |

Each scope records exact source SHA, source ref, qualification identity, build plan and status. Never substitute a different scope silently. Failures preserve last accepted output; concurrent publication must not overwrite unrelated scopes. Bootstrap absence must be explicit. PR qualification does not publish. TEST publication is separately authorized and bound to the exact candidate; retention/authorization details pending. Assemble each scope from matching source/evidence, verify paths and assets, publish only verified output. Use build and gh-pages generated branches; do not treat them as normal source.

Acceptance includes isolated failed builds, branch creation/removal, stale candidate, relative links, source provenance and concurrent publication.
