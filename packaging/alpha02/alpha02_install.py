#!/usr/bin/env python3
"""Offline reconstruction of Fallout Tactics Co-op into a fresh independent game copy, the optional Solo Play copy, import of saves
from an earlier co-op folder and uninstall."""
import argparse
import errno
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import uuid
import zipfile
import zlib

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE));sys.path.insert(0,str(ROOT))
import alpha02_profile as profile

spec=importlib.util.spec_from_file_location('alpha02_legacy_install',ROOT/'packaging/coop-alpha/alpha_install.py')
safe=importlib.util.module_from_spec(spec);spec.loader.exec_module(safe)
FORMAT='fot-alpha02-package-1'
DELTA_FORMAT='fot-alpha02-native-copy-1'
CONTROL='.coop-alpha02'
MANIFEST='packaging/alpha02/package-manifest.json'
# Another package of this version with the same game and programs, by the SHA-256 of its manifest.  An installation it made can be checked
# and added to: the first 1.4 package, before the license and the readme were replaced, and the published 1.4 package, whose Setup looks
# for a GOG game only, and the first 1.4 package for Steam copies.
SAME_GAME=('cebc23c87400538760857fb5d31d0189406d627a019f0279a2ead70b11acbdf4',
           'a1d15dbe1bfa7c745b3de7b92f3128494f6e8c4c533afd93d123498fddb06d30',
           'a4d9fb1d1f7819997dd21cff68b56a0a43acdefe2df8627cbc97d63dfd458f3b')
SOLO_PINS='packaging/alpha02/solo-maps.json'       # the unpacked payloads of the Solo Play maps, made by the package build
SOLO_RECEIPT='coop-solo.json'                      # what the launcher checks before it starts Solo Play
INVENTORY=CONTROL+'/inventory.json'                # every file the installation created: all that uninstall removes
INVENTORY_FORMAT='fot-coop-inventory-1'
SAVES='core/user/save'
SETTINGS='core/bos.cfg'                            # the game's own options
# <game>-checkpoints is found by its name alone, beside the installation: where it is does not make anything in it ours.  These are the names the launcher's workers
# write there (campaign_checkpoint.publish, campaign_freeport_departure, campaign_map_checkpoint and its worker, campaign_export_recovery, and the temporaries of
# those writes and of publish_new).  Uninstall deletes only these, Setup does not install beside a folder that holds anything else, and only these are imported.
_HEX,_TEMP='[0-9a-f]{64}','[a-z0-9_]{8}'
_MEMBER=r'(?:save\.cam|(?:mission|bunker)[0-9]{2}\.sav|mission[tz][0-9]{2}\.sav)'
_BUNDLE=rf'(?:(?:checkpoint|receipt|ownership)\.json|{_MEMBER})'
_CACHE=rf'native-cache-{_HEX}'
_RECOVERED=rf'(?:manifest\.json|{_MEMBER})'
CHECKPOINT_FOLDERS=re.compile('|'.join((rf'auto-{_HEX}','recoveries',rf'recoveries/{_CACHE}','map-return-original',rf'\.pending-{_TEMP}',
    rf'\.pointer-{_TEMP}',rf'\.departure-{_TEMP}',rf'map-return-original/\.departure-{_TEMP}',rf'recoveries/\.native-cache-{_TEMP}',
    rf'recoveries/\.native-cache-{_TEMP}/{_CACHE}')),re.IGNORECASE|re.ASCII)
CHECKPOINT_FILES=re.compile('|'.join((rf'(?:depart|arrival|map)-{_HEX}\.json',rf'(?:map-native|authored)-{_HEX}\.sav',r'latest-automatic\.json',
    rf'auto-{_HEX}/{_BUNDLE}',rf'recoveries/{_CACHE}/{_RECOVERED}',rf'map-return-original/(?:{_HEX}\.bin|export-{_HEX}\.json)',
    rf'\.pending-{_TEMP}/{_BUNDLE}',rf'\.pointer-{_TEMP}/latest\.json',rf'(?:map-return-original/)?\.departure-{_TEMP}/record\.json',
    rf'recoveries/\.native-cache-{_TEMP}/{_CACHE}/{_RECOVERED}',rf'(?:(?:auto-{_HEX}|map-return-original|recoveries/{_CACHE})/)?\.coop-[0-9a-f]{{12}}\.tmp')),
    re.IGNORECASE|re.ASCII)
# What the game and the launcher themselves write into an installed folder, by exact name: uninstall removes these with the files
# Setup installed.  Anything else in the same folders is the player's and stays.
_STATE=r'(?:save\.cam|random\.sav|(?:mission|bunker)[0-9]{2}\.(?:sav|mis)|mission[tz][0-9]{2}\.(?:sav|mis))'
_TEMPFILE=r'(?:\.alpha02-load-[a-z0-9_]{8}|\.coop-[0-9a-f]{12}\.tmp)'
_TEMPSTATE=rf'\.(?:resume|resume-m2|completed-m2|native-m3-cold)-{_TEMP}/{_STATE}'
_ENTRY=r'[0-9a-f]{8}-[0-9a-f]{8}-[0-9a-f]{32}\.sav(?:\.coop\.json)?'
GAME_FILES=re.compile('|'.join((r'core/user/coop-crash\.bin',
    rf'core/user/\$\$current\$\$/(?:{_STATE}|warning\.txt|{_TEMPFILE}|{_TEMPSTATE})',
    rf'core/user/alpha02-continuation/(?:{_STATE}|unfinished-rollback\.json(?:\.unreadable(?:\.[0-9]+)?)?|{_TEMPFILE}|{_TEMPSTATE}|'
    rf'set-aside/(?:[0-9a-f]{{16}}-{_STATE}|{_TEMPFILE}))',
    rf'core/user/alpha02-load/(?:FOTCoop(?:Entry|Map)-{_ENTRY}|FOTCoopStart\.sav|(?:depart|guest|host)-ready\.bin|{_TEMPFILE}|'
    r'(?:received|send|map-save-published|map-save-request|session-export-preserved|latest-save)\.bin)',
    rf'core/missions/alpha02-continuation/(?:(?:Encounter-Base|BrahminWood-Base|World-Map-Lobby)\.mis|{_TEMPFILE})',
    rf'core/bos\.cfg\.{_TEMP}\.tmp',r'(?:.*/)?\.alpha-replace-[0-9a-f]{32}')),re.IGNORECASE|re.ASCII)
# In core/user/save, and only with "delete saves": saved games, what stands beside one while it is overwritten, and temporaries.
SAVE_FILES=re.compile(rf'(?:.*/)?(?:[^/]+\.sav(?:\.coop\.json|\.(?:fotold[2-9]?|fotnew[2-9]?|fotdone))?|{_TEMPFILE}|\.m1-auto-{_TEMP}/complete\.bin)',
    re.IGNORECASE)
REWRITTEN=re.compile(r'core/missions/alpha02-continuation/[^/]+\.mis',re.IGNORECASE)      # installed maps the launcher writes again for some Loads
# What is written beside <name>.sav and belongs to that save: its co-op record and what an interrupted overwrite leaves.
SIDE_FILE=re.compile(r'(.+\.sav)(?:\.coop\.json|\.(?:fotold[2-9]?|fotnew[2-9]?|fotdone))',re.IGNORECASE)
COMPILED=re.compile(r'((?:.*/)?)__pycache__/([^/.]+)\.cpython-[0-9]+(?:\.opt-[0-9])?\.pyc',re.IGNORECASE)
# Folder names that would be, or share, the campaign folder of another installation: every earlier build kept the campaign files of
# a game in <game>-alpha02-checkpoints, this one keeps them in <game>-checkpoints.
RESERVED_ENDINGS=('-alpha02','-checkpoints')
NATIVE_RECIPE='packaging/alpha02/native.recipe.json'
MISSION_RECIPE='packaging/alpha02/mp22.recipe.json'
ORIGINAL_SHA='c5b91fe56ef8de118ce22ccd5e6512f217ca16c8b8758ea14c626229eb5a4e40'
ORIGINAL_BYTES=5345342
# Steam ships a high-resolution patch (FOT_HiRes_Patch.exe) that changes six bytes of BOS.exe, and the result as BOS_HR.exe.  The offsets and
# both values of each byte are the ones in its readme.
HIRES_SHA='ae7ddade7f3c5c48552b54f72b795b3919477b789bba7c910db46c8e75c812d0'
HIRES_BYTES=((0xb345e,0x75,0x7c),(0xb3466,0x74,0x7d),(0x254638,0x75,0x7c),(0x254640,0x75,0x7c),(0x25464c,0x75,0x7c),(0x254654,0x75,0x7c))
MISSION_RECIPE_SHA='45c7367179a30c1121cb9140e7847bd7784a8a2bf42cbba0722901fd6f6bb70c'
MAX_PACKAGE_FILES=1024      # source members of one package (the Alpha 5 package has about 510; 512 was the limit up to the cp3j build)
MAX_NATIVE_INSERT=1024*1024
MAX_NATIVE_JSON=4*1024*1024
# The Windows front ends (graphical Setup and Launcher), their artwork and the private Python runtime they use.  These are the only
# binary members a package may carry; each is still pinned by size and SHA-256 in the manifest and verified like every other file.
RUNTIME_DIR='coop-runtime'
WINDOWS_PROGRAMS=('Fallout Tactics Co-op Setup.exe','Fallout Co-op Launcher.exe')
WINDOWS_ART=('packaging/windows/Fallout_Coop_Installer.png','packaging/windows/Fallout_Coop_Launcher.png')
RUNTIME_NAMES=('LICENSE.txt','_asyncio.pyd','_bz2.pyd','_ctypes.pyd','_decimal.pyd','_elementtree.pyd','_hashlib.pyd','_lzma.pyd',
    '_multiprocessing.pyd','_overlapped.pyd','_queue.pyd','_remote_debugging.pyd','_socket.pyd','_sqlite3.pyd','_ssl.pyd','_uuid.pyd',
    '_wmi.pyd','_zoneinfo.pyd','_zstd.pyd','libcrypto-3.dll','libffi-8.dll','libssl-3.dll','libtommath.dll','pyexpat.pyd','python.cat',
    'python.exe','python3.dll','python314._pth','python314.dll','python314.zip','pythonw.exe','select.pyd','sqlite3.dll',
    'unicodedata.pyd','vcruntime140.dll','vcruntime140_1.dll','winsound.pyd')
