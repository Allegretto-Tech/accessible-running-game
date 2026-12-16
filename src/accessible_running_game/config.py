"""
Every tunable number in the game lives here, so balancing the game
never means hunting through the logic.

Distances are in grid squares, times in seconds, energy in percent.
"""

# ------------------------------------------------------------------
# Audio
# ------------------------------------------------------------------

SAMPLE_RATE = 44100
MIXER_CHANNELS = 48
MASTER_VOLUME = 0.8

# ------------------------------------------------------------------
# Speed and movement
# ------------------------------------------------------------------

MAX_SPEED = 30

# Speed 1: one step per second, 3 squares per step.
# Speed 30: one step every 0.3 seconds, 10 squares per step.
SLOW_STEP_INTERVAL = 1.0
FAST_STEP_INTERVAL = 0.3
SLOW_SQUARES_PER_STEP = 3.0
FAST_SQUARES_PER_STEP = 10.0

# Speeds at or above this use the running footstep instead of walking.
# Real people keep walking, just faster and faster, well past a gentle
# jog's pace, so the switch to a running stride comes two thirds of the
# way up the speed range.
RUN_SPEED = 21

# The ground's textures, which the car's tyres have their own sounds
# for. "default" is the original gravel path. Every so often (a random
# number of seconds between the two values, counting only time you're
# moving) you run into a new zone, like a forest or a rainy city, with
# its own Soundstage ambience and footsteps, and the tyres follow its
# main ground. Platforms, stairs, and bridges are always wood.
GROUND_TEXTURES = ("default", "rocks", "wood", "metal", "tile", "grass", "concrete")
GROUND_CHANGE_SECONDS = (20.0, 60.0)
RAISED_TEXTURE = "wood"

# How loud zone ambiences play next to everything else, so they never
# cover the obstacle pings. The player's Ambience volume setting goes
# on top.
AMBIENCE_VOLUME = 0.5

# Holding W or S: wait this long, then repeat this often.
SPEED_REPEAT_DELAY = 0.35
SPEED_REPEAT_INTERVAL = 0.07

# After the speed stops changing, wait this long before speaking it,
# so holding W says one number instead of thirty.
SPEED_SPEECH_DELAY = 0.45

# Turning, in degrees per second while A or D is held.
TURN_RATE = 55.0
# A soft tick plays every time you have turned this many degrees.
TURN_TICK_DEGREES = 15.0

# ------------------------------------------------------------------
# Jumping
# ------------------------------------------------------------------

JUMP_DURATION = 2.0
JUMP_SPEED_MULTIPLIER = 2.0

# ------------------------------------------------------------------
# Energy
# ------------------------------------------------------------------

START_ENERGY = 100.0

# At top speed, 100% down to 50% takes about two minutes.
MAX_SPEED_DRAIN_PER_SECOND = 50.0 / 120.0
# Drain = max_drain * (FLOOR + (1 - FLOOR) * (speed / 30) ** CURVE).
# The curve makes slow walking cheap and sprinting expensive.
DRAIN_FLOOR = 0.08
DRAIN_CURVE = 1.6

# Below this energy you get tired and your top speed starts to drop.
TIRED_ENERGY = 50.0
# The lowest top speed you can be capped to, at almost zero energy.
MIN_TIRED_SPEED_CAP = 3
# Spoken warnings when energy falls past these levels.
ENERGY_WARNINGS = (50, 25, 10)
# Below this energy you hear yourself breathing hard.
BREATHING_ENERGY = 25.0

# ------------------------------------------------------------------
# Lives and safety
# ------------------------------------------------------------------

START_LIVES = 1
# The most lives you can hold. Extra lives past this turn into energy.
MAX_LIVES = 10
SAFETY_SECONDS = 3.0
# After any lost life, energy is raised to at least this much.
RECOVERY_ENERGY = 60.0
# Obstacles closer than this when you lose a life are cleared too, so
# you aren't knocked straight into the next one.
RECOVERY_CLEAR_DISTANCE = 20.0

# ------------------------------------------------------------------
# The world
# ------------------------------------------------------------------

# How close you must be (sideways, as you pass) to hit or collect.
OBSTACLE_HIT_RADIUS = 1.5
POWERUP_COLLECT_RADIUS = 2.5

# Things are heard from this many seconds away at your current speed,
# but never from closer than MIN_HEARING_DISTANCE squares.
HEARING_SECONDS = 5.5
MIN_HEARING_DISTANCE = 40.0
MAX_HEARING_DISTANCE = 190.0
# New things appear at this fraction of the hearing distance.
SPAWN_FRACTION = 0.85

