"""Compose the reviewed story/lobby changes and original landscape recovery."""

from hashlib import sha256

from tools import campaign_bunker_return_deadline as deadline
from tools import campaign_difficulty as difficulty
from tools import campaign_host_lobby_difficulty as selector
from tools import campaign_lobby_controls as lobby
from tools import campaign_tactical_save as tactical
from tools.campaign_checkpoint import LANDSCAPE_MAP_AUTOSAVE_IMAGE_SHA as PARENT_SHA
from tools.campaign_roster_format import (ALPHA31_HOTFIX1_IMAGE_SHA, ALPHA31_AUTHORED_IMAGE_SHA, ALPHA31_CURTAIN_IMAGE_SHA, ALPHA3_COLD_MAP_IMAGE_SHA,
                                         ALPHA3_LOBBY_INPUT_IMAGE_SHA,
                                         ALPHA3_TACTICAL_SAVE_IMAGE_SHA,
                                         ALPHA3_WARM_COMPOSITION_SHA as IMAGE_SHA)


def overlay(raw):
    """Link the existing helpers after the landscape build's native code."""
    if sha256(raw).hexdigest() != PARENT_SHA:
        raise ValueError('Exact reviewed landscape recovery image required')
    image = deadline._append(raw)
    image = lobby._append(image)
    image = difficulty._append(image)
    image = selector._append(image)
    if sha256(image).hexdigest() != IMAGE_SHA:
        raise ValueError('Integrated Alpha 3 warm composition differs')
    return image


def tactical_save_candidate(image):
    """Scope the tactical Save gate to the current cooperative session."""
    if sha256(image).hexdigest() != IMAGE_SHA:
        raise ValueError('Exact reviewed warm composition required')
    previous, prior_symbols = tactical.code()
    corrected, symbols = tactical.code(bind_export_identity=True)
    begin = prior_symbols['gate_export'] - tactical.ADDRESS
    end = prior_symbols['previous_lease'] - tactical.ADDRESS
    if (any(symbols[name] != address for name, address in prior_symbols.items())
            or corrected[:begin] != previous[:begin]
            or corrected[end:len(previous)] != previous[end:]
            or not len(previous) < len(corrected) <= 4096):
        raise ValueError('Preserved tactical Save layout required')

    gate = tactical.lifecycle.offset(image, tactical.ADDRESS + begin, end - begin)
    helper = tactical.lifecycle.offset(image, tactical.ADDRESS + len(previous),
                                       len(corrected) - len(previous))
    helper_code = corrected[len(previous):]
    if (image[gate:gate + end - begin] != previous[begin:end]
            or image[helper:helper + len(helper_code)] != bytes(len(helper_code))):
        raise ValueError('Exact native tactical Save gate and unused code space required')
    result = bytearray(image)
    result[gate:gate + end - begin] = corrected[begin:end]
    result[helper:helper + len(helper_code)] = helper_code
    image = bytes(result)
    if sha256(image).hexdigest() != ALPHA3_TACTICAL_SAVE_IMAGE_SHA:
        raise ValueError('Integrated tactical Save candidate differs')
    return image


def cold_map_candidate(warm):
    """Link the cold-map helpers after the exact installed warm composition."""
    from tools import campaign_cold_map_lobby as cold_lobby
    from tools import campaign_cold_map_entry as cold_entry
    from tools import campaign_cold_map_reconnect as cold_reconnect
    from tools import campaign_cold_map_scope as cold_scope
    from tools import campaign_cold_map_confirmation as cold_confirmation
    from tools import campaign_cold_map_departure as cold_departure

    if sha256(warm).hexdigest() != ALPHA3_LOBBY_INPUT_IMAGE_SHA:
        raise ValueError('Exact installed Alpha 3 warm executable required')
    image = cold_lobby._append(warm)
    image = cold_entry._append(image, campaign_settings=True)
    for stage in (cold_reconnect, cold_scope, cold_confirmation, cold_departure):
        image = stage._append(image)
    if sha256(image).hexdigest() != ALPHA3_COLD_MAP_IMAGE_SHA:
        raise ValueError('Integrated Alpha 3 cold-map executable differs')
    return image


def curtain_candidate(frozen):
    """Alpha 3.1: link the loading curtain after the exact frozen Alpha 3 executable."""
    from tools import campaign_loading_curtain as curtain

    if sha256(frozen).hexdigest() != ALPHA3_COLD_MAP_IMAGE_SHA:
        raise ValueError('Exact frozen Alpha 3 executable required')
    if not curtain.data_is_unused(frozen):
        raise ValueError('Curtain data page must lie in unused zero-fill space')
    image = curtain._append(frozen)
    if sha256(image).hexdigest() != ALPHA31_CURTAIN_IMAGE_SHA:
        raise ValueError('Integrated Alpha 3.1 curtain executable differs')
    return image


def authored_candidate(frozen):
    """Alpha 3.1 release image: the curtain plus original authored special-encounter support."""
    from tools import campaign_authored_alpha31 as authored_overlay

    image = authored_overlay._append(curtain_candidate(frozen))
    import os
    flag = os.environ.get('FOT_TEST_FORCE_SPECIAL', '')
    if flag in ('1', 'first') or flag.startswith('back'):      # disposable test image only
        from tools import alpha31_test_force_special as force
        image = force.apply(image, first=flag == 'first', back=int(flag[4:]) if flag.startswith('back') else 0)
        return force.carry_probe(image) if os.environ.get('FOT_TEST_CARRY_PROBE') == '1' else image
    if sha256(image).hexdigest() != ALPHA31_AUTHORED_IMAGE_SHA:
        raise ValueError('Integrated Alpha 3.1 authored executable differs')
    return image


def hotfix_candidate(frozen):
    """Alpha 3.1 hotfix 1 image: the accepted authored image plus the three tail pages of ``campaign_alpha31_hotfix``."""
    from tools import campaign_alpha31_hotfix as hotfix

    accepted = authored_candidate(frozen)
    image = hotfix._append(accepted)
    if sha256(image).hexdigest() != ALPHA31_HOTFIX1_IMAGE_SHA:
        raise ValueError('Integrated Alpha 3.1 hotfix executable differs')
    return image
