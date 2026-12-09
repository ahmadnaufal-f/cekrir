# Backend Docker build

Run the VM build with plain output to see dependency build messages:

```sh
docker compose --progress plain -f apps/backend/compose.yaml build api
```

The API uses Python 3.12 on Debian, where the locked `zxing-cpp` version has a
prebuilt Linux wheel. The dependency install uses `--no-build`: if a compatible
wheel is unavailable, it fails with an error instead of silently compiling on
the VM. A BuildKit cache retains downloads for later builds on the same builder;
Docker may remove caches during garbage collection.

PostgreSQL continues to use `postgres:17-alpine` with the existing
`vm_postgres_data` volume. Redis uses `redis:7-alpine`; only the API image is
built locally. The first build downloads the new Python base and wheels.

The new API image runs under a different system user. If an existing
`vm_cctv_photos` volume is not writable, update its ownership from the Compose
directory before starting the API:

```sh
docker compose run --rm --no-deps --user root api \
  chown -R cekrir:cekrir /var/lib/cekrir/cctv-photos
```

If output does not advance, check CPU and memory on the VM in another terminal:

```sh
free -h
ps -eo pid,pcpu,pmem,comm --sort=-pcpu | head -20
```

If the build fails with an out-of-memory error or is killed, inspect the VM's
system logs and available memory before retrying. Avoid `--no-cache` when
building normally; it invalidates Docker's cached layers.
