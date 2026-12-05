# Repository privacy cleanup

The repository is private. Personal commit email metadata and machine-specific
home-directory paths are being removed from its reachable history at the
owner's request. Commit authorship uses the account's GitHub no-reply identity.
Future report provenance uses repository-relative source labels; external
sources expose only their basenames.

The cleanup changes metadata and compressed-file checksums, not prices, trade
selection, stakes, profit, ROI, drawdown or evaluation assumptions. Corresponding
report/acceptance digests are updated. Both frozen historical-result acceptance
tests remain required.

`python tests/check_privacy.py` inspects branch/tag refs and current HEAD commit
identities and UTF-8/gzip Git objects without printing private values. Local
tool-owned snapshots and protected offline backups are outside the published
repository scope and are left intact. Hosted Quality
checks out full history and runs the same audit. Use a GitHub no-reply identity
for future commits; never merge an old, unclean clone into the rewritten branch.

Old GitHub Actions run records copy commit author email metadata. Those records
are removed as part of this cleanup, with fresh CI run on the cleaned history.
Consequently, older Actions links in milestone logs may no longer resolve.
Checked-in measurement results and their limitations remain available; removed
hosted logs are not presented as newly verified CI evidence.

Rewriting a branch does not guarantee removal from GitHub's cached commit views,
other clones or downloads. There were no repository forks, pull requests,
releases or tags at the preflight check. Any remaining cached objects require
GitHub's server-side process. See [GitHub's sensitive-data removal guidance](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository#fully-removing-the-data-from-github).

Final cleanup counts and fresh hosted verification belong in the roadmap. No
personal email values, local source paths or private support-request contents
are included in this document.
