# Judge-runnable image: generation, gates, fault injection, Harbor export and reports run offline.
# Model evaluation additionally needs API keys passed as environment variables (never baked in).
FROM python@sha256:e70237b264442328526ff29d6b3c43bd8abcf6cbab78a949322fb69b7d91d6b6
WORKDIR /opt/needlepoint
COPY requirements.lock pyproject.toml README.md ./
RUN pip install --no-cache-dir -r requirements.lock
COPY needlepoint ./needlepoint
COPY studio ./studio
COPY recipes ./recipes
COPY evidence ./evidence
COPY tests ./tests
COPY scripts ./scripts
RUN pip install --no-cache-dir --no-deps -e . && chmod +x scripts/*.sh
EXPOSE 8000
ENTRYPOINT ["needlepoint"]
# Studio: docker run -p 8000:8000 needlepoint serve --host 0.0.0.0
CMD ["--help"]
