# Publishing FinFrame

Verify the distribution name is available on PyPI before publishing. A pending publisher does not reserve a name.

1. Create or sign into your PyPI account and enable 2FA.
2. Visit https://pypi.org/manage/account/publishing/ and add a pending GitHub publisher.
   - Project: finframe
   - Owner: adamfutur
   - Repository: finframe
   - Workflow: publish.yml
   - Environment: pypi
3. Configure the GitHub environment named pypi, restricting release access to trusted maintainers and protected tags.
4. Merge the reviewed pull request and verify CI.
5. Publish a GitHub release tagged v0.1.0 from the reviewed main commit.
6. Check the Publish Python package workflow. Only after it succeeds, verify the package listing and install in a fresh environment.

No API token is required with Trusted Publishing. Do not commit credentials.

Before publishing, choose an appropriate license and verify the package name, version, metadata, and contents.
