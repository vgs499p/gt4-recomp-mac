"""Produce the Spec II EE units of upstream's 1.3.0-rc14 Spec II build on macOS, and check every step against its pin.

Upstream's chain runs the Windows translator (eerecomp.exe). This is the macOS counterpart: the same donor translator built
with the host clang++ (ports/macos/ee_generate.py build_translator), the same scripts, the same pins:

  1. scripts/spec2_elf_patch.py           the derived SCUS_974.36 from the owner's Spec II 1.10 ISO     docs/inputs/spec2-elf.json
  2. the S4 translation with the 8 plugin entry seeds of S7b (the five jal hook targets, the thunk, 0x68C7C4, 0x68C6E8);
     its stats must be the ones docs/SPEC2-PLAN.md S4 records (1,285,650 instructions, 17,080 functions, 148,756 entries,
     2 rejected seeds)
  3. scripts/spec2_entry_seeds.py --generated <step 2>   the S8c seed file                             spec2-ee-generated.json
  4. the S8c translation with those seeds                                                               spec2-ee-generated.json
  5. scripts/spec2_aspect_patch.py's table: the TASK-166 aspect derivative and its translation (only unit_0031 and unit_003A
     change)                                                              slice408-spec2.json spec2_aspect_units
  6. scripts/camera360_units.py spec2: the rc14 hook sites                slice408-spec2.json camera360_units
  7. the Spec II VU0 table: the upload at 0x731180 (0x920 bytes, scripts/spec2_vu.py) padded to 4096 bytes, the 14 VCALLMS
     and CMSAR0 entries of docs/BUILD.md (1.3.0-rc9), tools/vu_recomp     slice408-spec2.json vu0_aot
     (VU1 is the v2.00 table: the blob is byte-identical, ports/macos/vu_generate.py)

The 8 seeds of step 2 are not written down upstream (SPEC2-PLAN says "12", the hook targets, the thunk and two internal
functions); with these 8 the translation reproduces the S4 stats exactly and step 3 the pinned seed file, which is the check.

Usage (repository root):
  private/tooling-venv/bin/python -E -s ports/macos/spec2_generate.py --iso "<Spec II 1.10 ISO>" --output private/<fresh>

Output: <fresh>/elf/SCUS_974.36 (the derived ELF the game runs), <fresh>/hooked (the units the build compiles),
<fresh>/vu0-gen (the Spec II VU0 table) and <fresh>/spec2-generation.json. Everything there is game-derived and stays under private/.
"""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'ports' / 'macos'))

import spec2_aspect_patch  # noqa: E402
import spec2_ee_generate  # noqa: E402

PYTHON = sys.executable
GENERATED_PIN = ROOT / 'docs/inputs/spec2-ee-generated.json'
ELF_PIN = ROOT / 'docs/inputs/spec2-elf.json'
RELEASE_PIN = ROOT / 'docs/inputs/slice408-spec2.json'
PLUGIN_SEEDS = (0x0068B1DC, 0x0068B334, 0x0068B744, 0x0068ABC4, 0x0068ADB4, 0x0068A768, 0x0068C7C4, 0x0068C6E8)
VU0_ENTRIES = ('0058', '0078', '00B8', '00F8', '0258', '0268', '0490', '05C0', '0648', '07A0', '07B0', '0848', '0850',
               '08B0')
S4_STATS = 'code 1285650 instructions (5022 KiB), functions 17080, entries 148756, rejected seeds 2'


def sha256_file(path):
    return spec2_aspect_patch.sha256_file(path)


def digest(directory):
    return spec2_aspect_patch.inventory_digest(spec2_aspect_patch.inventory(directory))


def translate(translator, elf, out, seeds, log):
    out.mkdir()
    arguments = [str(translator), str(elf), '--out', str(out), '--stats']
    if seeds:
        arguments += ['--entries', str(seeds)]
    with log.open('xb') as handle:
        subprocess.run(arguments, stdout=handle, stderr=subprocess.STDOUT, check=True, timeout=1200)
    text = log.read_text(encoding='utf-8', errors='replace')
    return next((line.strip() for line in text.splitlines() if line.startswith('code ')), '')


