# Built by the Supervisor on the Home Assistant host. The digest covers amd64 and arm64.
FROM python:3.13-alpine3.24@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --no-deps --only-binary :all: --require-hashes \
        -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt

COPY src/hai /app/hai
ENV PYTHONPATH=/app PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
CMD ["python", "-m", "hai.app"]
