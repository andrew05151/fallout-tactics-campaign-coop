"""One shared local Load-reply layout; native transport/envelope stay unchanged."""
MAX_ACTORS=6
MAGIC=b'A2LOAD02'
RESPONSE_SIZE=192
ROWS_OFFSET=48
DIGEST_OFFSET=ROWS_OFFSET+MAX_ACTORS*12
RESERVED_OFFSET=DIGEST_OFFSET+32
CONTEXT_OFFSET=RESERVED_OFFSET
STORY_OFFSET=RESERVED_OFFSET+4      # a later story's mission number (context 3 only); zero otherwise
DIFFICULTY_OFFSET=RESPONSE_SIZE-4
CONTEXT_FREEPORT=2
CONTEXT_ROCKFALLS=3
CONTEXT_ENCOUNTER=4
CONTEXT_FIRST_MISSION=5
CONTEXT_WORLD_MAP=6
CAMPAIGN_DIFFICULTY_VARIABLE='FOTCOOP_GAME_DIFFICULTY'
NORMAL_DIFFICULTY=1
DIFFICULTY_CHOICES=('Easy','Normal','Hard','Insane')
DIFFICULTY_IMAGE_SHA='4f0a21156d351520ada02db2e2b6906dd7ea488431f1dc81f29c31e6ae250013'
HOST_LOBBY_DIFFICULTY_IMAGE_SHA='44d9d94a8ecbb6acf4c7aa820f8054ef83fee5bbe635876e8d9775d3833ad8bf'
ALPHA3_WARM_COMPOSITION_SHA='e243d23b4aefb7d0143234f1a76ed8cebc8b0c51066381312cdab92c37269d13'
ALPHA3_TACTICAL_SAVE_IMAGE_SHA='78295a89fe9c1f49d58107fedf740cf392eb5aaacc10e96350427a84409589c8'
ALPHA3_WARM_BUNKER_V1_IMAGE_SHA='5606a4b586adf6647c21ca2e672e0459afe935c14700fda3d50157b2ec5db092'
ALPHA3_WARM_BUNKER_IMAGE_SHA='b2ae6f0c9c65a17ae1a6ce610ebedc94cfa6720cee29f109b937f6c225bfb285'
ALPHA3_WARM_BUNKER_RESET_IMAGE_SHA='e42f0923c6af5d37562407d919bf4a9c9ed08f41791756146d1d21611cea27a1'
ALPHA3_LOBBY_INPUT_IMAGE_SHA='8f772fbbbe0a5dab32059d546d5df417115cd754f704793329134c52f627e89d'
ALPHA3_COLD_MAP_IMAGE_SHA='d75a2a4e8a39582884ebdd3501e427a88a3dba5d1409a6ecb90d996682f4b65f'
ALPHA31_CURTAIN_IMAGE_SHA='9b4a8fd37ad2d50c63fad30785d349ddf5c04f6a2179b179e3773d3d9080c50f'
ALPHA31_AUTHORED_IMAGE_SHA='594724de584730be7c3243c003effdd1b5a174a90357a1959590cae5f4af7474'  # curtain + authored encounters
ALPHA31_HOTFIX1_IMAGE_SHA='0bbe1c0fbff313655b5a6087dfce5acab4325acb98367e457ecb21d7277d2a76'  # accepted Alpha 3.1 + un-stage guard + barter Escape/Return routing + Recruits stale-state reset + stale-handle-safe barter hash + bounded stuck-trade recovery + owned dialogue/barter closes + encounter XP + travel-check gate + Recruits stillness gate + hotfix 3 (Guest map sync/date, co-op setup screens, curtain Resume/Leave card, per-destination curtain art) + Alpha 3.2 layers 14 (Bunker entry completes with a reused Client address) and 15 (curtain refusal latch release); later tail layers (through Alpha 4) are listed in tools/campaign_alpha31_hotfix.py + barter teardown guard (partner lost during a shared barter) + shared-window native-close guard (Escape/Return/Tab/H/Alt+X and the screen openers cannot destroy a held shared window on one machine)
# The human-tested hotfix 2 build (Nov 23 playtest, package d65eb468): its saves, ownership records and map checkpoints name this image
# as producer and must stay loadable by hotfix 3 (same record formats; hotfix 3 changes only emitted code and Host-side validation).
ALPHA31_HOTFIX2_IMAGE_SHA='d7bfb5b23387bb610573f3dd48718200582e71efc0155807b76f7d38f7b87064'
# Earlier hotfix 3 candidate images (native test builds before the final executable): records they produced stay loadable when the pin
# moves (Sol round 2: moving the pin to e70c5229 had dropped f55a13f1 from every producer list).  Append, never replace, on every new pin.
ALPHA31_HOTFIX3_PRIOR_IMAGES=('d714c6659a54d7c44942531f60657c212e19594a522f7e10fa6e998008f01db5',
                              'f55a13f1fdf2763bff05121095431fdae4d230e5de47e20aec0a2bbaecc4c286',
                              'e70c5229dcf48a144dc2ca99061acf22859871466be3785fa33b4aaee48e1c12',   # the candidate built before the per-destination curtain art
                              'e203d636be90e7634b8da31af0f6bc5e0bbca817fa0c920f52c981437e7e1267',   # per-destination art before the strict bitmap validation
                              '8ef05d4f28983efd3b4f092b201cfc9ad92b9604016d891032d1b82818ae3f9e',   # strict destination bitmaps; the original curtain.bmp not yet validated
                              '3ac04c2b0380a5007e9194f26e267f0b9b554e6b6dbe3f243a29a81212b4de6d',   # the final Hotfix 3 human-test build (Nov 24 playtest, installer a1d12d2f): its saves and checkpoints must load on Alpha 3.2
                              '5d5285f320bfaa75ed50a7bc0f47763f134a7ac73068318c082376231d9bee02',   # Alpha 3.2 dev build with layer 14 only (native smoke build1)
                              '79308d45c8ef841be1a5f1df3798d8c2d789f6ef1e1baca244a8edce9b69c395',   # Alpha 3.2 build before the authored-encounter XP fix (layers 1-15)
                              '132bf2cd2e7ca241043e29016611f8977d234163060dc937e5a3256feb6691bf',   # Alpha 3.2 build before the party-marker click layer (layers 1-15 + authored XP fix)
                              '7481ce14bcdcf6bfff9ba3ba58c094072652a9f78d7de9c44e76024f432ccb19',   # Alpha 3.2 build before the Recruits refusal layer (layers 1-16)
                              '972b04a275843b6b3af871ea7c226dd0375e981e1b0c0d8c4e76ddc81b0d71ab',   # Alpha 3.2 build before the Options lock layer (layers 1-17)
                              '5ca98fd87e25412a5f902e9a80f66c2df1e5a5712ca96a5e4f16258797324eb5',   # Alpha 3.2 build before the dead-lobby layer (layers 1-18)
                              '6a578f0797d249b5f9fee312932f423ceb1919b79d9a6029abf279262f5fafc6',   # Alpha 3.2 build before the revisit exit-grid layer (layers 1-19)
                              '82d57c078fef43295f6a7604b5ea77c29cc9387c09fc4db70718d5eaa7fabfe4',   # Alpha 3.2 build before the authored click-line layer (layers 1-20)
                              '57f8b6e66e81f2a54eee8ec3696c766530c10472adf80000ee41030fbbcecd77',   # Alpha 3.2 build before the Celsius barter layer (layers 1-21)
                              '7fb854caf84e14eebd755b300b22059b1159d0e678af9fc9ea53dbac9abca5a5',   # Alpha 3.2 build before the Sol round-1 corrections (layers 1-22, layer 6 edited in place)
                              '9a4852f55467599cd9e1acd9f58fa2c145fd5e6e2a423b7ddc45c62228c24b73',   # Alpha 3.2 layers 1-23 (the Preview), before the briefing steps
                              '58fe39bcd079b9164821322aa04abb6b985620d743b30210a799ce49c0bbab77',   # Alpha 3.2 layers 1-24a (briefing suppress dev image), before the briefing present layer
                              '6c2c1897345eb95b66fcc729b07d9b01d26410735df31a321e07d1ecb4f4a51a',   # Alpha 3.2 layers 1-24b dev image with the locale/ voice-path check (native: rejected by the Guest), before the relaxed check
                              '3987b0d5522e03b39364589bd3790c86c3b648fdb5580ba11d3befdd378fe9cc',   # Alpha 3.2 layers 1-24b dev image with the relaxed voice check but a byte-wise copy of the wide voice string (Guest could not play it)
                              '2723c810f38361e66aee23b33f0e20e8409ae971767d3bba88a2684ceb0be0a1',   # Alpha 3.2 layers 1-24b dev image (briefing present, wide voice narrowing), before the guest-pair layer
                              '33da323dcbabc38962d8d7b77ca967f258b7c1d8a59306d7ca1b2fd2acb0fd65',   # Alpha 3.2 layers 1-25 first guest-pair dev image (lobby did not recognise the new map name natively)
                              '19b933ac67e5f21a9d2c9f3255881a15204cb89a9341b154e46d654ca4ffa8bb',   # 24a/24b: Mission 1 arming and drive
                              '4469e114cd269fe571748f4a0d4d9b0f2daefe51f92905ae3b86fc219ef79a23',   # 25: premade lobby table and NewCampaign names
                              '6b4954f57e71b3503aca7970e47f8332b3470bdbd2f8bf7019eff4f11d46e598',   # 24b lifecycle, 24a arm_common
                              '654c08a24b0aaf7a9cda6f2a7b103ac33effbf7bf5f2ef0e408beb1138943e82',   # 26: premade select
                              'eac11835c423d5b43eb67e3bdcd1cf346d49c9618462ec9dd642656a3e3aa9d5',   # 26: premade select at the chooser store
                              '180603f47b23fe4dad1259bdc4a3e08614c779db970ba50fa4f99d6f6d08dd17',   # 26: lobby String follows the chooser
                              '0f7a9d1b3aefef886e4c827ee164047daed39103e13ee5e9f10a428fa276f568',   # 26: five NEW buttons
                              '338b28a66679a33ab199bb68b063faa2e164433fce4acdf4fc698501601e97f4',   # 26: premade default-map push
                              '9773935f02a41a78f0bc037e8558b01619c98928bdcb528fafc8c913f394109f',   # 26: roster leader prefix
                              '702450dfbb2311858edd243c71ccf9af5742792784e3166ae066e96115023c4f',   # 24b: retire once
                              '8f833a56ba11b2459c0a215d1f99d8da528711a805248547d312c7e3f1be1429',   # 27-29: M1 tactical Save/Load
                              '296a2948a311ece4a51da741123d3fd060be60d1fcac0973b84cf0efaff84940',   # 30: saved path
                              'e126b2f30fdc0b2dc7d9e676641e38d4d61fc9b192178e7e15e90111b23be45e',   # 30: redundant ecx
                              'c4979471f36b10b5bbe57fb72fece5a563dff966c149755ec2a33c81155d72fb',   # 28: load fix-ups
                              '642f612fb11812c457421e9b58d3ce087aa80fe8e649d424e9aaf5d4bd7c8ca4',   # 29: loaded Host partner view
                              '9ef71697ca48541f8ef3001eb063e9247b4a004f253b64c7076d3db71d295c4a',   # 29: loaded Host partner view (LM_END)
                              'a382418d9bb4c849827ad5dda5ed5a3f3c8ee73d299cfa89c24cf1f4b68b9e31',   # Alpha 3.2 build25 (c9b647e0), superseded by the Sol reliability corrections
                              'a4b2bba033965bb98c4f5c3d81f1b755f9d991169b3c91ee12a49d4e71629f47',   # Alpha 3.2 build26 (d6360e67): reliability corrections without the loaded mission-one World start
                              '795c6f5b6acae7a791899d2f054c045d3107460f5804642b212eb5c9f07d4600',   # Alpha 3.2 build27 (11dbce1b), superseded by build29
                              '2f13686badc4f59056690bdcf0e15f135f3a3ba4f81a28becab58731a93df997',   # Alpha 3.2 build28/29 (724dc649), superseded by the build29 review corrections (layer 31, 24b)
                              '18315037525907a4f3174234a1eef228eef4a2dc6b1699bae12d960516f5240d',   # Alpha 3.2 build31 (5b3518bf), superseded by the build31 review corrections (layers 31, 24b, 32)
                              '94ba0faef31a8a5ff595d57ea2f99e20b9fb085b6d3a6222343cec1e827dac4d',   # Alpha 3.2 build32 (95291b24), Sol ACCEPT WITH CAVEATS; superseded by the audit corrections (layers 33, 34)
                              '45d2e24a8388e8a6d194ae59ad81f9ecc8e3dfbc6906822cb59148ebdda8136d',   # Alpha 3.2 build33 (6a487f45), audited candidate; superseded by the second audit (layer 35)
                              '69557e951dafb3f8f43e3b98ffc58579bcc846829a4b486046411067210d6d98',   # second-audit dev image with layer 35 only (b26ff957), never released; its native test saves stay loadable
                              '03aa41206b1913fae069c3429c744f66b2678f5dadc2917d778d5c1d434ec13a',   # build34, the accepted second-audit candidate
                              '4acb86c67152e27e1350b676231b3583015a27ba966be9560d60279a1aa9f18f',   # foundation dev image 35a (layers 37 and 38), used for native checks; its test saves stay loadable
                              '3174398a7ed23f4423644e50c7be91753fcc3e0b744c100b2bf8a8e0567786dd',   # foundation dev image with layers 37-39
                              'dec2610419dd7a79b01535e5e131d3fba895040a9895f918767ef7c43208ecae',   # build35, the Sol-accepted foundation candidate: its saves and checkpoints must load on the Alpha 3.3 successor
                              '48ca095f3a6a58dd04b86db7f662573fa5916d550e23251190dd14ff5cf7d9d1',   # build36 (5b01ca7b), Sol ACCEPT WITH CAVEATS, accepted human-test candidate: its saves and checkpoints must load on Alpha 4
                              'dad49a602ca9f318a48ba2de6ca6f433cb44c40b4e143f44017e35233f7a2915',   # Alpha 4 development image layers 1-45 (a24ba279): reputation layers; native V2 test saves stay loadable
                              '9e26985c516e5b41a63fb8ac8343a0e14e5f12e85d393dc4b48336869dbb2ab2',   # Alpha 4 development image layers 1-47 (7e067f4b): promotion and authored barter; native trade test saves stay loadable
                              '4a9930b586bb12ed4c4774d509d92ebfca2444fa866f1875375016753b54aa1b',   # Alpha 4 development candidate 1 (52ed2b61, layers 1-47): its saves and checkpoints must load on the post-story successor
                              '9f7d28c0b39d0e0647a44162d84de4f2bffae1e8267a5c0df62e453d2819f4ac',   # Alpha 4 development image with layer 48 before the Guest re-entry rule (eeffd8b4): its native test saves stay loadable
                              'ef3465c7bda12ac636700c0210064c030dc13dd61a39cd310e1656d64b469b62',   # Alpha 4 candidate 2 (layers 1-48)
                              '939f5707d8360ec1b1c9bcccc6cc5c71c7c9ced741cb2787921eb580b7af829a',   # Alpha 4 dev candidate 3 (layers 1-49, campaign-date rewind fix)
                              '589aa8217ca8f2325e50a164b7cac63803cfb0f17b78cf98c9967f500f8e8ca0',   # Alpha 4 layers 1-50 (departure clock); byte-identical to the foundation investigation image
                              '8f72f22b36f4f840c3e609d5501357b05beed4d724f8985005c4fac6122f651a',   # Alpha 4 layers 1-51 (departure clock and single-player healing, checkpoint A)
                              'aac29e5d7a5cdf87d5ec2f94f3ebef505edff2e8259306cac5e4823cd5abb152',   # Alpha 4 layers 1-52 (Bunker Beta admission, checkpoint B)
                              'cca457ed745b773916ce319d5f4a32300a2da02a123a682485f933483ebf3cad',   # Alpha 4 layers 1-53 first build (mode gate variant, native refusal at the classifier)
                              '48e32f4dadaaf10db64688eb6b871a72926a17021b740348e59668ffd826a834',   # Alpha 4 layers 1-53 third build (classifier modes 1-3; the failure was the launcher capture reader)
                              '56128c23bf7e302587b74f439c372fd732b6ccbe4fea1da1e3403c0e5bfa3aa6',   # Alpha 4 layers 1-53 (first later-Bunker entry; builds b5-b7)
                              '2ee6041f97a9cd0c13b5007af69185de95e05f54523b1563017820d48412d1d1',   # Alpha 4 layers 1-53 (first later-Bunker entry; builds b5-b7)
                              'ed574e2aa5dc7d2c2750191d7239798cd842eaabbf4308ac1c07f4ab3078cc72',   # Alpha 4 layers 1-53 (first later-Bunker entry; builds b5-b7)
                              'ed87dbc8d2db2ed8b99faf74cd977b2f83d39ad77a91ca3979e6bf32523d5ee9',   # Alpha 4 layers 1-53 (first later-Bunker entry; builds b5-b7)
                              'a95365f23cbba996cd5dd49cf780bd859148b1d30644a88c1a294a53af8aaa40',   # Alpha 4 Beta 4 (layers 1-55)
                              '0af7a7efe8231d873c8db94098900afdb1e101289816cd94058419b68170ed3d',   # Alpha 4 layers 1-56 (Quartermaster barter; build g1)
                              'f46df8a67030dc43464b60d565a7a62e0198a5251c3a681a2e5f17192a9f3ba3',   # Alpha 4 layers 1-57 (direct Bunker entry; builds g2-g5)
                              '82a407d64aff49e0f50b3c0efcf350db7db7ba22e086ba44045aba00ccfba294',   # Alpha 4 layers 1-58 (curtain location art, first form; build g6)
                              'eee1434eab0a49472ea1288f38a95454a4fc3abe1662b66f6fee91f49c106093',   # Alpha 4 layers 1-58 (curtain location art, Guest paint form; build g7)
                              '8aca65a6083d106a79a2592f770d8b06d178b76386c2d8665daa4946c9a0ef0a',   # Alpha 4 layers 1-58 (curtain location art; build g8)
                              '4d0ffeef89be78f0a30672cf68b4b8f84626a42e4ce36261699a243a29b15bf9',   # Alpha 4 layers 1-59 (Gamma; build g10, SSE curtain compare)
                              'c64b36d28a136b1e8f27b81de0b4b4874d9dc94571d2248f3120a7c36342b7bb',   # test branch alpha4/story-macomb base: Beta 5 image before the story layers
                              '70f553b81f20c37fb94f0b583a58eb728caa4d416a5891cdb259fbe51c41dd3a',   # test branch: story layers before the departure layer
                              '65edc288cf5ccdf156192576fb1d207ce734f54f875a4f51a81ba04226f7be6f',   # test branch: departure acceptance admitted source 1 only (Sol departure review)
                              'c015f56b057863872a8b3cf7ff4c6cf986ac3f7f3e18bdbdb8c0509ceac7681a',   # test branch: departure marked the entered-mission cache form too (Opus ending report)
                              'd97cb84f3345a9073e46f84502decaf16b563d9acf5ca86bcfe174eaf7fc9b62',   # test branch: party vehicle in a human unit list (exit walks, owner after boarding)
                              '43f68f5869e7c3abc3664c54afab6ecd215ba49c394893bac56a659a9fb172ee',   # test branch: a Bunker World holding the party vehicle starts (Opus bunker vehicle report)
                              'be176bb5b02aa8e07ff70059986f58eadef3d2905e5bdae1b7ef5ee1f93a7c81',   # test branch: second Bunker exit check and empty-player camera step over the party vehicle
                              'b734199beca261e42cc9897d9336b4aadb58f8e11cda1e81c583e75cd9eeafa3',   # test branch: interim refusal of encounters on a mission-return map (Opus return encounter report)
                              'dbdb6aeb9f2829944e918407c0a33fbf6d2425dcac8da1ecfc7cbc675e981bb1',   # test branch: named special left pending (Opus return special report; Sol guard review)
                              'd1cdafc13db8b1bc85f28d50c8363ddd81f4523ac6e72c9320bc16a350b0b265',   # held Beta 6 candidate (Beta 5 plus the two return-map layers, branch alpha4/beta6)
                              '6a9b6885d81fde35359f847df71034df73499b94b2275c6422281e00dc0e7697',   # Alpha 4 campaign branch: story-head image before the Phase 1 playtest layers
                              '7f3d115097e59ce835d8fb19a0090045205700665d669ef280d1548211160795',   # Alpha 4 playtest 1: dialogue page reset, Guest transition and curtain layers
                              'bf89c2b00058135071ece178cfde4623de2d8ea5f26e29823df54ea115f2f150',   # Alpha 4 playtest 1: barter take-back and Host transition reset
                              '15255f7db321e7fb194b128f766d83a3852c0da019022cbea53df4ef287ac2ac',   # Alpha 4 playtest 1: manual world-map save
                              'f6d9765fbaac4b17b9f2e5c389701e2af5da41a5a3538eb223be6de06a2e3add',   # return-encounter and recruit-vehicle layers (native: Mission 3 return encounter chain)
                              '6002db3d5031ea31c13db2517e8ac3d5e3ccc744f2913f3d7d756e8b1ea746df',   # recruits with a party vehicle (native: hire, assign, Done, Save/Load, vehicle departure and encounter)
                              '02f294324d36273f49f58baeef81f30309e68fbef715b4a662e6445ab0315eb1',   # recruits and Bunker entry with a party vehicle (native); before the minimap Player guard
                              'f2b14329c2a9b216e26aef62458aa4d22b0a82f73b30ab0ff008749691616184',   # stability checkpoint (layer 84) before the Sol review corrections
                              '203952d7699286d41a5cc752794e9f6ff6155b06d94f9f6f8e5f863bcd9b6011',   # Peoria checkpoint, before the Sol review corrections were merged
                              '580889f81a82b7918ea691177cadf6b0146759d879ff8caa23bb196e271a98e9',   # stable checkpoint with the Sol review corrections, before the story set was merged
                              '670d06ba3adebee968916094bccda104225aad5af5e77a73a5055ee50998302c',   # Peoria work branch with the Sol review corrections, before the Quincy layers
                              '3c537482533e20553ee992ed41212a70977f762e3e8a5b85f8af00d483b950ab',   # Quincy work branch, before the Mardin layers
                              '80b6ce442df3d237ab6b7fba471aafbff237792c1d209a987b850c2bd4ad47f9',   # combat record bounds on a lower branch, merged here
                              '8c87a7b3ddf7706c63e68d64fc2c00d530a7e829064753b7f5e3c6b87f69f765',   # combat record bounds on a lower branch, merged here
                              '7a0133237b837a31fb9a267ae13d96756f2983d47d6c0157e6f47aa7e08721bb',   # work branch before the combat record bounds layer
                              'd85e1f0949d37410142e8c91e26a6c0e3121571ab16d8d0ac5a3a806bdbb28ff',   # Mardin work branch, before the St. Louis layers
                              '171b09533fe68d4592211983d13873eab7dcc2385700070a6956070d61a114a0',   # combat record bounds on a lower branch, merged here
                              '3118af602a5a84b1072c75e5b42873f4eb36fc890e3f3e9147988a179609feed',   # combat record bounds on a lower branch, merged here
                              '1c86e40bdc4111229cde338622c1dbedac3ced14f46b5defe28ce0c749a57219',   # combat record bounds on a lower branch, merged here
                              'b90f56d69258756a2dc162f1658777ce81dac063740d64704b7a9ce2ecb43284',   # combat record bounds on a lower branch, merged here
                              '57c8995a08183e242d953e94b1117fdac36a76c4e699675e98a4ab1ce99eb16d',   # work branch before the map tick latch layer
                              '88158d923141093eb7d77d0cf68c27e1317ea679aba89319a400b6454545b79c',   # St. Louis work branch, before the Jefferson layers
                              '225c0f74f8bdc2506d7bef7dc50e6f3e665e85b89432abfbe18708707be5a717',   # combat record bounds on a lower branch, merged here
                              '7fc8d42680d73bd100d0a226362f17c4cbb4bc460a36c93ff2c1520242df2d39',   # full campaign before the unified nine-mission merge
                              '78e955122c170869aa20381c2d5a231e3b8a9d8dce8bdbade96f1385a6008380',   # unified candidate before the popup pause
                              'a794c0b46ea2cbc48a3b42fc07d7125121f8f44de2dc9cdce0166996f4d96fbe',   # the Sol-accepted unified nine-mission candidate (a21aaf4a), before the integrated review corrections
                              '9a838ad66fac05f50ab38d913467e47817be3946277511bb92ad0b0f6229974f',   # review-fixes image (Guest ending popups), before the paired ending
                              'fed87794ea7289c522feb37be511d54e3b43dc2be9444ea6f4d3d4bfb79ee4f5',   # paired ending (FB4): the Guest's mission ending follows the Host's committed ending; before field barter (FB3)
                              '7e08aa6d7f75067cc2af83a5ab91f694f7bedb4224805773f5e0e75bae2f1259',   # field barter (FB3) without gate diagnostics
                              'a91d0b231af8cebe04665cc35ede2fa5de2d143cd44e1dcb3a3421c75efc1e2b',   # field barter (FB3) context swap and window capture (iteration 3)
                              '64167e26e5d35228566ec3b81d1dfe0177db5bff9363bbed828a690e15859b63',   # Guest popup hold (V5): the Host waits for the Guest's script message window (iteration 4)
                              'ed911ba98858425aaf4d59403bc9929b206af55d53d09e428027a672daa4e383',   # Guest popup hold closer gate (V8) (iteration 5)
                              '3f6311ef1fea080fa0fbb605c5ea90eb5d4b86c0e3d0558d9b810f163062bb0d',   # Guest popup hold: closer gate only in contexts 2 and 3 (V3 finding)
                              'a32890392667d9388e591505a452dc2dcde6642f5b98e4dca91ea4115b460018',   # Paired ending covers Mission 1 (context 0); closer gate for 0/2/3 (iteration 6)
                              '7d07165307ab25d59c5bdac2f72d0cf8738175c600faf5658c88b59fa0afbfee',   # Paired ending for Mission 1 uses its own handoff record (iteration 7)
                              '4ac4c9793f5b61974aab16f5e897708b16d52349844692783300a0cf6d98ad7c',   # Sol ff9 findings: bound-session refusal, capture failure end, transition reset chain (layer 88), popup grace, CAS cleanup
                              'd6668d30b81e8435e92a476d82482211e4b2ac564e4a872aa742b9b15417e05c',   # Withdraw the popup grace (stalls the Host, cannot help); keep bound-session refusal, capture failure end, transition reset chain, CAS cleanup
                              '93972fbce25ff4921169c8b99fb7be75c1063a1deb713fda210108fc29183857',   # Sol ff11 findings: refusal epilogue hook, stricter transition substitution
                              '04a6157dd20f41d77c99f4a70dc454adb9d595e49d23ac9986856ebc0b97159f',   # Final sync integration: layer 89 Guest window pause, layer 86 symmetric admission (FB5)
                              '55e3af4e6045f67074cdd50f4ec7bba07540e49447474d3efb1dedf5a8e8fe71',   # Sol si1 finding: layer 89 also gates the catch-up loop's per-tick step test (0x4fc0c5)
                              'dc6e144b3dcd37da09085eb4888794a21520c124eecaa2f713914b52fe4780d5',   # Alpha 4 sync candidate si2 (layer 89)
                              '80aed4435ddff7fb2df6b3f1e2a0b75a06d001b1e2b9385f339f13c75f0509c7',   # bi1 blocking integration candidate (Sol Changes requested)
                              'b2e912b8b8f13ba17669a37eff81662faed26985cb1380a5946ea3043c4f8584',   # Shared blocking integration bi2: before the keyboard debrief close (Sol review of bi2)
                              'f6800f2218a86b7d002b1824b9412f2df6d2892ce8e09cc6c9c8f37743e1ff74',   # Alpha 4 bi3 (Sol High accepted for human testing; comprehensive review B1/B2)
                              '8780a63adf186362e33009fe35414c9e94a8bc8940c4f3dab1af9c699b05c8dd',   # Merchant corrections mb1: before the focused Sol High findings (transition context word, waiver arming, presenter return)
                              '06c4af83c01d5a31ba94e14dce7b0b5d8d31a8a4d8ea810b68079b31b96b4f20',   # mb2 (merchant blockers B1/B2), accepted for human testing
                              'e242e53f60176b99fffb82b6bd6315295ebe1525194b32172bf5f9904d2ba419',   # pf12 (Alpha 4 final polish), before the phase bank recycling and conversation click layers
                              '3ec6aa17baf9e73b729c95beaa882df7f98f5ae38f8d19e4865f6b048110cc31',   # capacity candidate 1, before the merchant-open bound removal
                              '7e73eab8daaffda7503eda620aac7ac3f7a0b0ae318d1fde683121102f49b4a0',   # cap2 (capacity integration), accepted for human testing, before the barter teardown guard
                              'b1515bf833079b8b360a833e08d2920eaf7162105eb96d9eb1beb607515d0370',   # dc2 (barter disconnect), accepted for human testing, before the speech native-close guard
                              '13b7f2d92d07496cb30aaa27407094a6741bc71b308f0997bc22affa6e04d2fe',   # se3 (speech Escape), Sol accepted with caveats, before the Character-screen stale completion guard
                              '3447412ec17797355888c0106e6f2c095ae26fa314df36d2c543a28386f6744c',   # se4 (owner VM accepted, first human Internet playtest), before the Alpha 04 hotfix 1 arrival retirement
                              'fcdeee101a205b6a3dd599b7e5bde19f7bc2e296bc1a1034f380552cb54214ee',   # Alpha 04 hotfix 1 (owner hotfix check candidate), before the hotfix 2 recruiter speech
                              '5a398e1f61def90dbddf5e1fc675b7cd8ba70603e5eaf97ed5bd2c6b85e266cf',   # Alpha 04 hotfix 2 development image d1 (recruiter speech only), before the co-op faction penalty
                              '66e09cf331a06589a843936de89976c6d2b6585b670834bba7b637140d8f6949',   # Alpha 04 hotfix 2 development image d2 (faction penalty mirrored, before the co-op team pair skip)
                              'a02937f33d296ecbae45affe93ce2831645ab96354fc61b6cb3049f99ceaa6cd',   # Alpha 04 hotfix 2 release candidate rc1 (before the recruiter guard against a field barter's context override)
                              '09c37754010423b69393d485fd195ae05414c5f68f9f1b3af9949346a0e27c18',   # Alpha 04 hotfix 2 release candidate rc2 (before the guard was limited to mission contexts)
                              'b048e48cffcd1f881d1f0240c6d94d608c72602a0dd794a7bcbf57428ab64855',   # Alpha 04 hotfix 2 (b048e48c); hotfix 3 adds the Recruits vehicle-owner, refusal-safety, park-diagnostic and co-op kill-tally layers
                              'fac63880199523458dda38225ce08ddd3678952280c978aeceeaf633c5f89da5',   # Alpha 04 hotfix 3 (accepted release); Track A adds the co-op script countdown
                              '3fc0b9eee6798f17ab2f923ee7ec4b260cddb8603d96267fac0226c875c8e0ee',   # Track A first countdown layer (build1, never released)
                              '42b29778b84fdd44e79b38e5a0d5f6b0bad2b8ff518d3cb035dc1aeb0910ac44',   # Track A milestone 1 (build4, never released), before Springfield
                              '5d94cdc660f38e4d683610de4ffa13d7ce1941768255346d7a0510e3dbed992a',   # Track A milestone 2 (build6, Sol accepted, never released)
                              '09e3cce0f2ca488ed41a8b9ee019709e0d597b77475e465edea23e993160ba9f',   # Track A campaign transfer fix alone (buildx1, Sol reviewed, never released)   # Track A milestone 2 (build6, Sol accepted, never released), before the campaign transfer bound
                              '6a39e337bbb103993204d045fbf9816f9be67dca4656273b0312c1841d4d2bdd',   # Track A milestone 3 (build14, Sol accepted, never released)
                              '84f329564fb001dc505a5935d612594e90688c3bfb0e2458e93fea2c7312ba99',   # Track A milestone 4 first build (build15, Sol changes requested, never released)
                              'cae974339a48dc204b3c44761ca1ac4ceb607d85b511d1f173fafc7d1417efc9',   # Alpha 04 Track A Milestone 4 build16 (accepted, not released)
                              'b85327d03613f2c55e6701b6906c4e9fa9caea1a46037c017b43154bc4fd5856',   # Alpha 04 Hotfix 4 candidate pinned at f1693785 (never released): its records stay loadable
                              '3b8cbd26edf3d1d7973da6541b5c24500b93a31a28f8f6ecc590819427f3c049',   # Alpha 04 Hotfix 4 candidate pinned at 17e9f6ec (never released): its records stay loadable
                              '5b63ffca410490412dbadad6c08810251453e8cffce72c16b3500a130850ef75',   # Alpha 04 Hotfix 4 candidate pinned at f13a0169 (never released): its records stay loadable
                              '1c912dbe79e746b38149e6885eddfd1e10ccaa3d0d53f97616731212e636a0b1',   # Alpha 04 Hotfix 4 candidate pinned at 3e1485b1 (never released): its records stay loadable
                              'd8f90bbc846cd62ea3a300579b47ff7c2524d3e2b28b0d6a942619be064eb55f',   # Alpha 04 Hotfix 4 candidate pinned at f9b15e0e (never released): its records stay loadable
                              '8e6f08ed03f1eb9c098b2b4424148701763528dd9c48d45f966cc1dea99a7d99',   # Alpha 04 Hotfix 4 build15 (Sol accepted, owner gates): its records stay loadable
                              '056f719c9f3a7836385f6c4e56c65c55ea0bce3624a9046df485c079400f2b24',   # Alpha 5 development candidate c1, pinned at acb43032 (never released): its records stay loadable
                              '7db56a822064ebd135afc7d88396e096c3ece4cfd0aa43d470487360c14d09bb',   # Alpha 5 development candidate c2, pinned at cd074c1d (never released): its records stay loadable
                              '29b09f511c3ced8893c613e6ed1ee49f9d36aa4db23efe0d45e038d691e58071',   # Alpha 5 development candidate c3, pinned at 50bbd8a4 (never released): its records stay loadable
                              'fb9c03b309bdda35ccca3059aecba6892a7771517ccc2f94a2bfd89f351c8f08',   # Alpha 5 Checkpoint 1 candidate c4, pinned at fb780fe0 (Sol Changes requested, never released): its records stay loadable
                              'bd00fadd5530016af5b3b02d8fa3ff343a63a3d2f128d91dddabdb13a9f3eb12',   # Alpha 5 development candidate c5, pinned at 3ada4735 (never released): its records stay loadable
                              '6b08bbce521e82207d5910a155a929d5c02a9ee4dc1f4a0599c702267a25cebb',   # Alpha 5 Checkpoint 1 candidate c6, pinned at f6df539a (Sol Changes requested, never released): its records stay loadable
                              '0e8d02188239cb6339f49998e0ef28a1cb2d209ab85497a5a2c16bf366aeb85d',   # Alpha 5 development candidate c7, pinned at 082859b9 (withdrawn after a native failure, never released): its records stay loadable
                              '0cc391e181c3921361b71d007dca380984d8b70e4b6c09dac05a801df7d42b17',   # Alpha 5 Checkpoint 1 candidate c8, pinned at 774aefb0 (Sol Changes requested, never released): its records stay loadable
                              '52b9113089105aa60ce016d6b1e633cb9086acbd1d0985dc21a1cca7c57a4210',   # Alpha 5 Checkpoint 1 candidate c9, pinned at df56570e (Sol Changes requested, never released): its records stay loadable
                              'bbab5fa870b564d15b04bcc5f2cf910dcede2f2962e157384617f8fd97d17246',   # Alpha 5 Checkpoint 1 candidate c10, pinned at 4cd5944c (Sol Changes requested, never released): its records stay loadable
                              '2f96cdc30213a183dc73789e5eef8628a0ff576c6a1ae864bb27e36cebeb1880',   # Alpha 5 Checkpoint 1 milestone c11, pinned at 4dd00900 (Neon accepted with changes, never released): its records stay loadable
                              'd7b925268f97bcba22ad5cc5edbd1d6e096004c8e65c0f93bc3a2aa3f7eee5bb',   # Alpha 5 Checkpoint 2 limitation 18/19 build c12a, pinned at 4cc255c6 (native tests only, never released): its records stay loadable
                              'b80be502e05f44ba21afebd4553596b979402307fa123943078fb653c9384562',   # Alpha 5 Checkpoint 2 integration build c12, pinned at 82f68d4a (Sol accepted with changes, never released): its records stay loadable
                              '519eb9faf613cdc1fddd3758fd52f12b967afa9fdf9810745977a012c32d3770',   # Alpha 5 Checkpoint 2 builds c13a/c13b, pinned at 72e63733 (native tests only, never released): its records stay loadable
                              'a7ff21e8b5d4bd41cbf787579b2347a7d6e2444c1c5c31bd95771d4843acb934',   # Alpha 5 Checkpoint 2 build c13c, pinned at a6db1e7a (native tests only, never released): its records stay loadable
                              'df40341acda52e94e398414a1e36e8037da782b2efef47c61663b2fe6fefd974',   # Alpha 5 Checkpoint 2 candidate c13d, pinned at 67e00469 (Sol Changes requested, never released): its Return saves stay loadable (Sol c14 finding 1)
                              '079ed37076ca0e17a71c5a7c9fb566b6d2a8e613ce1007538d082ea244607f76',   # Alpha 5 Checkpoint 2 candidate c14, pinned at f781b691 (Sol Changes requested, never released): its records stay loadable
                              'e49ea244bea58c7f24bb129ac5efc091acc2b4a961fef72f012b9835d087a8b7',   # Alpha 5 Checkpoint 2 milestone c15 (Sol accepted)
                              'd617c98e18c40a8da12033510770c6078bcf7c5e0b6dfe5f55a012239cd09bb2',   # Alpha 5 Checkpoint 3 ML candidate m1
                              '6e141c131f4ff5a70e4b010f80196b11c1d11b73d8cd722b4281497fb246ef6b',   # Alpha 5 Checkpoint 3 candidate cp3a, pinned at 562e9a75 (Sol Changes requested, never released): its records stay loadable
                              '5760f29e9b3753466fa5ade0aa2c6e07247df6d6841abb2dc2b3d2e8b9cf700b',   # Alpha 5 Checkpoint 3 candidate cp3c, pinned at 17446c02 (Sol Changes requested, never released): its records stay loadable
                              'f2dc1d2ca551ebf363ba595d95d546882b8f7497dd25c235ac4c5ae6c8731702',   # Alpha 5 Checkpoint 3 candidate cp3d, pinned at 539a57d5 (Sol Changes requested, never released): its records stay loadable
                              'd495b39b15274a2341c6d0fc86549c61465ecec514601d506e193e61aa198752',   # Alpha 5 Checkpoint 3 candidate cp3e, pinned at 139d7a22 (Sol accepted)
                              '55802da4e88c33596b5e4e2e9ce404b053ededd58230f4e3cfe3a995367a4280',   # Alpha 5 Checkpoint 3 candidate cp3f, pinned at 2031c5a0 (Sol Changes requested, never released; Sol verdict 6 finding 8)
                              '68337f1f7798e5080f25fad3b93e460dbe5b4c270b2f46bfb10f35e2ece68b18',   # Alpha 5 Checkpoint 3 candidate cp3g, pinned at 658cca73 (Sol Changes requested, never released)
                              '83181f57d0e03938ec96d1d31386770715e8514093b7049587067701452e4b17',   # Alpha 5 Checkpoint 3 candidate cp3h, pinned at c1662f78 (Sol Changes requested, never released)
                              '45647334184cc4cd9d9d98b86d42988f00ace87b698e18fb18b65caff0352544',   # Alpha 5 Checkpoint 3 build cp3i (DoModal gate), pinned at 8aaff41b (superseded natively by g18, never reviewed or released)
                              '54e1d991f55d17cf7171cc95cd04b9741c2a77970669147298fcd37a191f4066',   # Alpha 5 cp3j (Sol High accepted, Neon final review): its records stay loadable
                              '5e299c528d34019709012015a304fb1f472054492ea01af3751a409f00fd8b43',   # Alpha 5 Neon remediation rc1 (Sol Changes requested, installed on the Windows test VM): its records stay loadable
                              '6e90a3d04c4601e75960cb98f06dea609ab3f63b419359421b12f986f6131c10',   # Alpha 5 Neon remediation rc2 (Sol Changes requested, installed on the Windows test VM): its records stay loadable
                              'ddf3642e13058ea644822e4fd4d4b0f49b0c9ae46980d8edced04487ba681e4d',   # Alpha 5 Neon remediation rc3 (Sol Changes requested, installed on the Windows test VM): its records stay loadable
                              '7dcb7d87611c85bcdb5db26cd5fb11e6e5d37e05100e43bc359d1320e0be2202',   # Alpha 5 Neon remediation rc4 (Sol Changes requested, native and Windows test installs): its records stay loadable
                              '0a8e9ccfacd6cf8c041b69d915363df588585b8e47bbb24d48d469d4fdeebf46',   # Alpha 5 rc16 (accepted, human playtests 2026-12-15): its records stay loadable
                              '3267ef085aa00ab2d3fd3d5f4e0aeaab1360b953d4e489b0e1ebc7087b5f2905',   # Alpha 5 Skill-Check Hotfix 1 (accepted, tag alpha5-skillcheck-hf1): its saves, ownership records and checkpoints stay loadable
                              'c2a143294f3e2bcdd1331f467ce0d43bc24ae86d122515ce8f57b5918027d78a',   # final campaign content candidate pc7
                              'bca23a905ffc216033016ac8960be8cf605fe7e3aa00e016c54c5fad28fc671c',   # Release V1 candidate int30 (tag release-v1-review3, given to the owner and a tester): its saves, ownership records and checkpoints stay loadable
                              '3a4a8adbfe3eadbcfe7b54f493e2523d7bfe420b58612e3471e30f6c928398e5',   # Release V1 candidate int32 (tag release-v1-review4, installed by the owner): its saves, ownership records and checkpoints stay loadable
                              'd73ec9764e5b54b64608235982093308b1170d067ce9e8a404e80d1063ff3708',   # Release V1 (tag release-v1-review5, installed by the owner): its saves, ownership and records stay loadable
                              '9ff846aa5fe7acc8394b6fc2b107b205dd595546cc8516fb1d87643890cfceab',   # Release V1.1 (review1)
                              '97121f103ad6e3eac42f11d41ec3e146f2e98fe6e4a54c41462a7f9d5b50ee1f',   # Co-op 1.2 candidates review1 and review2 (the owner's playtest)
                              '6a73ed51dee5c837985a04baf1719633cf73b35c4d73a446fa1b6baa6865afa5',   # Co-op 1.2 candidate review3 (the owner's second playtest: Junction City saves)
                              '26a63c1afe62c16e0e0ac29f301cdc12888703e7bb8911087e1206b2fcf1e6a5',   # the Junction City hotfix handed out on 2026-12-28 (review4)
                              '1b12d3970eeef51224b1baab23877b179a98370eeb47bb92cdbcc37b431adf40',   # Co-op 1.2 (review5)
                              '16ad9c820dc67b16a4711450e206eb8dc6ca4f2a36447ba1adc69143ef0cbd2e')   # Co-op 1.3 (review1)
