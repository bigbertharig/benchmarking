# Hardware Upgrades — Big Bertha Home Infrastructure

Date: 2026-12-15 | Status: planning and prototype; no purchase commitment

## Direction

Combine the previously proposed new large-memory GPU rig and dedicated NAS controller into one expandable x86 server. Keep the mechanical HDD bank physically modular, with SSDs and NVMe storage in the main server. Retain the existing desktop, B250 mining rig, Raspberry Pi 5 gateway and Orange Pi worker modules. Upgrade storage first, networking independently, and the main server later.

## Existing hardware and measured baseline

- Controller: Raspberry Pi 5 Model B Rev 1.1, 8 GB RAM, four Cortex-A76 cores at 2.4 GHz, Debian 13 64-bit, 32 GB microSD, 2 GB compressed swap. Built-in 1GbE, USB 3 and PCIe 2.0 x1.
- Storage: 4 TB WD My Book USB HDD, reported 1.3 TB used and 2.2 TB available.
- Swarm: eight Xunlong Orange Pi Prime boards, Allwinner H5, four Cortex-A53 cores and 2 GB RAM each, microSD, gigabit Ethernet. Do not confuse these with the Pi 5 controller.
- Existing switches: TP-Link TL-SG105, five 1GbE ports each; retain for swarm modules.
- Spare PSUs: 850 W and 1000 W available for reuse.
- Existing GPU mining rig and desktop remain independent machines.

User-supplied benchmark results:

| Path | Read MB/s | Write MB/s |
|---|---:|---:|
| Pi 5 to local USB HDD | 178 | 173 |
| GPU rig to Pi via wired NFS 4.2 | 111 | 77 |
| Desktop to Pi via Wi-Fi/SSH | 0.42 | 0.29 |

Wired reads already nearly saturate gigabit Ethernet. Wi-Fi is not a target for storage transfers. The SSH and NFS tests use different protocols, so they are not a controlled comparison of network media alone. Investigate the write-speed gap later if useful.

## Immediate purchases (CAD planning estimates)

| Item | Budget | Notes |
|---|---:|---|
| Jonsbo N3 eight-bay SATA backplane | $35–70 | Passive individual SATA data connections; verify actual board revision and power inputs |
| Geekworm X1009 five-port Pi 5 SATA HAT | ~$85 | Standard 7-pin SATA data ports; preferred for separate backplane |
| SATA data cables | $10–20 | One per active bay |
| ATX PSU power-on adapter | $5–15 | Purpose-built standalone PSU switch |
| Total | $135–190 | Before shipping/tax; excludes drives, fans and enclosure materials |

Alternative HATs: Waveshare two-port (~C$26) for a mirror only; Radxa Penta (historical US$45) has four combined SATA power/data ports and one eSATA port, requiring appropriate adapters for a passive backplane. Verify kit contents, PCIe ribbon and power requirements. Prices are prior discussion estimates, not current quotes or confirmed local stock.

