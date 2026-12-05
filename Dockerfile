# Argus in one image: the dashboard and the whole detection pipeline.
#
#   docker compose up --build        dashboard on http://localhost:8000
#   docker compose run --rm argus help
#
ARG BASE_IMAGE=python:3.13-slim
FROM ${BASE_IMAGE}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/tmp/matplotlib \
    ARGUS_PORT=8000

WORKDIR /argus

# Dependencies first, so that code changes do not reinstall them.
# constraints.txt pins the exact versions the published results were produced with.
# libexpat is the one system library the rasterio wheel expects and the slim image lacks.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libexpat1 \
 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt constraints.txt ./
RUN pip install -r requirements.txt -c constraints.txt \
 && python -c "import rasterio, pyogrio, geopandas, scipy, matplotlib, PIL, requests"

# Code, the dashboard and the committed results. The data pack and the intermediates are never
# copied (see .dockerignore): they are mounted at run time by docker-compose.yml.
COPY src/ src/
COPY app/ app/
COPY outputs/ outputs/
COPY docs/ docs/
COPY docker/entrypoint.sh /usr/local/bin/argus
RUN sed -i 's/\r$//' /usr/local/bin/argus \
 && chmod +x /usr/local/bin/argus \
 && mkdir -p data work

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=5s --retries=3 CMD ["argus", "healthcheck"]

ENTRYPOINT ["argus"]
CMD ["serve"]