# Obstacles: a new one every OBSTACLE_GAP_SECONDS of travel (randomly
# between the two numbers), never closer together than
# MIN_OBSTACLE_GAP squares. The gap shrinks toward HARDEST_GAP_SECONDS
# as the game gets harder (see Difficulty below).
OBSTACLE_GAP_SECONDS = (2.4, 4.2)
HARDEST_GAP_SECONDS = (1.4, 2.6)
MIN_OBSTACLE_GAP = 18.0
# Chance that an obstacle sits right in your path, not off to a side:
# (at the start, at full difficulty).
OBSTACLE_IN_PATH_CHANCE = (0.5, 0.7)
OBSTACLE_SIDE_OFFSET = (2.5, 8.0)

# Power-ups.
POWERUP_GAP_SECONDS = (12.0, 20.0)
MIN_POWERUP_GAP = 60.0
POWERUP_AHEAD_CHANCE = 0.35
POWERUP_SIDE_OFFSET = (4.0, 12.0)
EXTRA_LIFE_CHANCE = 0.18
ENERGY_RESTORE = (10, 20)

# Things more than this far behind you, or this far away in any
# direction, are removed.
DESPAWN_BEHIND = 12.0
DESPAWN_DISTANCE = 260.0

# Sound pings: the closest things ping fastest, like a parking sensor.
PING_INTERVAL_NEAR = 0.22
PING_INTERVAL_FAR = 1.25
POWERUP_PING_INTERVAL_NEAR = 0.35
POWERUP_PING_INTERVAL_FAR = 1.5
# How much quieter and duller things behind you sound is the
# framework's positional audio (soundstage_games.positional).
# Newly spawned things fade in over this long so they never pop in.
FADE_IN_SECONDS = 1.0

# Power-up mix. Whatever isn't a life, rocket, or multiplier is energy.
ROCKET_CHANCE = 0.12
MULTIPLIER_CHANCE = 0.12

# ------------------------------------------------------------------
# Multiplier power-up
# ------------------------------------------------------------------

# Collecting a multiplier makes the next this-many power-ups count
# double. Grabbing another while one is active steps it up to triple,
# then quadruple, never more.
MULTIPLIER_POWERUPS = 10
MAX_MULTIPLIER = 4

# ------------------------------------------------------------------
# Rockets
# ------------------------------------------------------------------

START_ROCKETS = 1
# A rocket can only be launched mid-jump at this exact speed.
ROCKET_LAUNCH_SPEED = 30
ROCKET_DURATION = 20.0
# Rocket speed is this many times your speed-30 running speed.
ROCKET_SPEED_MULTIPLIER = 4.0
# You're told when the rocket has this many seconds left.
ROCKET_WARNING_SECONDS = 5.0

# ------------------------------------------------------------------
# Cars (the V key)
# ------------------------------------------------------------------

START_VEHICLES = 1
# Chance that a power-up in the world is a car.
VEHICLE_CHANCE = 0.06
# Pressing V (only at speed 0) parks a car this many squares ahead,
# and you walk up to it at this speed level.
CAR_DISTANCE = 30.0
CAR_WALK_SPEED = 5
# Getting in: the door opens, closes this long after, then the key
# turns this long after that. The engine catches CAR_CRANK_SECONDS
# into the ignition sound.
CAR_DOOR_SECONDS = 1.3
CAR_KEY_SECONDS = 1.0
CAR_CRANK_SECONDS = 1.1
# The car pulls away this long after the engine starts...
CAR_WARMUP_SECONDS = 5.0
# ...reaches top speed over this long (through a few gear changes)...
CAR_ACCEL_SECONDS = 6.0
# ...at this many times your speed-30 running speed...
CAR_SPEED_MULTIPLIER = 2.0
# ...rides at top speed this long, steered by autopilot, untouchable...
CAR_RIDE_SECONDS = 30.0
# ...then slows to a stop over this long, idles, and shuts off.
CAR_BRAKE_SECONDS = 5.0
CAR_IDLE_SECONDS = 5.0
CAR_SHUTOFF_SECONDS = 1.6
# The ride is split into this many equal slots, and exactly one pickup
# is collected at a random moment inside each one. Car pickups are
# only ever these kinds, with these chances.
CAR_PICKUPS = 5
CAR_PICKUP_KINDS = (("energy", 0.5), ("life", 0.25), ("multiplier", 0.25))
# A pickup appears this many seconds before the car reaches it.
CAR_PICKUP_LEAD = 1.5
# The car is wide: it scoops up anything this close as it passes.
CAR_COLLECT_RADIUS = 4.0
# The parked car fades away as you run off, gone by this distance.
CAR_FADE_DISTANCE = 110.0

# ------------------------------------------------------------------
# Computer autopilot (the C key)
# ------------------------------------------------------------------

# The directions it considers, in degrees either side of straight
# ahead, and how finely it checks them.
AUTOPILOT_MAX_ANGLE = 70
AUTOPILOT_ANGLE_STEP = 3
# It stops turning once it's within this many degrees of its target.
AUTOPILOT_DEADBAND = 1.5
# It steers to keep at least this many squares between you and an
# obstacle as you pass.
AUTOPILOT_OBSTACLE_CLEARANCE = 4.0
# If an obstacle on your path is closer than this many seconds of
# running, it's too late to steer, so it jumps instead.
AUTOPILOT_JUMP_SECONDS = 0.4

