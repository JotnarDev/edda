# The web interface (Svelte), built once and copied into the final image as static files.
FROM node:26-alpine AS web
WORKDIR /src/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web ./
RUN npm run build

FROM python:3.15-alpine
# rsgain measures ReplayGain; chromaprint gives fpcalc, the fingerprints AcoustID identifies songs with and finds
# repeated ones; ffmpeg and flac decode every file for the file check
RUN apk add --no-cache su-exec rsgain chromaprint ffmpeg flac
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --root-user-action=ignore -r requirements.txt
COPY edda ./edda
COPY --from=web /src/static ./static
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh

ENV MUSIC_DIR=/music DATA_DIR=/data PYTHONUNBUFFERED=1
# the commit, shown in the interface: docker build --build-arg EDDA_BUILD=$(git rev-parse --short HEAD)
ARG EDDA_BUILD=""
ENV EDDA_BUILD=$EDDA_BUILD
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD wget -qO- http://127.0.0.1:8000/healthz >/dev/null || exit 1
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["uvicorn", "edda.main:app", "--host", "0.0.0.0", "--port", "8000", "--log-level", "warning", "--no-proxy-headers"]
