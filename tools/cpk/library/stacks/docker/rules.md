## Dockerfile
- Multi-stage builds: the build stage has the tools, the runtime image only what is needed to run.
- Pin base images to a specific tag (better: with a digest); never `latest`.
- Run as a non-root user (`USER`); services have a `HEALTHCHECK`.
- Have a `.dockerignore`; `COPY` instead of `ADD`; copy dependency files before the code to use the cache.
- `apt-get update && apt-get install -y --no-install-recommends ...` in one `RUN`, then remove the apt cache.
- One main process per container; configuration through environment variables.
- No keys in `ENV`, `ARG` or any layer; use build secrets (`RUN --mount=type=secret`).

## Compose
- Pin image versions; set resource limits per service; passwords come from a `.env` file that is not in git.

## Checks (GT-BUILD, GT-CLEAN)
- `docker build --check` and hadolint are clean.

## Sources
- https://docs.docker.com/build/building/best-practices/
- https://docs.docker.com/reference/build-checks/
- https://github.com/hadolint/hadolint