# The released Network Helper, unchanged, with the licence notices of its release and its version.
HELPER='packaging/windows/FalloutTacticsCOOPNetworkHelper.exe'
HELPER_NOTES=('packaging/windows/network-helper-version.txt','packaging/windows/network-helper-licences.txt')
WINDOWS_MEMBERS=frozenset((*WINDOWS_PROGRAMS,*WINDOWS_ART,HELPER,*HELPER_NOTES,*(RUNTIME_DIR+'/python/'+name for name in RUNTIME_NAMES)))
MAX_WINDOWS_MEMBER=8*1024*1024
MAX_HELPER=32*1024*1024


def member_bound(name):
    if name==HELPER:return MAX_HELPER
    return MAX_WINDOWS_MEMBER if name in WINDOWS_MEMBERS else MAX_NATIVE_JSON


BASES=('core/missions/alpha02-continuation/Bunker-Base.mis',
       'core/missions/alpha02-continuation/Freeport-Base.mis',
       'core/missions/alpha02-continuation/RockFalls-Base.mis')
OUTPUTS={'BOS.exe',profile.MP22,profile.NORMAL_M1,*BASES}
REPLACED={}       # generated files that REPLACE a pinned file of the source (carried in the copy): path -> the source file's SHA-256
ORIGINALS={'BOS.exe':ORIGINAL_SHA,
    'core/campaigns/missions/core/mission01.mis':'c34677c79b8eed2585bf94bcd78d7e36256bc832d85895a285d185348cffdc57',
    'core/entities_0.bos':'b580f6e56d7e74b24ac7df908f52d2ca81154060009dee40886bd4ce48311fec',
    **{'core/campaigns/missions/core/'+name:sha for name,sha in profile.REFERENCES.items()}}
if profile.WORLD_MAP:
    from tools import campaign_cold_map_lobby as cold_lobby
    from tools import mission_random_encounter_continuation as landscapes

    OUTPUTS.add('core/'+cold_lobby.BASE)
    ORIGINALS['core/Mis-Main_0.bos'] = landscapes.ARCHIVE_SHA
CURTAIN_ASSET='core/gui/coop-curtain/curtain.bmp'
if profile.CURTAIN:
    OUTPUTS.add(CURTAIN_ASSET)
    if profile.HOTFIX:
        # hotfix 3: one background per destination (Freeport, Rock Falls, random encounter; the Bunker one is curtain.bmp)
        from tools import campaign_curtain_art_table as destination_table
        OUTPUTS.update(destination_table.names())
        OUTPUTS.update(destination_table.alpha4_asset(key) for key in destination_table.ALPHA4_ART)
        OUTPUTS.update(destination_table.v1_asset(key) for key in destination_table.V1_ART)
if profile.AUTHORED:
    from tools import campaign_authored_aliases as authored_aliases
    OUTPUTS.update(authored_aliases.names())
if profile.HOTFIX:
    from tools import mission_preset_registry as presets
    OUTPUTS.update(v['path'] for v in presets.VARIANTS)      # Alpha 3.2 New Campaign: one map per original premade (the Guest owns Stitch and Farsight in all of them)
    OUTPUTS.add(profile.M1_ALIAS)      # Alpha 3.2 M1 Co-op Load lobby map
    from tools import campaign_alpha4_progression as progression
    from tools import mission_bunker_continuation as bunker_layouts
    # A later Bunker's retained co-op cache names its own derived base map: it must exist before the Bunker is reopened.
    OUTPUTS.update('core/'+bunker_layouts.LAYOUTS[stem].base_name for stem in progression.ADMITTED_BUNKERS[1:])
    # An admitted later story's lobby base, generated from its pinned original (a joining Guest needs it before delivery).
    from tools import campaign_story_roster as admitted_stories
    OUTPUTS.update('core/'+story.lobby for story in admitted_stories.admitted())
    from tools import campaign_mission1_roster as first_story
    OUTPUTS.add('core/'+first_story.LOBBY)      # V1.2: Mission 1 as a story mission
    from tools import mission_m20_locale as vault0_locale      # UP-20b: Maximus's seven lines keyed apart (a loose locale file beats the archive)
    OUTPUTS.add(vault0_locale.PATH)
    from tools import mission_calculator_name as calculator      # the Calculator's World Map marker gets its name: the game's loose text file plus one line
    OUTPUTS.add(calculator.PATH)
    REPLACED[calculator.PATH]=ORIGINALS[calculator.PATH]=calculator.LOOSE_SHA256
    ORIGINALS.update({'core/campaigns/missions/core/'+story.stem+'.mis': story.sha256 for story in admitted_stories.admitted()
                      if story.stem+'.mis' not in profile.STORY_ARCHIVES})     # archived maps are checked as they are read


def native_document(raw):
    safe.require(len(raw)<=MAX_NATIVE_JSON,'Native recipe JSON bound')
    value=json.loads(raw,object_pairs_hook=safe._pairs,
        parse_constant=lambda _:safe.require(False,'Nonfinite native recipe'))
    safe.require(type(value)is dict,'Native recipe object required')
    return value


def validate_native(recipe):
    safe.keys(recipe,('format','source','output','operations'))
    safe.require(recipe['format']==DELTA_FORMAT,'Separate co-op native recipe required')
    for key in ('source','output'):
        safe.keys(recipe[key],('bytes','sha256'));safe.integer(recipe[key]['bytes'],1);safe.digest(recipe[key]['sha256'])
    safe.require(recipe['source']==dict(bytes=ORIGINAL_BYTES,sha256=ORIGINAL_SHA),
                 'Pinned pristine executable source required')
    safe.require(recipe['output']['sha256']==profile.IMAGE_SHA,'Exact accepted co-op image required')
    operations=recipe['operations']
    safe.require(type(operations)is list and 0<len(operations)<=20000,'Native operation bound')
    size=inserted=0
    for operation in operations:
        safe.require(type(operation)is dict and len(operation)==1,'One native operation required')
        if 'copy'in operation:
            value=operation['copy'];safe.require(type(value)is list and len(value)==2,'Native copy span required')
            at,count=value;safe.integer(at);safe.integer(count,1)
            safe.require(at+count<=recipe['source']['bytes'],'Native copy exceeds original')
            size+=count
        elif 'insert'in operation:
            value=operation['insert']
            safe.require(type(value)is str and safe.HEX.fullmatch(value)and len(value)%2==0,
                         'Native authored edit bytes required')
            count=len(value)//2;safe.require(0<count<=8192,'Native insert chunk bound')
            size+=count;inserted+=count
        else:raise ValueError('Unknown native operation')
        safe.require(size<=recipe['output']['bytes']and inserted<=MAX_NATIVE_INSERT,'Native output/literal bound')
    safe.require(size==recipe['output']['bytes'],'Native output size differs')
    return recipe


def reconstruct_native(original,recipe):
    validate_native(recipe)
    safe.require(len(original)==ORIGINAL_BYTES and safe.sha(original)==ORIGINAL_SHA,'Pristine BOS.exe differs')
    chunks=[]
    for operation in recipe['operations']:
        if 'copy'in operation:
            at,count=operation['copy'];chunks.append(original[at:at+count])
        else:chunks.append(bytes.fromhex(operation['insert']))
    raw=b''.join(chunks)
    safe.require(dict(bytes=len(raw),sha256=safe.sha(raw))==recipe['output'],'Native reconstruction checksum differs')
    return raw


