# Join-code relay

Lets friends join a host with a 5-letter **join code** from any network, phone hotspots and school Wi-Fi included.
Host and friends only connect *out* to this relay, so nobody opens a port. The relay passes the game's bytes from one
side to the other and never looks inside them. One file, `relay.py`, Python standard library only.

Join codes switch on in the game once `RELAY_URL` in `game/wsrelay.py` points at your relay. Until then the lobby works
exactly as before (same Wi-Fi address, port forwarding, VPN).

## Deploy on Fly.io (always on, ~$2-3/month at most, needs a card)

1. Install the Fly tool (PowerShell):

       iwr https://fly.io/install.ps1 -useb | iex

2. Make an account and log in:

       fly auth signup

3. From this folder, create the app (pick any free name; it decides the address) and deploy:

       cd relay
       fly launch --copy-config --no-deploy
       fly deploy

4. Your relay is now at `wss://<your-app-name>.fly.dev`.

## Or deploy on Render (free, no card; sleeps after 15 minutes without players)

1. Push the repository to GitHub (the private repo is fine): `git push private coop-voice-final`.
2. On render.com: sign up with GitHub, then **New → Blueprint**, pick the repository and the branch that has
   `render.yaml` (`coop-voice-final`), and **Apply**. It creates the `gents-relay` web service on the free plan (no
   card) and deploys it in a minute or two.
3. Your relay is at `wss://<service-name>.onrender.com`. After 15 idle minutes it sleeps; the first join after that
   waits about a minute while it wakes up.

## Check it, then switch join codes on

1. Check the deployed relay end to end (a host and two friends join by code and play for a minute):

       python tools/relaytest.py --url wss://<your-relay-address>

2. Put the address in `game/wsrelay.py`:

       RELAY_URL = "wss://<your-relay-address>"

3. Release as usual (`python tools/release.py`, then `--full`). Everyone on the new version gets join codes.

`GG_RELAY=<url>` overrides the address for one run (testing a new relay without a rebuild).

## How it works

- `/host` – the host's control line. The relay answers `CODE KZ7QF`, then `NEW <id>` for every friend who uses it.
- `/join/<code>` – a friend. Answered `OK` once the host has picked up, then raw game bytes; `ERR <why>` otherwise.
- `/accept/<code>/<id>` – the host's data line for one friend, paired with that friend.
- `GET /` – `ok` (health checks).

A code lives as long as the host's lobby/run (the control line). Codes use letters and digits without 0/O and 1/I.
