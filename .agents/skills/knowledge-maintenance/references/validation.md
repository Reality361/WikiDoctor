# Validation and repairs

## Confirm findings before changing files

- For a broken link, verify the intended destination and the actual heading or anchor. For an unreachable page, follow links from the configured index to confirm where the chain breaks. Check whether an orphan page should be linked from an existing topic.
- For an `AGENTS.md` coverage finding, read the applicable ancestor rules. Confirm whether the directory should inherit a rule or requires local instructions.
- For duplicate text, verify which page is authoritative and whether both copies serve a purpose. For conflicting values or dates, check the sources, scope, and chronology. Ask the user to resolve a conflict when the evidence is insufficient.
- For suspected credentials and tracked files, verify category and path locally. Preserve the user's control over credential rotation, untracking, and repository history. Keep private source material and reports within the authorized workspace.

## Verify the result

1. Review the changed files and confirm the edit is scoped to the request.
2. Rerun the original command on the same root and configuration. For date-dependent comparisons, use the same `--today YYYY-MM-DD` value with `scan` or `report`.
3. Confirm the targeted findings disappeared and check for new findings. Use `scan "<root>"` as well when the edit affects navigation, rules, or configuration beyond the scope of the original check.
4. Report the findings resolved and any remaining issues. For an audit with zero findings, state the checks and paths covered.

To smoke-test the integration from the WikiDoctor checkout, run `python -m wikidoctor scan examples/demo --fail-on warning`. The bundled example should return `0`. To exercise a repair, copy the example to a temporary directory, add a link to a missing file, run `check-links` and expect exit code `1`, then remove the added link and confirm the command returns `0`.
