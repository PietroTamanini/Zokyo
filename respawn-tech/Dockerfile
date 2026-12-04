FROM python:3.11-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=5500

WORKDIR /site

COPY server.py index.html robots.txt sitemap.xml favicon.* respawn-identidade.png ./
COPY assets/ assets/
COPY css/ css/
COPY fonts/ fonts/
COPY js/ js/
COPY os/ os/

RUN chmod -R go-w /site
USER nobody

EXPOSE 5500

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5500/', timeout=3).read()" || exit 1

CMD ["python", "server.py"]
