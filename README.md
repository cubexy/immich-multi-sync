<p align="center">
<img width="160" alt="Logo" src="web/public/favicon.svg" />
</p>
<h1 align="center">Immich Multi Sync</h1>
<p align="center">
<a href="https://github.com/cubexy/immich-multi-sync/actions/workflows/release.yml"><img alt="Release & Deploy" src="https://github.com/cubexy/immich-multi-sync/actions/workflows/release.yml/badge.svg"></a>
<img alt="GitHub Release" src="https://img.shields.io/github/v/release/cubexy/immich-multi-sync">
<img alt="GitHub Issues or Pull Requests" src="https://img.shields.io/github/issues/cubexy/immich-multi-sync">
<img alt="Python badge" src="https://shields.io/badge/Python-3776AB?logo=Python&logoColor=FFF&style=flat-square">
<img alt="TypeScript badge" src="https://shields.io/badge/TypeScript-3178C6?logo=TypeScript&logoColor=FFF&style=flat-square">
</p>

**Immich Multi Sync** is a self-hosted service that keeps albums on two or more Immich servers in sync. It sits between the servers, uses only stock Immich APIs and signs in to each server as an ordinary user that the albums are shared with.

This is an unofficial project and not affiliated with Immich or FUTO.

## Showcase

<img width="900" alt="Overview of all syncs" src="docs/syncs.png" />
<img width="560" alt="Creating a sync" src="docs/new-sync.png" />
<img width="231" alt="A sync on a phone" src="docs/phone.png" />

## Features

- Sync albums between two or more servers on a schedule
- Choose for each album whether it sends and receives, only sends or only receives
- Copy the originals with file name, dates and the video part of live photos
- Photos the Sync user already has are only added to the album and not uploaded again
- Sync removals as well if you want, the photos are only taken out of the album and not deleted
- Web interface for desktop and phone, protected by a password and an authenticator app
- A little bee that shows how your syncs are doing, just turn it on in the settings! 🐝

## Installation

### 1. Prepare every Immich server

1. Create an ordinary user, for example "Sync"
2. Log in as that user and create an API key (Account Settings → API Keys) with these permissions:
   - `album.read`
   - `albumAsset.create`
   - `albumAsset.delete`
   - `asset.download`
   - `asset.read`
   - `asset.upload`
   - `asset.view`
   - `user.read`
3. Log in as the owner of the album and share it with the Sync user as **Editor**. Viewer is enough for an album that only sends

### 2. Start the container

Create a `docker-compose.yml`:

```yaml
services:
  immich-multi-sync:
    container_name: immich_multi_sync
    image: ghcr.io/cubexy/immich-multi-sync:latest
    ports:
      - 8080:8080
    volumes:
      - data:/data
    restart: always

volumes:
  data:
```

Start it with `docker compose up -d`. To keep the data in a folder next to the compose file instead, use `./data:/data` and give the folder to the user of the container first:

```sh
mkdir data
sudo chown 1000:1000 data
```

The container needs free disk space for the largest files it copies.

### 3. Set up the app

1. Open `http://<your server>:8080` right after starting, because the first visitor chooses the password
2. Choose a password, scan the QR code with an authenticator app and enter the code it shows
3. Add each Immich server with its address and the API key of the Sync user. The address must be reachable from inside the container and is also used for the links to the albums

## Usage

### Creating a sync

1. Choose **New sync** and pick an album on each server, or paste the link of an album
2. Decide for each album whether it sends and receives, only sends or only receives
3. Set how often to check for new photos and whether removals are synced as well. **Sync removals** can turn itself off again after a day, a week, a month or on a date you choose
4. **Start sync** begins with the first run right away

A sync can be paused, resumed, started by hand and changed at any time. Pausing stops a running copy and nothing is copied twice afterwards. Deleting a sync leaves all photos where they are.

### Updating

Run this in the folder of the `docker-compose.yml`. Servers and syncs stay.

```sh
docker compose pull
docker compose up -d
```

### Lost password or authenticator

```sh
docker exec -it immich_multi_sync python -m immich_multi_sync reset-login
```

Then open the page again right away and choose a new password. Servers and syncs stay.

## Configuration

### Environment variables

| Variable              | Required | Default          | Description                                                                         |
| --------------------- | -------- | ---------------- | ----------------------------------------------------------------------------------- |
| `SECRET_KEY`          | no       | `secret.key`     | Encrypts the saved API keys. Without it a key is generated into `/data/secret.key`  |
| `FORWARDED_ALLOW_IPS` | no       | private networks | Addresses of reverse proxies whose `X-Forwarded-For` and `X-Forwarded-Proto` count  |
| `LOG_LEVEL`           | no       | `INFO`           | `DEBUG`, `INFO`, `WARNING` or `ERROR`                                               |

### Reverse proxy

Use HTTPS when the page is reachable from outside. The proxy has to pass `X-Forwarded-For` and `X-Forwarded-Proto`, otherwise the login cookie is not marked as secure and all visitors share one limit for wrong passwords. It must not buffer `/api/events`, which carries the live updates. Caddy does all of this without extra settings:

```
sync.example.com {
    reverse_proxy immich-multi-sync:8080
}
```

### Backup

Stop the container and copy the whole `/data` folder. It contains the database `immich-multi-sync.db` and `secret.key`, which decrypts the API keys. Without `secret.key` (or your `SECRET_KEY`) the backup is of little use, because every API key has to be entered again. Anyone who has both files can read the keys, so keep the backup private.

## Limitations

- All servers must run Immich v3 or newer
- Copied photos belong to the Sync user of the server and use its storage, so they show up in the shared album but not in the timeline of the other users
- Only the original file is copied, not edits, descriptions, favorites, tags, faces, stacks or a date or place that was changed in Immich
- Album name, description, cover and members are not synced
- A photo that another user already has in their library, but not in the album, is stored a second time for the Sync user
- A photo taken out of an album stays in the library of the Sync user, and if it is in the trash there, it has to be restored in Immich before it can be synced again
- Photos of an external library are downloaded once to learn their real checksum

## Tech Stack

```
- Web
  - Router: React Router
  - UI:     Tailwind CSS / React
  - Build:  Vite

- Server
  - API:    FastAPI
  - DB:     SQLite (SQLAlchemy)
```

## Contributing

Contributions are welcome! Please open an issue or submit a pull request on the GitHub repository.

See [`e2e/README.md`](e2e/README.md) for running the end to end tests against real Immich servers.
