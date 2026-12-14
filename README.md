# Accessible Running Game

An audio-only endless running game for blind and visually impaired players. There is nothing you need to see. You run across an endless open field, steering by ear around buzzing obstacles and toward chiming power-ups, and try to get as far as you can.

## Running it

```bash
uv run accessible-running-game
```

The game opens on a main menu with Start running, How to play, Learn game sounds, Speech options, and Exit. Use the up and down arrows (or W and S) to move, Enter to choose, and Escape to go back. Home and End jump to the first and last item. Control stops speech anywhere.

Learn game sounds is the best place to start. Every sound in the game is listed there with what it means, and pressing Enter plays it exactly as you will hear it in the game.

## Controls

W or Up Arrow speeds you up and S or Down Arrow slows you down. Hold either one to change speed quickly. A or Left Arrow and D or Right Arrow turn you while you move. Space jumps, or boosts your rocket while you're flying. E speaks your energy and speed. L speaks your lives. T speaks how long you've been playing, in hours, minutes, and seconds, so 77 minutes and 14 seconds is spoken as 1 hour, 17 minutes, and 14 seconds. R speaks how many rockets you have, or launches one mid-jump (see Rockets below). V calls a car while you're standing still (see Cars below). C turns computer autopilot on or off (see Autopilot below). F1 speaks help. Control stops speech. Press Escape twice to go back to the main menu.

## Speed

Speed works like a treadmill. It goes from 0, standing still, up to 30, a full sprint, and the game always starts at 0. At speed 0 the world keeps making sound but you don't move, turning and jumping do nothing, and only W gets you going again, so it works like a pause.

Every speed change plays a short tick whose pitch matches your speed, low for slow and high for fast. Once you stop changing speed, the new speed is spoken once, so holding W says one number instead of thirty. Hitting a limit plays a dull bonk.

Each footstep moves you a whole step on the grid. At speed 1 you take one step per second and each step covers 3 squares. At speed 30 you take one step every 0.3 seconds and each step covers 10 squares. Speeds in between scale smoothly. You glide forward between footsteps, so sounds around you fade in and out smoothly instead of jumping. Speeds 1 to 20 use a heel-and-toe walking footstep, and speeds 21 to 30 use a punchier running footstep, which is about where a real person stops speed-walking and breaks into a run.

## Ground textures

The ground under your feet changes as you run. You start on the default gravel path, and every 20 to 60 seconds of moving (a fresh random time each change), you cross onto a different texture. The textures are default, rocks, wood, metal, tile, grass, and concrete, and default is part of the rotation, so you'll come back to it. Each one has its own walking step, running step, and jump landing: rocks crunch and grind like stones shifting under your shoes, wood knocks hollow like a boardwalk, metal clanks and rings like a steel grate, tile clicks sharp and glassy, grass swishes softly, and concrete is a flat, dry slap. The voice never announces a change; you hear it in your feet. Platforms, staircases, and bridges are always wooden, whatever the ground around them is. Learn game sounds has an entry for every texture.

## Obstacles and jumping

Obstacles make a rough, buzzing double pulse. They are placed in stereo around you, relative to the way you are facing. If one sounds like it's on your right, turn left. If it sounds like it's on your left, turn right. They ping faster and louder as you get closer, like a parking sensor, and anything behind you sounds muffled and quieter. A soft click plays every 15 degrees you turn.

Space makes you jump. You stay in the air for 2 seconds, moving at double your current speed, and nothing can hit you. You hear a springy takeoff, rushing wind while you fly, and a landing thud, with a bright glint for each obstacle you sail over. You can't jump again while you're in the air, or while you're stopped. Jumping doesn't change your chosen speed, and the jump boost ignores the tired speed limit.

## Energy

You start with 100 percent energy. Moving drains it, and faster speeds drain it much faster. At top speed, going from 100 to 50 percent takes about two minutes. Standing still doesn't drain it at all.

Below 50 percent you get tired, and your top speed drops gradually as your energy keeps falling. When tiredness forces your speed down you hear a soft sighing slide. You get spoken warnings at 50, 25, and 10 percent, and below 25 percent you can hear yourself breathing hard. If energy reaches 0 you lose a life.

## Power-ups

Power-ups make smooth bell sounds, the opposite of the rough obstacle buzz. They can be off to your left, off to your right, or straight ahead. Turn toward them and run into them. Energy power-ups sound like two bright chimes leaping upward and give back 10 to 20 percent energy, never above 100. Extra-life power-ups sound like a warm, low heartbeat chime and give you one more life. You can hold up to 10 lives. Once you're full, an extra-life power-up gives you energy instead, the same amount an energy power-up would. Each one plays its own confirmation sound and tells you what you got.

