# Wörterbücher aus FreeDict (Englisch, Französisch, Latein) in eine Datenbank wandeln
FROM python:3.13-slim AS woerter
WORKDIR /bau
COPY werkzeug/fremdwoerter.py .
RUN apt-get update \
 && for s in eng fra lat; do apt-get download dict-freedict-$s-deu && mkdir $s-deu && dpkg -x dict-freedict-$s-deu_*.deb $s-deu || exit 1; done \
 && python fremdwoerter.py . fremdwoerter.db

FROM python:3.13-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends libreoffice-writer-nogui tzdata ca-certificates \
      fonts-noto-core fonts-hosny-amiri fonts-farsiweb fonts-dejavu fonts-liberation fonts-inter \
      fonts-crosextra-carlito fonts-crosextra-caladea \
      libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.ttf /usr/local/share/fonts/
COPY *.py *.css tls.pem woerterbuch.json.gz ./
COPY --from=woerter /bau/fremdwoerter.db ./

ENV PYTHONUNBUFFERED=1 TZ=Europe/Berlin
EXPOSE 8788
CMD ["python", "app.py"]