def generated_missions(source,mission_recipe):
    """Existing pure byte builders only: no emitters, assembler or game saves."""
    from tools import mission_fidelity as fidelity
    from tools import mission_bunker_continuation as bunker
    from tools import mission_freeport_continuation as freeport
    from tools import mission_rockfalls_continuation as rockfalls
    from tools import campaign_bunker_load as load
    from tools import mission_campaign_failure as failure
    mp22=safe.reconstruct(source,mission_recipe)
    safe.require(safe.sha(mp22)==profile.MP22_SHA,'MP22 recipe output differs')
    refs=source/'core/campaigns/missions/core'
    normal,_=fidelity.normal_m1(mp22,safe.regular(refs/'mission01.mis'))
    b,_=bunker.base_bytes(safe.regular(refs/'bunker01.mis'))
    f,_=freeport.base_bytes(safe.regular(refs/'mission02.mis'))
    f,_=fidelity.continuation_base(f,safe.regular(refs/'mission02.mis'))
    f,_=failure.adapt(f,context='freeport')
    r,_=rockfalls.base_bytes(safe.regular(refs/'mission03.mis'))
    r,_=fidelity.continuation_base(r,safe.regular(refs/'mission03.mis'))
    if profile.WORLD_MAP:
        # Retain the Rock Falls behavior already shipped in MapRegistry.
        r,_=failure.adapt(r,context='rockfalls')
    generated = {profile.MP22:mp22,profile.NORMAL_M1:normal,
        BASES[0]:load.selectable_base(b),BASES[1]:f,BASES[2]:load.selectable_base(r)}
    if profile.HOTFIX:
        from tools import mission_guest_pair_m1 as guest_pair
        from tools import mission_m1_fixes
        # The playable New Campaign maps carry the Brahmin Wood script corrections; the Load alias (terrain only) does not.
        generated[profile.NORMAL_M1] = mission_m1_fixes.apply(normal)
        generated[profile.M1_ALIAS] = guest_pair.build_bytes(normal)
        generated[profile.GUEST_PAIR_M1] = mission_m1_fixes.apply(generated[profile.M1_ALIAS])
        from tools import mission_preset_registry as presets
        for variant in presets.VARIANTS[1:]:
            # Snake, Peter, Betty, Wilma: reconstructed from the owner's own mission01.mis and the premade's entity templates by a standard bounded recipe
            recipe=safe.regular(ROOT/variant['recipe'],16*1024*1024)
            safe.require(safe.sha(recipe)==presets.RECIPE_SHA[variant['key']],'Premade recipe differs: '+variant['key'])
            built=safe.reconstruct(source,recipe)
            safe.require(safe.sha(built)==presets.SHA[variant['key']],'Premade map differs: '+variant['key'])
            generated[variant['path']]=mission_m1_fixes.apply(built)
            safe.require(safe.sha(generated[variant['path']])==presets.INSTALLED_SHA[variant['key']],
                         'Corrected premade map differs: '+variant['key'])
        for stem, original in profile.later_bunker_maps(source).items():
            layout = bunker.LAYOUTS[stem]
            generated['core/'+layout.base_name] = load.selectable_base(bunker.base_bytes(original, layout)[0])
    from tools import campaign_story_roster as story_roster, campaign_freeport_roster as shared
    for story in story_roster.admitted():
        # the later story's lobby base: the same bytes its preparation stages, so a joining Guest has it before delivery
        original = profile.story_original(source, refs, story.stem+'.mis')
        safe.require(safe.sha(original) == story.sha256, 'Original story map differs: ' + story.stem)
        mission = story_roster.mission(story.stem)
        header, _ = mission.adapter.base_bytes(original)
        generated['core/'+story.lobby], _, _ = shared._audited_base(header, original, mission.slug, False)
    from tools import campaign_mission1_roster as first_story
    original = safe.regular(source/'core/campaigns/missions/core/mission01.mis', 16*1024*1024)
    safe.require(safe.sha(original) == first_story.STORY.sha256, 'Original story map differs: ' + first_story.SLUG)
    generated['core/'+first_story.LOBBY] = first_story.lobby_base(original)
    if profile.HOTFIX:
        generated[vault0_locale.PATH] = vault0_locale.from_archive(safe.regular(source/vault0_locale.ARCHIVE, 32*1024*1024))
        generated[calculator.PATH] = calculator.corrected(safe.regular(source/calculator.PATH, 1024*1024))
    if profile.WORLD_MAP:
        archive = safe.regular(source/'core/Mis-Main_0.bos', 32*1024*1024)
        safe.require(safe.sha(archive) == landscapes.ARCHIVE_SHA, 'Original landscape archive differs')
        header = landscapes.lobby_header(archive)
        safe.require(safe.sha(header) == cold_lobby.HEADER_SHA, 'Original-derived map lobby differs')
        generated['core/'+cold_lobby.BASE] = header
    if profile.CURTAIN:
        from tools import campaign_curtain_art as art
        generated[CURTAIN_ASSET] = art.bmp()
        if profile.HOTFIX:
            from tools import campaign_curtain_art_destinations as destination_art   # embeds the images: imported only here, never at launch
            generated.update(destination_art.files())
            from tools import campaign_curtain_art_table as destination_table
            for key in destination_table.ALPHA4_ART:      # Alpha 4 backgrounds travel as bounded text members of the package
                text = safe.regular(ROOT/destination_table.member(key), destination_table.MAX_MEMBER)
                generated[destination_table.alpha4_asset(key)] = destination_table.alpha4_bmp(key, text)
            for key in destination_table.V1_ART:          # Release V1: Bunker and encounter pools, late missions
                text = safe.regular(ROOT/destination_table.v1_member(key), destination_table.MAX_MEMBER)
                generated[destination_table.v1_asset(key)] = destination_table.v1_bmp(key, text)
    if profile.AUTHORED:
        generated.update(authored_aliases.files(safe.regular(source/'core/Mis-Main_0.bos', 32*1024*1024)))
    return generated


def original_program(source):
    """The original BOS.exe of a game folder.  Where only the high-resolution patch was applied, it is undone in memory; the folder itself
    is never changed.  Any other program is refused: BOS.exe of the co-op game is built from parts of exactly this one."""
    raw=safe.regular(source/'BOS.exe')
    if safe.sha(raw)==HIRES_SHA:
        undone=bytearray(raw)
        for offset,before,_ in HIRES_BYTES:undone[offset]=before
        raw=bytes(undone)
    safe.require(safe.sha(raw)==ORIGINAL_SHA,'Unsupported original input: BOS.exe.  Another patch or mod changed it, or it is from another '
        'edition of the game.  Steam can restore it: Properties, Installed Files, Verify integrity of game files.')
    return raw


def input_files(source):
    original_program(source)
    for name,digest in ORIGINALS.items():
        if name=='BOS.exe':continue
        safe.require(safe.sha(safe.regular(source/name))==digest,'Unsupported original input: '+name)


def importable_at_root(name):
    """A source file the installed scripts could import from the game folder, in place of their own or a library module."""
    parts=name.casefold().split('/')
    return parts[-1].endswith(('.py','.pyc','.pyw','.pyd','.so'))and(len(parts)==1 or len(parts)==2 and parts[1].split('.')[0]=='__init__')


def merged_namespace(source,owned_files):
    """Reject case aliases and file/directory conflicts before publication.

    Include every directory, including empty ones: a source core/Missions must
    not coexist with generated core/missions on Linux then alias on Windows.
    """
    names={}
    def add(name,kind):
        parts=safe.relative(name).parts
        for index in range(1,len(parts)+1):
            current='/'.join(parts[:index]);entry=(current,kind if index==len(parts)else'directory')
            previous=names.setdefault(current.casefold(),entry)
            safe.require(previous[0]==entry[0],'Case-colliding merged namespace: '+current)
            safe.require(previous[1]==entry[1],'Merged namespace file/directory conflict: '+current)
    for name in sorted(owned_files):add(name,'file')
    for folder,dirs,files in os.walk(source,followlinks=False):
        for name,kind in [(name,'directory')for name in dirs]+[(name,'file')for name in files]:
            path=safe.checked_path(Path(folder)/name)
            add(path.relative_to(source).as_posix(),kind)


def package(root=ROOT):
    root=safe.checked_path(Path(root).absolute())
    raw=safe.regular(root/MANIFEST,safe.MAX_JSON);manifest=safe.document(raw)
    safe.keys(manifest,('format','image_sha256','build_sha256','native_source_identity','files','generated'))
    safe.require(manifest['format']==FORMAT and manifest['image_sha256']==profile.IMAGE_SHA
        and manifest['build_sha256']==profile.BUILD_SHA and manifest['native_source_identity']==profile.SOURCE_ID,
        'Exact accepted package identity required')
    safe.require(type(manifest['files'])is dict and 10<=len(manifest['files'])<=MAX_PACKAGE_FILES,'Package file bound')
    seen=set();files={}
    for name,entry in manifest['files'].items():
        rel=safe.relative(name)
        safe.require(name.casefold()not in seen,'Case-colliding package path');seen.add(name.casefold())
        allowed=name in WINDOWS_MEMBERS or(len(rel.parts)==2 and rel.parts[0]=='tools' and rel.suffix=='.py')or(
            len(rel.parts)==3 and rel.parent.as_posix()in('packaging/alpha02','packaging/coop-alpha')
            and(rel.suffix in('.py','.json','.md','.cmd','.sh','.txt')or rel.name=='LICENSE'))
        safe.require(allowed and name not in OUTPUTS and name!=MANIFEST,'Source-only package path required')
        safe.keys(entry,('bytes','sha256'));safe.integer(entry['bytes'],1,member_bound(name));safe.digest(entry['sha256'])
        value=safe.regular(root/name,member_bound(name))
        safe.require(dict(bytes=len(value),sha256=safe.sha(value))==entry,'Package checksum differs: '+name)
        files[name]=value
    required={NATIVE_RECIPE,MISSION_RECIPE,'packaging/alpha02/alpha02_install.py',
        'packaging/alpha02/alpha02_launch.py','packaging/alpha02/alpha02_profile.py',
        'packaging/alpha02/alpha02_observe.py','packaging/alpha02/alpha02_workers.py',
        'packaging/alpha02/normal-v7-loaded-contract.json',
        'packaging/coop-alpha/alpha_install.py','packaging/coop-alpha/alpha_record.py',
        'packaging/coop-alpha/alpha_snapshot_source.py'}
    safe.require(required<=files.keys(),'Required launcher/installer/runtime files missing')
    safe.require(safe.sha(files[MISSION_RECIPE])==MISSION_RECIPE_SHA,'Preserved MP22 recipe differs')
    validate_native(native_document(files[NATIVE_RECIPE]))
    safe.validate_recipe(safe.document(files[MISSION_RECIPE]))
    safe.require(type(manifest['generated'])is dict and set(manifest['generated'])==OUTPUTS,'Generated paths differ')
    for entry in manifest['generated'].values():
        safe.keys(entry,('bytes','sha256'));safe.integer(entry['bytes'],1);safe.digest(entry['sha256'])
    safe.require(manifest['generated']['BOS.exe']['sha256']==profile.IMAGE_SHA,'Generated image differs')
    files[MANIFEST]=raw
    return manifest,files


def no_cancel():pass


def cancel_check(path):
    """The Setup window asks for cancellation by creating this file; the installer stops at its next step and removes its stage."""
    def check():
        safe.require(path is None or not Path(path).exists(),'Installation cancelled')
    return check


