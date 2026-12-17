FROM python:3.12-slim AS build
WORKDIR /src
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir --prefix=/install .

FROM python:3.12-slim
RUN useradd --create-home --uid 10001 app && mkdir /app && chown app /app
COPY --from=build /install /usr/local
COPY --chown=app data /app/data
WORKDIR /app
USER app
ENTRYPOINT ["fault-triage"]
