# The always-on web app: editor, queue, job pages and the device API.
# Runs anywhere (jungean in production); the tree polls it for jobs.
FROM python:3.12-slim

WORKDIR /app
COPY upload/requirements-web.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY upload/src/store.py ./store.py
COPY upload/src/webapp ./webapp

RUN useradd --system --uid 10001 tree && mkdir /data && chown tree /data
USER tree
ENV TREE_DB=/data/tree.db PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 5000

# One worker: SQLite + a lock-free design is happiest in one process; the
# threads cover the 2 s polling from every open job page.
CMD ["gunicorn", "--workers", "1", "--threads", "8", "--bind", "0.0.0.0:5000", \
     "--access-logfile", "-", "webapp.app:app"]
