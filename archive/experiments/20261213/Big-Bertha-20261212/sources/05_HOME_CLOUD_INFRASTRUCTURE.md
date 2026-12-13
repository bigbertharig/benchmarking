# Home cloud — storage, networking and household applications

**Date:** 2026-12-12  
**Status:** Infrastructure ideas; no procurement or implementation authorized.  
**Owner:** Physical infrastructure / deployment operations.

## Concept

The existing GPU rig and larger compute machines remain separate. A compact always-on infrastructure rack can contain controllers, network equipment, drives/NAS and application services. Big Bertha becomes the shared computing/intelligence layer of a home cloud; media, personal files, home automation and externally hosted projects are independent applications. No final hardware configuration is required.

## Storage

Current arrangement: approximately 1 TB USB drive attached to the Pi. Move shared storage to an independent NAS when useful so the Pi coordinates work without carrying bulk data. The NAS can use separate drive pools and export independent shares with access permissions. Replacing one storage technology should not require changing the compute stack.

| Tier | Candidate hardware | Typical workload |
|---|---|---|
| Fast active | NVMe SSD | Active datasets, hot model library, staging |
| General active | SATA SSD | Frequently used files and projects |
| Bulk | HDD pool | Large archives, media, model files, backups of other systems |
| Independent backup | Separate/offline or offsite media | Recovery from accidental deletion, corruption, theft or failure |

TrueNAS and Unraid are possible NAS implementations. Actual drive expansion, hot-swap, redundancy and automatic tier movement depend on filesystem and hardware. RAID and snapshots are not substitutes for independent backups. Prefer local SSD staging for latency-sensitive model execution; a NAS is primarily shared persistent storage, not transparent remote GPU memory. Databases should use storage semantics appropriate to their engines, rather than assuming any network mount is safe.

## Networking

One existing router has a reported 100 Mbps cap. Local traffic between devices on a fast switch and same subnet does not need to traverse the router. Internet speed does not set internal network speed; routed inter-VLAN traffic does depend on router/L3-switch performance. A faster switch is a useful independent upgrade, but preserve the existing isolation of the Pi and GPU/worker networks. Use explicit NAS access between security zones, not a blanket flattening of networks.

| Link | Theoretical throughput | 50 GB transfer, ideal |
|---|---:|---:|
| 100 Mbps | 12.5 MB/s | 1 h 6 m 40 s |
| 1 Gbps | 125 MB/s | 6 m 40 s |
| 2.5 Gbps | 312.5 MB/s | 2 m 40 s |
| 10 Gbps | 1,250 MB/s | 40 s |
| 25 Gbps | 3,125 MB/s | 16 s |

Actual throughput depends on media, NICs, protocol overhead, contention and switch fabric. Faster Ethernet is not inherently faster than USB storage. A 10G backbone can be particularly useful for NAS and compute; ordinary Pis can stay at 1G. Consider short SFP+ DAC links, fibre where useful, and existing copper Ethernet for other devices. Check slots and transceiver compatibility before buying.

### Equipment references from discussion (rough CAD planning estimates, not current quotes)

| Equipment | Reference price range / notes |
|---|---|
| 5-port 2.5G switch | $60–90 |
| 8-port 2.5G switch | $110–170 |
| 8 × 2.5G + 2 × 10G SFP+ switch | $150–300 |
| MikroTik CRS305 | Four 10G SFP+ ports; around $210 discussed |
| MikroTik CRS309 | Eight 10G SFP+ ports; around $410 discussed |
| Used 10G NIC and DAC cable | Approx. $30–80 and $15–35 each |
| TP-Link TL-SG116 / TL-SG116E | 16-port gigabit, roughly $60–90; E has management features |
| MikroTik RB5009 | Router candidate if faster routing needed; verify firewall/VPN throughput separately from port rates |

A rough earlier illustration was ~$290 CAD for one mixed-speed switch, two used 10G adapters and two DAC cables, excluding NAS and storage. This was a planning estimate, not a purchasing recommendation. Existing Orange Pi pod switches and power distribution are already standardized and should not be replaced merely for tidiness.

## Local household services

| Application | Candidate independently maintained software |
|---|---|
| Private file cloud | [Nextcloud](https://nextcloud.com/) |
| Media | [Jellyfin](https://jellyfin.org/) |
| Photos | [Immich](https://immich.app/) |
| Smart home | [Home Assistant](https://www.home-assistant.io/) |
| Radio integration | [Zigbee2MQTT](https://www.zigbee2mqtt.io/), [ESPHome](https://esphome.io/) |
| Local cameras | [Frigate](https://frigate.video/) |
| Messaging | [Mosquitto](https://mosquitto.org/) |
| Firewall | [OPNsense](https://opnsense.org/) |
| Git hosting | [Forgejo](https://forgejo.org/) / [Gitea](https://about.gitea.com/) |
| App hosting | Docker / Coolify |
| Private access | Tailscale / WireGuard |

Zigbee and Z-Wave devices do not natively use IP and can be connected through a locally controlled coordinator. Thread is IPv6-based and requires appropriate border-router/firewall policy. Wi-Fi/Ethernet IoT devices should be segmented and granted only needed access. Non-IP devices can still be insecure, unreliable or electrically unsafe; local control is not a blanket guarantee of device safety. Prefer certified mains-powered equipment.

Home Assistant can run local automations and a local voice pipeline (Assist, wake-word detection, speech recognition, text-to-speech, local models when appropriate). Keep normal physical control and safety-critical rules deterministic, even when AI is unavailable. Big Bertha can use narrowly authorized APIs to interpret household data or schedule workloads around energy/thermal conditions. External projects should be hosted in isolated environments with no implicit access to household services or private documents.

## Physical mini-rack references

The existing eight-Pi pod is a finished physical design. These references concern the **broader always-on rack** for networking, controllers and storage, not redesigning the pod unnecessarily.

| Project | Relevance |
|---|---|
| [Project Mini Rack](https://github.com/geerlingguy/mini-rack) | General ecosystem, 10-inch compatibility and community examples |
| [KWS Rack](https://kwslabs.com/racks/) | Expandable 10-inch frame and storage accessories |
| [HomeRacker](https://github.com/kellerlabs/homeracker/) | Modular parametric OpenSCAD approach |
| [ButterflyRack](https://github.com/axiopaladin/ButterflyRack) | Printed brackets plus metal rails |
| [LabStack](https://github.com/JaredC01/LabStack) | Interchangeable SBC modules |
| [RackStack](https://github.com/jazwa/rackstack) | Parametric rack sections |
| [Lab Rax](https://makerworld.com/en/models/1294480-lab-rax-10-server-rack-5u) | Common 10-inch printable accessories; verify license for commercial reuse |

Consider a 10-inch rack with networking, controller trays, optional SSD/HDD/NAS shelves, cooling and power distribution. Verify actual dimensions, depth, mounting holes, load and airflow. Use metal support for heavy drives/UPS; printed parts are not assumed load-rated. Keep mains wiring enclosed, certified and protected. Large GPU rigs remain external.

PoE is useful for dispersed cameras, sensors, access points and compatible SBCs. The existing Orange Pi Prime pod already has centralized 5 V power and two switches, so eight additional PoE splitters are not a priority. A switch with eight device ports plus an uplink, or 16 gigabit ports, is an option only if it solves an actual problem. Preserve individual branches/protection and verify existing electrical assembly for commercial requirements if relevant.
