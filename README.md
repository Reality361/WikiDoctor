# WikiDoctor

**An offline CLI for auditing Markdown knowledge bases maintained by people and AI agents.**

As notes, handbooks, and instructions accumulate, readers need to find the right pages from the index, agents need to know which instructions apply in each directory, and maintainers need to catch files that were added to Git by mistake.

WikiDoctor checks all of these in a single local scan. Its rules cover navigation, content quality, `AGENTS.md` coverage, and Git tracking. Reports point to the affected files and lines and suggest fixes for maintainers to review. The scan reads source files without modifying them.

**Requirements** · Python 3.11+ · No third-party runtime dependencies · Git required for tracking checks

## Generate your first report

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

## Use WikiDoctor with Codex

The [knowledge-maintenance skill](.agents/skills/knowledge-maintenance/SKILL.md) gives Codex a workflow for auditing a knowledge base, reviewing findings, and verifying repairs with WikiDoctor.

Clone the repository and open it as the Codex workspace. The skill lives in the repository-level `.agents/skills` discovery directory. It can be selected from the request or invoked explicitly with `$knowledge-maintenance`.

~~~console
git clone https://github.com/Reality361/WikiDoctor.git
cd WikiDoctor
~~~

Try “Use $knowledge-maintenance to audit examples/demo and report any findings.” Codex can run the CLI directly from the checkout with Python 3.11 or newer. For use from another workspace, copy the entire `knowledge-maintenance` directory into `.agents/skills/` at that workspace root and install WikiDoctor so the `wikidoctor` command is on PATH.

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
    Skill[Knowledge maintenance skill] --> CLI[WikiDoctor CLI]
    CLI --> Scan
    Input[Local files and configuration] --> Scan[Scan and parse Markdown]
    Scan --> Checks[Run selected checks]
    Git[Local Git index and ignore rules] --> Checks
    Checks --> Findings[Findings and suggested fixes]
    Findings --> Output[Terminal, Markdown, or HTML]
```

The CLI selects the checks to run. Each check records its findings in the same format, so the terminal and file reports can show the same locations and suggested fixes.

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