Rocket power-ups sound like a smooth upward whoop with a little tap at the top, and give you one more rocket. Multiplier power-ups sound like three quick dings on the same note. After you grab a multiplier, your next 10 power-ups count double: energy restores twice as much, an extra life gives two lives, and a rocket gives two rockets. Grab another multiplier while one is running and it steps up to triple, then quadruple, which is the most it can go. Each new multiplier also resets the count back to 10. The voice tells you how many boosted power-ups are left, and says when the multiplier is used up.

## Rockets

You start with one rocket. Press R while you're on the ground to hear how many you have. To launch one, get to speed 30, press Space to jump, then press R while you're still in the air. If you're not at speed 30, or not jumping, R just tells you what you need.

A rocket carries you through the sky for 20 seconds at four times your top running speed, which covers roughly 2,700 squares. Up there you're far above everything, so nothing can hit you, the field is cleared, nothing new appears, and you use no energy. You hear an ignition roar, then the engine for the whole flight. With 5 seconds left the voice says you're coming down, the engine fades, and a falling whistle plays. When you land you hear how far the rocket carried you, and you keep running at your chosen speed. It's the quickest way to rack up distance when you're going for a big run.

While you're flying, press Space for a boost. Each boost plays a surging whoosh and adds 20 more seconds in the sky, and the voice tells you how long you have left. One flight can last up to 2 minutes in all, so that's up to five boosts; after that Space just tells you you're at full power. Boosts are free and don't use a rocket. If you boost during the last 5 seconds, while the engine is winding down, it roars right back up.

## Cars

You start with one car, and car power-ups give you more. A car power-up sounds like a friendly two-tone bell horn, bee-boo. Press V to use a car, but only while you're standing still at speed 0; otherwise V just tells you how many cars you have and what you need.

When you press V, the road ahead is cleared and a car parks 30 squares in front of you. A key fob chirps from it, and you walk up to it on your own. When you reach it, the door opens and closes, the key turns, the starter chugs, and the engine catches. Five seconds after the engine starts, the car pulls away, revving up through three gears to twice your top running speed. Once it's at top speed, a 30 second ride begins.

During the ride, autopilot always drives and nothing can hurt you. Obstacles rush past in stereo, each one whooshing from in front of you, past your side, to behind you, with a quick drop in pitch as it goes by, like a siren passing. The tires sound like whatever ground you're on, and change with it. The car collects exactly five pickups on every ride: the 30 seconds are split into five 6-second stretches, and one pickup arrives at a random moment in each. Car pickups are only ever energy, extra lives, or multipliers, never rockets or cars. In the car their pings ring higher than usual and dead centre, and the engine dips for a moment as you collect each one, so you always hear them. Extra lives past 10 turn into energy, just like anywhere else.

After the 30 seconds, the car slows to a stop, idles for 5 seconds, and shuts off, and you get out with the door opening and closing. You're left standing at speed 0 with the car just behind you, its hot engine ticking as it cools. Run off and it fades into the distance behind you, a little lower in pitch, duller, and quieter, until it's gone. The car uses no energy, and R and Space do nothing while you're with it.

## Locked controls while you ride

While you're in a car or flying a rocket, W, A, S, D, and the arrow keys are locked: the car or rocket is moving you, so you can't change speed or steer. Pressing one plays a soft bonk and a short reminder. That lock lasts from the moment you press V until you step out of the car, and from launch to touchdown for a rocket. Space still boosts a rocket, and E, L, T, R, V, C, and F1 all still work. The level timer also pauses for the whole ride or flight, and picks up exactly where it left off once you're back on your feet, so a car ride or a long rocket flight never skips you past a level.

## Levels and difficulty

The game starts gentle: at first you'll only ever hear one obstacle in front of you at a time. The longer you play, the harder it gets. Every 2 minutes a sparkly climbing chime plays and the voice announces your new level, and each new level brings obstacles a little closer together, puts a few more right in your path, and lets a few more be in earshot at once, up to five. Obstacles stop getting denser at level 16, 30 minutes in, but the levels keep counting for bragging rights, and game over tells you the level you reached.

New kinds of obstacle arrive one at a time, each a random 5 to 7 minutes of level time after the one before: first walls, then platforms, then staircases, then narrow bridges. So walls show up somewhere between 5 and 7 minutes in, and bridges somewhere between 20 and 28. Ten minutes after platforms arrive, some platforms start carrying hurdles, and ten minutes after bridges arrive, so do some bridges (see Hurdles below).

