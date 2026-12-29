"""Table of the loading-curtain backgrounds (small on purpose: imported by the launcher; the image data lives in campaign_curtain_art_destinations).

The launcher hashes every imported ``tools`` module with a 2 MiB bound (``alpha02_profile.source_identity``), so nothing that embeds artwork may be
imported at launch.  Index = art index used by the curtain; 0 is the original ``curtain.bmp`` (Bunker).  To add art for a later mission: append the
name to DESTINATIONS, put the PNG next to the others, rerun ``tools/build_curtain_art_destinations.py`` and extend ``campaign_curtain_destination.CONTEXT_ART``.
"""
DESTINATIONS = ('Bunker', 'M2_Freeport', 'M3_Rock_Falls', 'Random_Encounter')
ASSET_DIR = 'core/gui/coop-curtain/'


def asset_name(index):
    """Installed path of the background for an art index (0 is the original curtain.bmp)."""
    return ASSET_DIR + ('curtain.bmp' if index == 0 else f'curtain_{index}.bmp')


def names():
    return tuple(asset_name(index) for index in range(1, len(DESTINATIONS)))


# Alpha 4 backgrounds (owner-provided art, text-free 800x600; sources and checksums in ``poc/alpha4/art``).  Installed by every
# Alpha 4 package; the curtain routes a destination to its background once that destination is admitted (``ALPHA4_ROUTES``).
# The two ``encounter_*`` alternates are installed and not routed: the accepted encounter background stays the default.
# key: (source image, source SHA-256, composited BMP SHA-256).  Regenerate with ``tools/build_curtain_art_alpha4.py``; the
# ``ALPHA5_ART`` rows (Alpha 5 destinations, sources in ``poc/alpha5/art``) with ``tools/build_curtain_art_alpha5.py``.
BMP_BYTES = 54 + 800 * 600 * 3
MAX_MEMBER = 4 * 1024 * 1024
ALPHA4_ART = {
    'mission04': ('missions/m04_macomb.jpg', '87b967df5374375ac64315e9e6bb50bcbc7b393cf2c4504e5be128da37ba5410',
                  '91ad6a8e4f33ee850c0ee21a5e25a6d397efe552293d06ead027356752a53602'),
    'mission05': ('missions/m05_peoria.jpg', '0df21736868dc0f42165e66e9d5a6ce1b9db14d2f255ee0ff30c500541aaab75',
                  '51889022a0a4368b28a74ff172aa31b0444919ce39ed61bd9e9174341b83b8b2'),
    'mission06': ('missions/m06_quincy.jpg', '8cfe4b4553fe8d99ced1b24dbd5a2f7b57633683dcb2c050e8ce9f10b9f64c9b',
                  '893c495d45e1dcac4cfa9caa3ee9941c50d9a778a8531c4075fa597179117b3b'),
    'mission07': ('missions/m07_mardin.jpg', '162666bc72854856e98c524f677c685729c886061afd640e4061efbe52d47567',
                  '59deb7716d4478a3ed2ba405a5c30aba450126d119684e6fe1da498ff14bcc40'),
    'mission09': ('missions/m08_st_louis.jpg', 'baa33a1d8b90a6b22286fecf52e37a0a147adf5651a5dd5c48c1734cfd27036e',
                  '661806dbe8aa910941c07dc461ee7e97ab1bfcbb5447ff74525af688c06e54c0'),
    'mission10': ('missions/m09_jefferson.jpg', '469c865b83d302b42c32fa7ab2b3d67869532f1e7635a19d1c4bb9b1ad2823c5',
                  'c8c0cd78b8623baaec1be5b64a808aaba4cd6a8b6c46ac2fa454c8326890a572'),
    'bunker02': ('bunkers/bunker02_beta.jpg', '60f0910d3c065fa4edd1e66f30889cfd7e8ce07f180170d30baedc02febef4ee',
                 'b786dcbd9904b94c5b92c86b4b23cad88ab673ed009b2049c6f85440bdb27712'),
    'bunker03': ('bunkers/bunker03_gamma.jpg', 'c58a901eb53b8cd59db4ed40820016daaa5c068804e41441324dc48a09987ef4',
                 'feed610fe258e32832b244ab2beaa12a38f7fe85920c6a550ef81228afc5ebbf'),
    'encounter_patrol': ('alternates/wasteland_patrol.jpg', '91153ac98bde537c5a4746f077172e0b6659120511df515b08fd97594bf9e33b',
                         'eaa89ae24d140a685593affc2cef4c3d5d37c65e6851c86c69d79e8eeb1fed78'),
    'encounter_bridge': ('alternates/ruined_bridge_ghouls.jpg', 'd32b4ccdf04f930f82edea87f40352ade8d7e4bff4bd70a5f68026ba91a05a61',
                         'fb6bef846e86ba7c0562aa51d8c7ee029d64619a79b468653180acdadce8ae6b'),
    # Alpha 5 (owner art, sources pinned in ``poc/alpha5/art``; regenerate with ``tools/build_curtain_art_alpha5.py``)
    'mission11': ('800x600_bmp/curtain_mission11_kansas_city.bmp', 'e6e5127810d9272558b24c58e619a4531259d0c934b865a780c7843b171b1ecc',
                  '6a46ea2f05ee291cd8a51824ba3ae94c106f0ee4d740bd0e46c3ffc50b0bbec5'),
    'mission12': ('800x600_bmp/curtain_mission12_osceola.bmp', '6e789cfd67529d70914a94458dc7c3bbed72046e1b9894991008c60ce4612d23',
                  '6e2e726b73f81f71d9cc061fdb06e6d18d00876ea1796857598076572871e5ac'),
    'mission15': ('800x600_bmp/curtain_mission15_junction_city.bmp', 'a6e43a6b1a348743b09a4efafe3e60c31b5a7af76cdd46e21b820004a2213335',
                  '5f23d20c8bfa8eb96f6cca3b584c0f509af31f5990c2b5e3302bdca8cd3cbef0'),
    'mission16': ('800x600_bmp/curtain_mission16_great_bend.bmp', '1b9ebee1712d433b957f639aa5aea23edeb74472fa7c9345198453c33fc4c153',
                  '9d31b5f1e574622081a79db63544f574d99b730c65548fa3ff79d18632d6278d'),
    'mission17': ('800x600_bmp/curtain_mission17_coldwater.bmp', '979b59d240d9eaaed3a1b6ca39e700dfacac1ea28441357992bf921f67099c03',
                  '7366ba8358881bd71904fee384c23214ea45b1a95e7496dd472bfc5c3b3dd236'),
    'mission19': ('800x600_bmp/curtain_mission19_newton.bmp', '65dc1cdf15e7c58c6243266665a34375eafb0fa736a6e2b300d2c5160ee6a91a',
                  '59c10e872b39a21055fc56f8a96016e8f6fa76a1c9ff6681634e11375c77abeb'),
    'bunker04': ('800x600_bmp/curtain_bunker04_delta_cozy.bmp', '0c3c64bc6093b418b691e0fa5bbcca930a80a0be3ba916f97379550d738c4b8b',
                 '2a0735ae5ae0803548331b88d554f3f0416f845e354eb1e71a8d24ff534f9953'),
}
ALPHA4_ALTERNATES = ('encounter_patrol', 'encounter_bridge')
ALPHA5_ART = ('mission11', 'mission12', 'mission15', 'mission16', 'mission17', 'mission19', 'bunker04')