COLD_MAP_IMAGES=(ALPHA3_COLD_MAP_IMAGE_SHA, ALPHA31_CURTAIN_IMAGE_SHA, ALPHA31_AUTHORED_IMAGE_SHA, ALPHA31_HOTFIX2_IMAGE_SHA,
                 *ALPHA31_HOTFIX3_PRIOR_IMAGES, ALPHA31_HOTFIX1_IMAGE_SHA)
DIFFICULTY_IMAGES=(DIFFICULTY_IMAGE_SHA, HOST_LOBBY_DIFFICULTY_IMAGE_SHA,
                   ALPHA3_WARM_COMPOSITION_SHA, ALPHA3_TACTICAL_SAVE_IMAGE_SHA,
                   ALPHA3_WARM_BUNKER_V1_IMAGE_SHA, ALPHA3_WARM_BUNKER_IMAGE_SHA,
                   ALPHA3_WARM_BUNKER_RESET_IMAGE_SHA, ALPHA3_LOBBY_INPUT_IMAGE_SHA,
                   ALPHA3_COLD_MAP_IMAGE_SHA, ALPHA31_CURTAIN_IMAGE_SHA, ALPHA31_AUTHORED_IMAGE_SHA, ALPHA31_HOTFIX2_IMAGE_SHA,
                   *ALPHA31_HOTFIX3_PRIOR_IMAGES, ALPHA31_HOTFIX1_IMAGE_SHA)

assert DIGEST_OFFSET==120 and RESERVED_OFFSET<=RESPONSE_SIZE


def saved_difficulty(variables):
    """Read the locked original choice. Existing saves default to Normal."""
    value=variables.get(CAMPAIGN_DIFFICULTY_VARIABLE,str(NORMAL_DIFFICULTY))
    if value not in ('0','1','2','3'):
        raise ValueError('Invalid saved campaign difficulty')
    return int(value)
