# Website setup · cautalabs.com

The site is plain HTML in `site/`, with no build step. Pushing changes under `site/` to `main` deploys it (`.github/workflows/pages.yml`).

## One-time setup

1. Repository **Settings → Pages → Source: GitHub Actions**.
   - Alternatively, set a repository secret named `PAGES_TOKEN` to a token with Pages and repository administration write access. The workflow can then enable Pages automatically if it is not already enabled. Without this secret, Pages must be enabled manually first.
2. **Settings → Pages → Custom domain:** `cautalabs.com`. With Actions deployment this setting is what counts; `site/CNAME` is kept for reference.
3. DNS at the domain registrar:
   - `A` records for `cautalabs.com` → `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153`
   - `CNAME` for `www` → `akashchohan.github.io`
4. Verify the domain in your GitHub account settings (Pages → verified domains) so nobody else can claim it.
5. Tick **Enforce HTTPS** once the certificate is issued.

Check the IP addresses and action versions against GitHub's Pages documentation before setting them; they were correct as of 2025.
