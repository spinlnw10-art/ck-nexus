# CK-NEXUS Development and Independent Review Sign-off

**Record type:** Candidate-specific record  
**Repository:** spinlnw10-art/ck-nexus  
**Pull request:** https://github.com/spinlnw10-art/ck-nexus/pull/449  
**Status:** TEMPLATE — NOT AN APPROVAL OR RELEASE AUTHORIZATION

Complete a new copy for each candidate. Never reuse a sign-off after the candidate commit or PR diff changes. Use full 40-character commit IDs and ISO 8601 UTC dates.

## 1. Candidate identity

| Field | Value |
|---|---|
| Review record ID | CKNEXUS-REVIEW-________________ |
| Repository | spinlnw10-art/ck-nexus |
| PR | https://github.com/spinlnw10-art/ck-nexus/pull/449 |
| Base branch / SHA | main / ________________________________________ |
| Candidate branch | feature/evolution-factory-controller-v1 |
| Candidate commit SHA | ________________________________________ |
| Exact PR diff SHA-256 | ________________________________________________ |
| Captured at (UTC) | ____________________________ |
| PR state | DRAFT / READY FOR REVIEW / CLOSED |

Candidate SHA and diff digest must be captured from GitHub at review time. Any change to either invalidates this record and requires a fresh review.

## 2. Developer declaration

| Field | Value |
|---|---|
| GitHub account | spinlnw10-art |
| Signed name | Somchok Naunnin |
| GitHub ID | spinlnw10-art |
| Declaration date (UTC) | ____________________________ |
| Signature / approved identity record | ________________________________________ |

I certify that I am responsible for the development work identified by the exact candidate SHA above, that material changes and known limitations have been disclosed, and that this declaration is not an independent review or release authorization.

### Additional contributors — verify before attribution

| GitHub account | Role / contribution | Verified against GitHub evidence? |
|---|---|---|
| dlikemobile26 | Patch contributor referenced in prior audit records | YES / NO — evidence: ____________________ |
| toyotati1203-beep | Collaborator | YES / NO — evidence: ____________________ |

Do not treat account membership as proof of authorship. Confirm each contribution using commit authorship, PR activity, or other auditable repository evidence.

## 3. Independent reviewer declaration

| Field | Value |
|---|---|
| Reviewer name | Attapol Thongsongkaew |
| Organization / entity | ________________________________________ |
| GitHub ID | ________________________________________ |
| Allow-listed Ed25519 reviewer key ID (must equal GitHub ID) | ________________________________________ |
| Review performed on a separate trusted device | YES / NO |
| Declaration date (UTC) | ____________________________ |

I certify that I independently obtained and examined the exact candidate diff identified in Section 1, considered the evidence in Section 4, disclosed conflicts of interest, and did not use the developer's private signing key or the CK-NEXUS host's signing environment.

### Review outcome — select exactly one

- [ ] APPROVED — no blocking issue remains; eligible for the controller's VERIFIED attestation.
- [ ] APPROVED WITH CONDITIONS — not eligible to pass the current VERIFY gate. Close every condition and obtain a fresh review/signature against the new candidate.
- [ ] REQUEST CHANGES — not approved; changes and a fresh review are required.
- [ ] REJECTED — not approved; do not advance to RELEASE.

**Comments / findings:**

____________________________________________________________________

**Outstanding conditions or issues:**

____________________________________________________________________

**Reviewer human signature / signature record:** ________________________________________  
**Date (UTC):** ____________________________

### Machine-verifiable independent attestation

The controller does not trust a handwritten name, checkbox, GitHub review label, or unsigned JSON as proof of independent review. For APPROVED only, the reviewer must run scripts/evolution_verifier.py on a separate trusted device and sign the exact run ID, candidate SHA, and SHA-256 digest of the reviewed PR diff. The private key stays on that device; only the public key may be registered in the protected verifier-key configuration.

The current signer emits result=VERIFIED. Therefore only APPROVED maps to a passing VERIFY attestation. The other three outcomes must not produce a passing attestation. The signed attestation includes the review record ID, reviewer name, organization/entity, reviewer GitHub login, APPROVED outcome, SHA-256 of the completed sign-off form, SHA-256 of reviewer notes, run ID, candidate SHA, and exact diff digest. The completed form itself must be supplied to the signer; only its digest is stored in the controller evidence. The reviewer GitHub login must match the allow-listed key ID. Before registering a public key, the repository owner/administrator must independently verify that the key belongs to the named reviewer and that the reviewer controls the stated GitHub account; the signed name is an assertion, not proof of legal identity. The attestation expires, is single-use, and is bound to the run, candidate SHA, and exact diff digest.

