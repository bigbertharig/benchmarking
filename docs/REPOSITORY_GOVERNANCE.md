# Repository review and branch protection

The repository accepts pull requests but grants no contributor automatic merge,
publication, deployment, benchmark execution, or registry-promotion authority.
`CODEOWNERS` requests review from `@bigbertharig`; GitHub must also be configured
to enforce the policy.

For the default `master` branch, create a GitHub branch ruleset with:

- require a pull request before merging;
- require at least one approval;
- require review from Code Owners;
- dismiss stale approvals when new commits are pushed;
- require all review conversations to be resolved;
- block force pushes and branch deletion;
- do not allow bypass for repository collaborators; and
- limit ruleset bypass to the repository owner only for explicit recovery.

Keep automatic merge and merge queue disabled. Do not install a workflow or bot
that approves, merges, imports evidence, changes registries, publishes results,
deploys services, or runs contributor code on private hardware. Do not give
outside contributors repository write access; accept changes from forks.

These settings are configured in GitHub, not by files in the repository. The
owner must verify the active ruleset in repository settings. `CODEOWNERS` alone
does not prevent an authorized writer from merging without review.

## Manual acceptance sequence

1. Inspect the contributor and complete diff without executing submitted code.
2. Check for secrets, private identities, unsafe commands, binaries and generated churn.
3. Review model/runtime/hardware identity and evidence methodology.
4. Reproduce or independently check high-impact claims in an isolated environment when needed.
5. Request corrections through the pull request.
6. Approve and merge personally.
7. Decide separately whether to promote evidence into authoritative registries,
   generated references, recipes, runners, Gateway offers or runtime configuration.

Merging a report and promoting it are deliberately separate actions.
