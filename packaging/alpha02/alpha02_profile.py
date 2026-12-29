"""Exact normal V7 campaign profile; independent of the Alpha 01 guards."""
from pathlib import Path
import importlib.util
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from tools import campaign_pe_layout as layout
from tools import campaign_freeport_terminal_alpha as terminal
from tools.campaign_roster_format import (ALPHA31_HOTFIX1_IMAGE_SHA, ALPHA31_AUTHORED_IMAGE_SHA, ALPHA31_CURTAIN_IMAGE_SHA,
                                         COLD_MAP_IMAGES)


def load_recorder():
    path = HERE.parent/'coop-alpha/alpha_record.py'
    spec = importlib.util.spec_from_file_location('alpha02_existing_recorder', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


r = load_recorder()
CODE_IMAGE_SHA = layout.SOURCE_SHA
IMAGE_SHA = ALPHA31_HOTFIX1_IMAGE_SHA
WORLD_MAP = IMAGE_SHA in COLD_MAP_IMAGES
AUTHORED = IMAGE_SHA in (ALPHA31_AUTHORED_IMAGE_SHA, ALPHA31_HOTFIX1_IMAGE_SHA)
HOTFIX = IMAGE_SHA == ALPHA31_HOTFIX1_IMAGE_SHA
CURTAIN = IMAGE_SHA in (ALPHA31_CURTAIN_IMAGE_SHA, ALPHA31_AUTHORED_IMAGE_SHA, ALPHA31_HOTFIX1_IMAGE_SHA)
SOURCE_ID = terminal.source_identity()
BUILD_SHA = '2561945110affeea951c95b91875de50f695110f5564b9b5e8a759b7f0d4adb8'
CONTRACT_SHA = '506a09bf46141a162f1d5680b74d4095a67418fca2da548da59e34b43f52cce5'
REFERENCES = {
    'mission01.mis': 'c34677c79b8eed2585bf94bcd78d7e36256bc832d85895a285d185348cffdc57',
    'bunker01.mis': '899e018f932d60ca110ee55dca92133ba5790ef77e000141074b582f036c6985',
    'mission02.mis': 'b4b5b20b80ad66a015e4271a0c1ca3456cfd90ced8327fe2e6435d714c9a4761',
    'mission03.mis': '6b365585e32e16ecee459093530c5d964c17b559a342e3f343b726d619f231cf',
}
# Original maps of the Bunkers after Alpha, read from the owner's own installed archives (pinned by the builder layout).
BUNKER_ARCHIVES = {'bunker02': 'core/mis-core_B.bos', 'bunker04': 'core/mis-core_D.bos'}
# Gamma ships as a loose file, which the game loads instead of the archive member (the pinned layout is the loose one).
BUNKER_LOOSE = {'bunker03': 'core/campaigns/missions/core/bunker03.mis',
                # Epsilon ships as a loose file too (it is also in mis-core_E.bos; the loose copy is what the game loads)
                'bunker05': 'core/campaigns/missions/core/bunker05.mis'}
MP22_SHA = '1aa9fff1d1c9ba705557a098078bb87100d04dfa6f742715094d0ff7e4780400'
MP22 = 'core/missions/coop/BrahminWood-MP22-OriginalSquadLoadout.mis'
NORMAL_M1 = 'core/missions/coop/BrahminWood-Alpha02-Unified.mis'
M1_ALIAS = 'core/missions/alpha02-continuation/BrahminWood-Base.mis'   # Alpha 3.2 M1 Co-op Load lobby map (a constant copy of GUEST_PAIR_M1, tools/campaign_m1_load.py)
GUEST_PAIR_M1 = 'core/missions/coop/BrahminWood-NewCampaign-Mick.mis'   # Alpha 3.2 New Campaign (Mick): Stitch owned by the Guest (one byte differs); the other four premades: tools/mission_preset_registry.py


# Later stories whose original map the game keeps only in an archive (no loose copy beside Missions 1-4).
STORY_ARCHIVES = {'mission05.mis': 'core/mis-core_B.bos', 'mission07.mis': 'core/mis-core_B.bos', 'mission08.mis': 'core/mis-core_B.bos', 'mission10.mis': 'core/mis-core_C.bos',
                  # Missions 10-15 (mission11 is a loose copy)
                  'mission12.mis': 'core/mis-core_C.bos', 'mission15.mis': 'core/mis-core_D.bos', 'mission16.mis': 'core/mis-core_D.bos',
                  'mission17.mis': 'core/mis-core_D.bos', 'mission19.mis': 'core/mis-core_D.bos',
                  # Missions 16-20 and the Calculator (mission23 and mission24 are loose copies)
                  'mission21.mis': 'core/mis-core_E.bos', 'mission22.mis': 'core/mis-core_E.bos',
                  'mission25.mis': 'core/mis-core_E.bos', 'mission26.mis': 'core/mis-core_E.bos'}


def story_original(app, originals, name):
    """The original map of a later story, as the engine would open it: a loose campaign copy takes precedence over the
    archive, so any loose copy (in any letter case) is the map to verify; without one, the pinned archive's member.  The
    caller checks the digest."""
    loose = [p for p in originals.iterdir() if p.name.casefold() == name.casefold()] if originals.is_dir() else []
    r.require(len(loose) <= 1, 'One original campaign story map required: ' + name)
    if loose or name not in STORY_ARCHIVES:
        return r.regular(loose[0] if loose else originals/name, 16*1024*1024)
    from io import BytesIO
    from zipfile import ZipFile
    member = 'campaigns/missions/core/' + name
    with ZipFile(BytesIO(r.regular(app/STORY_ARCHIVES[name], 64*1024*1024))) as archive:
        r.require(archive.namelist().count(member) == 1 and archive.getinfo(member).file_size <= 16*1024*1024,
                  'Original campaign story map required: ' + member)
        return archive.read(member)


def later_bunker_maps(app):
    """{stem: original map} of every admitted Bunker after Alpha."""
    from io import BytesIO
    from zipfile import ZipFile
    from tools import campaign_alpha4_progression as progression
    from tools import mission_bunker_continuation as bunker
    maps = {}
    for stem in progression.ADMITTED_BUNKERS[1:]:
        layout = bunker.LAYOUTS[stem]
        member = layout.source_path
        if stem in BUNKER_LOOSE:
            raw = r.regular(app/BUNKER_LOOSE[stem], 16*1024*1024)
        else:
            archive = r.regular(app/BUNKER_ARCHIVES[stem], 64*1024*1024)
            with ZipFile(BytesIO(archive)) as originals:
                r.require(originals.namelist().count(member) == 1 and originals.getinfo(member).file_size <= 16*1024*1024,
                          'Original campaign Bunker map required: ' + member)
                raw = originals.read(member)
        r.require(r.sha(raw) == layout.base_sha256, 'Original campaign Bunker map differs: ' + member)
        maps[stem] = raw
    return maps


def verify_inputs(app, originals):
    """Read originals only, retaining existing worker/build provenance contracts."""
    from tools import mission_fidelity as mission
    app, originals = r.safe_path(app), r.safe_path(originals)
    image = r.regular(app/'BOS.exe', 64*1024*1024)
    image_requirement = ('Exact co-op curtain BOS.exe required' if WORLD_MAP
                         else 'Exact co-op Windows-layout BOS.exe required')
    r.require(r.sha(image) == IMAGE_SHA, image_requirement)
    envelope = layout.inspect(image)
    refs = {}
    from tools import campaign_story_roster as story_roster
    for name, expected in {**REFERENCES, **story_roster.references()}.items():
        raw = story_original(app, originals, name)
        r.require(r.sha(raw) == expected, 'Original campaign reference differs: '+name)
        refs[name] = raw
    mp22 = r.regular(app/MP22, 16*1024*1024)
    r.require(r.sha(mp22) == MP22_SHA, 'Exact preserved MP22 reference required')
    normal = r.regular(app/NORMAL_M1, 16*1024*1024)
    expected, _ = mission.normal_m1(mp22, refs['mission01.mis'])
    from tools import mission_m1_fixes
    r.require(normal == (mission_m1_fixes.apply(expected) if HOTFIX else expected),
              'Normal M1 must have diagnostic ownership zones removed')
    mission_bytes = normal
    if HOTFIX:
        from tools import mission_guest_pair_m1 as guest_pair
        guest = r.regular(app/GUEST_PAIR_M1, 16*1024*1024)
        unfixed = guest_pair.build_bytes(expected)
        r.require(guest == mission_m1_fixes.apply(unfixed), 'Guest-pair M1 must differ from the normal M1 only in the owner of Stitch')
        mission_bytes = guest
        r.require(r.regular(app/M1_ALIAS, 16*1024*1024) == unfixed, 'First-mission continuation alias must be the Mick New Campaign map')
        from tools import mission_preset_registry as presets
        variants = {'missions/coop/' + NORMAL_M1.rsplit('/', 1)[1]: normal, presets.BY_KEY['mick']['base']: guest}     # every co-op M1 base map an M1 save may name
        for variant in presets.VARIANTS[1:]:
            data = r.regular(app/variant['path'], 16*1024*1024)
            r.require(r.sha(data) == presets.INSTALLED_SHA[variant['key']], 'Premade New Campaign map differs: ' + variant['file'])
            variants[variant['base']] = data
    inputs = dict(image=image, pe_layout=dict(machine=envelope['machine'],
                    optional_magic=envelope['optional_magic'],sections=envelope['section_count'],
                    gaps=len(envelope['gaps'])), references=refs, mp22=mp22, mission=mission_bytes,
                input_hashes={**REFERENCES, 'mp22': MP22_SHA, 'normal_m1': r.sha(normal),
                              **({'guest_pair_m1': r.sha(mission_bytes)} if HOTFIX else {}),
                              **({'newcampaign_' + v['key']: presets.INSTALLED_SHA[v['key']] for v in presets.VARIANTS[1:]} if HOTFIX else {})},
                **({'variants': variants} if HOTFIX else {}))
    if HOTFIX:
        bunker_maps = later_bunker_maps(app)
        inputs['bunker_maps'] = bunker_maps
        inputs['input_hashes'].update({stem + '.mis': r.sha(raw) for stem, raw in bunker_maps.items()})
    if WORLD_MAP:
        from tools import campaign_cold_map_lobby as cold_lobby
        from tools import mission_random_encounter_continuation as landscapes
        archive = r.regular(app/'core/Mis-Main_0.bos', 32*1024*1024)
        lobby = r.regular(app/'core'/cold_lobby.BASE, 16*1024*1024)
        archive_sha, lobby_sha = r.sha(archive), r.sha(lobby)
        r.require(archive_sha == landscapes.ARCHIVE_SHA, 'Exact original landscape archive required')
        r.require(lobby_sha == cold_lobby.HEADER_SHA, 'Exact original-derived map lobby required')
        inputs.update(original_encounters=archive, warrior_identity=True, world_map=True)
        if AUTHORED:
            inputs.update(authored_encounters=True, authored_revisits=True)
        inputs['input_hashes'].update(original_encounters=archive_sha, world_map_lobby=lobby_sha)
    return inputs


def loaded_checks(image):
    """Exact composed RX sections and routing hook spans, without any DLL writes.

    The frozen executable pins all file bytes. Match its added executable sections
    and base routing spans in the actual owned child before servicing workers.
    """
    from tools import campaign_unified_sources as pe
    from tools import campaign_unified_image as unified
    sections = pe.sections(image)
    checks = []
    for section in sections:
        if section.address >= 0x920000 and section.flags & 0x20000000:
            # VirtualSize includes zero-filled inter-section tails. Never slice
            # beyond file-backed code into the following raw section.
            backed = min(section.size, section.raw_size)
            for offset in range(0, backed, 262144):
                size = min(262144, backed-offset)
                checks.append((section.address+offset, image[section.raw+offset:section.raw+offset+size]))
    raw = r.regular(HERE/'normal-v7-loaded-contract.json',65536)
    r.require(r.sha(raw) == CONTRACT_SHA, 'Frozen V7 loaded contract differs')
    contract = r.document(raw)
    # Retain the contract of the unchanged N7 code build. IMAGE_SHA additionally
    # pins its corrected Windows PE envelope, not different native hooks.
    r.require(contract['build_sha256'] == BUILD_SHA and contract['image_sha256'] == CODE_IMAGE_SHA,
              'Frozen V7 loaded contract identity differs')
    spans = [(h['address'],h['bytes']) for h in contract['hooks']+contract['callbacks']]
    spans += list(terminal.HOOKS)
    spans += [(address,4) for address in unified.CALLBACKS]
    if WORLD_MAP:
        from tools import campaign_difficulty, campaign_encounter_recovery_alpha, campaign_host_lobby_difficulty
        from tools import campaign_lobby_controls, campaign_map_autosave
        from tools import campaign_cold_map_entry

        # Retain the loaded spans used by the MapRegistry launcher.
        spans += [
            (campaign_encounter_recovery_alpha.REFUSAL_HOOK, len(campaign_encounter_recovery_alpha.REFUSAL_COUNT)),
            (4686496, 6), (4727168, 6), (4973718, 5), (5226358, 6), (5324220, 8),
            (4695718, 6), (5226851, 8), (6500048, 6), (6544441, 5), (6838360, 5),
            (6956094, 5), (6959168, 6), (7709855, 12), (22545708, 5), (22545946, 5),
            (22741035, 5), (22757420, 39), (22757768, 16), (23121991, 13), (23123670, 5),
            (4730977, 6), (4731353, 6), (4907164, 6), (4915996, 6), (4916226, 5),
            (4916266, 6), (5197289, 7), (6404504, 10), (6516371, 5), (6944211, 5),
            (campaign_host_lobby_difficulty.HOOK, len(campaign_host_lobby_difficulty.DISPLACED)),
            (campaign_lobby_controls.OPEN_SELECTOR_SLOT, 4),
            (campaign_difficulty.OPTIONS_CALL, 5),
            (campaign_map_autosave.TICK, 5), (campaign_map_autosave.DESTINATION, 6),
            (campaign_map_autosave.CALL, 5), (campaign_map_autosave.QUICK_SAVE, 6),
        ]
        spans += [(address, 5) for address in campaign_cold_map_entry.START_SITES]
        if CURTAIN:
            from tools import campaign_loading_curtain
            spans += list(campaign_loading_curtain.HOOK_SPANS)
        if AUTHORED:
            from tools import campaign_authored_alpha31
            spans += list(campaign_authored_alpha31.hook_spans())
        if HOTFIX:
            from tools import campaign_alpha31_hotfix
            spans += list(campaign_alpha31_hotfix.hook_spans())
        spans += [(address, 6) for _, address, _, _, _ in campaign_cold_map_entry.INPUTS]
    for address, size in spans:
        r.require(type(address) is int and type(size) is int and 0 < size <= 4096,
                  'Bounded native hook span required')
        matches = [s for s in sections if s.address <= address and address+size <= s.address+s.raw_size]
        r.require(len(matches) == 1, 'Unique exact native hook section required')
        section = matches[0]; start = section.raw+address-section.address
        checks.append((address, image[start:start+size]))
    r.require(checks, 'No co-op loaded checks')
    return tuple(checks)


class ImageMismatch(ValueError):
    """The running game's bytes differ from the exact image.  Never retried or tolerated; a failed read is a different error."""


def verify_loaded(process, checks):
    process.check()
    for address, expected in checks:
        if process.read(address, len(expected)) != expected:
            raise ImageMismatch('Owned co-op executable span differs at '+hex(address))
    process.check()


def verify_startup(process):
    if WORLD_MAP:
        from tools import campaign_cold_map_confirmation, campaign_cold_map_departure, campaign_cold_map_entry
        from tools import campaign_difficulty, campaign_map_autosave
        regions = ((campaign_cold_map_entry.DATA, campaign_cold_map_entry.SIZE),
                   (campaign_cold_map_confirmation.DATA, campaign_cold_map_confirmation.STATE_BYTES),
                   (campaign_cold_map_departure.DATA, campaign_cold_map_departure.STATE_BYTES),
                   (campaign_difficulty.LOCKED, 8),
                   (campaign_map_autosave.STATE, campaign_map_autosave.STATE_SIZE))
        if CURTAIN:
            from tools import campaign_loading_curtain as curtain
            regions += ((curtain.DATA, curtain.STATE_BYTES),)
        for address, size in regions:
            r.require(process.read(address,size) == bytes(size), 'Fresh cold map state required')
    r.require(process.read(0xd02000,4) == b'\0'*4,
              'Fresh owned co-op startup context zero required')


def source_identity():
    """Record actual imported worker sources as well as launcher/recorder sources."""
    paths = {Path(__file__).resolve(), (HERE/'alpha02_launch.py').resolve(),
             (HERE/'alpha02_observe.py').resolve(), (HERE/'alpha02_workers.py').resolve(),
             (HERE/'normal-v7-loaded-contract.json').resolve(),
             (HERE.parent/'coop-alpha/alpha_snapshot_source.py').resolve(),Path(r.__file__).resolve()}
    for name, module in tuple(sys.modules.items()):
        if name.startswith('tools.') and getattr(module, '__file__', None):
            paths.add(Path(module.__file__).resolve())
    files = {str(path.relative_to(ROOT)): r.sha(r.regular(path, 2*1024*1024)) for path in sorted(paths)}
    return dict(sha256=r.sha(r.canonical(files)), files=files)