Walls, platforms, staircases, and bridges all share one timer, so unlocking more kinds never means meeting them more often, just more variety. Between any two of them you always meet at least six ordinary obstacles on the ground to steer around, so the game stays a mix of steering, jumping, climbing, and crossing.

Your speed is your real difficulty setting. At speed 30 you get the full challenge, but at a slow walk the game only ever gets about half as tough, with obstacles further apart and the big obstacles spaced out more, so slow speeds always stay playable, even at high levels. Walls and platforms also leave a clear stretch of ground before and after them, sized to your speed, so you always have time to get ready.

## Walls

Walls are the first new obstacle, arriving 5 to 7 minutes in. A wall sounds like a deep, low foghorn hum, much lower and smoother than the obstacle buzz. It runs across your path and is far too wide to walk around, so you have to jump it. Listen for the jump beep: a quick double beep leaping upward that plays the moment a wall comes into jumping range. Press Space on the beep and you'll sail over with room to spare. Run into a wall on foot and you lose a life.

## Platforms

Platforms arrive 5 to 7 minutes after walls. A platform is a raised walkway sitting over a big swarm of obstacles, which sounds like a crowd of buzzes all at once, and the swarm spreads far wider than the platform, so you can't walk around it. The front edge of the platform knocks like a wooden stage, two hollow knocks at a time. Turn toward the knocks so you're lined up with the middle, then jump on the double beep. You land with a hollow wooden boom, and while you're up top your footsteps are wooden and the swarm buzzes muffled, below you.

Stay in the middle. If you drift near an edge, a dry wooden creak plays in the ear of that edge, so turn the other way. Step off a side and you fall into the swarm with a falling whistle. Keep running and you hop down off the far end with a little slide and a soft landing, safely past the swarm. There's always a power-up waiting on top, as a reward for the climb. Running into the front of the platform on foot, or into the swarm, costs a life.

## Staircases and narrow bridges

Staircases arrive 5 to 7 minutes after platforms, and narrow bridges 5 to 7 minutes after staircases. The first time you meet each one, the voice gives a short introduction, like "New: narrow bridges, stay centered." Nothing is ever spoken when you simply step onto or off one after that; you hear it instead.

### Staircases

A staircase is platforms stacked on platforms: three to five raised wooden steps in a row, each one higher than the last, over a long swarm of obstacles. The front of the next step up sounds like three quick wooden taps climbing upward, and only the next step taps, so you always know which one you're going for. Each step's taps are pitched a little higher than the one before. Jump on the double beep to land on a step. Every landing is a hollow wooden thunk with a bell note on top, and each step up rings higher, so climbing sounds like walking up a scale. Run a moment, wait for the next double beep, and jump again. Run into the front of a step without jumping and you lose a life. Like platforms, a creak warns you near a side edge, stepping off a side drops you into the swarm, and you hop down off the far end of the top step. A power-up waits on the top step.

### Narrow bridges

A narrow bridge crosses a gap far too wide to go around. The gap sounds like a hollow, low moan of wind, and the start of the bridge sounds like a rattle of loose wooden planks. Turn toward the rattle so you're lined up with the middle, and just walk on; there's no jump. You hear a low wooden thunk as you step on, and then wide wind blowing on both sides of you for as long as you're on the bridge. The bridge is only 5 squares wide. If you drift toward an edge, a falling warning tone plays in that ear, faster as you get closer, so turn the other way. Step off a side and you fall, which costs a life. Jumping on a bridge is allowed, but you have to land back on it.

Autopilot handles both: it jumps every step on the beep, and on a bridge it aims at a point close ahead on the bridge's middle line, which holds it tightly in the centre. With a platform, staircase, or bridge coming up, it ignores power-ups that aren't on it, so it never drifts off line chasing one.

## Hurdles

Ten minutes after platforms arrive, some platforms carry a hurdle right across their top, and ten minutes after bridges arrive, some bridges do too. A hurdle buzzes just like an ordinary obstacle, but up there there's no room to step around it, so you jump it. After you land on a platform, or step onto a bridge, you get a couple of seconds to settle, then the quick double beep tells you to jump. Jump on the beep and you land back on the platform or bridge with room to spare; platforms and bridges with a hurdle are a little longer to make sure of it. Run into a hurdle and you lose a life, but you stay on the platform or bridge. The first hurdle of each kind gets a short spoken introduction.

## Autopilot

