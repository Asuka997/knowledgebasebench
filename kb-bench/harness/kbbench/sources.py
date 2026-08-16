"""Where the corpus comes from.

The documents here are chosen to look like the contents of a real internal
knowledge base: many small files rather than a few large ones. Technical
documentation, process and governance pages, specifications and short policy
PDFs, mostly under fifty kilobytes.

Two earlier attempts got this wrong in the same way, and the reason is worth
recording. A corpus of SEC filings was dominated by four documents that produced
more chunks than forty others combined. Replacing them with documentation pages
fetched as HTML did not help: a rendered documentation page is two megabytes of
navigation, scripts and styling wrapped around thirty kilobytes of content, so
the platforms would again have spent their effort on markup.

So documentation is taken as the markdown it is written in, not as the page it
renders to. That is also the honest analogue of an internal knowledge base,
where documents arrive as files rather than as websites.

Sources are discovered through the GitHub API by listing a directory and
filtering on size, rather than hardcoding file paths that rot. Whatever the
discovery returns is written into the manifest, so a later run reproduces the
same corpus exactly.
"""

from __future__ import annotations

from dataclasses import dataclass

from .httpjson import HttpError, JsonClient


@dataclass(frozen=True)
class Source:
    """One document to fetch, with what it is meant to exercise."""

    url: str
    stem: str
    doc_type: str
    stresses: str


@dataclass(frozen=True)
class RepoDir:
    """A directory of markdown documents to sample from."""

    repo: str
    path: str
    ref: str
    prefix: str
    doc_type: str
    stresses: str
    take: int


# Documentation and governance written as markdown, which is the form it takes
# inside a company before anything renders it.
REPO_DIRS: tuple[RepoDir, ...] = (
    RepoDir("kubernetes/website", "content/en/docs/concepts/workloads/controllers",
            "main", "k8s-workloads", "tech_md",
            "YAML blocks, field tables, deep nesting", 5),
    RepoDir("kubernetes/website", "content/en/docs/concepts/configuration",
            "main", "k8s-config", "tech_md",
            "configuration keys and defaults", 4),
    RepoDir("kubernetes/community", "contributors/guide",
            "master", "k8s-guide", "process_md",
            "process prose, checklists, links", 6),
    RepoDir("cncf/foundation", ".", "main", "cncf", "policy_md",
            "charters and policies, the shape of a company policy page", 5),
    RepoDir("github/docs", "content/authentication/keeping-your-account-and-data-secure",
            "main", "gh-security", "process_md",
            "security procedure documentation", 5),
    RepoDir("kubernetes/website", "content/en/docs/concepts/security",
            "main", "k8s-security", "policy_md",
            "security policy and standards prose", 5),
    RepoDir("kubernetes/website", "content/en/docs/concepts/storage",
            "main", "k8s-storage", "tech_md",
            "parameter tables and provisioning options", 4),
    RepoDir("github/docs", "content/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository",
            "main", "gh-repo", "process_md",
            "product procedure with settings references", 4),
)

# Specifications in plain text: numbered sections and ASCII tables, with no
# markup for a parser to lean on.
SPECS: tuple[Source, ...] = tuple(
    Source(f"https://www.rfc-editor.org/rfc/rfc{number}.txt", f"rfc-{number}",
           "spec_text", "numbered sections, ASCII diagrams, no markup")
    for number in (8259, 7519, 6455, 7232, 6265)
)

# Short generated PDFs with form and table layouts, which stress a PDF parser
# differently from prose and are the one document class an office genuinely has
# as scans.
POLICY_PDFS: tuple[Source, ...] = (
    Source("https://www.irs.gov/pub/irs-pdf/fw9.pdf",
           "irs-fw9", "scanned_pdf", "form layout, boxed fields"),
    Source("https://www.irs.gov/pub/irs-pdf/fw4.pdf",
           "irs-fw4", "scanned_pdf", "worksheet layout"),
    Source("https://www.irs.gov/pub/irs-pdf/f1040.pdf",
           "irs-f1040", "scanned_pdf", "dense form grid"),
)

# Anything larger than this is not what this corpus is for: it would return the
# run to measuring outliers. Anything smaller rarely carries a fact specific
# enough to search for.
MIN_BYTES = 2_000
MAX_BYTES = 60_000


def discover_markdown(spec: RepoDir, token: str = "") -> list[Source]:
    """List a repository directory and pick markdown files in the size band.

    Sorted by path so the selection is stable for a given repository state, and
    every resolved URL is recorded in the manifest afterwards.
    """
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    client = JsonClient("https://api.github.com", headers, timeout_s=60.0)

    try:
        entries = client.get(f"/repos/{spec.repo}/contents/{spec.path}"
                             f"?ref={spec.ref}")
    except HttpError:
        return []

    if not isinstance(entries, list):
        return []

    picked: list[Source] = []
    for entry in sorted(entries, key=lambda e: str(e.get("path", ""))):
        if entry.get("type") != "file":
            continue
        name = str(entry.get("name", ""))
        if not name.endswith(".md") or name.startswith("_"):
            continue
        size = int(entry.get("size") or 0)
        if not (MIN_BYTES <= size <= MAX_BYTES):
            continue
        url = entry.get("download_url")
        if not url:
            continue
        stem = f"{spec.prefix}-{name[:-3]}".lower().replace("_", "-")
        picked.append(Source(url, stem, spec.doc_type, spec.stresses))
        if len(picked) >= spec.take:
            break

    return picked


def resolve_all(token: str = "") -> list[Source]:
    """Build the full source list, discovery included."""
    sources: list[Source] = []
    for spec in REPO_DIRS:
        sources.extend(discover_markdown(spec, token))
    sources.extend(SPECS)
    sources.extend(POLICY_PDFS)
    return sources
