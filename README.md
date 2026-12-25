# DeepMine

A private competition console for independently trained Minecraft Java PvP agents. Create a cup, choose kits and terrain, upload Python agents or register immutable Docker images, run sequential training jobs, then watch mirrored duels and compare scores.

**Status** â€” development preview for trusted entrants. The dashboard includes a read-only, synthetic tour. Real matches require a separately configured worker. Validate the pinned game and hardware on your competition host before relying on results. GPU finals require two matching, idle physical devices on a dedicated host.

## Run the console

Install Python 3.13 with uv, Node 24 with npm, and OpenSSL. From the repository root run the following.

```sh
./run.sh
```

Open [localhost:8000](http://localhost:8000). Choose **Explore demo** for a sample tournament, or use the random `DM_ADMIN_CODE` in the generated local `.env` to create the first administrator. Choose a username and a password of at least ten characters. Subsequent logins leave the code blank. **Settings â†’ Create invitation** generates a single-use code. Give each competitor their own account. The admin can enter too.

The local console uses SQLite. The React and Three.js client can also run in Next.js development mode with `cd web && npm run dev` against the API on port 8000. The standalone production bundle is served directly by FastAPI. The WebSocket feed falls back to polling. API schemas are at `/docs`.

The dashboard builds its inventory artwork locally from [minecraft-textures](https://github.com/destruc7i0n/minecraft-textures) and [mc-assets](https://github.com/zardoy/mc-assets). Minecraft artwork belongs to Mojang Studios. The Scenarios page loads the same local artwork for every kit, including in the exported tour.

### Hosted dashboard

[Open DeepMine](https://deepmine-67959.web.app). Firebase Hosting serves the web client and forwards `/api/**` to the DeepMine Cloud Run service in London. Firestore stores the competition state. The API and assigned workers use separate Google identities. Private Cloud Storage holds hosted submissions, frozen models and replay chunks. Local accounts and artifacts stay separate. **Explore demo** opens the synthetic tournament without signing in.

For the first administrator, open [deepmine-admin in Secret Manager](https://console.cloud.google.com/security/secret-manager/secret/deepmine-admin/versions?project=deepmine-67959) and view version 1 privately. Choose a username and a new password, then enter the value as the setup code. The code works only before the first account exists. Subsequent accounts need invitations. Keep the pinned secret enabled because Cloud Run reads it on startup.

**Deployments**

The [Dashboard workflow](https://github.com/DanielFlockhart/DeepMine/actions/workflows/dashboard.yml) tests the production image and runs Firestore emulator checks. Pull requests run checks only. Successful pushes to `main` update Cloud Run, then publish the client from that same image and verify the API through Firebase Hosting. Revert the commit on `main` to roll back both. Database changes persist across deployments.

GitHub authenticates with short-lived credentials restricted to this repository, workflow and branch. The deployment and Hosting accounts are separate from the runtime account. The service scales to zero when idle. Old dashboard images expire after one day except for the latest two. Firebase Hosting forwards the `__session` cookie. Never use Firebase test-mode rules with real accounts.

**Other projects**

[deploy/setup.sh](deploy/setup.sh) bootstraps a standalone Cloud Run deployment in a dedicated billing-enabled project. It is not required for the existing site. For a fork, review the IAM bindings and replace the repository and owner IDs, workflow condition, project, service identities and region. Firebase Hosting also needs the site configuration, publisher identity and Firestore rules in the target project. Set a budget alert before using paid services.

**Limits**

The service uses request-based billing with zero minimum instances and a maximum of one. This limits compute usage but does not cap the bill. Signed-in, visible tabs poll every 30 seconds. A cold start can delay the first request. Small competitions share a single compressed Firestore document capped at 1,000,000 bytes. Conflicting writes return HTTP 409 and must be retried after refreshing. Back up the database and migrate to a larger storage model before reaching the limit. For training and live matches use the private deployment below.

### Private deployment

Use a dedicated Linux machine with Docker, Java 25 JDK, Python 3.13, uv and the NVIDIA Container Toolkit for GPU training. All jobs on one host share the same worker profile. Install the worker dependencies outside Docker.

```sh
uv venv --allow-existing --python 3.13
uv pip install -r requirements.txt
./run.sh compose
```

Compose starts PostgreSQL and the console, bound to loopback. Do not mix SQLite and Compose workers. Use a private TLS reverse proxy with WebSocket support for remote friends and set `DM_HTTPS=1` in .env before starting the services. Keep the database and Docker socket private. Back up the database and .local/data together. The Compose API can write only the sources subdirectory of the artifact volume. Keep the worker on the host.

### Minecraft setup

The bridge targets Java Edition 26.4.1, Fabric Loader 0.20.1 and Carpet 26.4.1. The installer downloads these from Mojang, Fabric and Modrinth, checks pinned server, mod and mixin hashes and builds the integration locally. Minecraft software is excluded from the repository and application images.

Review the [Minecraft EULA](https://www.minecraft.net/en-us/eula). Only if you accept it, run the following on the worker.

```sh
.venv/bin/python bridge/setup.py --accept-eula
DM_TEST_GAME=1 .venv/bin/python -m pytest tests/test_minecraft.py -q
```

Without that flag the installer builds the mod but does not authorise hosting. The game tests start fresh servers and can take several minutes. Check Java, server startup, kit quantities, orientation, movement, attack damage, shields, projectiles, crystals, fall damage, totems and other intended mechanics before holding a contest. The automated game checks cover initial inventory, movement, attributed sword damage, screen occlusion, inventory controls, gRPC practice and the spectator status handshake. A successful status request still requires a separate signed-in player test for human viewing. See `.local/data/server.log` for the latest session. Practice servers use loopback and random ports. Keep all game and bridge ports private.

Set the hardware limits in .env and restart the worker. Defaults are `DM_CORES=0-1`, `DM_RAM=4g`, `DM_OUTPUT_BYTES=8589934592` and CPU rehearsal mode. On Linux set `DM_GPU=0` to use one NVIDIA device for training. Reserve the host for DeepMine. Avoid concurrent GPU workloads. Run one of these commands from the repository root.

```sh
./run.sh worker          # SQLite console
./run.sh compose-worker  # PostgreSQL console
```

### Direct uploads

In **My agents**, download the starter ZIP. It uses real practice observations to update and checkpoint a turning gain. Upload the ZIP with a name and version. Put nonempty train.py and compete.py files at the archive root, alongside sdk.py and any helpers. Use up to 64 flat files, 8 MiB compressed and 16 MiB expanded. Only stored and deflated ZIP entries are accepted. The Python 3.13 runner includes gRPC and protobuf. Use a digest-pinned image for custom dependencies such as PyTorch.

The API stores the source by SHA-256. The worker checks it again, mounts it read-only at /agent and runs Python in the same isolated job configuration as image submissions. Local run.sh builds the runner by default. Set DM_AGENT_IMAGE to a prebuilt image to skip that build. Give the starter several minutes per entrant for initial server setup.

### Watch in Minecraft

For a permanent Java address, see [Deploy the Minecraft lobby](deploy/LOBBY.md). Administrators can list open competitions there and launch them with named spectators on Batch. Join the lobby shown under **Arena**, then use `/trigger schedule` or `/trigger watch`. The following private connection instructions apply to unlisted events.

On your own Linux worker set DM_SPECTATORS to a comma-separated list of Minecraft Java account names in .env. Reserve Red and Blue for the agents. Optional settings are DM_SPECTATOR_PORT=25565 and DM_JOIN_SECONDS=30 (0 to 120). Restart the worker. Only finals use the named port and online authentication. Players join in spectator mode, start above the arena and are excluded from observations. Each fixture starts a fresh server. Reconnect for the next match.

Use Java Edition 26.4.1 and Direct Connection to 127.0.0.1:25565 on that worker. For remote access, first run ssh -N -L 25565:127.0.0.1:25565 user@worker on the spectator computer. Never forward the game port publicly. For Batch, enter approved account names at launch. With spectators enabled, the admin sees an operator tunnel command on the competition during training. Use it on a machine with gcloud, IAP TCP forwarding and SSH access to that VM. The VPC must already permit IAP to SSH. Use the tunnel on the operator machine only. Never grant contestants shell access. Batch allows 90 seconds per fixture for joining. Leave the field empty for browser viewing only.

#### Verify a signed-in spectator

After installing the bridge and accepting the Minecraft EULA, run the following on an idle worker. Replace YourJavaName with the account name you use in Java Edition.

```sh
python -m deepmine.spectator_check YourJavaName --timeout 600
```

Open **Multiplayer** in Java Edition 26.4.1. Use **Direct Connection** to join 127.0.0.1:25565 on the same computer or through the private tunnel above. The server waits for the named, authenticated player to finish loading. Leave the camera facing both players for about ten seconds. The duel starts automatically four seconds after the player loads.

The check records the result in DM_DATA/spectator-check.json (default .local/data/spectator-check.json) and shuts down. A pass requires the same real player in spectator mode with both fighters in view for at least 60 consecutive ticks including a credited hit. A server list ping, fake player or empty server cannot pass. This checks the server's view of the camera. A person still needs to confirm rendering on their screen. The check uses its own temporary world and requires no cloud VM.

### On-demand Google Cloud workers

An administrator can open **Competitions**, choose **Run on Google Cloud**, select hardware and set a maximum duration in minutes. Review the EULA and charges for each job. The timer covers the entire task, including setup, all training and both sides of every match. For a first test try two starter agents, one scenario, one seed and 180 seconds per entrant. Confirm the job appears in [Batch](https://console.cloud.google.com/batch/jobs?project=deepmine-67959). GPU availability depends on regional quota and capacity. The time limit is not a spending cap.

One Batch job gets one worker and no retries. Batch releases the machine after the task ends or times out. The worker runs the same immutable image as the API at launch, with a host Docker socket accessible only to the trusted worker. Entrants never receive that socket, host network or Google credentials. The API blocks a second active Batch competition. Use **Check job** to reconcile an interrupted run, then explicitly approve a resume. Frozen models and completed fixtures survive replacement. In-progress training can lose partial work when a VM disappears. Resume requires the pinned image to remain in Artifact Registry and a compatible worker profile.

For another project enable Batch, Compute, Firestore, Storage, Logging and Artifact Registry. Configure DM_BUCKET with uniform access and public access prevention. Set DM_FIRESTORE_PROJECT, DM_BATCH_REGION (default europe-west2), DM_BATCH_PROFILES (comma-separated cpu,t4,dual-t4) and DM_BATCH_MAX_MINUTES (default 60) on the API. An empty profile list disables launches. CI pins DM_WORKER_IMAGE to the pushed dashboard digest in the regional deepmine repository. Jobs accept ZIPs and public docker.io or ghcr.io digest references.

Grant the API batch.jobs.create and batch.jobs.get plus service account user on deepmine-worker@PROJECT.iam.gserviceaccount.com. Grant that worker Batch agent reporter, log writer and repository reader. Both identities need get/create/update on the Firestore console and object get/create on the private bucket. Keep admin secret access exclusive to the API. The Batch VM needs outbound HTTPS and a default VPC. Retained artifacts incur storage costs. Review and remove expired competitions' objects manually after backing up.

## Hold a rehearsal

1. Under **Scenarios**, select any of the 23 presets. Configure effects, terrain and spawn spacing, then save or export YAML. Coordinates are in blocks, match duration in ticks, cover in percent. A saved version is a separate template. Use unique names for styles in the same cup.
   - In **Loadout**, select a slot to edit its item, count, potion or enchantments. Drag a stack to move or swap it. With the inventory focused, use the arrow keys to select a slot, **1–9** to swap with the hotbar and **Tab** to reach the editor.
   - The bottom row is the hotbar (YAML slots 0–8) and the three rows above it are storage (9–35). The player and spawn previews equip the first hotbar slot and the offhand. Move the pointer over the inventory to inspect the grip from different angles. Replays use the items recorded in each hand. The crafting area is for display only.
   - The presets are DeepMine defaults inspired by [AvesClub duels](https://www.avesclub.net/modes/pvp) and [MC Ranks](https://www.mcranks.in/). Select an item to see its effects and enchantments. The totem count includes both hands and every spare. Changing a preset leaves previously saved versions and cup configurations intact.
   - **Crystal** fills all 41 slots. It pairs Protection IV netherite with Blast Protection IV leggings, a six-enchantment sword, a crossbow with slow-falling arrows and 17 totems. One totem starts in the offhand, one in hotbar slot 9 and 15 in storage. **Anchor** also has 17 totems. Both run in the Overworld for up to 9,600 ticks.
   - **UHC** disables natural regeneration. UHC, both potion kits, SMP and Diamond SMP allow 6,000 ticks. All other duels allow 3,600 ticks, including TNT Cart, Double Tap Crystal, Spear & Mace, Trident & Mace and Cave PvP.
   - With a spear equipped, use `attack` for a jab and hold `use` to charge. [Lunge](https://www.minecraft.net/en-us/article/minecraft-java-edition-1-21-11) can move the player even when the jab misses. Rebuild older worker bridges with `python bridge/setup.py` to enable native jabs.
2. Create a competition. Start with Sword, one seed, 100 ticks, 10 seconds of training and a 250 ms decision deadline. Each style and seed produces two fixtures per pair. Five seeds across all 23 styles means 230 fights per pair. Fresh server startup and sequential decisions add considerable wall time.
3. Build the bundled agents on the worker. Use the two printed IDs as manifest image values for the two accounts. Alternatively push images to your private registry and use repository@sha256 digests. Authenticate the worker to your registry first.

```sh
docker build -t deepmine-left example
docker build --build-arg DIRECTION=-1 -t deepmine-right example
docker image inspect --format '{{.Id}}' deepmine-left deepmine-right
```

4. Each entrant edits [the manifest](example/manifest.yaml) and imports it in **My agents**. Review the source, images and hardware. **Lock & queue** closes submissions. The worker resolves images, draws the hidden seed matrix, publishes its SHA-256 commitment, trains the entries sequentially and freezes the submitted model files.
5. Inspect private training logs and metric curves. Watch **Arena** during finals, then review **Replays**, **Rankings** and the exported competition manifest. The initial terrain comes from a seeded generator and each fight uses a fresh world. Minecraft internal randomness and machine scheduling are not guaranteed deterministic. Replays use recorded state, not re-simulation.
6. For an infrastructure failure inspect the worker traceback, correct the cause and resume the paused competition. The worker reopens existing checkpoints, skips frozen entries and completed matches, and restarts an interrupted fight. Training elapsed time is saved roughly once a second. A machine crash can lose the last accounting interval. Competitor code must resume its own model state.

### Training contract

The [Python helpers](example/sdk.py) are optional. Use any language, framework, simulator or reward system. Train from scratch under the agreed honour rule. DeepMine cannot detect all prior learning embedded in code or weights. Training receives the following mounts and values.

| Interface | Meaning |
| --- | --- |
| /output | Private writable directory retained between attempts |
| /output/model | Required regular file. Atomically replace on checkpoint, using an archive for multiple files |
| DM_SECONDS | Remaining wall seconds on this attempt |
| /practice/scenarios.json | Ordered JSON array of public style names |
| /practice/game.sock | One optional managed training environment over a Unix socket |
| stdout | Log lines, or `DM_METRIC {"loss":0.52,"episodes":45}` for numeric series |

Use [practice.proto](example/practice.proto) with gRPC and protobuf Struct. Send `{"reset":0}` to choose a zero-based scenario. The server starts a fresh world with its own seed and an independent sparring opponent. Send `{"action":{"forward":1}}` to play one tick. The reply contains only `observation` (the same player screen as finals) and `done`. Elimination or the tick limit ends the episode and adds `result`, one of `win`, `loss` or `draw`. Reset before stepping again. The [practice example](example/practice_train.py) uses grpcio and protobuf. The Docker example uses synthetic training and needs neither dependency.

Images run with a read-only root, UID 65534, no external network, bounded temporary storage and shared CPU/RAM settings. Deliver dependencies in the image. The clock includes Docker startup, checkpoint I/O, custom simulation and practice resets. Early exit ends training. Timeout uses the last complete model. Logs retain 100 lines and metrics retain 500 samples. Output size is checked periodically. Use host quotas for hard limits.

### Player protocol v2

**Migration.** Rebuild the local Java bridge with [the setup instructions above](#minecraft-setup) and restart the worker. Download the new SDK, update your policy, and resubmit old entries before lock. Set `protocol: v2` in Docker manifests. For locked v1 runs create a new competition. Existing replays retain their original format. The worker and queue refuse legacy entries.

Each inference command reads the frozen `/model`, initialises its policy, then prints and flushes `READY` within 60 seconds. Read one JSON observation per line from stdin. Print and flush a single controls object per observation. Omit tick identifiers. Keep other messages off stdout and stderr. The [competitor guide](https://deepmine-67959.web.app/#docs/inputs) includes a [recorded observation](web/app/observation.json), an example policy and a local reply checker.

```json
{"forward":1,"mouseX":-20,"mouseY":7,"attack":true,"slot":1}
```

- The bridge approximates a player's first-person view on the server. It does not run a graphical client or model every lighting, overlay or audio effect. Practice and finals use the same strict [observation and action schemas](deepmine/protocol.py). World coordinates, angle and velocity telemetry, opponent stats, terrain hit locations, event IDs, hit logs, damage, seeds, tick and remaining time stay out of the policy input.
- In `screen: "play"`, `view` contains 19 rows of 33 cells, centred at `view[9][16]`. A `P` marks a visible part of a fighter, `#` a surface and `.` no cue. Sight is limited to 32 blocks, with occlusion and invisibility checks. `hud` contains `health` and `absorption` in whole half-heart units rounded up, `food`, `armor`, the `charged` attack indicator, `selected` number key, `hotbar` and `offhand`. Items contain only `icon` and `count`. Both screens include `sounds` with at most eight distinct `cue` and `side` pairs.
- `forward` and `strafe` are digital axes (−1, 0, 1). Positive means forward and left respectively. Integer `mouseX` and `mouseY` counts range from −600 to 600. Each count turns by 0.15° in play, positive right or down. `slot` presses a number key from 1 to 9. Boolean keys are `jump`, `sprint`, `sneak`, `attack`, `use`, `swap`, `drop` and `inventory`. Release keys by omitting them. Send `{}` for neutral. Attack/use, sprint/sneak and swap/drop are mutually exclusive pairs. Press jump again while airborne to request elytra flight.
- Send `{"inventory":true}` alone to open or close the inventory. In `screen: "inventory"`, `items` (three rows of storage then the hotbar), `armor`, `offhand` and `cursor` replace the view and HUD. World time continues. Only mouse, number keys and the inventory toggle are active. The cursor starts at [81, 27] within a 9 × 4 grid of 18-unit slots. Each mouse count moves one unit and clamps to the grid. For example, `{"mouseX":-72,"mouseY":-18,"slot":3}` hovers the top-left slot and presses 3 for a native hotbar swap. Close the inventory to resume play.
- Both bots receive the same pre-step world from their own perspective. The worker alternates inference order and pauses containers between responses. Synchronise GPU work before replying. Late or malformed responses count as misses. At the configured threshold or process failure the agent forfeits. New containers start each fight.
- Elimination takes priority. When both survive, the greater attributed post-mitigation damage wins. Equal damage or simultaneous deaths draw. Win, draw and loss earn 1, 0.5 and 0. Both agents receive zero for a double forfeit. Score is the mean of per-style points percentages.
- Standings rank agents by Elo within each competition. Everyone starts at 1,500. Each completed duel in fixture order, including the return leg, transfers `32 × (result − expected)` points, with `expected = 1 / (1 + 10^((opponent − rating) / 400))`. A single forfeit counts as a loss. A double forfeit leaves ratings unchanged. Ratings retain full precision between duels. Agents enter the rankings after their first rated duel and share ranks at equal rounded ratings.

### Full local rehearsal

After installing Minecraft and accepting the EULA, run this on a dedicated Linux Docker host. It uses temporary accounts and a local test database. The two entrants upload the same starter ZIP, train independently against a real practice server and swap sides for the return fixture. The test checks model digests, metrics, damage, live frames, complete replay downloads and standings.

```sh
docker build -t deepmine-dashboard .
DM_TEST_GAME=1 DM_TEST_RUNNER=deepmine-dashboard .venv/bin/python -m pytest -s -q tests/test_live_cup.py
```

## Verification and limits

```sh
.venv/bin/python -m pytest -q
DM_TEST_IMAGE="$(docker image inspect --format '{{.Id}}' deepmine-left)" .venv/bin/python -m pytest tests/test_docker.py -q
(cd web && npm run build)
```

- Live Minecraft tests require explicit EULA acceptance. CI exercises Docker agents on Linux. Unit tests use temporary storage, scripted gameplay and fake participants. The web tour also uses synthetic data.
- Only trusted private submissions are supported. Entrants can submit ZIPs or digest-pinned images. API and worker use a single transactional state document. This is designed for small competitions.
- DM_GPU=0 selects serial GPU training and CPU finals. Inference must support CPU in this mode. DM_GPU=0,1 selects two matching physical GPUs for finals. Each side receives only its own UUID and mirrored fixtures exchange sides. MIG, duplicate devices, mismatched specifications and detected competing compute processes fail preflight. Reserve the host exclusively. These controls cannot certify equal timings or prevent unrelated privileged host processes from starting later.
- Server-attributed damage counts direct hits and attributed projectiles. Indirect damage without a responsible player in the damage source can be missed. Exhaustive item legality checks, full mechanic parity tests, and detailed item consumption and hit statistics are pending. Placement and mining toggles are basic input filters. Validate custom game commands on the actual server.
- Replays retain per-tick player state and block updates on disk locally, or in compressed private chunks on Cloud Storage. Long runs need storage planning. The hosted Firestore console has a 1 MB compressed state limit. This is a trusted competition service. Do not offer public execution of arbitrary code.
