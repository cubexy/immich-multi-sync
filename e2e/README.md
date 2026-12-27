# End to end tests

These tests run the service against real Immich servers. They create their own users and albums and delete them afterwards, so use test servers with an API key of the admin that has all permissions.

```sh
export IMMICH_A_URL=http://127.0.0.1:2283 IMMICH_A_ADMIN_KEY=...
export IMMICH_B_URL=http://127.0.0.1:2284 IMMICH_B_ADMIN_KEY=...
cd server
uv run --with pillow python -m pytest ../e2e -c ../e2e/pytest.ini -n 4 --dist worksteal -m "not stops_server"
uv run --with pillow python -m pytest ../e2e -c ../e2e/pytest.ini -m stops_server
```

`IMAGE` tests a built image instead of the source. `IMMICH_B_CONTAINER` names the container the second command stops and starts again. `IMMICH_A_EXTERNAL_DIR` and `IMMICH_A_EXTERNAL_PATH` are the folder for an external library on the host and in the container of the first server. `ffmpeg` has to be installed.
