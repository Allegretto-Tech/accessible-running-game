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
RUN_SPEED = 13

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
# MIN_OBSTACLE_GAP squares. The gap shrinks as you go further.
OBSTACLE_GAP_SECONDS = (2.4, 4.2)
HARDEST_GAP_SECONDS = (1.4, 2.6)
# Distance travelled at which obstacles are as dense as they get.
FULL_DIFFICULTY_DISTANCE = 6000.0
MIN_OBSTACLE_GAP = 18.0
# Chance that an obstacle sits right in your path, not off to a side.
OBSTACLE_IN_PATH_CHANCE = 0.6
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
# Sounds behind you are this much quieter (and muffled).
BEHIND_VOLUME = 0.45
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
