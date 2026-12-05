# Free Tools Setup — CK-NEXUS

Curated from the "free tools" list; this guide covers the **first 10** (security/release
evidence + immediate ops value). Install one at a time, verify, then expand.

## 0. Prerequisites
```bash
python3 --version   # >=3.11
pip install --upgrade pip
```

## 1. fail2ban (immediate: 370 failed logins already observed)
```bash
sudo apt-get update && sudo apt-get install -y fail2ban
sudo cp /etc/fail2ban/jail.conf /etc/fail2ban/jail.local
# edit jail.local: enable [sshd] with maxretry=5, bantime=1h
sudo systemctl enable --now fail2ban
sudo fail2ban-client status sshd
```
Evidence: `sudo fail2ban-client status sshd` shows banned IPs.

## 2. Uptime Kuma (dashboard + Telegram alerts)
```bash
docker run -d --name uptime-kuma -p 3001:3001 \
  -v uptime-kuma:/app/data --restart=always louislam/uptime-kuma:1
# open http://localhost:3001, add monitors for MCP/API/ports, set Telegram notify
```

## 3. OSV-Scanner (dependency CVEs, all transitive)
```bash
# install
curl -L https://github.com/google/osv-scanner/releases/latest/download/osv-scanner_linux_amd64 \
  -o /usr/local/bin/osv-scanner && chmod +x /usr/local/bin/osv-scanner
# scan
osv-scanner scan --lockfile=uv.lock
```
CI: add a job in `.github/workflows/ci.yml` (advisory first).

## 4. pip-audit (Python-specific)
```bash
pip install pip-audit
pip-audit -r requirements.txt 2>/dev/null || pip-audit
```

## 5. syft (SBOM)
```bash
curl -sSfL https://raw.githubusercontent.com/anchore/syft/main/install.sh | sh -s -- -b /usr/local/bin
syft . -o spdx-json > sbom.spdx.json
```
Attach `sbom.spdx.json` to every release.

## 6. cosign (sign release artifacts)
```bash
curl -LO https://github.com/sigstore/cosign/releases/latest/download/cosign-linux-amd64
sudo install cosign-linux-amd64 /usr/local/bin/cosign
cosign generate-key-pair   # creates cosign.key (keep secret) + cosign.pub
cosign sign-blob --key cosign.key sbom.spdx.json > sbom.spdx.json.sig
cosign verify-blob --key cosign.pub --signature sbom.spdx.json.sig sbom.spdx.json
```
Store `cosign.key` in GitHub Secrets (never in repo).

## 7. gitleaks (secrets in code/history)
```bash
# install
curl -sSfL https://github.com/gitleaks/gitleaks/releases/latest/download/gitleaks_linux_x64.tar.gz | tar xz
sudo install gitleaks /usr/local/bin/
gitleaks detect --source . --report-path gitleaks-report.json
```
CI: run on every PR (block on findings).

## 8. Schemathesis (auto API tests from OpenAPI)
```bash
pip install schemathesis
# if you have an OpenAPI spec:
schemathesis run http://localhost:8000/openapi.json
```

## 9. ast-grep + import-linter (structure guards)
```bash
pip install ast-grep-cli import-linter
ast-grep scan
# import-linter: add [tool.importlinter] to pyproject.toml with contracts
```

## 10. restic (encrypted backups)
```bash
sudo apt-get install -y restic
restic init --repo /backup/ck-nexus
restic backup . --exclude .git --exclude .venv
restic check
```

## CI integration (advisory first)
Add to `.github/workflows/ci.yml` as separate jobs with `continue-on-error: true`
for the first round, then flip to required once clean:
- osv-scanner
- pip-audit
- gitleaks
- syft (artifact upload)

## Rules
1. Install one tool at a time; verify before adding the next.
2. Read the tool's code before trusting third-party MCP/skills.
3. Never store tokens/keys in code or git history — scan with gitleaks first.
4. Free cloud tiers sleep or have quotas — keep critical ops on VMs we control.