## 4. Evidence and verification record

| Evidence | Reference / result |
|---|---|
| Reviewed commit | ________________________________________ |
| Reviewed PR | https://github.com/spinlnw10-art/ck-nexus/pull/449 |
| Exact PR diff SHA-256 | ________________________________________________ |
| CI workflow run IDs and conclusions | ________________________________________ |
| Required checks on exact candidate SHA | test / preflight / attack-regression / Block deleted files |
| Test evidence (command, run, result) | ________________________________________ |
| Security review evidence | ________________________________________ |
| Resolved review threads | ________ / ________ |
| Open review threads | ________ |
| Outstanding issues | ________________________________________ |
| VERIFY run ID | ________________________________________ |
| Reviewer key ID / attestation evidence digest | ________________________________________ |

Evidence must be current and tied to the exact candidate SHA. A green test result alone does not prove that the application is operational. Record runtime and end-to-end evidence separately, including what was actually exercised and what remains disabled or unconfigured.

## 5. Final release authorization — separate decision

| Field | Value |
|---|---|
| Release authorized by (owner) | ________________________________________ |
| Owner GitHub ID / allow-listed key ID | ________________________________________ |
| Authorization record ID | CKNEXUS-RELEASE-________________ |
| Authorization date (UTC) | ____________________________ |
| Exact release tag / commit SHA | ________________________________________ |
| Q10–Q16 evidence reference / digest | ________________________________________ |
| Owner Ed25519 attestation reference | ________________________________________ |
| Release decision | NOT AUTHORIZED / AUTHORIZED |

I authorize release of only the exact release subject recorded above, after all required release evidence is current and accepted. The owner must sign a separate Ed25519 authorization bound to the run ID, exact release subject SHA, and canonical Q10–Q16 evidence digest using an allow-listed owner key. A checkbox, typed name, or owner_approval boolean is not sufficient. The owner public key must be provisioned through the protected CKNEXUS_EVOLUTION_OWNER_KEYS_JSON configuration. This does not grant blanket permission for future commits, automatic merge, automatic deployment, or unrelated production changes.

**Owner signature / approval record:** ________________________________________

## 6. CK-NEXUS enforcement mapping and current boundary

| Human sign-off section | CK-NEXUS enforcement |
|---|---|
| Candidate identity | Candidate commit SHA and exact PR diff SHA-256 are bound into the run and reviewer attestation |
| Developer declaration | GitHub commit/PR attribution is evidence; the current controller does not cryptographically sign this human declaration |
| Independent reviewer | Ed25519 allow-listed reviewer key; reviewer identity must differ from authenticated run creator; one-time nonce and expiry are enforced |
| Evidence | Stage evidence is SHA-bound and revalidated before later transitions; PR checks must succeed on the exact candidate SHA |
| Release authorization | Separate RELEASE stage requires an allow-listed Ed25519 owner attestation bound to the exact release subject and current Q10–Q16 PASS evidence |

**Current project boundary (last verified PR status):** PR #449 is Draft and unmerged. Signed VERIFY code is implemented and locally tested, but live creator identity configuration and the independent reviewer's public-key registration are still required. No independent reviewer attestation has been recorded for this candidate. Provider execution, MCP Gateway & Registry activation, and complete end-to-end runtime remain unproven or inactive. This template does not authorize merge, deployment, or production mutation.

## 7. Re-review and invalidation rules

1. Any code change, new commit, rebase, force-push, changed PR diff, or changed release subject requires fresh candidate identity and review evidence.
2. The reviewer must independently fetch the diff from GitHub and sign its exact digest; do not rely only on a developer-supplied diff file.
3. Never transfer or store reviewer private keys on the CK-NEXUS host, in Git, CI secrets, chat, or PR comments.
4. A reviewer must not approve their own work or use the same authenticated identity/key as the run creator.
5. Conditions, requested changes, rejected reviews, expired attestations, replayed nonces, missing checks, and tampered evidence cannot advance VERIFY.
6. VERIFY is not RELEASE. RELEASE is not permission to merge or deploy unless the separate release contract and explicit owner action authorize those operations.
