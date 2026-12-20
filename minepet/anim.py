"""Frame schedules shared by the sprite (Qt) and the state machine (Qt-free)."""
FRAME_S = 0.12  # seconds per animation frame

# pillar (angry): (dirt blocks under the feet, jump height in cells, head shake side)
_UP = [(n, h, s) for n in (0, 1, 2) for h, s in ((0, 0), (0, 1), (3, 0), (5, 1), (3, 0))]
_TOP = [(3, 0, (k // 3) % 2) for k in range(24)]  # stays on top of the tower for a while, shaking its head
_DOWN = [(2, 0, 0), (1, 0, 0), (0, 0, 0)]
PILLAR = _UP + _TOP + _DOWN
PILLAR_FRAMES = len(PILLAR)

# bye: light the TNT, it blinks white faster and faster, then blows into grey particles
LIGHT_FRAMES = 4
BLINK = "NNNWWNNNWWNNNWWNNWWNNWNWNWNWWNWWWW"  # N = normal, W = white
BOOM_FRAMES = 20  # fireball puffs + falling particles; the last frame is empty
BYE_FRAMES = LIGHT_FRAMES + len(BLINK) + BOOM_FRAMES

# mlg (water bucket clutch): sprite frame 0 = in the air with the bucket, 1 = water placed, 2-4 = splash,
# 5-9 = scooping the water back up (the water block shrinks and the character sinks to the floor)
MLG_FRAMES = 10
MLG_SEQ = [1, 1, 2, 3, 4, 4, 5, 6, 7, 8, 9, 9]  # frames played after the water is placed
WATER_CELLS = 16  # one water block, in skin pixels
MLG_SPEED = 700.0  # px/s downwards: faster than this and the character reaches for the bucket

# tools: diamond pickaxe / axe / sword. mine and chop: equip, 5 swings with growing cracks, the block breaks, put away.
# slash: equip, 4 sweeps, put away.
TOOL_HITS = {'mine': 5, 'chop': 5, 'slash': 4}
TOOL_FRAMES = {'mine': 15, 'chop': 15, 'slash': 10}