# ------------------------------------------------------------------
# Rocket boosts (Space while flying)
# ------------------------------------------------------------------

# Each press of Space mid-flight adds this many seconds...
ROCKET_BOOST_SECONDS = 20.0
# ...but one flight never lasts longer than this in total.
ROCKET_MAX_FLIGHT_SECONDS = 120.0

# ------------------------------------------------------------------
# Difficulty over time
# ------------------------------------------------------------------

# A new level is announced every this many seconds of play.
LEVEL_SECONDS = 120.0
# Obstacles get a little closer together with every level until this
# many seconds in (level 16), then level off. Difficulty steps up once
# per level instead of creeping every second, so each "Level up!"
# really means a touch harder. Levels keep counting for bragging rights.
FULL_DIFFICULTY_SECONDS = 1800.0
# Difficulty is also scaled by your speed, so slow walking never turns
# into a wall of noise. At speed 1 the game only ever gets this
# fraction as hard as it does at speed 30.
SLOW_SPEED_DIFFICULTY = 0.55
# The most obstacles you can hear in front of you at once:
# (at the start, at full difficulty).
OBSTACLES_HEARD = (1, 5)

# How long before and after a wall or platform nothing else appears,
# in seconds of running on top of the jump itself, and never fewer
# than SPECIAL_MIN_CLEARANCE squares. That's your breathing room.
SPECIAL_REACTION_SECONDS = 2.5
SPECIAL_MIN_CLEARANCE = 30.0
# A double beep tells you to jump once a wall or platform is within
# this fraction of your jump's length. Jump on the beep and you clear
# it with room to spare.
JUMP_CUE_FRACTION = 0.7

# New kinds of obstacle arrive one at a time, in this order. Each one
# unlocks a random number of seconds of level timer (between the two
# values) after the one before it: walls 5 to 7 minutes in, platforms
# 5 to 7 minutes after walls, then staircases, then bridges.
SPECIAL_ORDER = ("wall", "platform", "stairs", "bridge")
SPECIAL_UNLOCK_SECONDS = (300.0, 420.0)

# Walls, platforms, staircases, and bridges all share one timer, so
# more kinds never means more of them. Seconds of running between one
# and the next, whatever kind: (at the start, at full difficulty).
SPECIAL_GAP_SECONDS = ((45.0, 65.0), (30.0, 46.0))
# And between any two of them you always meet at least this many
# ordinary obstacles to steer around on the ground.
SPECIAL_MIN_OBSTACLES = 6

# Walls: too wide to walk around, so you have to jump them.
WALL_HALF_LENGTH = 120.0

# Platforms: raised platforms sitting over a big field of obstacles.
# Jump up onto the platform, stay in the middle, and drop off the far end.
# The platform is this many squares either side of its middle line,
# and the obstacle field underneath is much wider.
PLATFORM_HALF_WIDTH = 5.0
FIELD_HALF_WIDTH = 40.0
# After the jump that lands you on it, a platform lasts this many
# more seconds of running at the speed you had when it appeared.
PLATFORM_WALK_SECONDS = 6.0
# A creak warns you when you're this close to a platform's edge.
PLATFORM_EDGE_WARNING = 2.0

# Staircases and bridges are introduced out loud the first time you
# meet one.

# Staircases: platforms stacked on platforms. Jump onto each step on
# the double beep; the steps rise in pitch as you climb.
# How many steps a staircase has (lowest, highest).
STAIR_STEPS = (3, 5)
STAIR_HALF_WIDTH = 5.0
# After landing on a step, you run this many seconds before the beep
# for the next one.
STAIR_WALK_SECONDS = 2.0

# Narrow bridges: a thin wooden bridge over a gap far too wide to go
# around. Walk on, stay centred, and don't step off a side.
BRIDGE_HALF_WIDTH = 2.5
GAP_HALF_WIDTH = 40.0
# A bridge takes this many seconds to cross at the speed you had when
# it appeared.
BRIDGE_WALK_SECONDS = 7.0
# A warning tone plays in one ear when you're this close to that edge.
BRIDGE_EDGE_WARNING = 1.2

# Hurdles: this many seconds of level timer after platforms arrive,
# some platforms carry a hurdle across their top, and the same time
# after bridges arrive, so do some bridges. Up there there's no room
# to step around it, so you jump it on the double beep.
HURDLE_DELAY_SECONDS = 600.0
# Chance a platform or bridge has a hurdle, once they've started:
# (at the start, at full difficulty).
HURDLE_CHANCE = (0.45, 0.7)
# Seconds of running from where you land on the platform (or step onto
# the bridge) to the double beep for the hurdle. That's your time to
# settle in and get ready.
HURDLE_RUNUP_SECONDS = 2.0
# A platform or bridge with a hurdle is this many seconds of running
# longer, so there's always plenty of room to land after it.
HURDLE_EXTRA_SECONDS = 3.0
