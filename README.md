# Adarsh Kumar engineering blog

A static GitHub Pages blog for practical DevOps, cloud engineering, and Infrastructure as Code projects.

Live site: [adarshk-dbops.github.io](https://adarshk-dbops.github.io/)

The website has a dedicated repository and deployment workflow. Publishing an article does not invoke the Oracle database provisioning workflow and requires no OCI credentials.

## Local preview

Use Python 3.12 or newer:

```bash
python -m venv .venv
# Activate the virtual environment using the command for your shell.
python -m pip install --require-hashes --only-binary=:all: -r requirements.txt
python -m unittest discover -s tests -v
python -m http.server 8000 --directory _site
```

Open [localhost:8000](http://localhost:8000/). The build is generated in the ignored `_site` directory. Source Markdown stays editable in `content/posts`.

## Publish another article

1. Create a feature branch.
2. Add a Markdown file under `content/posts`, following the existing article structure: an H1 title, H2 sections, and H3 subsections.
3. Add a JSON file with the same filename stem. Provide `slug`, `title`, `date` in YYYY-MM-DD format, `author`, `description`, `tags`, and the project `repository` URL.
4. Run the tests and open a pull request. The site build checks links, anchors, document structure, generated feeds, and accidental private infrastructure data.
5. Merge after the required check passes. GitHub Actions builds and publishes the generated directory through the `github-pages` environment.

The existing article's Mermaid source is paired with a reviewed static architecture illustration and a readable mobile flow. For a new diagram, add its asset and update the renderer instead of silently reusing the existing illustration.

## Publishing and security

- Configure GitHub Pages to use **GitHub Actions** as the publishing source.
- Limit the `github-pages` deployment environment to `main`.
- Require pull requests and the **Build and validate blog** status check on `main`.
- Pull requests build the site without deployment permissions or cloud credentials.
- Only the deployment job receives `pages: write` and `id-token: write`.
- Actions use full SHA pins; Python packages are pinned with wheel hashes.
- Only `_site` is uploaded. The build does not copy the repository or local working directory into the artifact.
- Raw HTML in article Markdown is escaped. The site uses local CSS, JavaScript, and SVG assets with no analytics or external font requests.
- Never publish signing keys, populated Terraform variable files, state, saved plans, wallet contents, credentials, private client IPs, or infrastructure OCIDs.

When upgrading Python dependencies, update versions and verified wheel hashes together, run the tests, and review the pull request. Dependabot proposes updates; a version-only update cannot bypass the hash check.

## Source layout

```text
content/posts/       Article Markdown and metadata
assets/              Styles, progressive enhancement, and architecture illustration
build.py             Static site generator
tests/               Publication checks
.github/workflows/   Build and GitHub Pages deployment
```

Articles are copyright Adarsh Kumar. Website source code is available under the MIT license.
