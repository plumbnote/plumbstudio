# Reports and CI

`plumbstudio report` writes the review state of a workspace: each draft's status and the checks on its latest revision, and every schedule. Its exit code tells a CI job whether any check failed. The GitHub Action wraps it.

## `plumbstudio report`

```sh
plumbstudio [--workspace path/to/workspace.json] report [--format markdown|json|html|junit|all] [--out PATH]
```

- `--format` defaults to `markdown`.
- Without `--out`, the report prints to stdout.
- With `--out`, it writes that file and prints `Wrote <path>`.
- `--format all` needs `--out` set to a folder. It writes `report.md`, `report.json`, `report.html` and `junit.xml` into it. Without `--out` it exits 2.
- It refuses to write over the workspace file or another PlumbStudio data file.
- It writes nothing else and changes no draft.

Examples:

```sh
plumbstudio report                                  # Markdown on stdout
plumbstudio report --format html --out report.html
plumbstudio report --format junit --out junit.xml
plumbstudio report --format all --out plumbstudio-report
```

### Exit codes

| Code | Meaning |
|---|---|
| 0 | Every check on every draft's latest revision passed |
| 1 | At least one check failed (the report is still written) |
| 2 | Bad input: bad flags, `--format all` without `--out`, a damaged workspace |
| 3 | An I/O or internal error |

A draft approved with `approve --force` still counts as failing, because its check still failed.

### Formats

| Format | Content |
|---|---|
| `markdown` | A pass/fail heading, a summary line, a table of drafts (id, channel, status, revision, failed checks), the failed checks with their reasons, and a schedule count |
| `json` | Everything as data: `passed`, a `summary` (drafts, checks, failed checks, counts by status), each draft with its body and checks, and each schedule |
| `html` | One page with each draft's copy and checks, and a schedule table |
| `junit` | JUnit XML: one test case per check on each draft's latest revision, so CI test viewers show failed checks as failed tests |

The checks themselves are described in [plumbstudio/reference/checks.md](../plumbstudio/reference/checks.md).

## GitHub Action

The repository's [action.yml](../action.yml) runs PlumbStudio in a GitHub workflow. It never calls an AI provider.

It either reports on a workspace you keep in the repository, or generates drafts from a brief with the built-in templates in a temporary workspace and reports on those. It then:

- adds the Markdown report to the job summary,
- uploads the report folder as a workflow artifact,
- posts or updates one comment on the pull request,
- fails the step when a check failed.

### Minimal workflow

```yaml
name: Copy checks
on: pull_request

permissions:
  contents: read
  pull-requests: write   # for the pull request comment

jobs:
  plumbstudio:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: plumbnote/plumbstudio@main
        with:
          brief: campaigns/spring/brief.json
          # until the next release, install from the repository (see below):
          package: "plumbstudio @ git+https://github.com/plumbnote/plumbstudio"
```

To report on a workspace instead, give `workspace: campaigns/spring/workspace.json` in place of `brief:`.

`action.yml` is new and is not part of release 1.2.0. Use `@main` for now. Once a release that contains `action.yml` is out, pin to that release tag or to a commit SHA.

### The `package` input (needed until the next release)

By default the Action runs `pip install plumbstudio`, which installs the latest release from PyPI. The `report` command is new after 1.2.0, so the 1.2.0 package does not have it. With it, the Action stops with exit 2 and this error:

```text
The installed plumbstudio has no 'report' command. It is new after 1.2.0: use a later release, or set the package input (e.g. to a git URL of plumbnote/plumbstudio).
```

Until the next release, set:

```yaml
package: "plumbstudio @ git+https://github.com/plumbnote/plumbstudio"
```

### Inputs

| Input | Default | What it does |
|---|---|---|
| `workspace` | `''` | Path to a PlumbStudio `workspace.json` in the repository to report on. Give this or `brief`. |
| `brief` | `''` | Path to a brief JSON file. Without `workspace`, drafts are generated from it with the templates in a temporary workspace, then reported. |
| `brand` | `''` | Optional brand guidelines JSON file, used with `brief`. |
| `channels` | `Email Social LinkedIn Blog` | Channels to generate from `brief`, separated by spaces. |
| `out` | `plumbstudio-report` | Folder for `report.md`, `report.json`, `report.html` and `junit.xml`. |
| `package` | `plumbstudio` | What pip installs. Pin it (for example `plumbstudio==1.2.0`), or give a path or git URL. |
| `python-version` | `3.12` | Python used to run PlumbStudio (3.11 or later). |
| `summary` | `true` | Add the Markdown report to the job summary. |
| `upload` | `true` | Upload the `out` folder as a workflow artifact. |
| `artifact-name` | `plumbstudio-report` | Name of the artifact, and the key that keeps one comment per report. |
| `comment` | `auto` | Post or update one report comment on the pull request. `auto` comments on `pull_request` and `pull_request_target` events only; `true` always tries; `false` never. Needs `pull-requests: write`. |
| `github-token` | `${{ github.token }}` | Token used for the comment. |
| `fail-on-failed-checks` | `true` | Fail the step when a check failed. Set to `false` to only report. |

If neither `workspace` nor `brief` is given, the Action fails with "Give the workspace or brief input." When both are given, `workspace` is used.

On pull requests from forks the token is read-only. The comment step then prints a warning and does not fail the job.

### Outputs

| Output | Value |
|---|---|
| `passed` | `"true"` when every check on every draft passed |
| `exit-code` | `0` passed, `1` a check failed, `2` invalid input, `3` runtime error |
| `report-dir` | The folder with the reports (the `out` input) |

Exit codes 2 and 3 always fail the step. Exit code 1 fails it only when `fail-on-failed-checks` is `true`.

### Report without failing

```yaml
      - id: studio
        uses: plumbnote/plumbstudio@main
        with:
          brief: examples/brand-rules/brief.json
          brand: examples/brand-rules/brand.json
          channels: Email Social
          package: "plumbstudio @ git+https://github.com/plumbnote/plumbstudio"
          fail-on-failed-checks: 'false'
      - run: echo "passed=${{ steps.studio.outputs.passed }}"
```

### A working example

[.github/workflows/action.yml](../.github/workflows/action.yml) runs the Action on this repository. One job reports a brief whose drafts pass and comments on the pull request. The other job uses a brand file with a banned term and checks that the Action reports the failure. It uses `uses: ./` and `package: .` to test the code in the pull request; your workflow uses `plumbnote/plumbstudio@...` instead.

See also: [Review and schedule](REVIEW_AND_SCHEDULE.md), [Troubleshooting](TROUBLESHOOTING.md#exit-codes).
