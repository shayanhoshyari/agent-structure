---
name: demo-release
description: "Prepare and publish a release: version bump, changelog, build and approval."
---

# Release

1. Confirm the main branch is green and the working tree is clean.
2. Bump the version. Use a major version for any breaking API change.
3. Move the unreleased changelog entries under the new version and date.
4. Build the API image and the web bundle, then run the smoke tests against staging.
5. Ask the maintainer to approve the build before publishing it.
6. Tag the release and record the version and the checks that passed.