Sources/options: [Geekworm X1009](https://geekworm.com/products/x1009), [Radxa Penta](https://arace.tech/products/radxa-penta-sata-hat-up-to-5x-sata-disks-hat-for-raspberry-pi-5), [Jonsbo backplane listing](https://www.newegg.com/p/3C6-01ZY-03WR0), [Amazon Canada search](https://www.amazon.ca/s?k=jonsbo+n3+backplane). No Burnaby pickup stock was confirmed.

## Modular HDD bank / DAS

Eight 3.5-inch HDDs, removable trays, passive backplane, standalone PSU and rear cooling. No CPU, OS or network card required inside the drive bank. Choose the backplane before finalizing mechanical spacing. The Jonsbo N3 board is the preferred starting point; alternative enterprise passive backplanes and open PCB designs remain options.

Initial data path: HDDs -> backplane -> individual SATA cables -> Pi 5 SATA HAT -> PCIe ribbon -> Pi 5 -> Ethernet switch. PSU powers the backplane and drives using the board's documented inputs; power the HAT/Pi according to its own instructions. Do not mix modular PSU cables from different models. Verify 5 V and 12 V rail capacity, connector ratings and simultaneous spin-up current. Eight HDDs may require roughly 150–250 W at startup depending on model; existing PSUs have ample nominal total capacity but rail/cable limits still matter.

Start with two or four drives; the five-port HAT cannot populate all eight bays. Future server can connect the same backplane directly to SATA ports, or use an external SAS HBA and compatible expander for longer-distance DAS. Standard internal SATA is limited to 1 m; external SAS cable lengths depend on equipment (often 1–6 m). A passive SATA backplane alone does not combine eight drives into one SAS cable. For an external SAS shelf, use compatible forward breakout wiring/expander and power sequencing. Across buildings use independent NAS controllers and network replication instead.

Hot-swap is a design goal, not validated with the Pi HAT. Confirm controller, backplane, OS and tray support before live removal. Until then power down for drive changes. Keep individual disk access and portable Linux storage formats. Back up the My Book before shucking: some USB bridges encrypt or translate sectors. RAID is not a backup; verify migration and recovery before deleting the original copy.

| Array (4 TB drives) | Usable nominal capacity |
|---|---:|
| 2-drive mirror | 4 TB |
| 4-drive RAID10 | 8 TB |
| 8-drive RAID10 | 16 TB |

Choose software that supports the desired incremental expansion; adding mirrored pairs is straightforward with appropriate pool layouts, but not every RAID implementation expands identically. Keep offsite/versioned backups with friends' mirrored systems.

## Networking upgrade (later)

Central multi-gigabit 10GbE switch supporting 1/2.5/5/10GbE. Keep existing TL-SG105 switches at the Orange Pi edge. Local same-subnet traffic stays on the switch; router upgrade is not required for faster local transfers. Inter-VLAN traffic may require faster routing. Maintain existing gateway/security boundaries.

| Item | CAD planning estimate |
|---|---:|
| USB 3 to 2.5GbE adapter for Pi 5 | $25–40 |
| Central 10GbE multi-gig switch | $200–500 |
| Used 10GbE PCIe NICs | $40–70 each |
| Cat6A cables if needed | $10–20 each |

The Pi needs only one network connection for normal NAS traffic; the USB adapter replaces the built-in gigabit link if desired. PCIe remains available for SATA. Intel X540-T2 supports 1/10GbE, not 2.5/5GbE; X550 is a better multi-gig candidate subject to driver/support checks. Used cards need cooling. Direct 10GbE between two machines is also possible before purchasing a switch.

Check existing cable jacket markings (Cat5e/Cat6/Cat6A). Cat5e can sometimes carry 10GbE over short runs but is not rated for it; use Cat6A for new 10GbE wiring. Test negotiated speed with `ethtool eth0` or PowerShell `Get-NetAdapter | Select Name, Status, LinkSpeed`. Test throughput independently of disks using `iperf3 -s` and `iperf3 -c SERVER_IP -P 4 -t 30`; repeat reverse with `-R`. Basic cable testers check continuity, not bandwidth qualification.

| Link/storage | Approximate sequential throughput |
|---|---:|
| 100 Mbps | 11 MB/s practical |
| 1GbE | 110–117 MB/s practical |
| 2.5GbE | 270–290 MB/s practical |
| 10GbE | ~1,100 MB/s practical |
| Single HDD | 100–250 MB/s |
| SATA SSD | 450–550 MB/s |
| PCIe 3 x4 NVMe | 2,000–3,500 MB/s |
| PCIe 4 x4 NVMe | 3,500–7,500 MB/s |
| Pi 5 PCIe 2 x1 | 500 MB/s theoretical shared ceiling |

Pi 5 unofficial Gen3 mode is not the default reliability target. Orange Pi microSD performance needs independent measurement; individual workers are expected to be fine on gigabit. Shared row uplinks can become aggregate bottlenecks. Prioritize high-speed storage traffic between desktop, GPU rigs and server rather than upgrading every worker.

## Modular physical infrastructure

HomeRacker prototype: 10 in internal width, 11.5 in external width; 3U internal height 5.25 in (133.35 mm), external height 6.75 in. Printed width rails 8+spacer+8, proposed depth rails 11+spacer+11 on nominal 15 mm grid (~345 mm nominal depth; verify assembled dimensions). Printed bars are temporary; final structure uses cut 1515 aluminium extrusion with printed corner and adjustable crossbar connectors. Continuous vertical posts allow different U heights and avoid repeated frame thickness interrupting U spacing. Keep standard U pitch (44.45 mm), but rack width/depth can change to fit hardware.

Eight-drive shelf concept: full-height HDD ~101.85 x 26.1 x 147 mm. Eight bare drives side by side occupy 208.8 mm; 30 mm pitch gives 240 mm before side supports. Final spacing follows selected backplane. Rear dual 120 mm fans fit nominal 254 x 133.35 mm opening; allow for mounting, cabling and airflow. Put heavy HDDs low for stability. Existing large ATX PSUs may require extra depth or a separate power section.

Each 3U Orange Pi module: eight boards, internal switches and PSU, ideally one Ethernet uplink and one AC connection. Existing module has two five-port switches and two uplinks; single-uplink layout requires appropriate internal switch topology (e.g. nine or more ports for eight boards plus uplink). Four modules give 32 boards, 128 cores and 64 GB distributed RAM, not shared memory. Four compute rows plus NAS yield five desired uplinks to central switch. Router can sit on top for antenna clearance. Original 18U concept was 3U HDD + 2U controller + 1U switch + 12U compute; combined EPYC server now sits separately, so the small infrastructure rack need not contain the full controller. Design remains portable and home-sized.

## Combined future EPYC server / inference rig

Recovered historical Orchestration research moved from Threadripper TRX50/WRX90 to used DDR4 EPYC. Reference platform: Supermicro H12SSL-i, EPYC 7302P (16 cores/32 threads), eight DDR4 ECC RDIMM channels, up to 2 TB supported RAM, five PCIe 4 x16 and two x8 slots. ATX board 305 x 244 mm; separate wider compute frame is preferable to forcing it into 10-inch rack. Board provides up to 16 SATA connections depending on NVMe/SlimSAS configuration. Check manual, lane allocation, HBA and NIC slot needs before selecting GPU count.

Start with 64–128 GB RAM, 2 TB NVMe, optional owned RTX 3090 Ti, 10GbE and HDD DAS. Grow RAM toward 256–512 GB, processing NVMe toward 4–8 TB, and GPUs as needed. Populate memory channels for bandwidth-sensitive CPU/MoE work; one DIMM provides capacity but not eight-channel bandwidth. Historical Machine A proposal: up to four 24 GB GPUs (96 GB aggregate VRAM), 512 GB RAM. Machine B: seven/eight GPUs and up to 2 TB RAM, separate larger power/cooling design. These are unvalidated planning configurations, not requirements for the home server. GPU slots must also accommodate storage/network cards. Direct-mounted full-size 3090-class GPUs generally require 4U–5U height; risers can change orientation. Check actual card dimensions, connector clearance, airflow and electrical/circuit budget.

Historical November USD estimates: EPYC 7302P $100–160, H12SSL-i $1,000–1,200, 256 GB RDIMM $1,760–2,600. Not refreshed quotes. No purchase decision. Existing B250 remains a smaller GPU worker farm. Keep models within a physical host; coordinate workloads across hosts. Reserve CPU/RAM/I/O for NAS and persistent services; GPU experiments and host reboots can interrupt storage, so isolate workloads and maintain backups. Pi gateway remains independent.

Storage tiers: HDD bulk/archive/model library; SATA SSD shared working data; local NVMe databases, active models, scratch and processing. Server also supports PostGIS, ingestion, containers, application backends and replication. Consider Ubuntu Server or Proxmox and UPS protection.

Historical sources:
- [Latest recovered hardware plan](https://github.com/bigbertharig/llm_orchestration/blob/566e1cd/shared/workspace/future/hardware_upgrades.md)
- [GPU watchlist](https://github.com/bigbertharig/llm_orchestration/blob/49ea7f6/shared/workspace/future/hardware_upgrades.md)
- [Threadripper builds](https://github.com/bigbertharig/llm_orchestration/blob/32356e8/shared/workspace/future/hardware_upgrades.md)
- [Original AI box upgrade](https://github.com/bigbertharig/llm_orchestration/blob/5d171dd/shared/workspace/future/ai_box_upgrade.md)
- [H12SSL-i specifications](https://www.supermicro.com/en/products/motherboard/h12ssl-i)

## Implementation order

1. Buy backplane and Pi SATA HAT; confirm connector/power compatibility and dimensions.
2. Build HDD bank using spare PSU; back up existing drive and establish redundant storage.
3. Benchmark local disks, NFS and wired network; retain current switches initially.
4. Add central multi-gig switch and faster NICs as needed; optionally upgrade Pi to USB 2.5GbE.
5. Build combined EPYC server when budget permits; migrate storage without replacing HDD enclosure, then expand SSD/NVMe, RAM and GPUs.

The immediate goal is capacity and redundancy. The current 111 MB/s wired read result means the network backbone upgrade can wait. All budgets and proposed component combinations require verification before purchase; no live hot-swap or new server configuration has been tested.