def clean_source(source,files):
    """The inventory of an unmodified source, refused if it carries files that the co-op installation would take for its own."""
    for _ in os.walk(source,followlinks=False,onerror=stop):pass      # a folder that cannot be listed would be left out unsaid
    entries=safe.inventory(source);names={name.casefold()for name,_,_ in entries}
    reserved={name.casefold()for name in files}|{name.casefold()for name in OUTPUTS if name!='BOS.exe'and name not in REPLACED}
    safe.require(not names&reserved and not any(name.split('/')[0]in(CONTROL,'tools','packaging',RUNTIME_DIR)for name in names)
        and SOLO_RECEIPT not in names and not (source/CONTROL).exists(),
                 'Source contains existing Alpha/support files')
    carried=sorted(name for name in names if importable_at_root(name))
    safe.require(not carried,'Source contains Python files at its top level: '+', '.join(carried[:5]))
    return entries


def copy_source(source,stage,entries,progress,check):
    total=sum(size for _,size,_ in entries);copied=0;last_percent=0
    progress('Copying original game files: 0%')
    for index,(name,size,stamp) in enumerate(entries,1):
        check()
        old=source/name;destination=stage/name
        safe.require(safe.signature(old.lstat())==stamp,'Source changed before copy: '+name)
        destination.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(old,destination,follow_symlinks=False)
        safe.require(safe.hash_file(old)==safe.hash_file(destination)and safe.signature(old.lstat())==stamp,
                     'Source/copy changed: '+name)
        copied+=size;percent=copied*100//max(total,1)
        if percent>=last_percent+10 or index==len(entries):
            progress(f'Copying original game files: {percent}% ({index}/{len(entries)} files)')
            last_percent=percent
    for folder,dirs,_ in os.walk(source,followlinks=False):
        for name in dirs:(stage/Path(folder).relative_to(source)/name).mkdir(parents=True,exist_ok=True)
    safe.require(safe.inventory(source)==entries,'Source tree changed during copy');input_files(source)


def full_colour(stage):
    """Steam's copy of the game comes with 16-bit colour, with which the game can stop at the start ("Could not create primary and back
    surfaces"), as current Windows has 32-bit screen modes.  The new copy gets 32; the original folder keeps its setting.
    A write-protected file (some players protect it to keep their resolution) is changed too and stays protected."""
    path=stage/SETTINGS
    if not path.is_file() or path.stat().st_size>1024*1024:return
    raw=safe.regular(path,1024*1024)
    new=re.sub(rb'(?m)^(\{display\.bpp\} = \{)16(?=\}\r?$)',rb'\g<1>32',raw)
    if new==raw:return
    mode=stat.S_IMODE(path.stat().st_mode)
    os.chmod(path,mode|stat.S_IWRITE);safe._replace(path,new,safe.sha(raw));os.chmod(path,mode)      # Windows does not replace a protected file


def long_path(path):
    """Windows: the path with its long names, so that a short 8.3 spelling of a folder leads to the same neighbours."""
    if os.name!='nt':return path
    ctypes,wintypes,kernel=windows_kernel()
    kernel.GetLongPathNameW.argtypes=(wintypes.LPCWSTR,wintypes.LPWSTR,wintypes.DWORD);kernel.GetLongPathNameW.restype=wintypes.DWORD
    buffer=ctypes.create_unicode_buffer(32768)
    length=kernel.GetLongPathNameW(str(path),buffer,len(buffer))
    return Path(buffer.value)if 0<length<len(buffer)else path                     # 0: nothing there yet


def folder_name_allowed(target,advice='Choose another folder name.'):
    """Refuse a game folder that would be, or keep its campaign files in, the campaign folder of another installation.  Windows
    drops dots and spaces at the end of a name, so they do not make it another name."""
    target=long_path(target)
    name=target.name.rstrip('. ')
    for ending in RESERVED_ENDINGS:
        if not name.casefold().endswith(ending):continue
        # "X-alpha02" would keep its files in "X-alpha02-checkpoints"; "X-checkpoints" is itself the folder of "X"
        shared=target.parent/(name+'-checkpoints'if ending=='-alpha02'else name)
        raise ValueError('%s  A game folder whose name ends in "-alpha02" or "-checkpoints" would share the campaign files of another '
            'installation: as "%s" it would use %s, which belongs to a game installed in "%s".'%(advice,name,shared,name[:-len(ending)]))


def campaign_drive(folder,advice='Choose a folder on another drive.'):
    """Refuse a drive on which a Host cannot keep a campaign.  The automatic saves and the campaign files become visible as a second
    name of a finished file (a hard link), which exFAT and FAT32 do not have.  Tried for real, on two small files that go again."""
    from tools import campaign_transient_io as transient
    with tempfile.TemporaryDirectory(prefix='.coop-drive-test-',dir=folder)as probe:
        first=Path(probe)/'first';first.write_bytes(b'co-op')
        try:transient.retry('drive-test',lambda:os.link(first,Path(probe)/'second'))
        except OSError as error:
            reason=error.strerror or type(error).__name__
            if getattr(error,'winerror',None)not in(1,50)and error.errno not in(errno.EPERM,errno.EOPNOTSUPP,errno.ENOSYS):
                raise ValueError('The automatic saves could not be tried in %s: %s.  A security program may be blocking it, or the drive is '
                    'full.  %s'%(folder,reason,advice))from None
            raise ValueError('The drive of %s cannot keep a co-op campaign: the automatic saves need a drive formatted as NTFS (Linux: ext4 '
                'or btrfs, for example), not exFAT or FAT32.  %s  (%s)'%(folder,advice,reason))from None


def stop(error):raise error


def write_inventory(stage,made_for=None):
    """Every file of the finished stage, and the inventory itself: uninstall removes these, as long as they are as installed, and
    leaves any other file.  A co-op installation gets an id of its own; ``made_for`` is the id of the one a Solo Play folder is
    set up for."""
    names,hashes=[INVENTORY],{}
    for folder,_,files in os.walk(stage,onerror=stop):
        for name in files:
            relative=(Path(folder)/name).relative_to(stage).as_posix()
            names.append(relative);hashes[relative]=safe.hash_file(Path(folder)/name)[1]
    listing=dict(format=INVENTORY_FORMAT,files=sorted(names),sha256=hashes)
    if co_op(stage):listing['id']=uuid.uuid4().hex
    if made_for is not None:listing['made_for']=made_for
    (stage/INVENTORY).parent.mkdir(exist_ok=True)
    safe.write_new(stage/INVENTORY,safe.canonical(listing))


def fresh_stage(target,required):
    safe.require(shutil.disk_usage(target.parent).free>=required,'Insufficient independent-copy space')
    stage=Path(tempfile.mkdtemp(prefix='.alpha02-stage-',dir=target.parent));info=stage.stat()
    return stage,(info.st_dev,info.st_ino)


def discard_stage(stage,identity):
    if stage.exists():
        safe.require((stage.stat().st_dev,stage.stat().st_ino)==identity,'Staging identity changed')
        safe.remove_tree(stage)


def install(source,target,package_root=ROOT,*,progress=None,check=no_cancel):
    progress=progress or (lambda message:None)
    progress('Checking original files and package...')
    source,target,package_root=safe.independent(Path(source).absolute(),Path(target).absolute(),Path(package_root).absolute())
    folder_name_allowed(target)
    safe.require(not target.exists()and target.parent.is_dir(),'Fresh target and existing parent required')
    campaign_drive(target.parent)
    beside=checkpoints_of(target)
    safe.independent(source,target,package_root,beside)                     # the campaign files are written beside the game
    safe.require(not holds(beside),'Choose another folder name; "Bring saves" takes your games along.  The folder %s already holds '
                 'files, and the new game would keep its campaign files there.'%beside)
    manifest,files=package(package_root);input_files(source)
    entries=clean_source(source,files)
    owned_files=set(files)|OUTPUTS|{CONTROL+'/original-BOS.exe',CONTROL+'/ownership.json',INVENTORY}
    merged_namespace(source,owned_files)
    original=original_program(source)
    check();progress('Building and validating mod files...')
    outputs=generated_missions(source,safe.document(files[MISSION_RECIPE]))
    outputs['BOS.exe']=reconstruct_native(original,native_document(files[NATIVE_RECIPE]))
    profile.layout.inspect(outputs['BOS.exe'])
    safe.require({name:dict(bytes=len(raw),sha256=safe.sha(raw))for name,raw in outputs.items()}==manifest['generated'],
                 'Generated mission/image identities differ')
    check()
    required=sum(size for _,size,_ in entries)+sum(map(len,files.values()))+sum(map(len,outputs.values()))+ORIGINAL_BYTES+16*1024*1024
    stage,identity=fresh_stage(target,required)
    published=False
    try:
        copy_source(source,stage,entries,progress,check);full_colour(stage)
        merged_namespace(source,owned_files)
        progress('Installing mod files...')
        control=stage/CONTROL;control.mkdir();safe.write_new(control/'original-BOS.exe',original)
        for name,raw in outputs.items():
            path=stage/name;path.parent.mkdir(parents=True,exist_ok=True)
            if name=='BOS.exe':safe._replace(path,raw,safe.sha(safe.regular(path)))      # the copy of the source's own file
            elif name in REPLACED:safe._replace(path,raw,REPLACED[name])      # the copy of the source's own file
            else:safe.write_new(path,raw)
        for name,raw in files.items():
            path=stage/name;path.parent.mkdir(parents=True,exist_ok=True);safe.write_new(path,raw)
            if name.endswith('.sh'):path.chmod(0o755)
        ownership=dict(format=FORMAT,state='active',package_sha256=safe.sha(files[MANIFEST]),generated=manifest['generated'])
        safe.write_new(control/'ownership.json',safe.canonical(ownership))
        check();progress('Verifying installed executable, PE layout and campaign files...')
        profile.verify_inputs(stage,stage/'core/campaigns/missions/core')
        write_inventory(stage)
        check();safe.require(not target.exists(),'Target appeared during installation')
        safe.require(not holds(beside),'Files appeared in %s while the game was copied, so it was not installed there.'%beside)
        safe.publish_directory(stage,target);published=True
        progress('Installation complete.')
        return dict(status='installed',target=str(target),image_sha256=profile.IMAGE_SHA,
            package_sha256=ownership['package_sha256'],original_source_unchanged=True)
    finally:
        if not published:discard_stage(stage,identity)


