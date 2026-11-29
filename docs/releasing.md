# Release to Maven Central

Use the manual **Publish to Maven Central** workflow on `main`.
It validates, signs, uploads, and publishes the Maven artifacts built by CI.
See [the workflow inputs](../.github/workflows/release.yml).

## Prerequisites

- A successful **Build and test** run from a push or manual dispatch on
  `main`. Record its run ID. The release workflow checks that CI used the
  same commit as the release run.
- In the GitHub `release` environment, set `SIGNING_KEY` and
  `SIGNING_PASSWORD` and make the public signing key available to Maven
  Central. For uploads and publication, set the Central Portal user token
  secrets `MAVEN_CENTRAL_USERNAME` and `MAVEN_CENTRAL_PASSWORD`.

## Publish a release

1. **Dry run.** Set `ci_run_id` to the successful CI run ID, leave
   `deployment_id` blank, and keep `dry_run=true`. The workflow downloads
   the Maven repository from CI, reruns the consumer tests on all five
   platforms, validates and signs the artifacts, and saves a signed
   `central-bundle-<commit>` workflow artifact. The dry run skips the upload.
2. **Upload.** Use the same `ci_run_id` with `dry_run=false` and
   `publishing_type=USER_MANAGED`. Leave `deployment_id` blank. The workflow
   repeats the checks and uploads the bundle. Wait for Central Portal to
   report `VALIDATED` and copy the deployment ID from the workflow log.
3. **Publish.** Run the workflow on `main` with that `deployment_id` and
   `dry_run=false`. Leave `ci_run_id` blank. This mode skips artifact
   preparation and upload, publishes the existing deployment, and waits
   for Central Portal to report `PUBLISHED`.
