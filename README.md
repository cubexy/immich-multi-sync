# immich-multi-sync

Keeps albums on two or more Immich servers in sync, using only stock Immich APIs.

This is an unofficial project and not affiliated with Immich or FUTO.

The service sits between the servers and signs in to each of them as an ordinary user that the albums are shared with. For every sync it compares the linked albums on a schedule and:

- downloads the originals an album does not have yet and uploads them to its server
- keeps file name, dates and the video part of live photos
- only adds a photo to the album when the server already has the same file
- takes photos out of the other albums when they were removed from one, if you turn that on for the sync (they are only detached from the album, not deleted)

Each album in a sync sends and receives, only sends or only receives. Everything is set up in a web interface that works on a phone as well.

![Overview of all syncs](docs/syncs.png)

## Setup on every Immich server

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

## docker compose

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

| Variable              | Required | Default          | Description                                                                         |
| --------------------- | -------- | ---------------- | ----------------------------------------------------------------------------------- |
| `SECRET_KEY`          | no       | `secret.key`     | Encrypts the saved API keys. Without it a key is generated into `/data/secret.key`  |
| `FORWARDED_ALLOW_IPS` | no       | private networks | Addresses of reverse proxies whose `X-Forwarded-For` and `X-Forwarded-Proto` count  |
| `LOG_LEVEL`           | no       | `INFO`           | `DEBUG`, `INFO`, `WARNING` or `ERROR`                                               |

The container needs free disk space for the largest files it copies.

## First start

1. Open `http://<your server>:8080` right after starting, because the first visitor chooses the password
2. Choose a password, scan the QR code with an authenticator app and enter the code it shows
3. Add each Immich server with its address and the API key of the Sync user. The address must be reachable from inside the container and is also used for the links to the albums

## Creating a sync

1. Choose **New sync** and pick an album on each server, or paste the link of an album
2. Decide for each album whether it sends and receives, only sends or only receives
3. Set how often to check for new photos and whether removals are synced as well. **Sync removals** can turn itself off again after a day, a week, a month or on a date you choose
4. **Start sync** begins with the first run right away

![Creating a sync](docs/new-sync.png)

A sync can be paused, resumed, started by hand and changed at any time. Pausing stops a running copy and nothing is copied twice afterwards. Deleting a sync leaves all photos where they are.

![A sync on a phone](docs/phone.png)

## Lost password or authenticator

```sh
docker exec -it immich_multi_sync python -m immich_multi_sync reset-login
```

Then open the page again right away and choose a new password. Servers and syncs stay.

## Backup

Stop the container and copy the whole `/data` folder. It contains the database `immich-multi-sync.db` and `secret.key`, which decrypts the API keys. Without `secret.key` (or your `SECRET_KEY`) the backup is of little use, because every API key has to be entered again. Anyone who has both files can read the keys, so keep the backup private.

## Reverse proxy

Use HTTPS when the page is reachable from outside. The proxy has to pass `X-Forwarded-For` and `X-Forwarded-Proto`, otherwise the login cookie is not marked as secure and all visitors share one limit for wrong passwords. It must not buffer `/api/events`, which carries the live updates. Caddy does all of this without extra settings:

```
sync.example.com {
    reverse_proxy immich-multi-sync:8080
}
```

## Limitations

- All servers must run Immich v3 or newer
- Copied photos belong to the Sync user of the server and use its storage, so they show up in the shared album but not in the timeline of the other users
- Only the original file is copied, not edits, descriptions, favorites, tags, faces, stacks or a date or place that was changed in Immich
- Album name, description, cover and members are not synced
- A photo that another user already has in their library, but not in the album, is stored a second time for the Sync user
- A photo taken out of an album stays in the library of the Sync user, and if it is in the trash there, it has to be restored in Immich before it can be synced again
- Photos of an external library are downloaded once to learn their real checksum

## End to end test

`e2e/` runs the service against real Immich servers. It creates its own users and albums and deletes them afterwards, so use test servers with an API key of the admin that has all permissions.

```sh
export IMMICH_A_URL=http://127.0.0.1:2283 IMMICH_A_ADMIN_KEY=...
export IMMICH_B_URL=http://127.0.0.1:2284 IMMICH_B_ADMIN_KEY=...
cd server
uv run --with pillow python -m pytest ../e2e -c ../e2e/pytest.ini -n 4 --dist worksteal -m "not stops_server"
uv run --with pillow python -m pytest ../e2e -c ../e2e/pytest.ini -m stops_server
```

`IMAGE` tests a built image instead of the source. `IMMICH_B_CONTAINER` names the container the second command stops and starts again. `IMMICH_A_EXTERNAL_DIR` and `IMMICH_A_EXTERNAL_PATH` are the folder for an external library on the host and in the container of the first server. `ffmpeg` has to be installed.
