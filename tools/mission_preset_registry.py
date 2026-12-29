"""Alpha 3.2: the five original premade protagonists and their co-op New Campaign map variants (pure data, safe to import anywhere, including the emitted-layer modules).

The Host chooses a premade by picking its map in the stock lobby Mission chooser before hosting (all five files are installed on both machines); every file name below is therefore also the name the
lobby advertises to the Guest and the name the saved-world code recognises.  Content: ``tools/mission_preset_m1.py``; recipes: ``tools/build_preset_recipes.py``."""
# The five original single-player premades in CHARACTER SELECTION order (native evidence: the arrow cycles Mick, Snake, Peter, Betty, Wilma).
PRESETS = (
    ('mick', 'Mick', 'entities/special/prefab/prefab1.ent'),
    ('snake', 'Snake', 'entities/special/prefab/prefab2.ent'),
    ('peter', 'Peter', 'entities/special/prefab/prefab3.ent'),
    ('betty', 'Betty', 'entities/special/prefab/prefab4.ent'),
    ('wilma', 'Wilma', 'entities/special/prefab/prefab5.ent'),
)
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Variant registry: one co-op New Campaign map per premade (the Host chooses it with the stock lobby Mission chooser before hosting).  Mick keeps the pipeline-derived GuestPair content; the other
# four are reconstructed at install time from the owner's original game files (mission01.mis + the premade's own entity templates in core/entities_0.bos) by a standard recipe.
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
FILE = 'BrahminWood-NewCampaign-{}.mis'
DIRECTORY = 'core/missions/coop/'
BASE_DIRECTORY = 'missions/coop/'
VARIANTS = tuple(dict(key=key, name=name, template=template, file=FILE.format(name), path=DIRECTORY + FILE.format(name),
                      base=BASE_DIRECTORY + FILE.format(name), recipe=f'packaging/alpha02/newcampaign-{key}.recipe.json')
                 for key, name, template in PRESETS)
BY_KEY = {v['key']: v for v in VARIANTS}
BY_BASE = {v['base']: v for v in VARIANTS}
BY_PATH = {v['path']: v for v in VARIANTS}
# SHA-256 of each shipped variant map (Stitch owned by the Guest).  The Mick pin equals mission_guest_pair_m1.GUEST_PAIR_SHA.
SHA = {'mick': 'e4dc508772cc01d0124b71d77a2657f7e444b7a84edba1107e1116b50e53e8ad',
       'snake': 'a84b67c4504f7bf5a052c6ddc340e4ebd70baff12db83b0b5d27ae908c9144c8',
       'peter': '25cc1f28b8021d7cd63723f0bcd5b202a9679936df2ebec6718f091bed7aad52',
       'betty': 'ab3e0ca3c85c39a117e9312db5a0cad6d90bd864c908b0fadff8b88a34f1542a',
       'wilma': '9e23da26e7c67094d80258b194b47acd0d7ca634952fce29cc88e2986110bba0'}
# SHA-256 of each variant as installed: the map above with the Brahmin Wood script corrections (tools/mission_m1_fixes.py).
INSTALLED_SHA = {'mick': '49aac2846a13698bbd3e44b7f80bc13d022d7377ede7e9731c9c4059008908d2',
                 'snake': '9b1ae3af17dff0c6ae440b33afd8d466611432b18637b850578357e6f2f67486',
                 'peter': '486618a558102a96f28b08058c39ef67d60f7bf9d1450c14c74aa9aeb6c95c8e',
                 'betty': '071f72d607ae3368421bd4719ec6419abf7262f5ec0433beb0a65963b8cec940',
                 'wilma': 'cae21241d605474293e60656d17caefbd9da07d9393f12b6febdbe4f6bfbdd95'}
# SHA-256 of each shipped recipe (non-Mick variants).
RECIPE_SHA = {'snake': 'ea595d94d38104bab33ff347b2c19daed10d0aa1429af82f14a43840ace6db3b',
              'peter': '4edd3b093545b1a51620ad8a2dbf2b333cdd4baac7888393548627fbd80fa5ee',
              'betty': 'e07ffc386877e05269ece122c41e0a9bbfaa682a37d6a9ae8cb756134aaa1993',
              'wilma': '569b8f9a3df0354c794f4897891c22186b56cc40590ac57d8cea4dd0621a27ff'}
