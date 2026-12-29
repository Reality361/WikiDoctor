# WikiDoctor

**An Agent Skill for auditing and maintaining Markdown knowledge bases, powered by a local CLI.**

The [`knowledge-maintenance` Skill](.agents/skills/knowledge-maintenance/SKILL.md) guides Codex from a knowledge base audit to a verified repair. WikiDoctor runs the checks offline and reports findings by file and line. Codex reviews the evidence, proposes targeted fixes, and reruns the checks after authorized edits.

## Get started with the Skill

Clone WikiDoctor and open the checkout as your Codex workspace.

~~~console
git clone https://github.com/Reality361/WikiDoctor.git
cd WikiDoctor
~~~

Try this prompt in Codex.

> Use `$knowledge-maintenance` to audit `examples/demo`. Verify the findings and propose the smallest useful fixes.

The Skill lives in the repository's `.agents/skills/` discovery directory. Codex can run WikiDoctor from the checkout with Python 3.11 or newer. To use the Skill in another workspace, copy the full `knowledge-maintenance` directory into that workspace's `.agents/skills/` and install WikiDoctor so the `wikidoctor` command is on your PATH.

## How the Skill works

1. **Audit.** Read the knowledge base rules and configuration, then run a full audit or a focused check.
2. **Diagnose.** Inspect the affected files and lines. Confirm what the evidence supports and flag findings that need a maintainer's judgment.
3. **Repair and verify.** Apply authorized edits and rerun the relevant checks to verify the fix.

The [validation guide](.agents/skills/knowledge-maintenance/references/validation.md) explains how to check the evidence and verify repairs.

## Run WikiDoctor from the command line

**Requirements** · Python 3.11+ · No third-party runtime dependencies · Git required for tracking checks

Run these commands from the project root using the bundled [example knowledge base](examples/demo/).

~~~console
python -m wikidoctor scan examples/demo
python -m wikidoctor report examples/demo --format html
~~~

Open `wikidoctor-report.html` in your browser. To scan your own knowledge base, replace `examples/demo` with its path. Put paths that contain spaces in quotes.

![WikiDoctor HTML report showing a broken link and an expired entry, with file locations and suggested fixes](docs/images/sample-report.png)

*The screenshot uses a copy of the example knowledge base with a broken link and an expired entry added to show how findings appear.*

To install the standalone command from source, run the following commands.

~~~console
python -m pip install .
wikidoctor --version
~~~

## What WikiDoctor checks

| Check | What it finds |
| --- | --- |
| **Links and pages** | Broken relative links, links that point outside the knowledge base, missing heading anchors, orphan pages, and empty Markdown files. |
| **Index coverage** | Pages that cannot be reached from an index, including groups of pages that link to each other but have no path from an index. |
| **Agent instructions** | Broken links in `AGENTS.md` files and directories without a nonempty `AGENTS.md` of their own or in an ancestor directory. |
| **Content consistency and freshness** | Paragraphs that match after normalization, different values for the same named fact, expired entries, and entries overdue for review. |
| **Credentials and Git tracking** | Suspected credentials in common text files, plus tracked files that match ignore rules or a configured list of files to keep out of Git. Credential findings show the category, path, and line number. |

## Architecture

```mermaid
flowchart LR
    Request[Maintenance request] --> Skill[knowledge-maintenance Skill]
    Skill --> CLI[WikiDoctor CLI]
    Input[Local Markdown, config, and Git] --> CLI
    CLI --> Findings[Findings and suggested fixes]
    Findings --> Review[Agent reviews evidence]
    Review -->|When authorized| Repair[Targeted edits]
    Repair -->|Recheck| CLI
```

The Skill guides the maintenance workflow. The CLI runs the checks and produces reports for the agent, terminal users, and CI.

## Commands and reports

| Command | Purpose |
| --- | --- |
| `wikidoctor scan [directory]` | Run all checks and print the findings in the terminal. |
| `wikidoctor check-links [directory]` | Check relative links and heading anchors. |
| `wikidoctor duplicates [directory]` | Find repeated paragraphs. |
| `wikidoctor report [directory] --format html` | Generate an HTML report with findings, locations, and suggested fixes. |

Omit the directory to scan the current directory. The `report` command generates Markdown by default. Reports are written to the current directory as `wikidoctor-report.md` or `wikidoctor-report.html`. Use `--output` to choose a new file or `--output -` to print the report to standard output. If the destination already exists, choose another filename.

By default, findings classified as errors produce exit code `1`. Use `--fail-on warning` to include warnings in that threshold or `--fail-on none` to return `0` regardless of findings. Invalid arguments, configuration errors, and output failures return `2`.

## Configuration

Create an optional `.wikidoctor.toml` file in the root of the knowledge base you want to scan. Set `index` to the actual filename of your entry page.

~~~toml
index = ["index.md"]
exclude = ["archive", "imports/drafts"]
require_agents = true
duplicate_min_chars = 40
stale_after_days = 365

# This list replaces the default Git tracking rules.
git_blocked = [".env", ".env.*", "*.pem", "*.key", "*.pdf", "private/*", "raw/*"]
git_allowed = [".env.example", ".env.sample"]
~~~

- When `index` is omitted, WikiDoctor uses the first readable entry in this order: `知识索引.md` (knowledge index), `index.md`, `README.md`, `目录.md` (contents), and `首页.md` (home). Set `index = []` to disable index coverage checks.
- The `exclude` patterns apply to the entire scan. Patterns without a slash match file or directory names. Patterns with a slash match paths relative to the knowledge base root. Matching is case-sensitive and paths use forward slashes.
- Duplicate paragraphs must contain at least 40 characters by default. Set `stale_after_days` to a positive number to flag records that have exceeded the review interval. The default is `0`.

Fact and date checks use explicit fields. If one page says `fact.handbook_status: approved` and another says `fact.handbook_status: pending review`, WikiDoctor flags the different values. Use `expires: 2026-06-30` to check expiry and `last_checked: 2026-01-15` with `stale_after_days` to check when a record is due for review.

## Check scope

Link checks support common Markdown inline links, reference links, image links, percent-encoded paths, and heading anchors. Directory links can lead to a recognized landing page, such as `index.md` or `README.md`. The scan skips external URLs, absolute paths, Obsidian wiki links, and links written in raw HTML.

Content checks compare normalized text and explicit fields. Review flagged fact differences in the context of their dates and scope. Credential checks cover selected patterns in UTF-8 text files. Git checks inspect the current index and ignore rules.

## Development

Run the tests and scan the example knowledge base from the project root.

~~~console
python -m unittest discover -s tests -v
python -m wikidoctor scan examples/demo --fail-on warning
~~~

The workflow installs the package, runs the tests, and checks the example on Windows and Linux. [GitHub Actions workflow](.github/workflows/ci.yml)
