# Release 1.4.0rc1

Prerelease candidate, not stable. Publication uses the existing PyPI Trusted Publisher.
Run the publish workflow only after the CI matrix and Linux integrations pass;
publish artifacts built in that same workflow. The workflow validates exact version,
wheel/sdist metadata and artifact names before OIDC publication.

The portable 1.4.0 development wheel previously passed 86 Linux and 83 Windows
pytest items; local Ollama and personal SageMaker Bedrock/S3 integration were also
exercised. Those historical results do not certify this rebuilt rc1 wheel.
The rc1 CI and post-publication clean-install verification are recorded separately.
The complete Agentic Systems grammar and real corporate ADA access remain pending.

The skill lives in skills/agentic-wallet with its original logo; notebooks and
skill archives are separate artifacts from the Python wheel.
