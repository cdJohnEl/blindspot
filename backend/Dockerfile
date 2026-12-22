FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt "adaption>=0.7.0"
COPY app app
RUN useradd -m app && mkdir /data && chown app /data
USER app
ENV DATABASE_PATH=/data/blindspot.db PORT=8000
# One worker: live event streams are held in memory.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers"]