def alpha4_asset(key):
    """Installed path of an Alpha 4 background."""
    if key not in ALPHA4_ART:
        raise ValueError('Known Alpha 4 artwork required')
    return ASSET_DIR + f'curtain_{key}.bmp'


def member(key):
    """Package member that carries the composited bitmap (zlib, base64)."""
    alpha4_asset(key)
    return f'packaging/alpha02/curtain-{key}.txt'


# Destination (original map stem) -> installed background.  Springfield has none (no owner artwork; general background).
ALPHA4_ROUTES = {key: ASSET_DIR + f'curtain_{key}.bmp' for key in ALPHA4_ART if key not in ALPHA4_ALTERNATES}


def alpha4_bmp(key, text):
    """The composited bitmap carried by a package member, verified against its pin."""
    return carried(key, text, ALPHA4_ART[key][2])


def carried(key, text, expected):
    import base64
    import hashlib
    import zlib
    inflate = zlib.decompressobj()
    raw = inflate.decompress(base64.b64decode(b''.join(text.split()), validate=True), BMP_BYTES + 1)
    if (len(raw) != BMP_BYTES or inflate.unconsumed_tail or not inflate.eof
            or hashlib.sha256(raw).hexdigest() != expected):
        raise ValueError('Curtain destination artwork differs: ' + key)
    return raw

