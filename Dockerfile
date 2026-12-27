FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/data

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY dailygamebot ./dailygamebot

# Refuse to build an image in which a ready game fails its sample share texts (GAM-5).
RUN python -m dailygamebot.tools selftest

RUN useradd --uid 1000 --create-home bot && mkdir -p /data && chown bot:bot /data
USER bot

CMD ["python", "-m", "dailygamebot"]
