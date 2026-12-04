FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY web ./web
RUN pip install --no-cache-dir -e .

ENV LASTBITE_DB=sqlite:////data/lastbite.db
VOLUME /data
EXPOSE 8000
CMD ["uvicorn", "lastbite.api:app", "--host", "0.0.0.0", "--port", "8000"]
