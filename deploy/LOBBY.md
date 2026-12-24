# Minecraft Java lobby on Google Cloud

The lobby is a single always-on VM in London. Each listed competition uses its own bounded Batch job. Only its finals listen on the private arena subnet. Practice and unlisted matches keep their existing access rules. Only one cloud competition runs at a time.

## Start or upgrade

Use Bash in an authenticated Cloud Shell checkout of this repository. Deploy main to Cloud Run first. The script expects project `deepmine-67959`, service `deepmine`, region `europe-west2`, the existing Batch worker identity and a deployed worker image digest. Use a project operator with permission to manage these resources. Keep the CI identities limited to dashboard deployment.

1. Run `bash deploy/lobby.sh plan` to review the proposed resources offline.
2. Choose an approved budget and accounts. Charges for the machine, reserved IPv4, persistent disk, snapshots, network traffic and dashboard requests are separate from any Batch jobs. Configure billing alerts in Google Cloud. They do not stop usage.
3. After accepting the [Minecraft EULA](https://www.minecraft.net/en-us/eula), replace the sample name and run the following. This starts billing and opens the two game ports. Running it again stops and starts the same VM to apply new settings or the latest deployed image. Wait until no match is active.

```bash
export LOBBY_NAMES=YourJavaName
export LOBBY_MACHINE=e2-standard-2
# To restrict the game ports to one network, set LOBBY_CLIENTS to its public IPv4 CIDR.
bash deploy/lobby.sh apply --accept-eula
bash deploy/lobby.sh status
```

Use comma-separated Java names without spaces. An empty setting fails closed. Only choose `LOBBY_NAMES='*'` if every authenticated player should enter the plaza. The match still requires named accounts. The default source range is all IPv4 addresses. A smaller `e2-medium` is available for light use. The VM has a 2 GB Java heap and 24 lobby slots. Switching machine size on an existing instance requires a separate resize while stopped.

The public address appears in **Arena** after startup. The deployment uses the same image digest as the deployed dashboard. Dashboard releases and new jobs follow pushes to main. An existing lobby stays on its pinned version until the next apply so a dashboard release cannot interrupt a match.

## Test a competition

1. Join the printed address on port 25565 from Java Edition 26.4.1. Use `/trigger schedule` in chat.
2. As a dashboard administrator, create a competition, choose **List in Minecraft lobby** and check the schedule again. Allow up to 30 seconds. Only opted-in competition titles and phases appear.
3. Submit two starter agents under separate accounts. Choose **Run on Google Cloud**, select CPU, provide the approved spectator names and approve the bounded job. Include startup, training, 90 seconds per fixture for joining and both sides in its time budget.
4. During Finals, use `/trigger watch` when the action bar shows a round. Confirm that both fighters are visible, the account stays in spectator mode, a hit occurs and the client returns to the plaza when the duel ends. Repeat for the mirrored fixture. Verify the replay and the completed job in Batch.

A successful server status query only checks connectivity. For the separate camera and hit check, see [signed-in verification](../README.md#verify-a-signed-in-spectator).

## Access and recovery

The VM uses OS Login and SSH via IAP. Its service account can read the DeepMine image repository. The lobby requests a Google identity token for the dashboard audience. The directory checks the signature, audience, expiry and expected account ID. The lobby receives a private destination only for a current final with a recent worker heartbeat. The relay on port 25566 connects only to port 25565 on the worker subnet. The match server independently authenticates each name. The lobby does not need Firestore, bucket, admin secret or Docker socket access.

Inspect startup and game logs with the following commands.

```bash
project=deepmine-67959
zone=europe-west2-b
gcloud compute instances get-serial-port-output deepmine-lobby --project="$project" --zone="$zone"
gcloud compute ssh deepmine-lobby --project="$project" --zone="$zone" --tunnel-through-iap --command='sudo journalctl -u deepmine-lobby -n 80'
```

If the lobby cannot retrieve its directory, verify the Cloud Run URL, the three DM_LOBBY settings on the service and the VM identity. If an apply fails, inspect the resources before retrying. A timeout can leave billable resources running.

The VM retains the 30 GB balanced boot disk on instance deletion. The plaza lives under `/srv/deepmine`. Daily disk snapshots start in the 03:00 UTC window with seven-day retention. These are crash-consistent backups. Check the first snapshot after launch. For recovery, create a new disk from the last good snapshot, mount it on a recovery VM and restore the plaza while the lobby service is stopped. Keep the previous disk until a signed-in player has verified the restored world.

To take the lobby offline, finish active competitions and remove open listings first. The following commands hide the dashboard entry and stop compute.

```bash
gcloud run services update deepmine --region=europe-west2 --project=deepmine-67959 --remove-env-vars=DM_LOBBY_IP,DM_LOBBY_SUB,DM_LOBBY_NAMES
gcloud compute instances stop deepmine-lobby --zone=europe-west2-b --project=deepmine-67959
```

The retained disk, snapshots and reserved address can still incur charges. For permanent retirement, back up the world first, then remove the dedicated instance, disk, snapshot schedule, remaining snapshots, address, lobby firewall rules and identity. Remove the dedicated subnets and network only when no listed jobs need them. Leave the dashboard, worker identity and competition storage in place.
