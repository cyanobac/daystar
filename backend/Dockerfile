# Daystar backend (FastAPI + uvicorn).
#
# Editable install so a dev bind-mount of ./backend over /app reflects code
# changes live (the compose override adds --reload). The mariadb python
# connector compiles against the MariaDB Connector/C, so build deps are needed
# to install it and libmariadb3 to run it.
FROM python:3.12-slim

# Build + runtime deps for the `mariadb` connector.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        gcc \
        libmariadb-dev \
        libmariadb3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install the package. Copying first lets Docker cache the dependency layer;
# the dev bind-mount later shadows this with the live source tree.
COPY pyproject.toml ./
COPY daystar ./daystar
RUN pip install --no-cache-dir -e .

EXPOSE 8000

CMD ["uvicorn", "daystar.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