# Release V1 backgrounds (owner art approved 2026-12-22, sources too large for Git; regenerate with
# ``tools/build_curtain_art_v1.py``).  key: (source under the art folder, source SHA-256, composited BMP SHA-256).
# Release V1 pictures shipped mirrored left to right, so that the subject is not behind the right-hand panel (owner,
# 2026-12-22).  One name per picture; the builder applies it before scaling: add or remove a name and rebuild to switch one.
MIRRORED = frozenset((
    'bunker_motor_pool', 'bunker_quartermaster', 'bunker_sick_bay',
    'mission21', 'mission22', 'mission23', 'mission24',
    'encounter_runaway_caravan', 'encounter_chess', 'encounter_toll_collector', 'encounter_bathtub'))
V1_ART = {
    'bunker_motor_pool': ('Bunker-Curtain-Additions/bunker_motor_pool.png',
        '8dc8a8d5e0561f289e64fa90502ea802dd68872fc1235fbd53668b217daa26e8',
        '3453d9f720e3577eed37d8acef3be305ceeaf6532195255f74895a9a9a743332'),
    'bunker_sick_bay': ('Bunker-Curtain-Additions/bunker_sick_bay.png',
        'acb137c24c370110c30db096074f5e0f42c494d246814e9b45e19e106cbe79a5',
        '811bc733b47e088968f590a185ecd8e63c9700e024ab719eb3d9b83d38c91f45'),
    'bunker_quartermaster': ('Bunker-Curtain-Additions/bunker_quartermaster.png',
        '6ecdf09d7f85f504d18e02503086ca73290020a9e16b088dbf21cf19a7c7e675',
        '6741aa7e9ed9a2df568470c570dfcd2516ecf215ed44edaeee9971e535eb16ba'),
    'bunker_firing_range': ('Bunker-Curtain-Additions/bunker_firing_range.png',
        'ee4a823da2784f8da4ed28c6ceddb201bcfc21a5939d3df2ff9a32acb1c2368c',
        'a42b13c1d5dd459f830e12aaf25bc4211dc80eccb1b426727d68cfd45a09f79d'),
    'encounter_monster_ambush': ('Random-Encounter-Curtain-Additions/random-encounters/01-monster-ambush.png',
        '67634580f0b3a4def85b1c5003bf5c51ea06b68e4289d5aeb7bf95e6812b122c',
        'b3b63613de60cdca2c647853662a895e4865e7f7ae582f9badd9e25915f73d61'),
    'encounter_traders_and_roaches': ('Random-Encounter-Curtain-Additions/random-encounters/02-traders-and-roaches.png',
        '16240a093dff4629e6fdd5f9057929cfbd8d87ccae55752c1e0120a48aa4365b',
        '5fd04f412555a8cbb0765caf1a03e8c09482cb8731616c9f9f52247cb9d45624'),
    'encounter_robot_mutant_brawl': ('Random-Encounter-Curtain-Additions/random-encounters/03-robot-mutant-brawl.png',
        '928cdec73c9bfc34f05f4050a386891dc3b5f286c48c46616dcc83b1d54a76cd',
        '5e7df4d46ff59615f5b9baaf73d0129066827e0dfe7e5422a1e276751c3aa4d0'),
    'encounter_minefield': ('Random-Encounter-Curtain-Additions/random-encounters/04-minefield.png',
        '7784b9436f2834c7b63918db78f7e4d02020114dbaab45ad4928e57794f26e79',
        '009171d7f8489ecaa444a96c6920372af5f4aa0870fbb72fbf9c9a602e9f30bd'),
    'encounter_radioactive_visitor': ('Random-Encounter-Curtain-Additions/random-encounters/05-radioactive-visitor.png',
        'd1ea5fc59649d037f884252c921d1015c1261631c739760d7ce61be31f01970b',
        'af8ea4c9f9b9256157f22f1a07afa0ac3451e88f67e7f9f72c713f21714a9978'),
    'encounter_radscorpion': ('Random-Encounter-Curtain-Additions/random-encounters/06-radscorpion.png',
        'e422a7b519f5e797f4c56fdf9a73a4f48e8cd72876652fb5624d18a1b85963bf',
        'b105770b9447860e67e335d666372ae324b066bbed0031cb9eb91c9a41d2c602'),
    'encounter_raider_ambush': ('Random-Encounter-Curtain-Additions/random-encounters/07-raider-ambush.png',
        'e546d52eeb5425d11f38bbeebcc9d1faf3683aa80148871e98ea32b953aaf0cb',
        '269deeaa3794a32d0c155dc9ab0a116c87279c15fb78a68051f825d51cce5b1f'),
    'encounter_runaway_caravan': ('Random-Encounter-Curtain-Additions/random-encounters/08-runaway-caravan.png',
        'c0f9443e675cb883b9f1b24bb63548cd5b42c44e62aadf092e72e5b948700d10',
        'c6890bcb3c1446d0765bb0794b37fae60076fdd3efa5f3c0d11dc24857c4a857'),
    'encounter_mutant_dog_frenzy': ('Random-Encounter-Curtain-Additions/random-encounters/09-mutant-dog-frenzy.png',
        'e7913204715f86dd1aa96df3a1d3920251ef743992455cc97b89e5e426aeaf3b',
        'f45b900141efb70e5c91af98c99bf1cb8a3d7a6fc9835028952876079fa23249'),
    'encounter_roach_swarm': ('Random-Encounter-Curtain-Additions/random-encounters/10-roach-swarm.png',
        '5e9349799b9dfb8c82aa070de05e044e4e4ef917b11479bffd8a69164df0d4a6',
        '392a8a30cfbb320097fceab210889d1e3e92dff3c7501999ce6bc1d48f16b521'),
    'encounter_robot_disaster': ('Random-Encounter-Curtain-Additions/random-encounters/11-robot-disaster.png',
        '0699a48e9a69db20b75e6c28d44dbb38798a01d0a133b99eb0b115102464c6fa',
        '14f57074510341aa1a9bf33f0b65ade0c945a0fbebe02245b09f837dfa178f48'),
    'encounter_heavy_burst_friendly_fire': ('Random-Encounter-Curtain-Additions/random-encounters/12-heavy-burst-friendly-fire.png',
        '6c654cd5ca910a900c4a2ea2ba6a916d5a552ed872de3b819c763a1a1ed888f6',
        '2eb420b484375ce7bd5646d1c2754a8b2bc4a330ccbbf51286bf9378677cbbed'),
    'encounter_rocket_friendly_fire': ('Random-Encounter-Curtain-Additions/random-encounters/13-rocket-friendly-fire.png',
        'ffa9f5475bdaa884393daee63f84b588d0754d0d55be69ed7a631d742c785bdc',
        '67bde72f88e97502e99b0189b3d3c65dfdc90dd93e507e5ba11b3d7ef32f2aa7'),
    'encounter_chess': ('Random-Encounter-Curtain-Additions/random-encounters/14-chess.png',
        '52b0569924330fff0674f4bc10893db45f14de5927d97e24bfdf155ea9613089',
        '3ee9ef5efb3ed01f0f08a06e062f28c56e716f46868b14e20b052b494965dd07'),
    'encounter_toll_collector': ('Random-Encounter-Curtain-Additions/random-encounters/15-toll-collector.png',
        '22c972ceeebcab04e59b1de70c75c96c15a995eb0a72550656116cdc2a756e7c',
        'ad8f07f5039f0731157a7c797f9bd2b561a3a559499827c1ead53d36bab1e42b'),
    'encounter_bathtub': ('Random-Encounter-Curtain-Additions/random-encounters/16-bathtub.png',
        '63bab7cc0b86e1a84174f5cea0427321e585d094408a4f0db7724283712bec21',
        '270291e528ff84459a3ff8015196f91054d8168ecbffbdeb2f3ea4215a0731aa'),
    'mission19_v1': ('Late-Mission-Curtains/mission-curtains/M15-Newton-mission19.png',
        '81be6c28d30e8bc74c3fd22796ffa6fcf4af26a8cc4eb5576c96ef0103440378',
        'd7802894b9f43ade38495d5d147bd3b4209bae1a6e31aaf5c49f29d2844b7014'),
    'mission08': ('Springfield/V1-Springfield-mission08.png',
        '2f9ef5050964f6378166926cf8381395610de63c21338cfe5347bc70f4c5de80',
        'c625d27908513187da5e559486b658ea968085e5afaaf050adc38fc164c0428d'),
    'mission21': ('Late-Mission-Curtains/mission-curtains/M16-Canyon-City-mission21.png',
        'd12576f09abdfe29471f4b2640fa1a9884452609ab39cdf840c48df2e8c8ea51',
        'd534a5b9766e2121d9646ecb8713253729e5328c7c5427d9ff24eba6215c0207'),
    'mission22': ('Late-Mission-Curtains/mission-curtains/M17-Buena-Vista-mission22.png',
        'cffc82ae1dd4c59f0f8d0a9168e57225affd207026c80d55df72011afbf01415',
        '349b4a59ccb428dabb83d4dfa52b4e1a4f1e1bd8aef47f3af1dad91d724ba2a3'),
    'mission23': ('Late-Mission-Curtains/mission-curtains/M18-Scott-City-mission23.png',
        'd6542b8d3cf6f9646e2b184623775b08e1cb498a4760f28ca217c5c144b43734',
        'adb6cbf744ca7387eed613973c39ee0f4b656ceea64250316ca3e2de887bd4a2'),
    'mission24': ('Late-Mission-Curtains/mission-curtains/M19-Cheyenne-Mountain-mission24.png',
        'c2e15fef23feb0c7aef3682e587a611b02fe2401e03baed3669716b22f7fdbf5',
        '272640d47ae86908b9f7461048dea5e322c9bd443f6392b3639ee06998b40a00'),
    'mission25': ('Late-Mission-Curtains/mission-curtains/M20-Vault-0-mission25.png',
        'e586b60cb39723c19d8b4aa0f1ed574a1118c4d728e409c58c3268e44028bd06',
        '0557b4808da2cf968ef881f1697cb90b62778904096a889ceff67e1a5591a55c'),
    'mission26': ('Late-Mission-Curtains/mission-curtains/M20-Calculator-Finale-mission26.png',
        'dbec3633b786911f3f4a03487003802705c9173ac38964860794d35ec7ede48d',
        'c9d5bffcf2a495b1c4ed1e48747324d2db66dc7c27744ae064517c24832887af'),
    # V1.2: shown while both players return to the lobby after a defeat (DEFEAT_POOL), nowhere else
    'defeat_aftermath': ('Defeat-Curtains/defeat_aftermath.png',
        '8824c20f43fb36de2b0e0b533bea509691c249bfc9b9901fa236d6b77aac26e3',
        'ebf5ca2686ea489121ef4a76c613147d82a85e240c077c39a48e576fcb3a4522'),
    'defeat_oops': ('Defeat-Curtains/defeat_oops.png',
        '708b2bcbe491523b9ce475342614f7df49608ac5acf46f36dc49b3c13fcd40f9',
        'c09deeb0f51784fff298f5045a2aff117387deee44d265bfecfcb2af656dfc22'),
    'defeat_rage': ('Defeat-Curtains/defeat_rage.png',
        '8c90e34ac52daf08d818859f3cbbefd8f241da1d23260c5292d13b85687603ba',
        '81e03a1909321301b13f67a0fd1e84b4ec07df4a100d4a7e14ff59930295e18a'),
    'defeat_your_fault': ('Defeat-Curtains/defeat_your_fault.png',
        '39406268c84ab1dedcfdb5187e59b61f671e374c3a25e3dee3d193b01a177855',
        '99b3b0385d366e76bbf9aa435a80876298984f5e68dfffeea8dd564b40e7b78b'),
}


