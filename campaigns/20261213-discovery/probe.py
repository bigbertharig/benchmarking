"""Stream this file to python3 -B - on a Linux GPU host."""
import csv
import datetime
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return None


def temperature(value, scale=1):
    try:
        return int(value) / scale
    except (TypeError, ValueError):
        return None


def nvidia():
    fields = 'index,uuid,pci.bus_id,name,memory.total,memory.free,temperature.gpu,compute_mode'
    output = subprocess.check_output(
        ['nvidia-smi', '--query-gpu=' + fields, '--format=csv,noheader,nounits'],
        text=True, timeout=15)
    for idx, uid, pci, name, total, free, temp, mode in csv.reader(
            output.splitlines(), skipinitialspace=True):
        if not re.fullmatch(r'GPU-[0-9a-fA-F-]{36}', uid):
            raise ValueError('Missing NVIDIA UUID')
        domain, rest = pci.lower().split(':', 1)
        yield dict(id=uid, pci=f'{int(domain, 16):04x}:' + rest, index=int(idx),
                   model=name, backend='CUDA', total_mib=int(total), free_mib=int(free),
                   temperature_c=temperature(temp), compute_mode=mode)


def amd(device):
    pci = device.resolve().name
    uid = read(device/'unique_id')
    stable = bool(uid and re.fullmatch('[0-9a-fA-F]+', uid) and int(uid, 16))
    signature = tuple(read(device/key) for key in
                      ('device', 'revision', 'subsystem_vendor', 'subsystem_device'))
    model = ('RX Vega VEGA10' if signature == ('0x687f', '0xc1', '0x1002', '0x0b36')
             else 'AMD ' + str(signature))
    total = int((device/'mem_info_vram_total').read_text())
    used = int((device/'mem_info_vram_used').read_text())
    if not 0 <= used <= total:
        raise ValueError('Invalid AMD usage')
    temp = next(device.glob('hwmon/hwmon*/temp1_input'), None)
    return dict(id='amd:' + uid if stable else 'pci:' + pci, pci=pci,
                drm=device.parent.name, model=model, signature=signature,
                backend='Vulkan', total_mib=total//1048576,
                free_mib=(total-used)//1048576,
                temperature_c=temperature(read(temp), 1000) if temp else None)


def collect():
    cards, warnings = [], []
    if shutil.which('nvidia-smi'):
        cards.extend(nvidia())
    else:
        warnings.append('nvidia-smi absent. NVIDIA coverage unknown.')
    for card in sorted(Path('/sys/class/drm').glob('card*')):
        if not re.fullmatch(r'card[0-9]+', card.name):
            continue
        device = card/'device'
        vendor = read(device/'vendor')
        if vendor == '0x1002':
            cards.append(amd(device))
        elif vendor == '0x10de':
            if not any(c['pci'] == device.resolve().name for c in cards):
                raise ValueError('NVIDIA DRM device missing from telemetry')
        else:
            warnings.append(f'{card.name} unsupported or unreadable vendor {vendor}')
    return dict(host=socket.gethostname(), utc=datetime.datetime.now(
        datetime.timezone.utc).isoformat(), cards=cards, warnings=warnings)


if __name__ == '__main__':
    print(json.dumps(collect()))
