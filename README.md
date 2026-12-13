# Big Bertha | Pi experiment home

[December 13 consolidated report](REPORT-20261213.md) covers GPU placement, parking, scheduling, the CPU fleet update and next steps.

Use this directory for new GPU work. From the desktop use ssh pi-wifi, then cd ~/big-bertha. The physical root is /media/bryan/shared/experiments/big-bertha. Confirm /media/bryan/shared is mounted before writing. Avoid writing large files on the SD card. Keep code checkouts in their existing locations.

## Start here

- [Project briefs](project/README.md) and [chat memory](project/01-chat-pool.md). The five briefs started from the December 13 desktop snapshot. Other ongoing chats may have newer independent fleet or Gateway changes.
- [Paired campaign](campaigns/20261213-paired/README.md). Check last.json, events.log and terminal.json. The live supervisor is bb-paired-13. The watchdog is bb-paired-watch. Touch STOP in the campaign folder to stop scheduling after the current case.
- [Prior evidence checksums](archives/SHA256SUMS). desktop.tar.gz contains the original project and shared guides. controller.tar.gz contains the first Pi runners and overnight state. gpu.tar.gz contains both earlier GPU run trees excluding cached models. Keep these archives separate from working output.

## New runs

Create a dated subfolder of campaigns for each run. Store configuration, exact sources, executable hash, logs and test receipts together. Retain failed cases under their original IDs. Put only reusable inputs and active compute binaries on GPU NVMe. The GPU sees this disk at /mnt/shared/experiments/big-bertha. Pass the runner as read-only and mount only the case output writable inside test containers. The controller and its local reservation state remain the scheduling authority.

Use raw/ for individual runs, receipts/ for their summaries, comparison.csv for analysis and terminal.json for final status. Check per-case exits, memory return and rig restoration before archiving. Keep models out of evidence archives. Original desktop files are historical copies. Do not run the old Windows sync watcher for new work.

## Latest measurements

[Verified results](RESULTS.md) refresh from raw receipts during the run. Regenerate with python3 -B review.py. [Nemotron retry](campaigns/20261213-bolt/README.md) follows the paired tests. The paired controller intentionally holds model restoration for the handoff. Check campaigns/20261213-bolt/terminal.json for the final restoration outcome. Follow bb-paired-13 and bb-bolt-13 with systemctl --user status. No recurring desktop downloads.

[December 13 chat reactivation](campaigns/20261213-resume/README.md) passed all four cases and restored both services. The paired and Bolt units above are historical.

[Active chat latency](campaigns/20261213-busy/README.md) passed all four cases, including 2,048 tokens. Services restored.
