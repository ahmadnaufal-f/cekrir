# Backend Docker build

Run the VM build with plain output to see dependency build messages:

```sh
docker compose --progress plain -f apps/backend/compose.yaml build api
```

The shared image uses Alpine, matching the PostgreSQL 17 image used by the VM.
The locked `zxing-cpp` release does not provide an Alpine (`musllinux`) wheel,
so uv compiles it from source. This can take several minutes on a small VM even
after the other dependencies have downloaded. The first successful build still
needs that compilation. The Dockerfile uses a BuildKit cache mount to retain
downloads and compiled wheels for subsequent builds on the same builder; Docker
may remove caches during garbage collection.

If output does not advance, check CPU and memory on the VM in another terminal:

```sh
free -h
ps -eo pid,pcpu,pmem,comm --sort=-pcpu | head -20
```

CPU activity from compiler processes such as `c++` or `cc1plus` indicates that
compilation is progressing. If the build fails with an out-of-memory error or is
killed, inspect the VM's system logs and available memory before retrying. Avoid
`--no-cache` when building normally; it invalidates Docker's cached layers.
