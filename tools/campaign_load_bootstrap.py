"""Install the static Bunker lobby asset independently of any campaign save.

Caller verifies the owned/installed game root. Derivation needs only the pinned
original GOG Bunker file, never a private checkpoint or host campaign. This does
not deliver save data, mark a guest ready or permit saved-World admission.
The writer currently reuses the owned Wine launcher IO; Windows packaging is a
separate gate. Original assets and all native saved-state files remain untouched.
"""
from tools import campaign_bunker_load as load
from tools import campaign_load_host as files

RELATIVE='core/'+load.b.BASE_NAME


def build(original_bunker):
    legacy,_=load.b.base_bytes(load.bunker_original(original_bunker,load.b.ALPHA))
    return load.selectable_base(legacy)


def install(app,original_bunker):
    root=files._safe_root(app)
    original_bunker=load.bunker_original(original_bunker,load.b.ALPHA)
    legacy,_=load.b.base_bytes(original_bunker)
    bootstrap=load.selectable_base(legacy)
    target=root/RELATIVE
    # Check every parent before reading an existing target. Creating missing
    # directories is limited to this one mod-owned asset path.
    files._directory(root,target.relative_to(root).parent,create=True)
    written=False
    if target.exists()or target.is_symlink():
        previous,_=files._read(target,load.c.m.LIMIT)
        if previous not in (legacy,bootstrap):
            raise ValueError('Unrecognized Bunker lobby asset; refusing to overwrite')
    else:previous=None
    if previous!=bootstrap:
        files._replace(root,RELATIVE,bootstrap);written=True
    return dict(relative=RELATIVE,source_sha256=load.c.sha(original_bunker),
                sha256=load.c.sha(bootstrap),bytes=len(bootstrap),written=written,
                saved_state_written=False,
                limits='Static lobby asset only; no save/ownership data, networking, '
                       'guest readiness, native campaign admission or Windows acceptance.')


def install_freeport(app,original_freeport):
    """The same static lobby prerequisite, with no checkpoint/owner input."""
    from tools import mission_freeport_continuation as freeport
    from tools import mission_fidelity as fidelity
    root=files._safe_root(app);asset,_=freeport.base_bytes(original_freeport)
    asset,_=fidelity.continuation_base(asset,original_freeport)
    relative='core/'+freeport.BASE_NAME;target=root/relative
    files._directory(root,target.relative_to(root).parent,create=True)
    if target.exists()or target.is_symlink():
        previous,_=files._read(target,load.c.m.LIMIT)
        if previous!=asset:raise ValueError('Unrecognized Freeport lobby asset; refusing to overwrite')
    else:previous=None
    written=previous!=asset
    if written:files._replace(root,relative,asset)
    return dict(relative=relative,source_sha256=load.c.sha(original_freeport),
                sha256=load.c.sha(asset),bytes=len(asset),written=written,saved_state_written=False,
                limits='Static original-derived lobby map only; no saved state, ownership or readiness.')


def install_encounter(app,original_encounters):
    """Ensure the existing lobby can open its metadata before receiving a World."""
    from tools import mission_random_encounter_continuation as encounter

    root=files._safe_root(app)
    asset=encounter.lobby_header(original_encounters)
    relative='core/'+encounter.BASE_NAME
    target=root/relative
    files._directory(root,target.relative_to(root).parent,create=True)
    try:
        previous,_=files._read(target,load.c.m.LIMIT)
    except FileNotFoundError:
        previous=None
    if previous is None:
        files._replace(root,relative,asset)
    elif previous!=asset and not encounter.is_derived_base(previous,original_encounters):
        raise ValueError('Unrecognized encounter lobby asset')
    installed=asset if previous is None else previous
    return dict(relative=relative,source_sha256=encounter.ARCHIVE_SHA,
                sha256=load.c.sha(installed),bytes=len(installed),written=previous is None,
                saved_state_written=False)
