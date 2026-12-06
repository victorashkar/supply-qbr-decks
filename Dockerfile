# Builds and verifies the latest quarter's deck from the committed extract.
#
#   docker build -t supply-qbr .
#   mkdir -p out
#   docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/out:/out" supply-qbr
#
# The container runs `dbt build` (3 models, 26 tests) into /app/build, then
# writes /out/supply-qbr-<quarter>.pptx and reopens it to verify every
# figure. Any other supply-qbr command can be given instead, for example
#   docker run --rm -v "$PWD/out:/out" supply-qbr build-all --out /out
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DBT_SEND_ANONYMOUS_USAGE_STATS=false \
    # A user given with --user has no home directory in the image.
    HOME=/tmp

WORKDIR /app

# Dependencies first, so editing the code does not reinstall them.
COPY docker/constraints.txt docker/constraints.txt
COPY pyproject.toml ./
COPY src/ src/
# dbt_build.py finds the dbt project next to src/, so install in editable
# mode from /app (see the Limitations section of the README).
RUN pip install -c docker/constraints.txt -e .

COPY dbt/ dbt/
COPY data/extract/ data/extract/

# build/ holds the dbt-built DuckDB file; /out is where the deck goes. Both
# are writable by any user so the deck can be owned by the caller.
RUN mkdir -p build /out && chmod 777 build /out

VOLUME ["/out"]
ENTRYPOINT ["supply-qbr"]
CMD ["build", "--quarter", "latest", "--out", "/out"]