def v1_asset(key):
    """Installed path of a Release V1 background."""
    if key not in V1_ART:
        raise ValueError('Known Release V1 artwork required')
    return ASSET_DIR + f'curtain_{key}.bmp'


def v1_member(key):
    """Package member that carries the composited bitmap (zlib, base64)."""
    v1_asset(key)
    return f'packaging/alpha02/curtain-{key}.txt'


def v1_bmp(key, text):
    """The composited bitmap carried by a Release V1 member, verified against its pin."""
    return carried(key, text, V1_ART[key][2])


# The pools of ``campaign_curtain_pools``: a Bunker destination shows one of these, a random or special encounter one of
# those.  The first entries are the pictures the game already showed (and the two installed, unused encounter alternates).
BUNKER_POOL = ((asset_name(0), alpha4_asset('bunker02'), alpha4_asset('bunker03'), alpha4_asset('bunker04'))
               + tuple(v1_asset(key) for key in V1_ART if key.startswith('bunker_')))
ENCOUNTER_POOL = ((asset_name(3), alpha4_asset('encounter_patrol'), alpha4_asset('encounter_bridge'))
                  + tuple(v1_asset(key) for key in V1_ART if key.startswith('encounter_')))
# V1.2: the return to the lobby after a defeat shows one of these four, and only it.
DEFEAT_POOL = tuple(v1_asset(key) for key in V1_ART if key.startswith('defeat_'))
# Story destinations with a Release V1 picture of their own (Newton's replaces the Alpha 5 one, which stays installed).
V1_STORY = {'mission08': 'mission08', 'mission19': 'mission19_v1',
            **{stem: stem for stem in ('mission21', 'mission22', 'mission23', 'mission24', 'mission25', 'mission26')}}
