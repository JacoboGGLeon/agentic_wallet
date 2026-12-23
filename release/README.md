# Wallet 1.5.0 promotion

The reviewed [manifest](wallet-1.5.0.json) identifies the original [quality run](https://github.com/JacoboGGLeon/agentic_wallet/actions/runs/51205772728), [mutation run](https://github.com/JacoboGGLeon/agentic_wallet/actions/runs/51205772625), commit and archive digests. The wheels, source distribution and authoring skill have independent hashes. Changes to promotion tooling after that commit do not rebuild the candidate.

## Read-only rehearsal

Use the reviewed manifest digest from the independent acceptance record. On main, the following dispatch runs only the preview job.

```sh
gh workflow run publish.yml --ref main -f quality_run_id=51205772728 -f manifest_sha256=5218f4456acce56dcfc6ee4eefaf88e05afc9c62adfb3a1ea83d7f799323a226 -f confirm_publish=false
```

The preview verifies the original runs and downloads four immutable artifacts. A missing public Systems wheel is reported during rehearsal and blocks production. A partial, yanked or different release fails closed. An identical release requires a fresh byte comparison and skips upload. Verify the job summary and confirm the publish job was skipped.

Only after explicit production authorization may the operator set the confirmation input. The protected job repeats the artifact and index checks before using OIDC. Only the Wallet wheel and sdist enter the upload directory. The post-check downloads both files and verifies their full hashes. Keep the skill ZIP and manifest for the separate GitHub release. Investigate any failure before retrying, including partial uploads.

## Expiry

Quality and mutation can retrieve the exact Systems wheel from PyPI if the PUB5 artifact becomes unavailable. A downloaded archive with a mismatched hash fails immediately. Promotion still requires the original approved Wallet artifacts. If they expire, stop and review a new candidate instead of silently selecting a later run.
