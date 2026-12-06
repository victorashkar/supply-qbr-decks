# LibreOffice, poppler and the Carlito font, for scripts/render_slides.py.
#
#   docker build -f docker/render.Dockerfile -t supply-qbr-render .
#   docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/repo" supply-qbr-render
#
# The checkout is mounted at /repo, so the script and the committed decks
# come from it, not from the image. With no arguments it renders the latest
# deck in artifacts/ into docs/; arguments after the image name go to the
# script, for example `--out build/render`.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    # A user given with --user has no home directory in the image.
    HOME=/tmp

# Carlito has Calibri's letter widths, so text wraps where it would in
# PowerPoint; fontconfig maps Calibri to it.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       libreoffice-impress poppler-utils fonts-crosextra-carlito fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY docker/constraints.txt /tmp/constraints.txt
RUN pip install -c /tmp/constraints.txt python-pptx pillow

WORKDIR /repo
ENTRYPOINT ["python", "scripts/render_slides.py"]