Press C during a game to turn on computer autopilot. The computer takes over steering: it turns you around obstacles and toward power-ups, and if an obstacle ever ends up too close to steer around, it jumps over it. It also jumps walls on the beep, and lines up with platforms, jumps on, and stays in the middle. You keep full control of your speed with W and S, so you decide how fast the demo runs, and the computer won't move you at all while you're stopped. You can still launch rockets yourself, and holding A or D nudges you by hand without turning autopilot off. Press C again to take back the wheel. Three machine beeps climbing up mean autopilot is on, and the same beeps climbing down mean it's off.

It's a great way to hear how the game plays before you try it, or just to sit back and listen to the computer run. Under the hood, every frame it imagines straight lines fanning out in front of you, from sharp left to sharp right, scores each one (obstacles on a line cost points, power-ups on it earn points, turning sharply costs a little), and turns toward the best one. Its settings live in the Autopilot section of `config.py`.

## Lives

You start with one life and can hold up to 10. Hitting an obstacle or running out of energy costs a life, and losing your last one ends the game. After losing a life, the obstacle you hit and any others right in front of you are cleared, your energy is raised to at least 60 percent, and you're safe for 3 seconds. A glassy tick plays while you're safe, and two falling notes tell you when the safety is over. At game over you hear the level you reached, how far you ran, how long you lasted, how many obstacles, walls, and hurdles you jumped, how many platforms and staircases you climbed, how many bridges you crossed, and how many power-ups you collected.

## How the sounds are made

Every sound is generated from mathematics when the game starts, in `src/accessible_running_game/synth.py`. There are no audio files. Sounds are built from sine waves, sawtooth waves, pitch sweeps, and seeded random noise, shaped with Butterworth filters from scipy and volume envelopes from numpy. Seeding the noise means the game sounds the same every time.

Most sounds are mono and placed around you with equal-power panning. The long background sounds of the car and the rocket are true stereo instead, with a different left and right ear. The car's engine note is the same in both ears, so it sits low and dead centre, with just a little width in its rumble. The cabin's room tone is completely different in each ear and slightly muffled, so it wraps around you like the inside of a closed car. The tires roll differently under each side of you. The rocket's deep roar stays mostly in the middle while its hiss spreads wide, during the launch, the flight, boosts, and the descent. Obstacles rushing past the car and the parked car's ticking stay mono, because they need to sound like they're at one spot.

## Speech

Speech uses pyttsx3 in its external loop mode, driven once per frame from the main thread, which keeps the macOS voice responsive. This idea comes from Accessible Survival Game. On top of that is a polite waiting line, which now comes from Soundstage Games, the framework the game runs on, with `speech.py` as its voice. Only one sentence is given to the voice at a time. Messages about the same thing replace older ones that haven't been spoken yet, so they never pile up. More important news, like losing a life, jumps ahead of the line, and cuts off less important speech that's talking. And news that has gone stale, like a speed that already changed again, is dropped.

## Speech options

Speech options on the main menu lets you pick the voice, rate, pitch, and volume. Arrow up and down to a setting, then use Left and Right arrows (or A and D) to change it. Each change is spoken in the new voice right away, and a dull thud means you're already at the end of the range. Voice lists every voice installed on your computer, with its language, plus System default. Rate goes from 80 to 500 words per minute, pitch from 50 to 150 percent of the voice's normal pitch, and volume from 10 to 100 percent. Test speech plays a sample sentence, and Reset to defaults puts everything back.

Your choices are saved as you make them, to `~/.accessible-running-game/speech.json`, and loaded every time the game starts. Set the `ACCESSIBLE_RUNNING_GAME_SETTINGS` environment variable to use a different file. If the file is missing or broken, the game just uses the defaults. pyttsx3 can't change pitch on macOS by itself, so the game sets it on the Mac's speech synthesizer directly.

## Tuning and tests

Every number in the game, including speeds, energy drain, spawn rates, hearing distance, and when each new obstacle arrives, lives in `src/accessible_running_game/config.py`. Run the tests with:

```bash
uv run pytest
```

Or use the taskipy shortcuts: `uv run task test` runs the tests, `uv run task lint` checks the code, and `uv run task --list` shows them all.

## Building a stand-alone app

To make a copy of the game that runs without uv or Python installed:

```bash
uv run task build
```

That clears out the last build and runs PyInstaller with `Accessible Running Game.spec`. On macOS you get `dist/Accessible Running Game.app`; on Windows and Linux you get a `dist/Accessible Running Game` folder with the program inside. The script lives in `scripts/build.py`.
