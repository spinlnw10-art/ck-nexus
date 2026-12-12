# CK-NEXUS Termux Runtime Profile

## Purpose

Termux is a supported local development and orchestration host, not a replacement
for the Linux production execution boundary. The launcher detects Termux using
Android Python, the Termux PREFIX, or TERMUX_VERSION. It does not rely on the
generic platform string from sysconfig, which may report Linux on Android.

## Install and start

Install uv in Termux, then run:

    ./start_unified.sh

The Termux path uses the locked base dependency set and skips native or optional
packages that are not required for the local SQLite/API profile: cryptography, cffi,
asyncpg, uvloop, httptools, and watchfiles. Existing extras are preserved because the
sync is inexact. Install uvloop/httptools/watchfiles or PostgreSQL/crypto extras only
on a host where their native wheels and platform support are verified. If uv is
unavailable, startup stops with an actionable error instead of falling back to a
source build that is known to be unreliable on Android.

## Capability boundaries

| Capability | Termux | Linux staging/production |
|---|---|---|
| API, local orchestration, SQLite, file workflows | Supported subject to installed dependencies | Supported |
| PostgreSQL runtime binding | Not included in the Termux base profile | Supported with asyncpg |
| Read-only repository analysis and agent planning | Supported | Supported |
| Encrypted credential vault (Fernet) | Disabled unless cryptography is installed | Supported with cryptography |
| Ed25519 OMNI signing and proof verification | Proof verification unavailable without cryptography; signing depends on the injected key provider | Supported with cryptography |
| Linux namespaces, chroot and seccomp sandbox | Not a supported execution backend | Requires host capabilities and tests |
| Uvicorn native accelerators (uvloop/httptools/watchfiles) | Uses asyncio/h11 fallback | Optional performance extras |
| Delegated cgroup v2 enforcement | Not assumed available | Requires writable delegated cpu, memory, pids controllers and enabled subtree controllers |
| Production execution | Prohibited | Still requires all release gates and independent approval |

No pure-Python or weaker cryptographic substitute is introduced. If the crypto package
is absent, importing the application remains possible, but an Ed25519 verification
operation raises an explicit OmniCryptoUnavailable error. Credential-vault setup
continues to fail closed with CredentialVaultError.

## Sandbox readiness

CgroupV2Manager.health() now reports both controllers available to the delegated
root (cgroup.controllers) and controllers enabled for child cgroups
(cgroup.subtree_control). A cgroup is ready only when cpu, memory, and pids are
available, enabled, and writable. Permission-denied metadata probes report
unavailable rather than crashing the application.

A healthy Termux API process does not imply sandbox readiness. Keep execution
fail-closed and route isolated code execution to a separately verified Linux runner.

## Startup readiness

The unified launcher reconciles dependencies on every start, launches the server,
waits for /health/ready, exits if the process dies or readiness times out, and
keeps the server in the foreground with signal cleanup. HTTP 200 alone is not enough:
the response must explicitly contain ready: true.