def install_solo(source,target,package_root=ROOT,*,progress=None,check=no_cancel,made_for=None):
    """The Solo Play folder: a full copy of the original game, the same BOS.exe as co-op and the corrected maps as loose files.
    ``made_for`` is the co-op game it belongs to; only that game's uninstall takes it along."""
    from tools import solo_maps
    progress=progress or (lambda message:None)
    progress('Checking original files for Solo Play...')
    source,target,package_root=safe.independent(Path(source).absolute(),Path(target).absolute(),Path(package_root).absolute())
    folder_name_allowed(target)
    safe.require(not target.exists()and target.parent.is_dir(),'Fresh target and existing parent required')
    owner=None if made_for is None else installation_id(made_for)
    safe.require(made_for is None or owner is not None,'%s is not a co-op game of this version, so Solo Play cannot be set up for it'%made_for)
    manifest,files=package(package_root);input_files(source)
    entries=clean_source(source,files)
    safe.require(SOLO_PINS in files,'The package carries no Solo Play pins')
    original=original_program(source)
    check();progress('Building the Solo Play maps...')
    outputs=solo_maps.build(source,safe.regular)
    safe.require(solo_maps.pins(outputs)==safe.document(files[SOLO_PINS]),'Solo Play maps differ from the release')
    outputs['BOS.exe']=reconstruct_native(original,native_document(files[NATIVE_RECIPE]))
    check()
    stage,identity=fresh_stage(target,sum(size for _,size,_ in entries)+sum(map(len,outputs.values()))+16*1024*1024)
    published=False
    try:
        merged_namespace(source,set(outputs)|{SOLO_RECEIPT,INVENTORY})
        copy_source(source,stage,entries,progress,check);full_colour(stage)
        progress('Installing Solo Play files...')
        for name,raw in outputs.items():
            path=stage/name;path.parent.mkdir(parents=True,exist_ok=True)
            if path.exists():safe._replace(path,raw,safe.sha(safe.regular(path)))      # the copy of the source's own file
            else:safe.write_new(path,raw)
        receipt=dict(format='fot-coop-solo-1',image_sha256=profile.IMAGE_SHA,files={name:safe.sha(raw)for name,raw in sorted(outputs.items())})
        safe.write_new(stage/SOLO_RECEIPT,safe.canonical(receipt))
        write_inventory(stage,owner)
        check();safe.require(not target.exists(),'Target appeared during installation')
        safe.publish_directory(stage,target);published=True
        progress('Solo Play installed.')
        return dict(status='solo_installed',target=str(target),image_sha256=profile.IMAGE_SHA,files=len(receipt['files']))
    finally:
        if not published:discard_stage(stage,identity)


WINDOWS=os.name=='nt'
SHARING=(32,33)                                    # ERROR_SHARING_VIOLATION, ERROR_LOCK_VIOLATION: another program holds the file
FILE_DELETE,GENERIC_WRITE,GENERIC_READ=0x00010000,0x40000000,0x80000000


def windows_kernel():
    import ctypes
    from ctypes import wintypes
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateFileW.restype=kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.CreateFileW.argtypes=(wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,
                                 wintypes.DWORD,wintypes.HANDLE)
    kernel.OpenProcess.argtypes=(wintypes.DWORD,wintypes.BOOL,wintypes.DWORD)
    kernel.QueryFullProcessImageNameW.argtypes=(wintypes.HANDLE,wintypes.DWORD,wintypes.LPWSTR,ctypes.POINTER(wintypes.DWORD))
    kernel.CloseHandle.argtypes=(wintypes.HANDLE,)
    return ctypes,wintypes,kernel


def open_error(path,access):
    """Windows: the error of opening an existing file for this access while granting every sharing, or 0."""
    ctypes,wintypes,kernel=windows_kernel()
    handle=kernel.CreateFileW(str(path),access,7,None,3,0x00200000,None)      # OPEN_EXISTING, a link itself
    if handle==wintypes.HANDLE(-1).value:return ctypes.get_last_error()
    kernel.CloseHandle(handle);return 0


def blocked(error):
    """What to say when Windows refuses a file because a security program reports it, or None.  Python names that only "[Errno 22] Invalid
    argument", so the same file is asked for once more for the error of Windows itself."""
    if not WINDOWS or not isinstance(error,OSError)or not isinstance(error.filename,(str,os.PathLike)):return None
    code=getattr(error,'winerror',None)
    if code is None and error.errno==errno.EINVAL:
        try:code=open_error(error.filename,GENERIC_READ)
        except Exception:return None                                          # the first error is the one to report
    if code not in(225,226):return None                                       # ERROR_VIRUS_INFECTED, ERROR_VIRUS_DELETED
    return ('Windows blocked the file %s, because a security program reports it as a threat (Windows error %d).  Its name for the threat is in '
        'Windows Security, Virus & threat protection, Protection history, or in the history of your own security program.  Please report '
        'it.'%(error.filename,code))


