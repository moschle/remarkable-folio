FROM python:3.13-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends libreoffice-writer-nogui tzdata ca-certificates \
      fonts-noto-core fonts-hosny-amiri fonts-farsiweb fonts-dejavu fonts-liberation \
      fonts-crosextra-carlito fonts-crosextra-caladea \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py tls.pem ./

ENV PYTHONUNBUFFERED=1 TZ=Europe/Berlin
EXPOSE 8788
CMD ["python", "app.py"]