def check(condition, message):
    if not condition:
        raise SystemExit('spec2-generate: ' + message)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--iso', type=Path, required=True, help="the owner's Spec II 1.10 disc image")
    parser.add_argument('--output', type=Path, required=True, help='fresh folder under private/')
    parser.add_argument('--translator', type=Path, help='an existing macOS build of the donor translator '
                        '(default: build it, as ports/macos/ee_generate.py does)')
    args = parser.parse_args(argv)
    out = args.output.resolve()
    check(not out.exists(), f'{out} exists; choose a fresh folder')
    out.mkdir(parents=True)
    generated_pin = json.loads(GENERATED_PIN.read_text(encoding='utf-8'))
    release = json.loads(RELEASE_PIN.read_text(encoding='utf-8'))
    receipt = {'schema_version': 1, 'target': 'spec2', 'release_pin': RELEASE_PIN.name}

    # 1. derived ELF
    subprocess.run([PYTHON, '-E', '-s', str(ROOT / 'scripts/spec2_elf_patch.py'), '--iso', str(args.iso),
                    '--output', str(out / 'elf')], check=True, stdout=subprocess.DEVNULL)
    elf = out / 'elf' / 'SCUS_974.36'
    derived = json.loads(ELF_PIN.read_text(encoding='utf-8'))['derived']['sha256']
    check(sha256_file(elf) == derived, 'derived ELF differs from spec2-elf.json')
    receipt['derived_elf'] = derived

    # translator
    if args.translator:
        translator = args.translator.resolve()
    else:
        import ee_generate
        donor = ROOT / 'private' / 'references' / 'ps2-web-recomp'
        translator = ee_generate.build_translator(out, {'donor': str(donor)})
    receipt['translator'] = {'path': str(translator), 'sha256': sha256_file(translator)}

    # 2. the S4 translation (plugin seeds)
    plugin_seeds = out / 'plugin-seeds.txt'
    plugin_seeds.write_text(f'{len(PLUGIN_SEEDS)}\n' + ''.join(f'0x{a:08X}\n' for a in PLUGIN_SEEDS), encoding='ascii')
    stats = translate(translator, elf, out / 's4-generated', plugin_seeds, out / 's4-generation.log')
    check(stats == S4_STATS, f'S4 translation stats {stats!r} differ from {S4_STATS!r}')

    # 3. the S8c seed file
    seeds = out / 'entry-seeds.txt'
    subprocess.run([PYTHON, '-E', '-s', str(ROOT / 'scripts/spec2_entry_seeds.py'), '--elf', str(elf), '--generated',
                    str(out / 's4-generated'), '--output', str(seeds)], check=True, stdout=subprocess.DEVNULL)
    check(sha256_file(seeds) == generated_pin['entry_seeds']['sha256'], 'entry seeds differ from spec2-ee-generated.json')
    receipt['entry_seeds'] = generated_pin['entry_seeds']['sha256']

    # 4. the S8c translation
    stats = translate(translator, elf, out / 'generated', seeds, out / 'generation.log')
    check(stats == generated_pin['stats'], f'translation stats {stats!r} differ from the pin')
    check(digest(out / 'generated') == generated_pin['inventory_sha256'], 'translation differs from spec2-ee-generated.json')
    receipt['generated'] = generated_pin['inventory_sha256']

    # 5. the TASK-166 aspect units
    pin = release['spec2_aspect_units']
    patched = spec2_aspect_patch.patch_elf(elf.read_bytes())
    check(spec2_aspect_patch.sha256_bytes(patched) == pin['patched_elf_sha256'], 'aspect ELF differs from the pin')
    aspect_elf = out / 'SCUS_974.36.aspect.elf'
    aspect_elf.write_bytes(patched)
    stats = translate(translator, aspect_elf, out / 'aspect-generated', seeds, out / 'generation-aspect.log')
    check(stats == generated_pin['stats'], f'aspect translation stats {stats!r} differ from the pin')
    base = {row['name']: row for row in spec2_aspect_patch.inventory(out / 'generated')}
    changed = sorted(row['name'] for row in spec2_aspect_patch.inventory(out / 'aspect-generated')
                     if row != base.get(row['name']))
    check(changed == sorted(pin['changed_units']), f'aspect translation changed {changed}')
    receipt['aspect_units'] = {'patched_elf': pin['patched_elf_sha256'], 'changed_units': changed}

    # 6. the rc14 hook sites
    hooked = out / 'hooked'
    subprocess.run([PYTHON, '-E', '-s', str(ROOT / 'scripts/camera360_units.py'), 'spec2', str(out / 'aspect-generated'),
                    str(hooked)], check=True, stdout=subprocess.DEVNULL)
    hook_receipt = json.loads((out / 'hooked.camera360-units.json').read_text(encoding='utf-8'))
    expected = release['camera360_units']
    check(hook_receipt['source_inventory_sha256'] == expected['source_inventory_sha256'],
          'aspect units differ from the rc14 source inventory')
    check(hook_receipt['output_inventory_sha256'] == expected['output_inventory_sha256'],
          'hooked units differ from the rc14 output inventory')
    receipt['hooked'] = {'path': str(hooked), 'output_inventory_sha256': expected['output_inventory_sha256']}
    # 7. the Spec II VU0 table
    import spec2_vu
    vu0 = release['vu0_aot']
    start = spec2_vu.spec2_file_offset(spec2_vu.SPEC2_VU0_VADDR)
    upload = elf.read_bytes()[start:start + spec2_vu.SPEC2_VU0_BYTES]
    image = out / 'vu0-image' / 'vu0_image.bin'
    image.parent.mkdir()
    image.write_bytes(upload + bytes(4096 - len(upload)))
    check(sha256_file(image) == vu0['image_sha256'], 'VU0 image differs from the pin')
    entries = out / 'vu0-image' / 'entries-vcallms.txt'
    entries.write_text(''.join(entry + '\n' for entry in VU0_ENTRIES), encoding='ascii')
    source = ROOT / 'tools/vu_recomp/src'
    donor = ROOT / 'private/references/ps2-web-recomp'
    emitter = out / 'vu0-image' / 'gt4_vu_recomp'
    subprocess.run(['clang++', '-std=c++20', '-O2', '-I', str(source), '-I', str(donor / 'runtime/include'), '-I',
                    str(donor / 'runtime/src'), '-o', str(emitter), str(source / 'vurecomp_main.cpp'),
                    str(source / 'vurecomp.cpp'), str(source / 'sha256.cpp')], check=True)
    subprocess.run([str(emitter), '--unit', '0', '--namespace', 'gt4::vugen::vu0', '--entry-policy', 'vcallms', '--image',
                    str(image), '--entries', str(entries), str(out / 'vu0-gen')], check=True, stdout=subprocess.DEVNULL)
    check(sha256_file(out / 'vu0-gen' / 'vu0_generated.cpp') == vu0['table_sha256'], 'VU0 table differs from the pin')
    check(sha256_file(out / 'vu0-gen' / 'manifest.json') == vu0['manifest_sha256'], 'VU0 manifest differs from the pin')
    receipt['vu0'] = {'path': str(out / 'vu0-gen'), 'table_sha256': vu0['table_sha256']}

    receipt['qualification'] = 'Source identity with upstream rc14 Spec II; not runtime proof'
    (out / 'spec2-generation.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