def running_images():
    """Windows: the program file of every running process this user may ask about."""
    ctypes,wintypes,kernel=windows_kernel()
    ids=(wintypes.DWORD*16384)();used=wintypes.DWORD()
    if not kernel.K32EnumProcesses(ids,ctypes.sizeof(ids),ctypes.byref(used)):return []
    found=[]
    for identity in ids[:used.value//ctypes.sizeof(wintypes.DWORD)]:
        handle=kernel.OpenProcess(0x1000,False,identity)                      # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:continue
        name=ctypes.create_unicode_buffer(32768);size=wintypes.DWORD(len(name))
        if kernel.QueryFullProcessImageNameW(handle,0,name,ctypes.byref(size)):found.append(name.value)
        kernel.CloseHandle(handle)
    return found


def in_use(folder,*,probe=True):
    """True when a game, launcher or Network Helper of this folder is running.  On Windows the running programs are compared with
    the folder's own; for a folder that is going to be changed (``probe``) write access is asked for as well, which also finds
    another user's game (a sharing violation; a read-only file answers "access denied" and is not in use).  Without ``probe``
    nothing is opened for writing.  On Linux a running Wine game has the folder as its working directory."""
    if WINDOWS:
        programs=[folder/name for name in('BOS.exe','Fallout Co-op Launcher.exe',HELPER,RUNTIME_DIR+'/python/python.exe')]
        programs=[path for path in programs if path.is_file()]
        if not programs:return False
        names={path.name.casefold()for path in programs}
        for image in running_images():
            if image.replace('\\','/').rsplit('/',1)[-1].casefold()not in names:continue
            for path in programs:
                try:
                    if os.path.samefile(image,path):return True
                except OSError:pass
        return probe and any(open_error(path,GENERIC_WRITE)in SHARING for path in programs)
    for process in Path('/proc').glob('[0-9]*'):
        try:
            if b'BOS.exe'in (process/'cmdline').read_bytes() and os.path.samefile(process/'cwd',folder):return True
        except OSError:pass
    return False


def installed_folder(target):
    """An installation of this program (co-op or Solo Play) with its inventory."""
    target=long_path(safe.checked_path(Path(target).absolute()))
    safe.require(target.is_dir()and((target/CONTROL/'ownership.json').is_file()or(target/SOLO_RECEIPT).is_file())
        and(target/INVENTORY).is_file(),'Not a co-op installation of this version: '+str(target))
    return target


# An uninstall that cannot finish must be able to run again, and Windows starts it from the installed folder: the Setup program there
# copies the Python runtime, packaging and tools and runs them.  So those go after everything else, in this order, the control files
# after them and the list of installed files at the very end; and from the first of them that cannot be removed, the ones already
# removed are put back.  The copy of the original game is not needed for that and goes with the game files.
NEEDED_AGAIN=2                      # from this rank on a second try needs the file


def removal_rank(name):
    if name==INVENTORY:return 5
    if name==CONTROL+'/original-BOS.exe':return 0
    if name.startswith((CONTROL+'/',SOLO_RECEIPT)):return 4
    if name==WINDOWS_PROGRAMS[0]:return 3
    if name.startswith((RUNTIME_DIR+'/','packaging/','tools/')):return 2 if name.startswith(RUNTIME_DIR+'/')or name.endswith('.py')else 1
    return 0


def walk_own(root,unlisted=None):
    """(files, folders, links) below ``root`` as relative names.  A link or a junction is listed as such and never entered.  A
    folder that cannot be listed is an error, or with ``unlisted`` is named there and passed over."""
    files,folders,links=[],[],[]
    pending=['']
    while pending:
        here=pending.pop()
        try:
            with os.scandir(root/here)as entries:
                for entry in entries:
                    name=here+'/'+entry.name if here else entry.name
                    info=os.lstat(entry.path)
                    if safe.redirects(info):links.append(name)
                    elif stat.S_ISDIR(info.st_mode):folders.append(name);pending.append(name)
                    else:files.append(name)
        except OSError:
            if unlisted is None:raise
            unlisted.append(here)
    return files,folders,links


def holds(folder):
    """True unless there is nothing there, or an empty folder."""
    try:info=os.lstat(folder)
    except FileNotFoundError:return False
    if safe.redirects(info)or not stat.S_ISDIR(info.st_mode):return True
    with os.scandir(folder)as entries:return next(entries,None)is not None


def co_op(folder):
    """A folder the co-op installer made (it has the ownership receipt)."""
    return (folder/CONTROL/'ownership.json').is_file()


def is_solo(folder):
    """A Solo Play folder as Setup makes it: its receipt, and not a co-op installation, which may simply be named "... Solo"."""
    return (folder/SOLO_RECEIPT).is_file()and not co_op(folder)


def read_inventory(target):
    """The inventory: (its names, the SHA-256 of each as installed, the whole document)."""
    listing=safe.document(safe.regular(target/INVENTORY,safe.MAX_JSON))
    safe.require(listing.get('format')==INVENTORY_FORMAT and type(listing.get('files'))is list,'Unknown installation inventory')
    safe.require(type(listing.get('sha256'))is dict,'The installation in %s was made by another build.  Uninstall it with its own uninstaller '
                 '(Windows: Settings, Apps).'%target)
    return [safe.relative(name).as_posix()for name in listing['files']],listing['sha256'],listing


def installation_id(folder):
    """The random id a co-op installation was given, or None."""
    try:value=read_inventory(Path(folder).absolute())[2].get('id')
    except (OSError,ValueError,KeyError):return None
    return value if type(value)is str and re.fullmatch('[0-9a-f]{32}',value)else None


def made_for(solo,game):
    """True when Solo Play's own inventory holds the id of this very co-op installation.  Neither a name nor a path says it."""
    wanted=installation_id(game)
    try:return wanted is not None and read_inventory(Path(solo))[2].get('made_for')==wanted
    except (OSError,ValueError,KeyError):return False


def as_installed(target,name,hashes):
    """False for an installed file the player changed or replaced: it stays.  The control files are ours whatever they hold."""
    if name.startswith(CONTROL+'/')or name in(SOLO_RECEIPT,INVENTORY):return True
    known={hashes.get(name)}
    if name=='BOS.exe':known.add(ORIGINAL_SHA)                  # rolled back
    if name in REPLACED:known.add(REPLACED[name])
    try:return safe.hash_file(target/name)[1]in known
    except (OSError,ValueError):return False


def compiled(name,listed):
    """A .pyc Python wrote for an installed module, and no other."""
    found=COMPILED.fullmatch(name)
    return bool(found)and(found[1]+found[2]+'.py').casefold()in listed


def removal(target,delete_saves):
    """What uninstall may remove from one installation, in the order it goes, the saves found there, and for the installed files
    their SHA-256: each of those is looked at again immediately before it is deleted."""
    names,hashes,_=read_inventory(target)
    present=walk_own(target)[0]                                               # nothing reached through a link or a junction
    there={name.casefold()for name in present}
    listed={name.casefold()for name in names}
    root=SAVES.casefold()+'/'
    saves=[name for name in present if name.casefold().startswith(root)]
    installed={name for name in names if name.casefold()in there}             # a path that is missing now is not deleted later
    # a name the installation listed is an installed file, whatever the game also writes under it: it is compared first
    own={name for name in present if GAME_FILES.fullmatch(name)and name.casefold()not in listed or compiled(name,listed)}
    if delete_saves:
        own|={name for name in saves if SAVE_FILES.fullmatch(name[len(root):])}
        # written by the game and the launcher while a campaign is played, so they go with the saved games, changed or not
        own|={name for name in present if name.casefold()==SETTINGS or GAME_FILES.fullmatch(name)
              or name.casefold()in listed and REWRITTEN.fullmatch(name)}
    chosen=installed|own
    if not delete_saves:chosen={name for name in chosen if not name.casefold().startswith(root)}
    decided={name.casefold()for name in own}
    check={name:hashes for name in installed if name.casefold()not in decided}
    return sorted(chosen,key=lambda name:(removal_rank(name),name)),saves,check


def few(names,most=3):
    return ', '.join(names[:most])+(' and %d more'%(len(names)-most)if len(names)>most else'')


def count(number,what):
    return '%d %s%s'%(number,what,''if number==1 else's')


def checkpoints_of(target):
    """The campaign checkpoints of an installation: a folder beside it."""
    return target.parent/(target.name+'-checkpoints')


def unlink(path):
    try:path.unlink()
    except PermissionError:
        if path.is_symlink():raise                      # chmod would change what the link points at
        os.chmod(path,0o600);path.unlink()      # the copy of the original game keeps its read-only attribute


def can_try_again(folder):
    """The two control files without which no uninstaller takes the folder."""
    return (folder/INVENTORY).is_file()and(co_op(folder)or(folder/SOLO_RECEIPT).is_file())


def by_hand(folder,campaign):
    """What the player can do when a failed removal could not put back what the next one needs.  ``campaign``: a co-op folder."""
    window=('Close what uses the folder, then press Uninstall once more while this window is still open: it has its own copy of the '
            'uninstaller.  If that does not work, or the window is closed: ' if can_try_again(folder)else'')
    then=('then give the folder %s another name if it is there, run the downloaded Setup once more into the same folder and uninstall '
          'that, which also removes the shortcuts and the entry in Installed apps, and give the campaign folder its name back.'
          %checkpoints_of(folder) if campaign else 'then uninstall again.')
    return window+('%s Windows, copy the saved games in %s and anything else of your own in this folder somewhere else if you want to '
                   'keep them, delete the folder %s yourself, %s'%('restart' if window else'Restart',folder/SAVES,folder,then))


def remove_installed(target,names,saves,delete_saves,check):
    removed,failed=0,[]
    campaign=co_op(target)          # read before anything goes; a Solo Play folder has no campaign folder
    def remove(name):
        nonlocal removed
        path=target/name
        try:
            safe.checked_path(path.parent)
            if path.is_symlink()or path.is_file():
                if name in check and not as_installed(target,name,check[name]):return False      # changed: it stays
                unlink(path)
                removed+=1
                return True
        except (OSError,ValueError):failed.append(name)
        return False
    first=[name for name in names if removal_rank(name)<NEEDED_AGAIN]       # ``names`` is ordered by rank
    for name in first:remove(name)
    gone=[]                                                                 # (name, bytes) of what a second try needs
    for name in names[len(first):]:
        if failed:break
        path=target/name
        try:raw=path.read_bytes()if path.is_file()else None
        except OSError:failed.append(name);break
        if remove(name)and raw is not None:gone.append((name,raw))
    lost=[]                                                                 # of those, what could not be put back
    if failed:
        for name,raw in gone:
            try:safe.publish_new(target/name,raw)
            except (OSError,ValueError):lost.append(name)
    if target.exists():
        for folder in sorted(walk_own(target)[1],key=len,reverse=True)+['']:
            try:os.rmdir(target/folder)
            except OSError:pass
    left=sum(map(len,walk_own(target)[::2]))if target.exists()else 0
    if lost and(campaign or not can_try_again(target)):                     # the uninstaller itself lives in the co-op folder
        raise ValueError('The uninstaller in %s could not be put back together (missing now: %s).  %s'%(target,few(lost),by_hand(target,campaign)))
    safe.require(not failed,'%d files are still there, among them these that could not be removed (in use?): %s.  Close what uses '
        'them and uninstall again.'%(left,few(failed)))
    others=[]                                                             # what stayed and is not a save that was asked to stay
    if target.exists():
        files,_,links=walk_own(target)
        others=sorted(name for name in files+links if delete_saves or not name.casefold().startswith(SAVES.casefold()+'/'))
    notes=[]
    if others:notes.append('%s stayed in %s: yours, or changed after the installation (%s).'%(count(len(others),'file'),target,few(others)))
    # A campaign folder is never deleted: it is found by its name, and saves brought elsewhere may need it.
    checkpoints=checkpoints_of(target)
    try:kept=campaign and holds(checkpoints)
    except OSError:kept=True                                              # nothing after the removal may fail on that folder
    if kept:notes.append('The campaign files stay in %s.  Delete that folder yourself only if no installed game and no save you '
                         'keep uses it.'%checkpoints)
    return dict(status='uninstalled',target=str(target),removed=removed,files_left=left,
        saves_kept=0 if delete_saves else len(saves),checkpoints_kept=str(checkpoints)if kept else None,
        **(dict(note='  '.join(notes))if notes else{}))


def uninstall(target,*,delete_saves=False,solo=None,progress=None):
    """Remove what the installation created and what the game wrote for itself; saves stay unless ``delete_saves``, the campaign
    folder always stays, and so does any other file.  With ``solo`` the Solo Play folder is removed too, if it was set up for this
    game, after both folders have been found free: nothing is removed while a program of either is running or holds one of the
    files."""
    progress=progress or (lambda message:None)
    foreign=None
    if solo and not made_for(solo,installed_folder(target)):foreign,solo=(solo if os.path.lexists(solo)else None),None
    if solo:safe.require(is_solo(Path(solo)),'Nothing was removed.  Not a Solo Play folder (it has no '+SOLO_RECEIPT+', or it is a co-op installation of '
                          'its own): '+str(solo))
    folders=[installed_folder(folder)for folder in((solo,target)if solo else(target,))]
    for folder in folders:
        safe.require(not in_use(folder),'Nothing was removed.  Close the game, the launcher and the Network Helper first ('
                     +str(folder)+').')
    plans=[(folder,*removal(folder,delete_saves))for folder in folders]
    if WINDOWS:
        for folder,names,_,_ in plans:
            busy=[name for name in names if open_error(folder/name,FILE_DELETE)in SHARING]
            safe.require(not busy,'Nothing was removed.  Another program has files of '+str(folder)+' open: '+few(busy))
    progress('Removing files...')
    results=[]
    for folder,names,saves,check in plans:
        try:results.append(remove_installed(folder,names,saves,delete_saves,check))
        except (OSError,ValueError)as failure:
            if not solo:raise ValueError('Not removed completely: '+str(folder)+'.  '+str(failure))
            done=('Solo Play was removed.  The co-op folder '+str(folder)+' was not removed completely: ' if results else
                  'The Solo Play folder '+str(folder)+' was not removed completely and the co-op folder was not touched: ')
            raise ValueError(done+str(failure))
    result=results[-1] if not solo else dict(results[-1],solo=results[0])
    if foreign:
        note='%s was not set up for this game, so it stays.'%foreign
        result=dict(result,note='  '.join(part for part in(result.get('note'),note)if part))
    return result


def discard(target):
    """Take back an installation Setup made a moment ago, when the player cancels the rest: the files the installation listed, as
    installed, and nothing else.  The folder beside it with the campaign files was not made by this, and stays."""
    target=installed_folder(target)
    safe.require(not in_use(target),'Nothing was removed.  Close the game, the launcher and the Network Helper first ('+str(target)+').')
    listed,hashes,_=read_inventory(target)
    present=walk_own(target)[0]
    there={name.casefold()for name in present};known={name.casefold()for name in listed}
    installed=[name for name in listed if name.casefold()in there]
    names=set(installed)|{name for name in present if compiled(name,known)}
    return remove_installed(target,sorted(names,key=lambda name:(removal_rank(name),name)),[],False,{name:hashes for name in installed})


SAVE_LIMIT=256*1024*1024
EARLIER_CHECKPOINTS=('-checkpoints','-alpha02-checkpoints')      # the earlier builds named the folder <game>-alpha02-checkpoints


def is_folder(path):
    """Path.is_dir() that does not take "cannot be looked at" for "not there"."""
    try:return stat.S_ISDIR(os.stat(path).st_mode)
    except (FileNotFoundError,NotADirectoryError):return False


def tree_files(folder,problems):
    """The names of every file below ``folder``.  A folder that cannot be listed, and a link, which is not followed, go to
    ``problems``."""
    unlisted=[]
    files,_,links=walk_own(folder,unlisted)
    problems+=[folder/name for name in unlisted+links]
    return files


def campaign_files(folder,problems):
    """(the campaign files of an earlier checkpoint folder, how many other things it holds)."""
    try:
        info=os.lstat(folder)
        if safe.redirects(info):problems.append(folder);return [],1
        if not stat.S_ISDIR(info.st_mode):return [],1
    except FileNotFoundError:return [],0
    except OSError:problems.append(folder);return [],0
    unlisted=[]
    files,_,links=walk_own(folder,unlisted)
    problems+=[folder/name for name in unlisted]
    problems+=[folder/name for name in links if CHECKPOINT_FILES.fullmatch(name)or CHECKPOINT_FOLDERS.fullmatch(name)]
    ours=[name for name in files if CHECKPOINT_FILES.fullmatch(name)]
    return ours,len(files)-len(ours)+len(links)


def earlier_solo(old,problems):
    """The Solo Play folder of the earlier co-op folder, or None."""
    solo=old.parent/(old.name+' Solo')
    try:
        if not is_folder(solo/SAVES):return None
    except OSError:problems.append(solo/SAVES);return None
    # A co-op copy that merely ends in " Solo" (installed, or left with its saves by an uninstall) is not the earlier Solo Play folder.
    if co_op(solo)or(solo/'packaging/alpha02').is_dir()or any(os.path.lexists(solo.parent/(solo.name+suffix))for suffix in EARLIER_CHECKPOINTS):
        return None
    return solo


def shown(problems,old):
    return sorted({Path(os.path.relpath(path,old.parent)).as_posix()for path in problems})


def check_import(old,target):
    """Everything an import needs, looked at before anything is installed; nothing is written.  ``target`` need not exist yet."""
    old=long_path(safe.checked_path(Path(old).absolute()));target=long_path(safe.checked_path(Path(target).absolute()))
    folder_name_allowed(target)
    old,target,_,_=safe.independent(old,target,checkpoints_of(target),target.parent/(target.name+' Solo'))
    problems,found=[],[]
    solo=earlier_solo(old,problems)
    own=is_folder(old/SAVES)                                    # an earlier installation may have only Solo Play saves left
    safe.require(own or solo or problems,'No saved games found in '+str(old))
    safe.require(not any(in_use(folder,probe=False)for folder in(old,solo)if folder),'Close the earlier game and launcher first')
    for folder in(old if own else None,solo):
        if folder:found+=[folder/SAVES/name for name in tree_files(folder/SAVES,problems)]
    for suffix in EARLIER_CHECKPOINTS:
        source=old.parent/(old.name+suffix)
        found+=[source/name for name in campaign_files(source,problems)[0]]
    for path in found:
        try:safe.regular(path,SAVE_LIMIT)
        except (OSError,ValueError):problems.append(path)
    safe.require(not problems,'Not everything in the earlier folder can be read, so nothing was changed: %s.  Move or repair the '
        'files named, then try again.'%few(shown(problems,old),8))
    safe.require(found,'No saved games found in '+str(old))
    return dict(status='import_checked',source=str(old),files=len(found))


def keep_time(old,new):
    """The game lists saves by their file time, newest first: a copy with the time of the copying would lose that order.  The
    contents are there already, so a file system that refuses the time is no failure."""
    try:os.utime(new,ns=(os.stat(new).st_atime_ns,os.stat(old).st_mtime_ns))
    except (OSError,OverflowError):pass


def copy_missing(source,target,counts,kind,names,problems,kept):
    """Copy the files of ``source`` named that ``target`` does not have.  Nothing is moved or overwritten, and a file appears only
    when it is whole (a disk that fills up leaves nothing under its name, so a later try copies it).  A file that cannot be read,
    or cannot be written at its new place, goes to ``problems`` and the others are still copied.

    A save and its side files are one group.  It is copied only where nothing else of that name lies: neither a different file nor a
    side file it does not have itself, which would then belong to the wrong save.  A group that stays out counts as not brought over
    if it holds a save, and is returned.  So does a campaign file whose name, which says what is in it, belongs to something else."""
    groups,there,clashes={},{},[]
    def key(name):
        side=None if kind=='checkpoints'else SIDE_FILE.fullmatch(name)
        return(side[1]if side else name).casefold()
    for name in names:groups.setdefault(key(name),[]).append(name)
    if kind!='checkpoints'and os.path.lexists(target):
        unlisted=[]
        files,_,links=walk_own(target,unlisted)
        if unlisted:problems.append(source);return clashes                      # what lies there cannot be seen: nothing is put beside it
        for name in files+links:there.setdefault(key(name),set()).add(name)
    for group in sorted(groups):
        members=sorted(groups[group],key=lambda name:(name.casefold()!=group,name))      # the save first
        save=kind!='checkpoints'and group.endswith('.sav')
        held=[name for name in members if save and not name.casefold().endswith('.coop.json')]   # what holds a saved game
        spelled={name.casefold():name for name in members}                      # the same name in other letters is another file on Linux
        extra={other for other in there.get(group,())if other not in members
               and not(other.casefold()in spelled and os.path.lexists(target/spelled[other.casefold()]))}
        lying=there.get(group,())
        missing,at=[],members[0]
        differs=len({other.casefold()for other in lying})<len(lying)            # two saves whose names differ only in their letters
        try:
            for name in members:                                                # all of them are looked at before one is copied
                at=name
                raw=safe.regular(safe.checked_path(source/name),SAVE_LIMIT)
                new=safe.checked_path(target/name)
                if not os.path.lexists(new):missing.append((name,new,raw))
                elif safe.regular(new,SAVE_LIMIT)==raw:
                    counts[kind+'_already_there']+=1
                    if name.casefold()==group:extra={other for other in extra if other.casefold().endswith('.coop.json')}   # this very save is there
                else:
                    counts[kind+'_different_kept']+=1;kept.append(new);differs=True
                    if kind=='checkpoints'and name.casefold()!='latest-automatic.json':problems.append(source/name)
            if save and(differs or extra):
                kept+=[target/name for name in sorted(extra)]
                if held:problems.append(source/held[0]);clashes.append(source/held[0])
                continue
            for name,new,raw in missing:
                at=name
                new.parent.mkdir(parents=True,exist_ok=True)
                safe.publish_new(new,raw);counts[kind+'_copied']+=1
                keep_time(source/name,new)
        except (OSError,ValueError):problems.append(source/(held[0]if held else at))
    return clashes


def import_saves(old,target):
    """Copy the saves and campaign checkpoints of an earlier co-op folder into this installation, and its Solo Play saves when
    this installation has Solo Play.  The earlier folder may be one an uninstall left with its saves (no BOS.exe any more)."""
    old=long_path(safe.checked_path(Path(old).absolute()));target=installed_folder(target)
    folder_name_allowed(target)
    old,target=safe.independent(old,target)
    problems,kept=[],[]
    solo_old=earlier_solo(old,problems)
    own=is_folder(old/SAVES)
    safe.require(own or solo_old or problems,'No saved games found in '+str(old))
    solo_new=target.parent/(target.name+' Solo')
    foreign=bool(solo_old)and os.path.lexists(solo_new)and not made_for(solo_new,target)    # another installation's: nothing is written there
    solo_new=solo_new if solo_old and is_solo(solo_new)and not foreign else None
    safe.require(not any(in_use(folder,probe=False)for folder in(old,solo_old)if folder)
                 and not any(in_use(folder)for folder in(target,solo_new)if folder),'Close both games and launchers first')
    counts={kind+suffix:0 for kind in('saves','solo_saves','checkpoints')
            for suffix in('_copied','_already_there','_different_kept')}
    counts['checkpoints_not_ours']=0
    clash=[]
    if own:clash+=copy_missing(old/SAVES,target/SAVES,counts,'saves',tree_files(old/SAVES,problems),problems,kept)
    campaign=False
    for suffix in EARLIER_CHECKPOINTS:
        source=old.parent/(old.name+suffix)
        ours,other=campaign_files(source,problems)
        counts['checkpoints_not_ours']+=other
        campaign=campaign or bool(ours)
        if ours:copy_missing(source,checkpoints_of(target),counts,'checkpoints',ours,problems,kept)
    counts['solo_saves_left']=0
    if solo_new:clash+=copy_missing(solo_old/SAVES,solo_new/SAVES,counts,'solo_saves',tree_files(solo_old/SAVES,problems),problems,kept)
    elif solo_old:                                                              # a save that an interrupted write set aside counts too
        counts['solo_saves_left']=len({(side[1]if side else name).casefold()for name in tree_files(solo_old/SAVES,problems)
            for side in(SIDE_FILE.fullmatch(name),)if name.casefold().endswith('.sav')or side and not name.casefold().endswith('.coop.json')})
    note='Brought over %s and %s'%(count(counts['saves_copied'],'save file'),count(counts['checkpoints_copied'],'campaign file'))
    if counts['solo_saves_copied']:note+=' and %s'%count(counts['solo_saves_copied'],'Solo Play save file')
    note+=' from %s.'%old
    there=sum(counts[kind+'_already_there']for kind in('saves','solo_saves','checkpoints'))
    if there:note+='  Already there: %d.'%there
    if counts['solo_saves_left']:
        note+='  Not brought over: %s, because '%count(counts['solo_saves_left'],'Solo Play save')
        note+=('%s does not belong to this game.  Install this version in a folder with another name, with Solo Play, and bring the saves there.'
               %(target.parent/(target.name+' Solo'))if foreign else'Solo Play is not set up here.  Set it up, then bring the saves once more.')
    if kept:
        note+='  Kept as it was, because a different one was there: %s.'%few([Path(os.path.relpath(path,target.parent)).as_posix()for path in kept],8)
    if clash:
        note+=('  To bring the other save as well, rename one of the two, together with the files beside it that begin with its name, '
               'and bring the saves once more.')
    if counts['saves_copied']and not campaign:
        note+='  No campaign files were found beside %s: saves made on the World Map may not load.'%old
    return dict(status='incomplete'if problems else'imported',source=str(old),target=str(target),failed=shown(problems,old),note=note,**counts)


def owned(target,package_root=ROOT):
    target=safe.checked_path(Path(target).absolute());manifest,files=package(package_root)
    ownership=safe.document(safe.regular(target/CONTROL/'ownership.json',safe.MAX_JSON))
    safe.keys(ownership,('format','state','package_sha256','generated'))
    made_by=files[MANIFEST]
    if ownership['package_sha256']in SAME_GAME:made_by=safe.regular(target/MANIFEST,safe.MAX_JSON)     # held to its own list of files
    safe.require(ownership['format']==FORMAT and ownership['state']in('active','rolled_back')
        and ownership['package_sha256']==safe.sha(made_by)and ownership['generated']==manifest['generated'],
        'Owned installation identity differs')
    manifest=safe.document(made_by)
    original=safe.regular(target/CONTROL/'original-BOS.exe')
    safe.require(len(original)==ORIGINAL_BYTES and safe.sha(original)==ORIGINAL_SHA,'Original executable backup differs')
    return target,manifest,ownership,original


def verify(target,package_root=ROOT):
    target,manifest,ownership,original=owned(target,package_root)
    for name,expected in manifest['files'].items():
        raw=safe.regular(target/name,member_bound(name))
        safe.require(dict(bytes=len(raw),sha256=safe.sha(raw))==expected,'Installed runtime/support file differs: '+name)
    for name,expected in manifest['generated'].items():
        path=safe.checked_path(target/name)
        if ownership['state']=='rolled_back':
            if name in REPLACED:      # the source's own file is back
                safe.require(safe.sha(safe.regular(path))==REPLACED[name],'Replaced file differs after rollback: '+name);continue
            if name!='BOS.exe':safe.require(not path.exists(),'Generated file remains after rollback');continue
            expected=dict(bytes=len(original),sha256=ORIGINAL_SHA)
        safe.require(dict(bytes=path.stat().st_size,sha256=safe.sha(safe.regular(path)))==expected,
                     'Installed generated file differs: '+name)
    binary=safe.regular(target/'BOS.exe');profile.layout.inspect(binary)
    return dict(status='verified',state=ownership['state'],target=str(target),image_sha256=safe.sha(binary),
                pe_layout='validated PE32 sections, directories, alignment and entry point')


def rollback(target,package_root=ROOT):
    target,manifest,ownership,original=owned(target,package_root)
    current=safe.sha(safe.regular(target/'BOS.exe'))
    safe.require(current in(profile.IMAGE_SHA,ORIGINAL_SHA),'Unknown executable; rollback refused')
    if ownership['state']=='rolled_back':
        safe.require(current==ORIGINAL_SHA,'Executable changed after rollback')
        return dict(status='already_rolled_back',target=str(target))
    for name,expected in manifest['generated'].items():
        if name=='BOS.exe':continue
        path=safe.checked_path(target/name)
        if name in REPLACED and path.exists() and safe.sha(safe.regular(path))==REPLACED[name]:continue      # restored by an interrupted rollback
        if path.exists():safe.require(dict(bytes=path.stat().st_size,sha256=safe.sha(safe.regular(path)))==expected,
            'Modified generated file; rollback refused: '+name)
    if current!=ORIGINAL_SHA:safe._replace(target/'BOS.exe',original,current)
    for name in manifest['generated']:
        if name=='BOS.exe':continue
        path=safe.checked_path(target/name)
        if name in REPLACED and path.exists() and safe.sha(safe.regular(path))==REPLACED[name]:continue
        if path.exists():
            safe.require(safe.sha(safe.regular(path))==manifest['generated'][name]['sha256'],'Generated file changed during rollback')
            if name in REPLACED:      # the file was the source's own: put it back, never delete it
                from tools import mission_calculator_name as calculator
                shipped=calculator.original(safe.regular(path,1024*1024))
                safe.require(safe.sha(shipped)==REPLACED[name],'Source file is not restored: '+name)
                safe._replace(path,shipped,manifest['generated'][name]['sha256']);continue
            path.unlink()
    ownership['state']='rolled_back';path=target/CONTROL/'ownership.json'
    safe._replace(path,safe.canonical(ownership),safe.sha(safe.regular(path,safe.MAX_JSON)))
    return dict(status='rolled_back',target=str(target),preserved='Original source, user saves/configs and supporting scripts retained')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='action',required=True)
    add=sub.add_parser('install');add.add_argument('--source',type=Path);add.add_argument('--target',type=Path)
    add.add_argument('--solo',type=Path,help='also (or only, without --target) install Solo Play into this new folder')
    add.add_argument('--for',dest='made_for',type=Path,help='with --solo alone: the co-op game folder the Solo Play belongs to')
    add.add_argument('--cancel-file',type=Path,help='stop and clean up when this file appears')
    for name in('verify','rollback'):sub.add_parser(name).add_argument('--target',type=Path,required=True)
    remove=sub.add_parser('uninstall');remove.add_argument('--target',type=Path,required=True)
    remove.add_argument('--delete-saves',action='store_true')
    remove.add_argument('--solo',type=Path,help='also remove this Solo Play folder; nothing is removed unless both are free')
    sub.add_parser('discard',help='take back an installation just made (Setup, after Cancel)').add_argument('--target',type=Path,required=True)
    bring=sub.add_parser('import-saves');bring.add_argument('--from',dest='old',type=Path,required=True)
    bring.add_argument('--target',type=Path,required=True)
    look=sub.add_parser('check-import',help='see that an import can be complete, before anything is installed')
    look.add_argument('--from',dest='old',type=Path,required=True);look.add_argument('--target',type=Path,required=True)
    args=parser.parse_args(argv)
    say=lambda message:print(message,file=sys.stderr,flush=True)
    try:
        if args.action=='install':
            source=args.source or Path(input('Original game directory: ').strip().strip('"'))
            target=args.target
            if target is None and args.solo is None:target=Path(input('New co-op game folder: ').strip().strip('"'))
            check=cancel_check(args.cancel_file);result=None
            for folder in(target,args.solo):
                if folder is not None:folder_name_allowed(safe.checked_path(Path(folder).absolute()))
            if target is not None:result=install(source,target,progress=say,check=check)
            if args.solo is not None:
                solo=install_solo(source,args.solo,progress=say,check=check,made_for=target if target is not None else args.made_for)
                result=solo if result is None else dict(result,solo=solo)
        elif args.action=='verify':result=verify(args.target)
        elif args.action=='rollback':result=rollback(args.target)
        elif args.action=='discard':result=discard(args.target)
        elif args.action=='uninstall':result=uninstall(args.target,delete_saves=args.delete_saves,solo=args.solo,progress=say)
        elif args.action=='check-import':result=check_import(args.old,args.target)
        else:result=import_saves(args.old,args.target)
        print(json.dumps(result,sort_keys=True))
        if result.get('status')=='incomplete':
            for name in result['failed']:say('Not brought over: '+name)
            say('Not finished: not all saves were brought over.  Keep the earlier folder.  Could not be brought: %s.  %s'
                %(few(result['failed'],8),result['note']))
            return 3
        note='  '.join(part['note']for part in(result,result.get('solo')or{})if 'note'in part)
        if note:say('Note: '+note)
        return 0
    except (zipfile.BadZipFile,zlib.error)as error:
        # a damaged or unexpected game archive (.bos) read while the original files were checked
        print('Co-op installation refused: a game archive could not be read ('+type(error).__name__+': '+str(error)[:200]
              +'). Use an unmodified Fallout Tactics folder (Steam or GOG).',file=sys.stderr);return 1
    except (OSError,ValueError,KeyError,EOFError)as error:
        print('Co-op installation refused: '+(blocked(error)or str(error)),file=sys.stderr);return 1


if __name__=='__main__':raise SystemExit(main())
