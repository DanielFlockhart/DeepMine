# DeepMine

A private competition console for independently trained Minecraft Java PvP agents. Create a cup, choose kits and terrain, register immutable Docker images, run sequential training jobs, then watch mirrored duels and compare scores.

**Status** — development preview for trusted entrants. The dashboard includes a read-only, synthetic tour. Real matches require a separately configured worker. Validate the pinned game and hardware on your competition host before relying on results. GPU finals are gated because Docker pause alone cannot guarantee exclusive CUDA execution.

## Run the console

Install Python 3.13 with uv, Node 24 with npm, and OpenSSL. From the repository root run the following.

```sh
./run.sh
```

Open [localhost:8000](http://localhost:8000). Choose **Explore demo** for a sample tournament, or use the random `DM_ADMIN_CODE` in the generated local `.env` to create the first administrator. Choose a username and a password of at least ten characters. Subsequent logins leave the code blank. **Settings → Create invitation** generates a single-use code. Give each competitor their own account. The admin can enter too.

The local console uses SQLite. The React and Three.js client can also run in Next.js development mode with `cd web && npm run dev` against the API on port 8000. The standalone production bundle is served directly by FastAPI. The WebSocket feed falls back to polling. API schemas are at `/docs`.

### Firebase Hosting tour

The [public dashboard](https://deepmine-67959.web.app) opens the synthetic tournament directly. It includes the preset maps and replays. This static deployment has no sign-in form and cannot read or write competition data. The bundled API and local console still support accounts.

The Dashboard workflow builds the Docker image and runs the test suite on pull requests and pushes to `main`. On this repository, with both Cloud Run project variables unset, a successful push to `main` publishes the sample dashboard through Firebase Hosting. The publisher uses GitHub OIDC and a dedicated account whose only project permission is `firebasehosting.sites.update`. The export reads the bundled client and generated fixtures only. Firestore rules deny all direct client access.

### Host the dashboard on Google Cloud

Cloud Run serves the bundled dashboard and API from the same HTTPS URL. Firestore stores the competition state. The public demo remains available, and personal data requires sign-in. The hosted service starts with an empty database. Local accounts, recordings and the Minecraft worker stay on your machine.

**First deployment**

1. Use a dedicated, billing-enabled Google Cloud or Firebase project. The setup creates a Firestore Native database if the default database is missing. Keep direct client access denied. Never use Firebase test-mode rules with real accounts. The backend reads and writes through its service account. Set a budget alert before deploying. Google charges for usage above its free allowances.
2. In [Cloud Shell](https://shell.cloud.google.com/), check out the reviewed `main` branch of `DanielFlockhart/DeepMine` and run the following from the repository root. The optional region defaults to London. Use the database region if a default database already exists.

   ```sh
   bash deploy/setup.sh YOUR_PROJECT_ID europe-west2
   ```

   The [setup script](deploy/setup.sh) enables APIs, grants permissions to separate runtime and deployment identities, creates a fresh bootstrap secret, builds and tests the image, then publishes a public Cloud Run service. It applies a [cleanup policy](deploy/cleanup.json) to the dedicated `deepmine` Artifact Registry repository. This keeps the two most recent dashboard images and expires older ones after a day.
3. Open the printed URL. In [Secret Manager](https://console.cloud.google.com/security/secret-manager), view version 1 of `deepmine-admin`. Use it as the first sign-in code. Keep the secret in Google Cloud. The service reads this pinned version on startup. The code only creates the first administrator.
4. Add the printed `GCP_PROJECT_ID`, `GCP_PROJECT_NUMBER` and `GCP_REGION` as [GitHub Actions repository variables](https://github.com/DanielFlockhart/DeepMine/settings/variables/actions). No service account key is required. The identity provider trusts the numeric repository and owner IDs for this repository and the Dashboard workflow on `main`. Forks must set up their own trust.
5. Run [Dashboard](https://github.com/DanielFlockhart/DeepMine/actions/workflows/dashboard.yml) once on `main` and check the deployed URL in the workflow summary. Subsequent pushes to `main` deploy the tested Docker image after the API, bundle and Firestore emulator checks pass. Pull requests run checks only. To roll back, revert the offending commit on `main` or move traffic to a previous healthy revision in Cloud Run.

**Limits**

The service uses request-based billing with zero minimum instances and a maximum of one. This limits compute usage but does not cap the bill. Signed-in, visible tabs poll every 30 seconds. A cold start can delay the first request. Small competitions share a single compressed Firestore document capped at 1,000,000 bytes. Conflicting writes return HTTP 409 and must be retried after refreshing. Back up the database and migrate to a larger storage model before reaching the limit. For training and live matches use the private deployment below.

### Private deployment

Use a dedicated Linux machine with Docker, Java 25 JDK, Python 3.13, uv and the NVIDIA Container Toolkit for GPU training. All jobs on one host share the same worker profile. Install the worker dependencies outside Docker.

```sh
uv venv --allow-existing --python 3.13
uv pip install -r requirements.txt
./run.sh compose
```

Compose starts PostgreSQL and the console, bound to loopback. Do not mix SQLite and Compose workers. Use a private TLS reverse proxy with WebSocket support for remote friends and set `DM_HTTPS=1` in .env before starting the services. Keep the database and Docker socket private. Back up the database and .local/data together. The API mounts artifacts read-only. Keep the worker on the host.

### Minecraft setup

The bridge targets Java Edition 26.4.1, Fabric Loader 0.20.1 and Carpet 26.4.1. The installer downloads these from Mojang, Fabric and Modrinth, checks pinned server, mod and mixin hashes and builds the integration locally. Minecraft software is excluded from the repository and application images.

Review the [Minecraft EULA](https://www.minecraft.net/en-us/eula). Only if you accept it, run the following on the worker.

```sh
.venv/bin/python bridge/setup.py --accept-eula
DM_TEST_GAME=1 .venv/bin/python -m pytest tests/test_minecraft.py -q
```

Without that flag the installer builds the mod but does not authorise hosting. The game tests start fresh servers and can take several minutes. Check Java, server startup, kit quantities, orientation, movement, attack damage, shields, projectiles, crystals, fall damage, totems and other intended mechanics before holding a contest. The automated game checks cover initial inventory, movement and a sword hit. See `.local/data/server.log` for the latest session. The loopback server uses offline simulated players and must never be exposed to a network.

Set the hardware limits in .env and restart the worker. Defaults are `DM_CORES=0-1`, `DM_RAM=4g`, `DM_OUTPUT_BYTES=8589934592` and CPU rehearsal mode. On Linux set `DM_GPU=0` to use one NVIDIA device for training. Reserve the host for DeepMine. Avoid concurrent GPU workloads. Run one of these commands from the repository root.

```sh
./run.sh worker          # SQLite console
./run.sh compose-worker  # PostgreSQL console
```

## Hold a rehearsal

1. Under **Scenarios**, select any of the 17 presets. Drag inventory slots, edit item IDs, potions, effects or enchantments, configure terrain and spawn spacing, then save or export YAML. Coordinates are in blocks, match duration in ticks, cover in percent. A saved version is a separate template. Use unique names for styles in the same cup.
2. Create a competition. Start with Sword, one seed, 100 ticks, 10 seconds of training and a 250 ms decision deadline. Each style and seed produces two fixtures per pair. The full default of five seeds for 17 styles means 170 fights per pair. Fresh server startup and sequential decisions add considerable wall time.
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
| /practice/scenarios.json | Public competition scenarios |
| /practice/game.sock | One optional managed training environment over a Unix socket |
| stdout | Log lines, or `DM_METRIC {"loss":0.52,"episodes":45}` for numeric series |

Use [practice.proto](example/practice.proto) with gRPC and protobuf Struct. Send `{"reset":0,"seed":7}` to select a zero-based scenario and start a fresh world. Send `{"actions":[{},{}]}` for each subsequent tick. The privileged response contains both observations, players, entities, block changes, alive flags and damage. The Python practice client needs grpcio and protobuf inside your image. The bundled example uses a tiny synthetic tracking task and requires neither library. It demonstrates the interface and is not a competitive PvP model.

Images run with a read-only root, UID 65534, no external network, bounded temporary storage and shared CPU/RAM settings. Deliver dependencies in the image. The clock includes Docker startup, checkpoint I/O, custom simulation and practice resets. Early exit ends training. Timeout uses the last complete model. Logs retain 100 lines and metrics retain 500 samples. Output size is checked periodically, not enforced as a filesystem quota. Use host quotas for hard limits.

### Finals protocol v1

Provide a long-lived inference command. Read the frozen file at `/model`, initialise, then print and flush `READY` within 60 seconds. Read newline-delimited JSON from stdin, emit exactly one JSON line per observation, echo its tick and flush. Keep stdout and stderr free of other messages. Example response:

```json
{"tick":42,"forward":1,"yaw":-3.2,"pitch":1,"attack":true,"slot":0}
```

- Inputs include tick, remaining ticks, arena size, mining and placement settings, self, visible entities and terrain rays. Positions and velocities use world XYZ coordinates. Entity visibility requires line of sight within 48 blocks and a 120° cone. Rays sample 13 × 9 directions in 10° increments up to 24 blocks, reporting sample offsets, hit point, face and block ID. Sound events provide an ID, compass bearing in 22.5° units and approximate distance in four-block units. Hidden inventory and opponent health are withheld.
- Actions default to neutral. Forward and strafe range from −1 to 1. Relative yaw and pitch are bounded to ±90° per tick. Slot selects hotbar 0–8. Move swaps a storage index 0–35 with a hotbar index. Boolean controls are jump, sprint, sneak, attack, use, swap, drop and glide. Release a held control by omitting it. Attack and use are mutually exclusive.
- Both bots receive the same pre-step world from their own perspective. The worker alternates inference order and pauses containers between responses. Synchronise GPU work before replying. Late or malformed responses count as misses. At the configured threshold or process failure the agent forfeits. New containers start each fight.
- Elimination takes priority. When both survive, the greater attributed post-mitigation damage wins. Equal damage or simultaneous deaths draw. Win, draw and loss earn 1, 0.5 and 0. Both agents receive zero for a double forfeit. Score is the mean of per-style points percentages. Equal scores share a rank.

## Verification and limits

```sh
.venv/bin/python -m pytest -q
DM_TEST_IMAGE="$(docker image inspect --format '{{.Id}}' deepmine-left)" .venv/bin/python -m pytest tests/test_docker.py -q
(cd web && npm run build)
```

- Live Minecraft and Docker tests are opt-in. Unit tests use temporary storage, scripted gameplay and fake participants. The web tour also uses synthetic data.
- Only trusted private submissions are supported. Entrants reference images by digest, not direct archive upload. API and worker use a single transactional state document. This is designed for small competitions.
- GPU finals pause unless `DM_EXPERIMENTAL_GPU=1` is explicitly set. CPU process suspension does not flush CUDA kernels or partition VRAM. Two loaded models must fit together. Docker and OS latency introduce jitter. No certified GPU isolation or automatic fresh-process fallback is implemented.
- Server-attributed damage counts direct hits and attributed projectiles. Indirect damage without a responsible player in the damage source can be missed. Exhaustive item legality checks, full mechanic parity tests, and detailed item consumption and hit statistics are pending. Placement and mining toggles are basic input filters. Validate custom game commands on the actual server.
- Replays retain full per-tick player state and block updates on disk. Long runs need storage planning. Current storage is local. No automated cloud provisioning or public untrusted execution.
