# Big Bertha | Pi experiment home

[December 13 consolidated report](REPORT-20261213.md) covers GPU placement, parking, scheduling, the CPU fleet update and next steps.

Use this directory for new GPU work. From the desktop use ssh pi-wifi, then cd ~/big-bertha. The physical root is /media/bryan/shared/experiments/big-bertha. Confirm /media/bryan/shared is mounted before writing. Avoid writing large files on the SD card. Keep code checkouts in their existing locations.

## Start here

[HTTP and depth results](campaigns/20261213-depth/README.md) and [live rig discovery](campaigns/20261213-discovery/README.md). The two-slot server passed concurrent streaming, disconnect and history replay. The small models passed through 32K. Connect the authenticated Gateway and native checkpoint path next.

- [Project briefs](project/README.md) and [chat memory](project/01-chat-pool.md). The five briefs started from the December 13 desktop snapshot. Other ongoing chats may have newer independent fleet or Gateway changes.
- [Paired campaign](campaigns/20261213-paired/README.md) and [Bolt retry](campaigns/20261213-bolt/README.md) finished. The paired runner handed service restoration to Bolt. Check a new campaign's events.log, last.json and terminal.json for its own status. Touch STOP in the active campaign to skip future cases after the current case finishes.
- [Prior evidence checksums](archives/SHA256SUMS). desktop.tar.gz contains the original project and shared guides. controller.tar.gz contains the first Pi runners and overnight state. gpu.tar.gz contains both earlier GPU run trees excluding cached models. Keep these archives separate from working output.

## New runs

Create a dated subfolder of campaigns for each run. Store configuration, exact sources, executable hash, logs and test receipts together. Retain failed cases under their original IDs. Put only reusable inputs and active compute binaries on GPU NVMe. The GPU sees this disk at /mnt/shared/experiments/big-bertha. Pass the runner as read-only and mount only the case output writable inside test containers. The controller and its local reservation state remain the scheduling authority.

Use raw/ for individual runs, receipts/ for their summaries, comparison.csv for analysis and terminal.json for final status. Check per-case exits, memory return and rig restoration before archiving. Keep models out of evidence archives. Original desktop files are historical copies. Do not run the old Windows sync watcher for new work.

## Measurements and history

- [Five-layout portability campaign](campaigns/20261213-portability/README.md) passed across five models and ten placements. [Timing data](campaigns/20261213-portability/comparison.csv) and [controller receipt](campaigns/20261213-portability/terminal.json) cover the short-context screen. Both services returned ready.
- [Paired and Bolt timing tables](RESULTS.md) and [consolidated findings](REPORT-20261213.md).
- [GPU reactivation](campaigns/20261213-resume/README.md), [active chat latency](campaigns/20261213-busy/README.md) and [admission, scheduling and switching](campaigns/20261213-pool/README.md).
- [Code and experiment revisions](HISTORY.md). Run git log --oneline from this directory to see subsequent documentation and campaign commits.
